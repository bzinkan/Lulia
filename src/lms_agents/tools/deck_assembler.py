"""Assemble an ordered list of slide PNGs into deliverable deck formats.

Used by the catalog slide-deck pipeline: each slide is rendered to a full-bleed PNG
(by slide_image_renderer), then this module packs them into:
  - PDF  (Pillow; zero deps beyond Pillow, canonical artifact)
  - PPTX (python-pptx; one full-slide image per slide, drop into PowerPoint/Slides)

The Google Slides container is handled separately (gemini_slides.create_google_slides_from_images),
since it needs the library Google identity + public image URLs.
"""
from __future__ import annotations

import io
from typing import Iterable

from PIL import Image

# 16:9 slide at 96 DPI → 1280x720 logical; we render PNGs at 1920x1080 (2x) for crispness.
SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5


def _load_rgb(paths: Iterable[str]) -> list[Image.Image]:
    imgs = []
    for p in paths:
        im = Image.open(p)
        if im.mode != "RGB":
            im = im.convert("RGB")
        imgs.append(im)
    return imgs


def images_to_pdf(png_paths: list[str], out_path: str) -> str:
    """Pack PNG slides into a single PDF (one image per page). Returns out_path."""
    if not png_paths:
        raise ValueError("no slides to assemble")
    imgs = _load_rgb(png_paths)
    imgs[0].save(out_path, "PDF", save_all=True, append_images=imgs[1:], resolution=150.0)
    return out_path


def images_to_pdf_bytes(png_paths: list[str]) -> bytes:
    if not png_paths:
        raise ValueError("no slides to assemble")
    imgs = _load_rgb(png_paths)
    buf = io.BytesIO()
    imgs[0].save(buf, "PDF", save_all=True, append_images=imgs[1:], resolution=150.0)
    return buf.getvalue()


def set_picture_description(shape, description: str) -> None:
    """Write the Office picture's alternative text, separately from the speaker notes."""
    if description:
        shape._element.xpath("./p:nvPicPr/p:cNvPr")[0].set("descr", description)


def images_to_pptx(png_paths: list[str], out_path: str, title: str = "",
                   notes: list[str] | None = None, *, descriptions: list[str] | None = None) -> str:
    """Pack PNG slides into a 16:9 PPTX, each slide a single full-bleed image.
    `notes[i]`, when given, becomes slide i's speaker notes (the teacher deck)."""
    from pptx import Presentation
    from pptx.util import Inches

    if not png_paths:
        raise ValueError("no slides to assemble")
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    blank = prs.slide_layouts[6]  # fully blank layout
    for i, p in enumerate(png_paths):
        slide = prs.slides.add_slide(blank)
        shape = slide.shapes.add_picture(p, 0, 0, width=prs.slide_width, height=prs.slide_height)
        if descriptions and i < len(descriptions):
            set_picture_description(shape, descriptions[i])
        if notes and i < len(notes) and notes[i]:
            slide.notes_slide.notes_text_frame.text = str(notes[i])
    if title:
        prs.core_properties.title = title
    prs.save(out_path)
    return out_path


if __name__ == "__main__":
    # Self-test: synthesize 3 dummy slide PNGs and assemble both formats.
    import os
    import tempfile
    from PIL import ImageDraw

    tmp = tempfile.mkdtemp(prefix="deck_test_")
    pngs = []
    for i, color in enumerate([(216, 108, 82), (251, 243, 228), (60, 42, 30)]):
        im = Image.new("RGB", (1920, 1080), color)
        d = ImageDraw.Draw(im)
        d.text((80, 80), f"Slide {i + 1}", fill=(255, 255, 255) if i != 1 else (60, 42, 30))
        p = os.path.join(tmp, f"slide_{i}.png")
        im.save(p)
        pngs.append(p)

    pdf = images_to_pdf(pngs, os.path.join(tmp, "deck.pdf"))
    pptx = images_to_pptx(pngs, os.path.join(tmp, "deck.pptx"), title="Test Deck")
    print(f"PDF  : {pdf}  ({os.path.getsize(pdf)} bytes)")
    print(f"PPTX : {pptx}  ({os.path.getsize(pptx)} bytes)")
    assert os.path.getsize(pdf) > 1000 and os.path.getsize(pptx) > 1000
    print("OK: both formats assembled from 3 slides")
