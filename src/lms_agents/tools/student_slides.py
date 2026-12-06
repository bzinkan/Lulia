"""Student slides: a sheet as a Chromebook activity students type into (Phase 85).

Brian gives his class a slides assignment in Google Classroom, separate from the
worksheet, that students work through on their Chromebooks. This turns any sheet's
stored content into that file with no model call: a cover with a box for the
student's name and the directions, the reading and tutorial when supplied, one
slide a question with its drawing and a box to type the answer in, and a last
slide that says to turn it in. Math examples use separate practice problems.
Students type; nothing is dragged.

The file is a PowerPoint; "Save to Google Slides" uploads it to the teacher's Drive,
where Google turns it into Google Slides for Classroom's "Make a copy for each student".
"""
from __future__ import annotations

import io
import base64
import logging
import re
from typing import Any

from src.lms_agents.tools.assignment_docx import DocxUnavailable, check_exportable, sheet_parts, uses_alternate_question_text
from src.lms_agents.tools.slide_artwork import TUTORIAL_FIELD, encoded_art, question_art
from src.lms_agents.tools.assignment_pdf import bucket_name
from src.lms_agents.tools import slide_practice as practice
from src.lms_agents.tools.student_slide_lesson import FIELD as LESSON_FIELD
from src.lms_agents.tools.assignment_pptx import (
    CORAL, GREY, INK, PPTX_MIME, SLIDE_H, SLIDE_W, TEAL,
    _answer_box, _place_art, _place_picture, _size_for, _textbox, add_math_work,
)

log = logging.getLogger(__name__)

LAYOUT = 1                 # raise when the layout changes, so cached files are built again
PASSAGE_CHARS = 900        # about what one slide holds at a readable size
LESSON_LAYOUT_OFFSET = 10
ARTWORK_LAYOUT_OFFSET = 20


# Told to the writer after the Topic, so every question can be answered by typing. Never shown to a teacher
# (dashboard/src/lib/materialView.mjs takes it off the topic line).
WRITER_NOTE = ("(a Chromebook slides activity: students answer every question by typing a short answer; no drawing, "
               "circling or matching)")


class StudentSlidesUnavailable(RuntimeError):
    """The row has no stored questions to put on slides."""


# Slides are seen on a screen, so a library drawing shows its colour copy and a picture
# its flat colour, as teaching slides do; printed sheets keep the ink (Phase 48 rule).
SCREEN_CSS = ("<style>.library-diagram .diagram-colour{display:inline!important;}"
              ".library-diagram .diagram-ink{display:none!important;}"
              ".pic-flat{display:inline!important;}.pic-ink{display:none!important;}</style>")


def _screen_pictures(parts: dict, row: dict) -> dict:
    """{picture number: Picture} for every question with a drawing, in colour, in one browser.
    Each such question gets its ``picture`` number here (as the Word file's pictures do)."""
    from src.lms_agents.tools import sheet_looks as looks
    from src.lms_agents.tools import template_renderer as tr
    from src.lms_agents.tools.assignment_docx import _work_order
    from src.lms_agents.tools.mermaid_renderer import warm
    from src.lms_agents.tools.visual_images import draw, sheet_css
    from src.lms_agents.tools.visual_renderer import render_visual

    asked = [q for group in parts["groups"] for q in group["questions"] if q.get("visual")]
    if not asked:
        return {}
    css, body = sheet_css(looks.meta_from(_work_order(row)), row.get("design_theme"))
    try:
        warm({"questions": [{"visual": q["visual"]} for q in asked]}, tr._current_theme)
    except Exception as exc:  # noqa: BLE001 - a diagram that cannot be drawn falls back to HTML
        log.warning(f"[student_slides] diagrams not warmed: {exc}")
    htmls = []
    for q in asked:
        try:
            htmls.append(render_visual(q["visual"]) or "")
        except Exception as exc:  # noqa: BLE001 - one bad drawing is left out
            log.warning(f"[student_slides] drawing for question {q.get('number')} failed: {exc}")
            htmls.append("")
    drawn = draw(htmls, css=css + SCREEN_CSS, body_class=body)
    for n, q in enumerate(asked):
        q["picture"] = n
    return {n: pic for n, pic in enumerate(drawn) if pic is not None}


