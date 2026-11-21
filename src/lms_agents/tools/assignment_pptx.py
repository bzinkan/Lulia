"""PowerPoint export of a stored slide deck (chat-first Phase 3b).

The deck's slides are rebuilt from the row's ``content_json`` through
``slide_html_builder.deck_documents``, rasterized to 1920x1080 PNGs with
Playwright (``slide_image_renderer``) and packed by ``deck_assembler`` into a
16:9 PPTX, one full-bleed image per slide; the teacher variant carries the
speaker notes. Cached per (assignment, version, variant) in the generated
bucket under ``assignments/{id}/v{version}/{variant}.pptx`` and served through
a short-lived presigned URL, exactly like ``assignment_pdf``.
"""
from __future__ import annotations

import logging
import os
import tempfile
from typing import Any

from src.lms_agents.tools.assignment_pdf import bucket_name, normalize_variant

log = logging.getLogger(__name__)

PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
DECK_TEMPLATE = "slide_deck"


class PptxUnavailable(RuntimeError):
    """The row is not a deck or has no stored content."""


def pptx_key(assignment_id: str, version: int | None, variant: str) -> str:
    try:
        v = max(1, int(version or 1))
    except (TypeError, ValueError):
        v = 1
    return f"assignments/{assignment_id}/v{v}/{normalize_variant(variant)}.pptx"


def deck_work_order(row: dict) -> dict:
    """Grade, subject and codes for the slide chips: the stored work order, else
    the deck's own meta."""
    wo = row.get("work_order") if isinstance(row.get("work_order"), dict) else {}
    content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
    meta = ((content.get("deck") or {}).get("meta") or {}) if isinstance(content.get("deck"), dict) else {}
    return {
        "grade_level": wo.get("grade_level") or meta.get("grade") or "",
        "subject": wo.get("subject") or meta.get("subject") or "",
        "standards_ids": wo.get("standards_ids") or meta.get("codes") or [],
    }


def build_pptx_bytes(row: dict, variant: str = "student") -> tuple[bytes, int]:
    """(pptx bytes, slide count) for a deck row. SYNC: call via asyncio.to_thread."""
    from src.lms_agents.tools.deck_assembler import images_to_pptx
    from src.lms_agents.tools.slide_html_builder import deck_documents
    from src.lms_agents.tools.slide_image_renderer import slides_html_to_pngs

    content = row.get("content_json")
    if (row.get("output_template_id") or "") != DECK_TEMPLATE or not isinstance(content, dict) or not content.get("deck"):
        raise PptxUnavailable("Only a slide deck has a PowerPoint export. Say \"make slides for this\" on a sheet first.")
    teacher = normalize_variant(variant) == "teacher"
    from src.lms_agents.tools.sheet_looks import base_theme
    theme = base_theme(row.get("design_theme") or "retro_earth")
    docs = deck_documents(content, deck_work_order(row), theme, teacher=teacher)
    workdir = tempfile.mkdtemp(prefix="pptx_")
    pngs = slides_html_to_pngs([d["html"] for d in docs], workdir, prefix="s")
    out_path = os.path.join(workdir, "deck.pptx")
    images_to_pptx(pngs, out_path, title=str(row.get("title") or "Slides"),
                   notes=[d["notes"] for d in docs] if teacher else None)
    with open(out_path, "rb") as f:
        data = f.read()
    for p in pngs + [out_path]:
        try:
            os.remove(p)
        except OSError:
            pass
    try:
        os.rmdir(workdir)
    except OSError:
        pass
    return data, len(pngs)


def ensure_pptx(
    assignment_id: str,
    row: dict,
    variant: str = "student",
    *,
    download_name: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Build (or reuse) the PPTX for ``row`` and return ``{key, url, cached, variant, version, slide_count}``."""
    from src.lms_agents.tools import storage

    variant = normalize_variant(variant)
    if (row.get("output_template_id") or "") != DECK_TEMPLATE:
        raise PptxUnavailable("Only a slide deck has a PowerPoint export. Say \"make slides for this\" on a sheet first.")
    version = row.get("version") or 1
    key = pptx_key(assignment_id, version, variant)
    bucket = bucket_name()
    cached = (not force) and storage.exists(bucket, key)
    slide_count = None
    if not cached:
        data, slide_count = build_pptx_bytes(row, variant)
        storage.put_bytes(bucket, key, data, content_type=PPTX_MIME)
        log.info(f"[assignment_pptx] built {key} ({len(data)} bytes, {slide_count} slides)")
    else:
        content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
        slide_count = ((content.get("deck") or {}).get("slide_count")) if isinstance(content.get("deck"), dict) else None
    url = storage.presigned_get(bucket, key, download_name=download_name)
    return {"key": key, "url": url, "cached": cached, "variant": variant, "version": version, "slide_count": slide_count}
