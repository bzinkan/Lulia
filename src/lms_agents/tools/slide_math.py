"""Typeset only equation paragraphs in Office slides. The surrounding text and input boxes stay editable."""
from copy import deepcopy
from io import BytesIO

from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from src.lms_agents.tools import visual_images
from src.lms_agents.tools.math_notation import has_math, html_math, plain_math

MATH_PICTURE = "Typeset mathematics"


def _paragraph_html(paragraph, width_px, background):
    # Lulia writes one font per paragraph. Explicit newlines are soft line breaks in the Office file.
    run = next(iter(paragraph.runs), None)
    font = run.font if run is not None else paragraph.font
    size = (font.size or paragraph.font.size or Pt(20)).pt
    color = str(font.color.rgb) if font.color.type == MSO_COLOR_TYPE.RGB else "2B2622"
    alignment = "center" if paragraph.alignment == PP_ALIGN.CENTER else "left"
    words = paragraph.text.replace("\v", "\n")
    return (f'<div style="width:{width_px}px;font:{700 if font.bold else 400} {size}pt Arial,sans-serif;'
            f'color:#{color};background:#{background};white-space:pre-wrap;overflow-wrap:anywhere;text-align:{alignment}">'
            f'{html_math(words)}</div>')


def _plain_runs(paragraph):
    for run in paragraph.runs:
        run.text = plain_math(run.text)


def typeset_slide_math(prs, *, pictures):
    """Measure mixed text blocks in one Chromium batch, placing images only for their math paragraphs."""
    jobs, fragments = [], []
    for slide in prs.slides:
        for shape in slide.shapes:
            if not shape.has_text_frame or not has_math(shape.text):
                continue
            frame = shape.text_frame
            if not pictures:
                for paragraph in frame.paragraphs:
                    _plain_runs(paragraph)
                continue
            width = max(1, shape.width - frame.margin_left - frame.margin_right)
            px = max(1, round(visual_images.PX_PER_INCH * width / Inches(1)))
            jobs.append((slide, shape, width, len(fragments)))
            background = "FFFFFF"
            if shape.fill.type == MSO_FILL_TYPE.SOLID and shape.fill.fore_color.type == MSO_COLOR_TYPE.RGB:
                background = str(shape.fill.fore_color.rgb)
            fragments.extend(_paragraph_html(p, px, background) for p in frame.paragraphs)
    if not jobs:
        return
    images = visual_images.draw(fragments, width_px=round(prs.slide_width.inches * visual_images.PX_PER_INCH),
                                css="<style>.vx.vx{padding:0}math{font-family:math}</style>")
    for slide, shape, width, start in jobs:
        frame = shape.text_frame
        paragraphs = frame.paragraphs
        drawn = images[start:start + len(paragraphs)]
        if not all(drawn):
            for paragraph in paragraphs:
                _plain_runs(paragraph)
            continue
        height = max(1, shape.height - frame.margin_top - frame.margin_bottom)
        gaps = [int(p.space_after or 0) for p in paragraphs[:-1]] + [0]
        heights = [Inches(pic.height_in) for pic in drawn]
        needed = sum(heights) + sum(gaps)
        scale = min(1, height / needed)
        top = shape.top + frame.margin_top
        if frame.vertical_anchor == MSO_ANCHOR.MIDDLE:
            top += round((height - needed * scale) / 2)
        # Keep the original shape's border/fill, and keep the new paragraphs in the same stacking order.
        after = shape._element
        for p, pic, block_height, gap in zip(paragraphs, drawn, heights, gaps):
            left = shape.left + frame.margin_left
            w, h = max(1, round(width * scale)), max(1, round(block_height * scale))
            if p.alignment == PP_ALIGN.CENTER:
                left += (width - w) // 2
            words = p.text.replace("\v", "\n")
            if has_math(words):
                added = slide.shapes.add_picture(BytesIO(pic.png), left, top, w, h)
                added.name = MATH_PICTURE
                added._element.nvPicPr.cNvPr.set("descr", plain_math(words))
            else:
                added = slide.shapes.add_textbox(left, top, w, h)
                box = added.text_frame
                box.margin_left = box.margin_right = box.margin_top = box.margin_bottom = 0
                box.word_wrap = True
                first = box.paragraphs[0]._p
                first.getparent().replace(first, deepcopy(p._p))
                if scale < 1:
                    for run in box.paragraphs[0].runs:
                        if run.font.size:
                            run.font.size = Pt(run.font.size.pt * scale)
            after.addnext(added._element)
            after = added._element
            top += h + round(gap * scale)
        frame.clear()