def _band(slide, prs, label: str):
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.14))
    bar.fill.solid()
    bar.fill.fore_color.rgb = RGBColor.from_string(TEAL)
    bar.line.fill.background()
    if label:
        _textbox(slide, 0.6, 0.3, SLIDE_W - 1.2, 0.5, [(label, 16, True, CORAL)])


def _passage_chunks(paragraphs: list[str]) -> list[list[tuple[int, str]]]:
    chunks, current, size = [], [], 0
    for number, text in enumerate(paragraphs, start=1):
        if current and size + len(text) > PASSAGE_CHARS:
            chunks.append(current)
            current, size = [], 0
        current.append((number, text))
        size += len(text)
    if current:
        chunks.append(current)
    return chunks


def _video_url(row: dict) -> str | None:
    order = row.get("work_order") or {}
    material = order.get("browser_material") or {}
    url = (material.get("video") or {}).get("url")
    if isinstance(url, str) and re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}", url):
        return url
    return None


def _layout(row: dict) -> int:
    # Keep existing files for worksheets whose exported contents are unchanged.
    layout = LAYOUT + 1 if _video_url(row) or uses_alternate_question_text(row) else LAYOUT
    from src.lms_agents.tools.sheet_text import secondary
    if secondary((row.get("work_order") or {}).get("grade_level")):
        layout += 1000
    content = row.get("content_json") or {}
    from src.lms_agents.tools.math_notation import contains_math
    if contains_math(content):
        layout += 100
    if content.get(LESSON_FIELD):
        layout += LESSON_LAYOUT_OFFSET
    if encoded_art(content, TUTORIAL_FIELD) or any(
        question_art(content, q.get("question_number")) for q in content.get("questions", []) if isinstance(q, dict)
    ):
        layout += ARTWORK_LAYOUT_OFFSET
    return layout + practice.MATH_STUDENT_LAYOUT_OFFSET if practice.uses_math_work(content, row.get("work_order") or {}) else layout


def _lesson(parts: dict, row: dict, math: bool) -> tuple[dict | None, list[str], dict]:
    lesson = (row.get("content_json") or {}).get(LESSON_FIELD) or {}
    passage = parts.get("passage") or (None if math else lesson.get("reading"))
    return passage, lesson.get("tutorial") or [], (lesson.get("examples") or {}) if math else {}


def _lesson_text(lines: list[str]) -> list[tuple]:
    return [(line, _size_for(line, ((65, 28), (110, 24), (999, 20))), False, INK) for line in lines]


def _html_art(art: str, label: str) -> str:
    return f'<img alt="{label}" src="data:image/jpeg;base64,{art}" style="object-fit:contain">' if art else ""


def drive_variant(row: dict) -> str:
    """The name a Drive copy is kept under (``google_exports.variant``, 16 characters at most)."""
    layout = _layout(row)
    variant = "chromebook" if layout == 1 else f"chromebook-s{layout}"
    variant = variant + "-a" if encoded_art(row.get("content_json")) else variant
    # A grade 7-12 file with a cover picture ran to 18 characters and could not be kept; it loses its "-s".
    return variant if len(variant) <= 16 else variant.replace("-s", "", 1)


