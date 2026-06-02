"""End-to-end: build one grade-appropriate slide deck for a single catalog row.

catalog row → grade-appropriate questions (reuse run_content_agent + pedagogy brief)
           → 16:9 grade-styled slide HTML (slide_html_builder)
           → PNGs (slide_image_renderer, Playwright)
           → blob upload + PDF + PPTX (deck_assembler) + Google Slides deck in the
             org-owned Shared Drive (gemini_slides.create_google_slides_from_images).

We construct curriculum_output straight from the catalog row (which carries the
standard code + description), so no DB standards lookup / teacher context is needed
for a library deck. Synchronous + Playwright-using → call it from a script or, from
async Inngest, via asyncio.to_thread (a worker thread has no event loop, so sync
Playwright is safe there).
"""
from __future__ import annotations

import logging
import os
import tempfile
import uuid

log = logging.getLogger(__name__)

BUCKET = "lulia-generated"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _curriculum_from_row(wo: dict) -> dict:
    std = (wo.get("standards_ids") or [""])[0]
    return {
        "standards": [{
            "code": std,
            "description": wo.get("standard_description", ""),
            "grade_level": wo.get("grade_level", ""),
            "subject": wo.get("subject", ""),
            "domain": wo.get("domain", ""),
        }],
        "subject": wo.get("subject", ""),
        "grade_level": wo.get("grade_level", ""),
        "standards_count": 1,
    }


def _theme_for(wo: dict) -> str:
    # Could vary by band later; modern_clean is the safe default the renderer themes.
    return wo.get("design_theme") or "modern_clean"


def build_deck_for_row(wo: dict, *, make_slides: bool = True,
                       make_pdf: bool = True, make_pptx: bool = True,
                       question_count: int | None = None) -> dict:
    """Generate every artifact for one catalog work_order. Returns a dict of URLs +
    metadata (pdf_url, pptx_url, slides_url, presentation_id, slide_count, title)."""
    from src.lms_agents.crews.assignment_crew import _get_client, run_content_agent
    from src.lms_agents.tools.pedagogy_director import generate_brief
    from src.lms_agents.tools.slide_html_builder import build_slide_htmls
    from src.lms_agents.tools.slide_image_renderer import slides_html_to_pngs
    from src.lms_agents.tools import storage

    wo = dict(wo)
    wo.setdefault("output_template_id", "worksheet")
    wo.setdefault("question_count", question_count or 6)
    wo.setdefault("difficulty_distribution", {"easy": 2, "medium": 3, "hard": 1})
    theme = _theme_for(wo)

    curr = _curriculum_from_row(wo)
    brief = None
    try:
        brief = generate_brief(wo, curr)
    except Exception as e:
        log.warning(f"[Deck] brief generation failed (continuing): {e}")

    content = run_content_agent(_get_client(), wo, curr, brief)
    title = (content.get("title")
             or f"{wo.get('course') or wo.get('subject')}: {(wo.get('standards_ids') or [''])[0]}")

    htmls = build_slide_htmls(content, brief, wo, theme=theme)
    workdir = tempfile.mkdtemp(prefix="deck_")
    pngs = slides_html_to_pngs(htmls, workdir, prefix="s")

    rid = str(wo.get("catalog_row_id") or uuid.uuid4().hex[:8])
    out = {"title": title, "slide_count": len(pngs)}

    # Upload each slide PNG → public URL (needed for Slides createImage).
    img_urls = []
    for i, p in enumerate(pngs):
        key = f"decks/{rid}/s{i:03d}.png"
        with open(p, "rb") as f:
            storage.put_bytes(BUCKET, key, f.read(), "image/png")
        img_urls.append(storage.public_url(BUCKET, key))

    if make_pdf:
        from src.lms_agents.tools.deck_assembler import images_to_pdf
        pdf_path = os.path.join(workdir, "deck.pdf")
        images_to_pdf(pngs, pdf_path)
        with open(pdf_path, "rb") as f:
            storage.put_bytes(BUCKET, f"decks/{rid}/deck.pdf", f.read(), "application/pdf")
        out["pdf_url"] = storage.public_url(BUCKET, f"decks/{rid}/deck.pdf")

    if make_pptx:
        from src.lms_agents.tools.deck_assembler import images_to_pptx
        pptx_path = os.path.join(workdir, "deck.pptx")
        images_to_pptx(pngs, pptx_path, title=title)
        with open(pptx_path, "rb") as f:
            storage.put_bytes(BUCKET, f"decks/{rid}/deck.pptx", f.read(), PPTX_MIME)
        out["pptx_url"] = storage.public_url(BUCKET, f"decks/{rid}/deck.pptx")

    if make_slides:
        from src.lms_agents.tools.gemini_slides import create_google_slides_from_images
        res = create_google_slides_from_images(img_urls, title)
        out["slides_url"] = res["url"]
        out["presentation_id"] = res["presentation_id"]

    log.info(f"[Deck] row {rid} built: {out.get('slide_count')} slides "
             f"slides_url={out.get('slides_url')}")
    return out
