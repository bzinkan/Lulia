"""Server-side PDF for generated assignments (Phase 0 of docs/CHAT_FIRST_PLAN.md).

The stored HTML of an assignment (``file_paths.student_html`` / ``answer_key_html``)
is rendered to a Letter PDF with Playwright Chromium (already in the api image for the
deck pipeline), stored in the generated bucket under
``assignments/{id}/v{version}/{variant}.pdf`` and served through a short-lived
presigned URL, the same way the worksheet shelf serves its PDFs. The object is cached
by (assignment, version, variant), so a refine that bumps ``version`` gets a fresh file
and an unchanged sheet never renders twice.
"""
from __future__ import annotations

import logging
import os
from typing import Any

from src.lms_agents.tools.visual_images import BROKEN_IMAGE, has_placeholder

log = logging.getLogger(__name__)

VARIANTS = ("student", "teacher")
_TEACHER_ALIASES = {"teacher", "answer_key", "key", "with_key"}


class PdfUnavailable(RuntimeError):
    """The assignment has no rendered HTML (still generating, failed, or skipped)."""


def bucket_name() -> str:
    return os.environ.get("S3_BUCKET_GENERATED", "lulia-generated")


def normalize_variant(variant: str | None) -> str:
    return "teacher" if (variant or "").strip().lower() in _TEACHER_ALIASES else "student"


def pdf_key(assignment_id: str, version: int | None, variant: str) -> str:
    try:
        v = max(1, int(version or 1))
    except (TypeError, ValueError):
        v = 1
    return f"assignments/{assignment_id}/v{v}/{normalize_variant(variant)}.pdf"


def grids_redrawn(row: dict) -> bool:
    """A sheet whose stored page printed its coordinate grids too small to count on (Phase 183,
    `template_renderer.shrank_grids`): it is drawn again from its content, the way the Word copy
    is. A shelf copy keeps its page. `sheet_codes.redraws_grids` says whether a sheet whose
    copies were already printed with scan codes keeps the page they were printed from."""
    fp = row.get("file_paths") or {}
    content = row.get("content_json")
    if not isinstance(fp, dict) or fp.get("source") or not isinstance(content, dict):
        return False
    from src.lms_agents.tools.template_renderer import shrank_grids
    return shrank_grids(row.get("output_template_id") or "", content, fp.get("student_html") or "")


def html_for(row: dict, variant: str, *, redraw_grids: bool = True) -> str:
    """The page of a sheet as it is shown and printed: its stored HTML, or the page drawn
    again from its content where the stored one is out of date. ``redraw_grids=False`` keeps
    a stored page whose grids printed small (`grids_redrawn`), for copies printed from it."""
    fp = row.get("file_paths") or {}
    if not isinstance(fp, dict):
        return ""
    key = "answer_key_html" if normalize_variant(variant) == "teacher" else "student_html"
    html = fp.get(key) or ""
    if (key == "answer_key_html" and row.get("output_template_id") == "quiz_test"
            and row.get("key_corrections") and row.get("content_json")):
        from src.lms_agents.tools.answer_rules import grading_key
        from src.lms_agents.crews.assignment_crew import render_python_view
        from src.lms_agents.tools.assessment_flow import without_old_explanations
        return render_python_view("quiz_test", without_old_explanations(row["content_json"], row["key_corrections"]),
                                  {"answer_key": grading_key(row, source=True)}, row.get("design_theme"),
                                  True, row.get("work_order"))
    if html and row.get("output_template_id") == "slide_deck":
        from src.lms_agents.tools.slide_html_builder import current_student_deck_preview
        return current_student_deck_preview(row, html, teacher=normalize_variant(variant) == "teacher")
    if html and ((row.get("output_template_id") in ("worksheet", "reading_comprehension")
                  and 'data-source-layout="2"' not in html and (row.get("content_json") or {}).get("passage")
                  and (row.get("content_json") or {}).get("questions") and not fp.get("source"))
                 or (redraw_grids and grids_redrawn(row))):
        from src.lms_agents.crews.assignment_crew import render_python_view
        from src.lms_agents.tools.answer_rules import grading_key
        return render_python_view(row["output_template_id"], row["content_json"], {"answer_key": grading_key(row)},
                                  row.get("design_theme") or "retro_earth", normalize_variant(variant) == "teacher",
                                  row.get("work_order"))
    return html


def _check_drawings(html: str) -> None:
    if has_placeholder(html):
        raise PdfUnavailable("A drawing is missing. Check the drawing before printing this copy.")


def html_to_pdf_bytes(html: str, *, timeout_ms: int = 60_000) -> bytes:
    """Render one HTML document to a Letter PDF. SYNC: call via asyncio.to_thread."""
    _check_drawings(html)
    from playwright.sync_api import sync_playwright

    # The Python templates set `@page { margin: 0; size: letter }` and pad `.page`
    # themselves; Gemini-rendered HTML usually does not, so give it a margin.
    margin = "0" if "@page" in html else "0.3in"
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page()
            page.set_default_timeout(timeout_ms)
            # "load" rather than "networkidle": a blocked font CDN must not hang the render.
            page.set_content(html, wait_until="load")
            try:
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:  # noqa: BLE001 - fonts may never settle; print anyway
                pass
            page.emulate_media(media="print")
            if page.locator(".question-visual img").evaluate_all(BROKEN_IMAGE):
                raise PdfUnavailable("A drawing could not load. Check the drawing and try again.")
            pdf = page.pdf(
                format="Letter",
                print_background=True,
                prefer_css_page_size=True,
                margin={"top": margin, "bottom": margin, "left": margin, "right": margin},
            )
        finally:
            browser.close()
    return pdf


def ensure_pdf(
    assignment_id: str,
    row: dict,
    variant: str = "student",
    *,
    download_name: str | None = None,
    force: bool = False,
    redraw_grids: bool = True,
) -> dict[str, Any]:
    """Render (or reuse) the PDF for ``row`` and return ``{key, url, cached, variant, version}``."""
    from src.lms_agents.tools import storage

    variant = normalize_variant(variant)
    html = html_for(row, variant, redraw_grids=redraw_grids)
    if not html.strip():
        raise PdfUnavailable("This assignment has no rendered copy yet.")
    _check_drawings(html)
    version = row.get("version") or 1
    key = pdf_key(assignment_id, version, variant)
    if normalize_variant(variant) == "teacher" and row.get("key_corrections"):
        import hashlib
        import json
        digest = hashlib.sha256(json.dumps(row["key_corrections"], sort_keys=True).encode()).hexdigest()[:16]
        key = key.removesuffix(".pdf") + f".{digest}.pdf"
    if row.get("output_template_id") == "slide_deck" and 'data-reading-version="2"' in html:
        key = key.removesuffix(".pdf") + ".slides2.pdf"
    elif 'data-source-layout="2"' in html:
        key = key.removesuffix(".pdf") + ".reading2.pdf"
    if redraw_grids and grids_redrawn(row):        # not the file its small grids were cached in (Phase 183)
        key = key.removesuffix(".pdf") + ".grids2.pdf"
    bucket = bucket_name()
    cached = (not force) and storage.exists(bucket, key)
    if not cached:
        pdf = html_to_pdf_bytes(html)
        storage.put_bytes(bucket, key, pdf, content_type="application/pdf")
        log.info(f"[assignment_pdf] rendered {key} ({len(pdf)} bytes)")
    url = storage.presigned_get(bucket, key, download_name=download_name)
    return {"key": key, "url": url, "cached": cached, "variant": variant, "version": version}