def build_student_slides_bytes(row: dict, *, pictures: bool = True, legacy_math: str | None = None) -> tuple[bytes, int]:
    """(pptx bytes, slide count) of a sheet as a typing activity. SYNC: call via a thread."""
    from pptx import Presentation
    from pptx.util import Inches

    try:
        check_exportable(row)
        parts = sheet_parts(row, "student")
    except DocxUnavailable as exc:
        raise StudentSlidesUnavailable(str(exc)) from None
    questions = [q for group in parts["groups"] for q in group["questions"]]
    if not questions:
        raise StudentSlidesUnavailable("This sheet has no questions to put on slides.")
    order = row.get("work_order") or {}
    math_work = legacy_math != "single" and practice.uses_math_work(row["content_json"], order)
    grade = order.get("grade_level") or ""
    drawn = {}
    if pictures:
        try:
            drawn = _screen_pictures(parts, row)
        except Exception as exc:  # noqa: BLE001 - a file without pictures is still a file
            log.warning(f"[student_slides] drawings left out: {exc}")

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    prs.core_properties.title = f"{parts['title']} - Student slides"
    prs.core_properties.author = "Lulia Lesson Lab"
    blank = prs.slide_layouts[6]
    width = SLIDE_W - 1.2

    cover = prs.slides.add_slide(blank)
    _band(cover, prs, "")
    art = encoded_art(row.get("content_json"))
    cover_width = 7.1 if art else width
    title_size = _size_for(parts["title"], ((60, 34), (90, 29), (999, 24))) if art else 40
    _textbox(cover, 0.6, 1.0, cover_width, 1.4, [(parts["title"], title_size, True, INK)])
    if art:
        cover.shapes.add_picture(io.BytesIO(base64.b64decode(art)), Inches(8.0), Inches(1.1), width=Inches(4.7))
    _textbox(cover, 0.6, 2.5, 1.4, 0.6, [("Name", 22, True, INK)], anchor="middle")
    _answer_box(cover, 2.0, 2.5, 5.7 if art else 6.0, 0.7, "Type your name.")
    video_url = _video_url(row)
    if video_url:
        watch = _textbox(cover, 8.35, 5.9 if art else 2.5, SLIDE_W - 8.95, 0.7,
                         [("Watch the source video", 18, True, TEAL)], anchor="middle")
        watch.text_frame.paragraphs[0].runs[0].hyperlink.address = video_url
    directions = parts.get("instructions") or (practice.MATH_DIRECTIONS if math_work else
                                               "Read each slide. Type your answer in the box. Then turn it in.")
    _textbox(cover, 0.6, 3.6, cover_width, 2.6, [("Directions", 18, True, TEAL), (directions, 22, False, INK)])
    if parts.get("word_bank"):
        _textbox(cover, 0.6, 5.9, cover_width, 1.2, [("Word bank: " + " · ".join(parts["word_bank"]), 18, False, GREY)])

    passage, tutorial, examples = _lesson(parts, row, math_work)
    if passage and passage.get("paragraphs"):
        for chunk in _passage_chunks(passage["paragraphs"]):
            slide = prs.slides.add_slide(blank)
            _band(slide, prs, "Read")
            paragraphs = [(passage.get("title") or "Reading", 24, True, INK)] if chunk[0][0] == 1 else []
            paragraphs += [(f"{number}. {text}", 17, False, INK) for number, text in chunk]
            _textbox(slide, 0.6, 0.9, width, SLIDE_H - 1.3, paragraphs)

    def teaching_slide(label: str, lines: list[str], art: str = "") -> None:
        page = prs.slides.add_slide(blank)
        _band(page, prs, label)
        text_w = width * 0.56 if art else width
        _textbox(page, 0.6, 1.05, text_w, SLIDE_H - 1.55, _lesson_text(lines))
        if art:
            _place_art(page, art, 0.9 + text_w, 1.05, width - text_w - 0.3, SLIDE_H - 1.55)

    content = row["content_json"]
    if tutorial:
        teaching_slide("Lesson tutorial", tutorial, encoded_art(content, TUTORIAL_FIELD))
    for q in questions:
        if example := examples.get(str(q.get("number"))):
            teaching_slide("Worked example", example)
        slide = prs.slides.add_slide(blank)
        _band(slide, prs, f"Question {q.get('number')}" if q.get("number") is not None else "Question")
        text = q.get("text") or ""
        picture = drawn.get(q.get("picture")) if q.get("picture") is not None else None
        scene = question_art(content, q.get("number"))
        if math_work:
            text_w = practice.math_prompt_width(width, text, bool(picture or scene))
            layout = practice.math_work_layout(text, parts["title"], grade=grade, structured=not legacy_math)
            question_height = layout.question_bottom - 0.9
            size = practice.math_prompt_size(text, text_w, question_height)
        else:
            text_w = width * (0.55 if picture or scene else 1.0)
            size = _size_for(text, ((90, 30), (180, 26), (320, 22), (520, 19), (99999, 16)))
            question_height = 3.4
        _textbox(slide, 0.6, 0.9, text_w, question_height, [(text, size, False, INK)])
        if picture:
            _place_picture(slide, picture, 0.6 + text_w + 0.3, 0.9, width - text_w - 0.3, question_height)
        elif scene:
            _place_art(slide, scene, 0.9 + text_w, 0.9, width - text_w - 0.3, question_height)
        if math_work:
            add_math_work(slide, layout, legacy=legacy_math == "steps")
        else:
            _answer_box(slide, 0.6, 4.5, width, 2.4)

    done = prs.slides.add_slide(blank)
    _band(done, prs, "")
    _textbox(done, 0.6, 2.2, width, 2.5, [("You're done!", 44, True, INK),
                                         ("Check each answer, then turn it in on Google Classroom.", 24, False, GREY)],
             align="center")
    from src.lms_agents.tools.slide_math import typeset_slide_math
    typeset_slide_math(prs, pictures=pictures)
    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue(), len(prs.slides)


def _pct(value: float, whole: float) -> str:
    return f"{value / whole * 100:.3f}%"


def _cqw(points: float) -> str:
    """A PowerPoint point size as a share of the slide's width, so the preview scales like the slide."""
    return f"{points / (SLIDE_W * 72) * 100:.3f}cqw"


def _html_box(x, y, w, h, inner: str, cls: str = "", style: str = "") -> str:
    return (f'<div class="ss-box {cls}" style="left:{_pct(x, SLIDE_W)};top:{_pct(y, SLIDE_H)};'
            f'width:{_pct(w, SLIDE_W)};height:{_pct(h, SLIDE_H)};{style}">{inner}</div>')


def _html_text(paragraphs) -> str:
    from html import escape
    return "".join(
        f'<p style="white-space:pre-line;font-size:{_cqw(size)};font-weight:{700 if bold else 400};color:#{colour}">{escape(str(text))}</p>'
        for text, size, bold, colour in paragraphs
    )


def _html_answer(x, y, w, h, prompt: str = "Type your answer here.") -> str:
    from html import escape
    return _html_box(x, y, w, h, f'<span style="font-size:{_cqw(20)}">{escape(prompt)}</span>', "ss-answer")


def student_slides_html(row: dict) -> tuple[str, int]:
    """(a web page, slide count) of the same slides as ``build_student_slides_bytes``, for the
    preview on the material's page (Phase 105): the same parts in the same places, drawings
    in colour. No model; a diagram may be drawn once by the Mermaid browser."""
    from html import escape

    from src.lms_agents.tools import sheet_looks as looks
    from src.lms_agents.tools import template_renderer as tr
    from src.lms_agents.tools.assignment_docx import _work_order
    from src.lms_agents.tools.slide_html_builder import MATH_WORK_CSS, math_work_html
    from src.lms_agents.tools.visual_images import sheet_css
    from src.lms_agents.tools.visual_renderer import render_visual

    try:
        check_exportable(row)
        parts = sheet_parts(row, "student")
    except DocxUnavailable as exc:
        raise StudentSlidesUnavailable(str(exc)) from None
    questions = [q for group in parts["groups"] for q in group["questions"]]
    if not questions:
        raise StudentSlidesUnavailable("This sheet has no questions to put on slides.")
    css, body = sheet_css(looks.meta_from(_work_order(row)), row.get("design_theme"))
    asked = [q for q in questions if q.get("visual")]
    if asked:
        try:
            from src.lms_agents.tools.mermaid_renderer import warm
            warm({"questions": [{"visual": q["visual"]} for q in asked]}, tr._current_theme)
        except Exception as exc:  # noqa: BLE001 - a diagram that cannot be drawn falls back to HTML
            log.warning(f"[student_slides] diagrams not warmed for the preview: {exc}")

    width = SLIDE_W - 1.2
    order = row.get("work_order") or {}
    math_work = practice.uses_math_work(row["content_json"], order)
    grade = order.get("grade_level") or ""
    slides: list[str] = []

    def slide(inner: str, label: str = "") -> None:
        band = '<div class="ss-band"></div>'
        if label:
            band += _html_box(0.6, 0.3, SLIDE_W - 1.2, 0.5, _html_text([(label, 16, True, CORAL)]))
        slides.append(band + inner)

    art = encoded_art(row.get("content_json"))
    cover_width = 7.1 if art else width
    title_size = _size_for(parts["title"], ((60, 34), (90, 29), (999, 24))) if art else 40
    cover = _html_box(0.6, 1.0, cover_width, 1.4, _html_text([(parts["title"], title_size, True, INK)]))
    if art:
        cover += _html_box(8.0, 1.1, 4.7, 4.7, f'<img alt="" src="data:image/jpeg;base64,{art}" '
                           'style="width:100%;height:100%;object-fit:contain;border-radius:4%">')
    cover += _html_box(0.6, 2.5, 1.4, 0.7, _html_text([("Name", 22, True, INK)]), style="justify-content:center")
    cover += _html_answer(2.0, 2.5, 5.7 if art else 6.0, 0.7, "Type your name.")
    directions = parts.get("instructions") or (practice.MATH_DIRECTIONS if math_work else
                                               "Read each slide. Type your answer in the box. Then turn it in.")
    cover += _html_box(0.6, 3.6, cover_width, 2.6, _html_text([("Directions", 18, True, TEAL), (directions, 22, False, INK)]))
    if parts.get("word_bank"):
        cover += _html_box(0.6, 5.9, cover_width, 1.2, _html_text([("Word bank: " + " · ".join(parts["word_bank"]), 18, False, GREY)]))
    slide(cover)

    passage, tutorial, examples = _lesson(parts, row, math_work)
    if passage and passage.get("paragraphs"):
        for chunk in _passage_chunks(passage["paragraphs"]):
            paragraphs = [(passage.get("title") or "Reading", 24, True, INK)] if chunk[0][0] == 1 else []
            paragraphs += [(f"{number}. {text}", 17, False, INK) for number, text in chunk]
            slide(_html_box(0.6, 0.9, width, SLIDE_H - 1.3, _html_text(paragraphs)), "Read")

    def teaching_slide(label: str, lines: list[str], art: str = "") -> None:
        text_w = width * 0.56 if art else width
        inner = _html_box(0.6, 1.05, text_w, SLIDE_H - 1.55, _html_text(_lesson_text(lines)))
        if art:
            inner += _html_box(0.9 + text_w, 1.05, width - text_w - 0.3, SLIDE_H - 1.55,
                               _html_art(art, "Illustration for this lesson"), "ss-pic")
        slide(inner, label)

    content = row["content_json"]
    if tutorial:
        teaching_slide("Lesson tutorial", tutorial, encoded_art(content, TUTORIAL_FIELD))
    for q in questions:
        if example := examples.get(str(q.get("number"))):
            teaching_slide("Worked example", example)
        drawing = ""
        if q.get("visual"):
            try:
                drawing = render_visual(q["visual"]) or ""
            except Exception as exc:  # noqa: BLE001 - one bad drawing is left out, as in the file
                log.warning(f"[student_slides] preview drawing for question {q.get('number')} failed: {exc}")
        if not drawing:
            drawing = _html_art(question_art(content, q.get("number")), "Illustration for this question")
        text = q.get("text") or ""
        if math_work:
            text_w = practice.math_prompt_width(width, text, bool(drawing))
            layout = practice.math_work_layout(text, parts["title"], grade=grade)
            question_height = layout.question_bottom - 0.9
            size = practice.math_prompt_size(text, text_w, question_height)
            response = math_work_html(layout)
        else:
            text_w = width * (0.55 if drawing else 1.0)
            size = _size_for(text, ((90, 30), (180, 26), (320, 22), (520, 19), (99999, 16)))
            question_height = 3.4
            response = _html_answer(0.6, 4.5, width, 2.4)
        inner = _html_box(0.6, 0.9, text_w, question_height, _html_text([(text, size, False, INK)]))
        if drawing:
            inner += _html_box(0.6 + text_w + 0.3, 0.9, width - text_w - 0.3, question_height, drawing, "ss-pic")
        inner += response
        slide(inner, f"Question {q.get('number')}" if q.get("number") is not None else "Question")

    slide(_html_box(0.6, 2.2, width, 2.5, _html_text([
        ("You're done!", 44, True, INK), ("Check each answer, then turn it in on Google Classroom.", 24, False, GREY),
    ]), style="text-align:center"))

    total = len(slides)
    deck = "".join(
        f'<section class="ss-slide" aria-label="Slide {n} of {total}">{inner}<span class="ss-num">{n} / {total}</span></section>'
        for n, inner in enumerate(slides, start=1)
    )
    page = (
        '<!DOCTYPE html><html><head><meta charset="utf-8">' + css + SCREEN_CSS
        + "<style>" + MATH_WORK_CSS + "html,body{margin:0!important;padding:0!important;background:#EFE9E1!important;}"
        ".ss-deck{display:flex;flex-direction:column;gap:18px;padding:18px;max-width:960px;margin:0 auto;}"
        ".ss-slide{position:relative;aspect-ratio:16/9;background:#fff;border-radius:10px;overflow:hidden;"
        "box-shadow:0 2px 10px rgba(60,40,20,.15);container-type:inline-size;font-family:Arial,Helvetica,sans-serif;}"
        f".ss-band{{position:absolute;left:0;top:0;right:0;height:{_pct(0.14, SLIDE_H)};background:#{TEAL};}}"
        ".ss-box{position:absolute;display:flex;flex-direction:column;overflow:hidden;}"
        ".ss-box p{margin:0 0 .35em;line-height:1.2;white-space:pre-wrap;}"
        f".ss-answer{{border:0.2cqw solid #{TEAL};border-radius:1cqw;background:#fff;padding:0 1.1cqw;"
        "justify-content:center;color:#9C948C;font-family:Arial,Helvetica,sans-serif;}"
        ".ss-pic{align-items:center;justify-content:center;}"
        ".ss-pic > *{max-width:100%;max-height:100%;margin:0!important;}"
        ".ss-pic svg{max-width:100%;max-height:100%;height:auto;}"
        ".ss-num{position:absolute;right:1.4cqw;bottom:1cqw;font-size:1.2cqw;color:#9C948C;}</style></head>"
        f'<body class="{escape(body)}"><div class="ss-deck">{deck}</div></body></html>'
    )
    from src.lms_agents.tools.math_html import typeset_document
    return typeset_document(page), total


def slides_key(assignment_id: str, row: dict) -> str:
    try:
        version = max(1, int(row.get("version") or 1))
    except (TypeError, ValueError):
        version = 1
    illustrated = ".illustrated" if encoded_art(row.get("content_json")) else ""
    return f"assignments/{assignment_id}/v{version}/student-slides.s{_layout(row)}{illustrated}.pptx"


def ensure_student_slides(assignment_id: str, row: dict, *, download_name: str | None = None) -> dict[str, Any]:
    """Build (or reuse) the file and return ``{key, url, cached, version}``."""
    from src.lms_agents.tools import storage

    key, bucket = slides_key(assignment_id, row), bucket_name()
    cached = storage.exists(bucket, key)
    if not cached:
        data, count = build_student_slides_bytes(row)
        storage.put_bytes(bucket, key, data, content_type=PPTX_MIME)
        log.info(f"[student_slides] built {key} ({len(data)} bytes, {count} slides)")
    return {"key": key, "url": storage.presigned_get(bucket, key, download_name=download_name), "cached": cached,
            "version": row.get("version") or 1}


def student_slides_bytes(assignment_id: str, row: dict) -> bytes:
    """The file's bytes, built once and kept (for Save to Google Slides)."""
    from src.lms_agents.tools import storage

    info = ensure_student_slides(assignment_id, row)
    buffer = io.BytesIO()
    storage.get_to_fileobj(bucket_name(), info["key"], buffer)
    return buffer.getvalue()

