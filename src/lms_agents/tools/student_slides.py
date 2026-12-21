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
import logging
import re
import textwrap
from typing import Any

from src.lms_agents.tools.assignment_docx import DocxUnavailable, check_exportable, sheet_parts, uses_alternate_question_text
from src.lms_agents.tools.slide_artwork import (
    QUESTION_ART_LABEL, TUTORIAL_FIELD, TUTORIAL_PICTURES, cover_for, encoded_art, question_art,
)
from src.lms_agents.tools import slide_layout, subject_themes, week_figures
from src.lms_agents.tools.assignment_pdf import bucket_name
from src.lms_agents.tools import slide_practice as practice
from src.lms_agents.tools.student_slide_lesson import FIELD as LESSON_FIELD
from src.lms_agents.tools.assignment_pptx import (
    CORAL, GREY, INK, PPTX_MIME, SLIDE_H, SLIDE_W, TEAL,
    _answer_box, _place_art, _place_picture, _size_for, _textbox, add_math_work,
)

log = logging.getLogger(__name__)

LAYOUT = 1                 # raise when the layout changes, so cached files are built again
DRAWING_LAYOUT_OFFSET = 202  # was 200. Reserve final digits 3, 4, 7, 8 and stay within three hex digits.
WRITING_LAYOUT_OFFSET = 400   # distinct from drawing, equations, secondary and source editions
LARGE_RESPONSE_OFFSET = 600   # keep automatic and expanded response decks distinct even on illustrated questions
LESSON_LAYOUT_OFFSET = 10
ARTWORK_LAYOUT_OFFSET = 20
TUTORIAL_LAYOUT_OFFSET = 40    # the tutorial as several slides, each with its own picture (Phase 174)

# What each kind of tutorial slide is called on its band.
TUTORIAL_LABELS = {"hook": "Think about it", "idea": "Learn", "compare": "Compare", "look": "Look closely"}
# The tutorial's layouts (Phase 178, from Gemini 4 Neon's photo tutorial) are drawn in the teal look's colours, which
# `subject_themes.hue` turns into the sheet's subject theme: its dark, its pale panel, its tint.
DARK, SOFT, SURFACE, WHITE, ACCENT_SOFT = "12414B", "DCEDEF", "F1F8F9", "FFFFFF", "FCEDE8"
# The box on a Look closely slide: practice, never read or graded (it has no "Question" label; slide_answers).
NOTICE_PROMPT = "Type what you notice."
HAND_IN_PROMPT = "Check your work. Follow your teacher’s directions to turn it in."
# A line that points at a picture, said of a slide whose picture could not be made, or of two pictures when one was.
_POINTS_AT = re.compile(r"\b(?:this|that|the|these|those|each|both|two|first|second|other)\s+(?:pictures?|images?|photos?)\b"
                        r"|\b(?:in|on) this\b", re.I)
_POINTS_AT_TWO = re.compile(r"\b(?:these|those|each|both|two|first|second|other)\s+(?:pictures?|images?|photos?)\b", re.I)
_LOOK_FIRST = re.compile(
    r"^(?:notice|look at|observe|point to) (?:the|these|those) [^.!?\d]{1,100}[.!] +(?=[A-Z])", re.I)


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
    from src.lms_agents.tools.visual_images import draw, has_placeholder, sheet_css
    from src.lms_agents.tools.visual_renderer import render_visual

    asked = [q for group in parts["groups"] for q in group["questions"] if q.get("visual")]
    if not asked:
        return {}
    css, body, theme = sheet_css(looks.meta_from(_work_order(row)), row.get("design_theme"))
    with tr.using_theme(theme):
        try:
            warm({"questions": [{"visual": q["visual"]} for q in asked]}, theme)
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
    for index, question in enumerate(asked):
        if index >= len(drawn) or drawn[index] is None or not htmls[index].strip() or has_placeholder(htmls[index]):
            raise StudentSlidesUnavailable(
                f"The drawing on question {question.get('number') or index + 1} is missing. Check it before sharing slides."
            )
    for n, q in enumerate(asked):
        q["picture"] = n
    return {n: pic for n, pic in enumerate(drawn) if pic is not None}


def _band_text(label: str, colour: str) -> tuple:
    # Subject accents are suitable for shapes but can be faint on white.
    # Keep the light labels on dark picture panels and long rubric headings.
    size = 18 if len(label) <= 36 else 16
    return label, size, True, DARK if colour == CORAL else colour


def _band(slide, prs, label: str, colour: str = CORAL):
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.14))
    bar.fill.solid()
    bar.fill.fore_color.rgb = RGBColor.from_string(subject_themes.hue(TEAL))
    bar.line.fill.background()
    if label:
        _textbox(slide, 0.6, 0.3, SLIDE_W - 1.2, 0.5, [_band_text(label, colour)])


def _panel(slide, x, y, w, h, colour: str, shape: str = "rect"):
    """A filled shape with no line, behind what a slide shows (Phase 178)."""
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    kind = {"round": MSO_SHAPE.ROUNDED_RECTANGLE, "dot": MSO_SHAPE.OVAL}.get(shape, MSO_SHAPE.RECTANGLE)
    panel = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == "round":
        panel.adjustments[0] = 0.06
    panel.fill.solid()
    panel.fill.fore_color.rgb = RGBColor.from_string(subject_themes.hue(colour))
    panel.line.fill.background()
    panel.shadow.inherit = False
    return panel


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
    from src.lms_agents.tools.visual_images import structured_drawings
    if structured_drawings(row):
        layout += DRAWING_LAYOUT_OFFSET
    from src.lms_agents.tools.office_pictures import uses_picture_descriptions
    if uses_picture_descriptions(row):
        layout += 4096  # separate edition for accessible figures and callouts
    from src.lms_agents.tools.sheet_text import secondary
    if secondary((row.get("work_order") or {}).get("grade_level")):
        layout += 1000
    content = row.get("content_json") or {}
    from src.lms_agents.tools.math_notation import contains_math
    if contains_math(content):
        layout += 100
    from src.lms_agents.tools.humanities_export import revised_export
    if revised_export(row):
        layout += 2000
    if content.get(LESSON_FIELD):
        layout += LESSON_LAYOUT_OFFSET
    if (content.get(LESSON_FIELD) or {}).get("slides"):
        layout += TUTORIAL_LAYOUT_OFFSET
        if _record_slide(row.get("work_order")):
            layout += 16  # refresh native measurement diagrams in cached student decks
    if encoded_art(content, TUTORIAL_FIELD) or content.get(TUTORIAL_PICTURES) or any(
        question_art(content, q.get("question_number")) for q in content.get("questions", []) if isinstance(q, dict)
    ) or week_figures.of_content(content):
        layout += ARTWORK_LAYOUT_OFFSET
    if practice.uses_math_work(content, row.get("work_order") or {}):
        return layout + practice.MATH_STUDENT_LAYOUT_OFFSET
    if (row.get("work_order") or {}).get("student_slide_space") == "large":
        return layout + LARGE_RESPONSE_OFFSET
    if week_figures.of_content(content) or any(
        slide_layout.adaptive(str(q.get("question_text") or q.get("text") or ""),
                              bool(q.get("visual") or question_art(content, q.get("question_number"))),
                              bool(content.get("_extra_answer_space")))
        for q in content.get("questions") or [] if isinstance(q, dict)
    ):
        layout += WRITING_LAYOUT_OFFSET
    return layout


def _question_plan(q: dict, content: dict, picture: bool, *, order: dict, legacy: bool = False) -> slide_layout.QuestionLayout:
    # Classroom may rebuild a missing original without drawing images. Preserve each answer's location.
    try:
        extra = bool(content.get("_extra_answer_space")) or order.get("student_slide_space") == "large"
        return slide_layout.question(q.get("text") or "", picture or bool(q.get("visual") and not legacy),
                                     extra_space=extra, sheet=True, legacy=legacy)
    except slide_layout.SlideTooFull as exc:
        raise StudentSlidesUnavailable(f"Question {q.get('number')}. {exc}") from None


def _lesson(parts: dict, row: dict, math: bool) -> tuple[list[dict], list[str], dict]:
    lesson = (row.get("content_json") or {}).get(LESSON_FIELD) or {}
    from src.lms_agents.tools.humanities_export import slide_reading_pages
    pages = slide_reading_pages(parts["sources"], "student")
    support = (row.get("work_order") or {}).get("student_support")
    if support == "questions_only":
        return pages, [], {}
    reading = lesson.get("reading")
    if reading and (support == "reading" or (not support and not pages and not math)):
        source = {"title": reading["title"], "unit": "paragraph", "units": reading["paragraphs"]}
        intro = [{**page, "lesson_reading": True} for page in slide_reading_pages([source], "student")]
        pages = intro + pages
    if support == "reading":
        return pages, [], {}
    return pages, lesson.get("tutorial") or [], (lesson.get("examples") or {}) if math and not support else {}


def _reading_text(page: dict) -> list[tuple]:
    """Spend spare space on larger text without changing pagination, edits or response positions."""
    # Source and poetry layouts reserve space for hard line breaks, gaps
    # and credits. Preserve their original pagination and type sizes.
    sizes = [(23, 17)]
    if (page["paragraphs"] and not page["credit"] and not page["breaks_before"]
            and all(len(text.splitlines()) == 1 for _, text in page["paragraphs"])):
        sizes = [(28, 24), (26, 22), (24, 20), *sizes]
    for heading, body in sizes:
        lines = [(page["heading"], heading, True, INK)]
        if page["credit"]:
            lines.append((page["credit"], 14, False, GREY))
        for number, text in page["paragraphs"]:
            if number in page["breaks_before"]:
                lines.append(("", 8, False, INK))
            lines.append((f"{number}. {text}", body, False, INK))
        # Reserve frame margins and a little extra space for font substitution on import.
        if body == 17 or sum(slide_layout._height(text, SLIDE_W - 1.2, size, bold)
                             for text, size, bold, _ in lines) <= SLIDE_H - 1.6:
            return lines


def _lesson_text(lines: list[str]) -> list[tuple]:
    return [(line, _size_for(line, ((65, 28), (110, 24), (999, 20))), False, INK) for line in lines]


def _fit(box: tuple, ratio: float) -> tuple:
    """A picture of this width-to-height ratio, whole and as large as the box allows, centred across its top."""
    x, y, w, h = box
    pw, ph = (w, w / ratio) if w / ratio <= h else (h * ratio, h)
    return (x + (w - pw) / 2, y, pw, ph)


def _record_slide(order):
    """Give a small approved table its own projection layout. Cells are locked in the preview."""
    from src.lms_agents.tools.lesson_collection import table_fields

    shared = (order or {}).get("lesson_collection")
    if not isinstance(shared, dict) or shared.get("teacher_only") or not order.get("package_mode"):
        return None
    table = table_fields(shared)
    rows = table.get("record")
    if not rows or len(rows) > 6 or len(rows[0]) > 3:
        return None
    # A unit often needs a second line ("Length in meters"). Keep the approved
    # heading whole, without splitting a word or wrapping a measurement.
    limit = 13 if len(rows[0]) == 2 else 9
    headings = [textwrap.wrap(cell, width=limit, break_long_words=False, break_on_hyphens=False)
                for cell in rows[0]]
    if (any(len(lines) > 2 or any(len(line) > limit for line in lines) for lines in headings)
            or any(len(str(v)) > limit for row in rows[1:] for v in row)):
        return None
    rows = [["\n".join(lines) for lines in headings], *rows[1:]]
    panels, texts = [], []

    def label(box, value, pt, color, bold=False):
        texts.append((box, [(str(value), pt, bold, color)], "middle"))

    title = "Read one row"
    label((0.65, 1.0, 4.6, 0.9), title, 32, DARK, True)
    prompt = "Read across one row. Think about what each value tells you."
    label((0.65, 2.0, 4.35, 2.0), prompt, 23, INK)
    if table["caption"]:
        # The shared record permits 180 characters. Use the free space below
        # the prompt for longer legends without shrinking or losing the table.
        top, height = (4.12, 2.88) if len(table["caption"]) > 112 else (4.45, 2.25)
        panels.extend([(0.65, top, 4.45, height, SURFACE, "round"), (0.65, top, .09, height, TEAL, "rect")])
        label((0.88, top + .07, 4.1, height - .15), table["caption"], 17, DARK)
    step, width = min(1.24, 5.64 / len(rows)), 7.1 / len(rows[0])
    for i, row in enumerate(rows):
        top = 3.87 + step * (i - len(rows) / 2)
        for j, value in enumerate(row):
            x = 5.55 + j * width
            panels.append((x, top, width - .025, step - .035, DARK if not i else SOFT if i % 2 else SURFACE, "rect"))
            size = 30 if len(str(value)) < 6 else 19
            label((x + .13, top, width - .24, step - .04), value, size, WHITE if not i else DARK, True)
    return dict(title=title, lines=[prompt], layout="record", label="Observe", label_colour=CORAL,
                texts=texts, keys=[[] for _ in texts], panels=panels, pictures=[], notice=None)


def _without_scene(line, *, grids=False):
    """Keep independent teaching sentences, including edits, at their original line keys."""
    kept, omitted = [], False
    for sentence in re.split(r"(?<=[.!?])\s+", line.strip()):
        cue = (re.search(r"(?:^|,\s*)(?:notice|look|observe|point to)\b", sentence, re.I)
               and not (grids and re.match(r"Notice that\b", sentence, re.I)))
        position = not grids and re.search(
            r"^(?:on|at|to) (?:the )?(?:left|right)\b|\bon the (?:left|right)\b.*\bon the (?:left|right)\b"
            r"|,\s*on the (?:left|right),|\b(?:is|are) on the (?:left|right)\b", sentence, re.I)
        if cue or position or _POINTS_AT.search(sentence) or re.search(
                r"^(?:seeing it|it helps)\b|\b(?:picture|illustration|photo) (?:shows|on)\b", sentence, re.I):
            omitted = True
        elif not (omitted and re.search(
                r"^(?:it|its|they|that|these|each (?:reaches|follows))\b|\bthat (?:much|length|distance)\b", sentence, re.I)):
            if not grids:
                sentence = re.sub(r"\bback to the (?:starting )?dot\b", "back to the starting point", sentence, flags=re.I)
                sentence = re.sub(r"\b(top|bottom) stripe\b", r"\1 edge", sentence, flags=re.I)
            kept.append(sentence)
    return " ".join(kept)


def _unit_square(page, order, lines):
    """Use the free space under one teaching card to show the unit interval it names."""
    from src.lms_agents.tools import rectangle_plate

    if len(lines) != 1 or page["layout"] != "cards":
        return
    line = lines[0][1]
    text = f"{page['title']} {line}"
    unit = re.search(r"\bedge\s+(?:is|represents|measures|equals)\s+(?:1|one)\s*([a-z]+)\b", line, re.I)
    if not unit or "?" in line or not re.search(r"\bdots?\b", text, re.I) or not re.search(r"\b(?:grid|cell)\b", line, re.I):
        return
    shared = order.get("lesson_collection")
    if not isinstance(shared, dict) or shared.get("teacher_only") or not (dims := rectangle_plate.dimensions(shared)):
        return
    if rectangle_plate._unit(unit[1].lower()) != dims[0]:
        return
    x, y, side = 4.0, 4.08, 2.48
    page["panels"].extend([(x, y, side, side, DARK, "rect"), (x + .04, y + .04, side - .08, side - .08, SOFT, "rect"),
                           (x, y, side, .08, CORAL, "rect")])
    for dx in (0, side):
        for dy in (0, side):
            page["panels"].append((x + dx - .1, y + dy - .1, .2, .2, DARK, "dot"))
    page["texts"].append(((6.92, 4.3, 5.4, 2.0), [("One grid square", 23, True, DARK),
                         (f"Each side measures 1 {dims[0]}.", 20, False, INK)], "middle"))
    page["keys"].append([])


def _boundary_demo(page, order):
    """Show a closed loop or two complementary paths, never a solution to a named exercise."""
    from src.lms_agents.tools import rectangle_plate

    lines = page["lines"]
    if page["layout"] != "cards" or not 1 <= len(lines) <= 3 or any(len(v) > 104 for v in lines):
        return
    text = " ".join([page["title"], *lines]).casefold()
    loop = ("ribbon" in text and "boundary" in text and "perimeter" in text
            and re.search(r"\b(?:without a gap|no gaps?|once around)\b", text))
    pair = (re.search(r"\btwo paths\b", text) and "corners" in text and "boundary" in text
            and re.search(r"\blength and (?:a |the )?width\b", text))
    if not (loop or pair) or re.search(r"[?\d]|\b(?:diagonal|shortcut|triangle|circle)\b", text):
        return
    dims = rectangle_plate.dimensions(order["lesson_collection"])
    if not dims or any(re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", text)
                       for name, _, _ in dims[1]):
        return
    # Reserve the right column for editable shapes. Keep all original line edit keys.
    box = (.6, 2.05, 6.7, 4.9)
    steps = ((52, 22), (78, 19), (104, 17))
    panels, cards = _cards(*box, lines, steps)
    page.update(panels=panels, texts=[page["texts"][0], *cards], text_box=box, sizes=(34, steps))
    panels.append((7.56, 2.05, 5.17, 4.67, SOFT, "round"))

    def path(label, y, height, edges):
        x, width = 8.22, 3.85
        page["texts"].append(((x, y - .54, width, .45), [(label, 18, True, DARK)], "middle"))
        page["keys"].append([])
        panels.append((x, y, width, height, WHITE, "rect"))
        for name, dx, dy, horizontal in (("top", 0, 0, True), ("bottom", 0, height, True),
                                         ("left", 0, 0, False), ("right", width, 0, False)):
            marked = name in edges
            t = .115 if marked else .035
            panels.append((x + dx - t/2, y + dy - t/2, width + t if horizontal else t,
                           t if horizontal else height + t, CORAL if marked else DARK, "rect"))
        for dx, dy in ([(0, height), (width, 0)] if pair else [(0, height)]):
            panels.append((x + dx - .115, y + dy - .115, .23, .23, DARK, "dot"))

    if pair:
        # Illustrate the grouping only when the explanation already gives this rule.
        # Both paths contain one length and one width. Leave practice prompts alone.
        show_sum = "perimeter" in text and re.search(
            r"\bdouble (?:the )?(?:sum of (?:the )?)?length (?:plus|and) (?:the )?width\b", text)
        height = 1.09 if show_sum else 1.27
        path("Path A", 2.86, height, {"bottom", "right"})
        path("Path B", 4.81 if show_sum else 5.06, height, {"left", "top"})
        if show_sum:
            page["texts"].append(((7.8, 6.12, 4.7, .47), [("2 × (length + width)", 21, True, DARK)], "middle"))
            page["keys"].append([])
    else:
        path("Ribbon", 3.37, 2.51, {"left", "top", "right", "bottom"})


def _comparison_grids(order, title, lines, source):
    """Use the two named rows only. Draw native vector shapes at one scale in both renderers."""
    from src.lms_agents.tools import rectangle_plate

    shared = (order or {}).get("lesson_collection")
    if not isinstance(shared, dict) or shared.get("teacher_only"):
        return None
    dimensions = rectangle_plate.dimensions(shared)
    if not dimensions or order.get("package_mode") != "unit" or len(title) > 56:
        return None
    unit, rows = dimensions
    text = " ".join(line for _, line in lines)
    matches = []
    for row in rows:
        if match := re.search(r"(?<!\w)" + re.escape(row[0]) + r"(?!\w)", text, re.I):
            matches.append((match.start(), match.end(), row))
    matches.sort()
    if len(matches) != 2 or matches[0][1] > matches[1][0]:
        return None
    # A teacher may name the right-hand item first. Resolve positions before
    # preserving the original directional language. Never infer from a paint prompt.
    positions = set()
    for i, (_, _, row) in enumerate(matches):
        for side in re.findall(rf"(?<!\w){re.escape(row[0])}(?:,| is)? on the (left|right)\b", text, re.I):
            positions.add(i if side.lower() == "left" else 1 - i)
    if len(positions) > 1:
        return None
    if positions == {1}:
        matches.reverse()
    kept = [(n, clean) for n, line in lines if (clean := _without_scene(line, grids=True))]
    if sum(1 + len(line) // 76 for _, line in kept) > 4:
        return None  # Let the full-width cards accommodate longer teacher wording.
    cell = min(.57, 5.24 / max(m[2][1] for m in matches), 2.32 / max(m[2][2] for m in matches))
    panels, texts, keys = [], [], []

    def label(box, text, size, *, key=None, bold=False):
        texts.append((box, [(text, size, bold, DARK if bold else INK)], "middle"))
        keys.append([key] if key else [])

    title_box = (.6, .77, SLIDE_W - 1.2, .74)
    label(title_box, title, 28 if len(title) <= 48 else 24, key=f"lesson:slide:{source}:title", bold=True)
    for left, (_, _, (name, cols, rows)) in zip((.6, 6.78), matches):
        panels.append((left, 1.6, 5.95, 3.26, SURFACE, "round"))
        label((left + .25, 1.68, 5.45, .44), f"{name}   {cols} {unit} by {rows} {unit}", 20, bold=True)
        width, height = cols * cell, rows * cell
        x, y = left + (5.95 - width) / 2, 3.43 - height / 2
        panels.extend([(x, y, width, height, WHITE, "rect"), (x, y, cell, cell, SOFT, "rect")])
        for i in range(cols + 1):
            t = .035 if i in (0, cols) else .018
            panels.append((x + i * cell - t / 2, y - .0175, t, height + .035, DARK, "rect"))
        for i in range(rows + 1):
            t = .035 if i in (0, rows) else .018
            panels.append((x - .0175, y + i * cell - t / 2, width + .035, t, DARK, "rect"))
        panels.append((x, y - .034, cell, .068, CORAL, "rect"))
    legend = (f"Each square covers 1 {unit}². Each side of a square measures 1 {unit}." if unit != "unit" else
              "Each square covers one square unit. Each side of a square measures one unit.")
    label((.64, 4.94, 12, .5), legend, 19, bold=True)
    text_box = (.64, 5.5, 12, 1.65)
    if kept:
        texts.append((text_box, [(line, 16, False, INK) for _, line in kept], "top"))
        keys.append([f"lesson:slide:{source}:line:{n}" for n, _ in kept])
    else:
        label(text_box, "Find a shaded square. Trace only its thick top edge. Which unit describes each part?", 21)
    return dict(title=title, lines=[line for _, line in kept], layout="grids", label=TUTORIAL_LABELS["compare"],
                title_box=title_box, text_box=text_box, label_colour=CORAL, texts=texts, keys=keys,
                panels=panels, pictures=[], notice=None)


def tutorial_plan(content: dict, order: dict | None = None) -> list[dict]:
    """The tutorial's slides (Phase 174) as the boxes both the file and the preview draw, so the two match:
    {label, title, title_box, lines, text_box, sizes, pictures: [(base64 JPEG, (x, y, w, h))]}. A slide whose
    picture could not be made keeps across the slide only the words that do not point at one, a hook or a last look
    with no picture is left out, and a comparison missing a picture shows the other."""
    from src.lms_agents.tools import lesson_photos
    from src.lms_agents.tools.slide_artwork import painted_caption

    if (order or {}).get("student_support") in ("questions_only", "reading"):
        record = _record_slide(order) if order.get("retain_slide_record") is True else None
        return [record] if record else []
    lesson = content.get(LESSON_FIELD) or {}
    painted = content.get(TUTORIAL_PICTURES) if isinstance(content.get(TUTORIAL_PICTURES), dict) else {}
    plan, with_picture = [], 0
    record = _record_slide(order) if lesson.get("slides") else None
    if record:
        plan.append(record)
    for source, item in enumerate(lesson.get("slides") or []):
        if not isinstance(item, dict) or not item.get("title"):
            continue
        shown, captions, photos = [], [], []
        for description in item.get("pictures") or []:
            made = lesson_photos.made_of(painted.get(description))
            if made and (art := lesson_photos.art(made)):
                shown.append((art, made["w"] / made["h"]))
                photos.append(lesson_photos.is_photo(made))
                captions.append(lesson_photos.caption(made) if photos[-1] else painted_caption(order, description))
        kind = item.get("kind") if item.get("kind") in TUTORIAL_LABELS else "idea"
        # Each line keeps its place in the stored slide, so a word typed on the preview goes back to it (Phase 186).
        lines = [(n, line) for n, line in enumerate(item.get("lines") or []) if isinstance(line, str)]
        if record and kind == "compare" and not shown and item.get("pictures"):
            if grids := _comparison_grids(order, item["title"], lines, source):
                plan.append(grids)
                continue
        if item.get("pictures") and len(shown) < len(item["pictures"]):
            # A painting can be referenced indirectly ("Notice the wrappers. Each pack
            # gets one row."). Keep the independent explanation and its original edit key.
            if record and not shown:
                lines = [(n, clean) for n, line in lines if (clean := _without_scene(line))]
            else:
                lines = [(n, _LOOK_FIRST.sub("", line, count=1)) for n, line in lines]
        if not shown:
            # A slide whose picture could not be made never talks about it; a hook or a last look is only its picture.
            if kind in ("hook", "look"):
                continue
            lines = [(n, line) for n, line in lines if not _POINTS_AT.search(line)]
            if not lines:
                continue
        if kind == "compare" and len(shown) < 2:
            kind = "idea"
            lines = [(n, line) for n, line in lines if not _POINTS_AT_TWO.search(line)]
            if not lines:
                continue
        shown = shown[:2 if kind == "compare" else 1]
        captions, photos = captions[:len(shown)], photos[:len(shown)]
        page = _tutorial_layout(kind, item["title"], [line for _, line in lines], shown, with_picture)
        if shown:
            with_picture += 1
        title_key, line_keys = f"lesson:slide:{source}:title", [f"lesson:slide:{source}:line:{n}" for n, _ in lines]
        keys = [[title_key], *([key] for key in line_keys)] if page["layout"] == "cards" else [[title_key], line_keys]
        plan.append({"label": TUTORIAL_LABELS[kind], "title": item["title"], "lines": [line for _, line in lines],
                     "captions": captions, "photos": photos, "keys": keys, **page})
        if record and not shown and item.get("pictures"):
            _unit_square(plan[-1], order, lines)
            _boundary_demo(plan[-1], order)
    return plan


def _middle(box: tuple, ratio: float) -> tuple:
    """`_fit`, centred down the box too."""
    x, y, w, h = _fit(box, ratio)
    return (x, box[1] + (box[3] - h) / 2, w, h)


def _cards(x: float, y: float, w: float, h: float, lines: list[str], steps) -> tuple[list, list]:
    """Each line on a card of its own down the box, a bar of the theme's colour at its left: (panels, texts)."""
    gap = 0.16
    tall = min(1.45, (h - gap * (len(lines) - 1)) / max(1, len(lines)))
    panels, texts = [], []
    for i, line in enumerate(lines):
        top = y + i * (tall + gap)
        panels += [(x, top, w, tall, SURFACE, "round"), (x, top, 0.09, tall, TEAL, "rect")]
        texts.append(((x + 0.3, top + 0.05, w - 0.45, tall - 0.1), [(line, _size_for(line, steps), False, INK)], "middle"))
    return panels, texts


def _tutorial_layout(kind: str, title: str, lines: list[str], shown: list[tuple], ideas: int) -> dict:
    """One tutorial slide's layout (Phase 178, from Gemini 4 Neon's photo tutorial): the hook a split slide with its
    picture on a dark half; Learn the words on cards beside a framed picture (on the other side from the picture
    before), or cards across with no picture; Compare a diptych of two framed pictures over the words; Look closely a
    dark slide, the picture in a white frame, with a box for what students notice. A picture is always whole, and
    its caption fits under it inside its frame. Every word is in ``texts`` ((box, paragraphs, anchor)); ``title_box``
    and ``text_box`` are where the title and the lines are, for the checks that nothing covers them."""
    out = {"panels": [], "notice": None, "label_colour": CORAL, "caption_colour": GREY}
    if kind == "compare":
        frames = [(0.6, 1.6, 5.95, 3.95), (6.78, 1.6, 5.95, 3.95)]
        title_box, text_box = (0.6, 0.85, SLIDE_W - 1.2, 0.7), (0.6, 5.72, SLIDE_W - 1.2, 1.6)
        pictures = [(art, _middle((fx + 0.2, fy + 0.15, fw - 0.4, fh - 0.62), ratio))
                    for (art, ratio), (fx, fy, fw, fh) in zip(shown, frames)]
        out["panels"] = [(*frame, SOFT, "round") for frame in frames]
        title, steps, title_colour, ink = (title, 30, DARK), ((80, 20), (999, 17)), DARK, INK
        layout = "diptych"
    elif kind == "hook":
        title_box, text_box = (7.35, 0.95, 5.4, 1.5), (7.35, 2.55, 5.4, 4.45)
        pictures = [(shown[0][0], _middle((0.45, 0.8, 6.0, 6.1), shown[0][1]))]
        out.update(panels=[(0, 0.14, 6.9, SLIDE_H - 0.14, DARK, "rect")], label_colour=ACCENT_SOFT, caption_colour=SOFT)
        title, steps, title_colour, ink = (title, 32, DARK), ((60, 24), (100, 21), (999, 19)), DARK, INK
        layout = "split"
    elif kind == "look":
        title_box, text_box = (8.2, 0.95, 4.55, 1.3), (8.2, 2.3, 4.55, 2.6)
        pictures = [(shown[0][0], _middle((0.7, 1.08, 6.9, 5.35), shown[0][1]))]
        out.update(panels=[(0, 0.14, SLIDE_W, SLIDE_H - 0.14, DARK, "rect"), (0.5, 0.9, 7.3, 6.15, WHITE, "round")],
                   label_colour=ACCENT_SOFT, notice=(8.2, 5.1, 4.55, 1.6))
        title, steps, title_colour, ink = (title, 28, WHITE), ((60, 21), (100, 19), (999, 17)), WHITE, WHITE
        layout = "observe"
    elif shown:
        left = ideas % 2 == 1                           # the picture on the other side from the hook's
        frame = (0.6, 0.95, 6.75, 5.95) if left else (SLIDE_W - 7.35, 0.95, 6.75, 5.95)
        tx = 7.7 if left else 0.6
        title_box, text_box = (tx, 0.95, 5.03, 1.15), (tx, 2.2, 5.03, 4.7)
        pictures = [(shown[0][0], _middle((frame[0] + 0.22, 1.12, 6.31, 5.2), shown[0][1]))]
        out["panels"] = [(*frame, SOFT, "round")]
        title, steps, title_colour, ink = (title, 28, DARK), ((60, 20), (100, 18), (999, 16)), DARK, INK
        layout = "cards"
    else:
        title_box, text_box = (0.6, 0.95, SLIDE_W - 1.2, 1.0), (0.6, 2.05, SLIDE_W - 1.2, 4.9)
        pictures = []
        title, steps, title_colour, ink = (title, 34, DARK), ((65, 26), (110, 23), (999, 21)), DARK, INK
        layout = "cards"
    texts = [(title_box, [(title[0], title[1], True, title_colour)], "top")]
    if layout == "cards":
        panels, cards = _cards(*text_box, lines, steps)
        out["panels"] += panels
        texts += cards
    else:
        texts.append((text_box, [(line, _size_for(line, steps), False, ink) for line in lines], "top"))
    return {**out, "layout": layout, "title_box": title_box, "text_box": text_box, "sizes": (title[1], steps),
            "pictures": pictures, "texts": texts}


def _caption_box(box: tuple) -> tuple:
    x, y, w, h = box
    return (x, y + h + 0.04, w, 0.3)


def _html_art(art: str, label: str, caption: str = "") -> str:
    from html import escape
    if not art:
        return ""
    note = f'<figcaption style="font-size:1.3cqw">{escape(caption)}</figcaption>' if caption else ""
    return (f'<figure style="height:100%;width:100%;margin:0;text-align:center"><img alt="{escape(label)}" '
            f'src="data:image/jpeg;base64,{art}" style="width:100%;height:{85 if caption else 100}%;object-fit:contain">'
            f'{note}</figure>')




# Every name drive_variant gives, and its "classroom" twin for a Classroom draft (a POSIX pattern, so the database
# can use it). Grade from Classroom knows Lulia's student slides by it: a name it misses is graded as the teacher's
# own slides. Change it with drive_variant; tests/test_classroom_work.py checks every layout.
DRIVE_VARIANTS = r"^(chromebook|classroom)((-s)?[0-9]+(-a)?|-a|-r[0-9a-f]+a?|-[pb][0-9a-f]{4})?$"


def _reading_edition(row: dict) -> bool:
    content = row.get("content_json") or {}
    support = (row.get("work_order") or {}).get("student_support")
    return bool(content.get("sources") or content.get("passage") or
                (support in (None, "", "reading") and (content.get(LESSON_FIELD) or {}).get("reading")))


def drive_variant(row: dict) -> str:
    """The name a Drive copy is kept under (``google_exports.variant``, 16 characters at most; ``DRIVE_VARIANTS``)."""
    layout = _layout(row)
    from src.lms_agents.tools.office_pictures import uses_specimens
    if _reading_edition(row):
        # A separate cache entry for readable passages. Previously assigned
        # files still use their old identifiers for Classroom submission review.
        return f"chromebook-b{2 * layout + bool(encoded_art(row.get('content_json'))):04x}"
    if uses_specimens(row):
        # Preserve prior assigned -r decks for readback. Newly projected specimen
        # pairs use a distinct cache edition within the 16-character Drive limit.
        return f"chromebook-p{2 * layout + bool(encoded_art(row.get('content_json'))):04x}"
    if layout >= 4096:
        # Four decimal digits leave room for the cover suffix in varchar(16).
        return f"chromebook{layout}" + ("-a" if encoded_art(row.get("content_json")) else "")
    if layout >= 2000:
        return f"chromebook-r{layout:x}" + ("a" if encoded_art(row.get("content_json")) else "")
    variant = "chromebook" if layout == 1 else f"chromebook-s{layout}"
    variant = variant + "-a" if encoded_art(row.get("content_json")) else variant
    # A grade 7-12 file with a cover picture ran to 18 characters and could not be kept; it loses its "-s".
    return variant if len(variant) <= 16 else variant.replace("-s", "", 1)


def build_student_slides_bytes(row: dict, *, pictures: bool = True, legacy_math: str | None = None) -> tuple[bytes, int]:
    """`_build_student_slides_bytes` in the row's subject theme (Phase 178)."""
    from src.lms_agents.tools.sheet_looks import theme_of_row
    with subject_themes.wearing(subject_themes.active() or theme_of_row(row)):
        return _build_student_slides_bytes(row, pictures=pictures, legacy_math=legacy_math)


def _build_student_slides_bytes(row: dict, *, pictures: bool = True, legacy_math: str | None = None) -> tuple[bytes, int]:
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
        except StudentSlidesUnavailable:
            raise
        except Exception as exc:
            raise StudentSlidesUnavailable("The question drawings could not load. Try again before sharing slides.") from exc

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    prs.core_properties.title = f"{parts['title']} - Student slides"
    prs.core_properties.author = "Lulia Lesson Lab"
    blank = prs.slide_layouts[6]
    width = SLIDE_W - 1.2

    from src.lms_agents.tools.slide_artwork import artwork_caption
    cover = prs.slides.add_slide(blank)
    art, cover_caption = cover_for(row.get("content_json"), order, parts["title"])
    # A cover with a picture is a dark hero (Phase 178): the slide in the theme's dark, the words light, the boxes white.
    if art:
        _panel(cover, 0, 0, SLIDE_W, SLIDE_H, DARK)
    ink, quiet, head = (WHITE, SOFT, SOFT) if art else (INK, GREY, TEAL)
    _band(cover, prs, "")
    cover_width = 7.1 if art else width
    title_size = _size_for(parts["title"], ((60, 34), (90, 29), (999, 24))) if art else 40
    _textbox(cover, 0.6, 1.0, cover_width, 1.4, [(parts["title"], title_size, True, ink)])
    if art:
        _place_art(cover, art, 8.0, 1.1, 4.7, 5.2, cover_caption, caption_colour=quiet, decorative=True)
    _textbox(cover, 0.6, 2.5, 1.4, 0.6, [("Name", 22, True, ink)], anchor="middle")
    _answer_box(cover, 2.0, 2.5, 5.7 if art else 6.0, 0.7, "Type your name.")
    video_url = _video_url(row)
    if video_url:
        watch = _textbox(cover, 8.35, 5.9 if art else 2.5, SLIDE_W - 8.95, 0.7,
                         [("Watch the source video", 18, True, head)], anchor="middle")
        watch.text_frame.paragraphs[0].runs[0].hyperlink.address = video_url
    directions = parts.get("instructions") or (practice.MATH_DIRECTIONS if math_work else
                                               "Read each slide. Type your answer in the box. Then turn it in.")
    _textbox(cover, 0.6, 3.6, cover_width, 2.6, [("Directions", 18, True, head), (directions, 22, False, ink)])
    if parts.get("word_bank"):
        _textbox(cover, 0.6, 5.9, cover_width, 1.2, [("Word bank: " + " · ".join(parts["word_bank"]), 18, False, quiet)])

    pages, tutorial, examples = _lesson(parts, row, math_work)
    for page in pages:
        slide = prs.slides.add_slide(blank)
        _band(slide, prs, "Read")
        _textbox(slide, 0.6, 0.9, width, SLIDE_H - 1.3, _reading_text(page))

    def teaching_slide(label: str, lines: list[str], art: str = "") -> None:
        page = prs.slides.add_slide(blank)
        _band(page, prs, label)
        text_w = width * 0.56 if art else width
        _textbox(page, 0.6, 1.05, text_w, SLIDE_H - 1.55, _lesson_text(lines))
        if art:
            _place_art(page, art, 0.9 + text_w, 1.05, width - text_w - 0.3, SLIDE_H - 1.55,
                       artwork_caption(order, (row["content_json"].get(LESSON_FIELD) or {}).get("image_description", "")))

    content = row["content_json"]
    if plan := tutorial_plan(content, order):
        from src.lms_agents.tools.lesson_photos import CAPTION
        for item in plan:
            page = prs.slides.add_slide(blank)
            for panel in item["panels"]:
                _panel(page, *panel)
            _band(page, prs, item["label"], item["label_colour"])
            for box, paragraphs, anchor in item["texts"]:
                _textbox(page, *box, paragraphs, anchor=anchor)
            for (art, box), caption in zip(item["pictures"], item.get("captions") or [CAPTION] * len(item["pictures"])):
                _place_art(page, art, *box, top=True)
                _textbox(page, *_caption_box(box), [(caption, 11, False, item["caption_colour"])])
            if item["notice"]:
                _answer_box(page, *item["notice"], NOTICE_PROMPT, size=18, top=True)
    elif tutorial and not (content.get(LESSON_FIELD) or {}).get("slides"):     # a tutorial written before Phase 174
        teaching_slide("Lesson tutorial", tutorial, encoded_art(content, TUTORIAL_FIELD))
    for q in questions:
        if example := examples.get(str(q.get("number"))):
            teaching_slide("Worked example", example)
        slide = prs.slides.add_slide(blank)
        _band(slide, prs, f"Question {q.get('number')}" if q.get("number") is not None else "Question")
        text = q.get("text") or ""
        picture = drawn.get(q.get("picture")) if q.get("picture") is not None else None
        # A question about the week's figures shows the ones it names (Phase 175).
        scene = question_art(content, q.get("number"))
        figure_description = ""
        if not (scene or picture):
            from src.lms_agents.tools.office_pictures import MissingFigure, shared
            try:
                scene, figure_description = shared(content, text)
            except MissingFigure as exc:
                if pictures:
                    raise StudentSlidesUnavailable(f"Question {q.get('number')}. {exc}") from None
        if math_work:
            text_w = practice.math_prompt_width(width, text, bool(picture or scene))
            layout = practice.math_work_layout(text, parts["title"], grade=grade, structured=not legacy_math)
            question_height = layout.question_bottom - 0.9
            size = practice.math_prompt_size(text, text_w, question_height)
            prompt = (0.6, 0.9, text_w, question_height)
            media = (0.9 + text_w, 0.9, width - text_w - 0.3, question_height)
        else:
            plan = _question_plan(q, content, bool(picture or scene), order=order, legacy=legacy_math == "single")
            prompt, size, media = plan.prompt, plan.size, plan.art
        _textbox(slide, *prompt, [(text, size, False, INK)])
        if picture:
            _place_picture(slide, picture, *media, visual=q.get("visual"))
        elif figure_description:
            _place_art(slide, scene, *media, description=figure_description)
        elif scene:
            _place_art(slide, scene, *media, artwork_caption(order, (content.get("instructional_image") or {}).get("description", "")),
                       description=QUESTION_ART_LABEL)
        if math_work:
            add_math_work(slide, layout, legacy=legacy_math == "steps")
        else:
            _answer_box(slide, *plan.response, top=plan.top)

    from src.lms_agents.tools.humanities_export import rubric_pages, rubric_title
    for rubric in rubric_pages(content):
        teaching_slide(rubric_title(content) + " — " + rubric["label"], rubric["lines"])

    done = prs.slides.add_slide(blank)
    _band(done, prs, "")
    _textbox(done, 0.6, 2.2, width, 2.5, [("You're done!", 44, True, INK),
                                         (HAND_IN_PROMPT, 24, False, GREY)],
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


def _html_text(paragraphs, keys=None) -> str:
    """Paragraphs of the preview. ``keys`` has one entry a paragraph and marks the words the material's page lets
    the teacher type into (Phase 186): a key marks the whole paragraph, (prefix, key) only the words after a prefix
    that stays (a reading's "1. "), and None marks nothing. Nothing but that page reads a mark."""
    from html import escape
    keys = list(keys or [])
    out = []
    for n, (text, size, bold, colour) in enumerate(paragraphs):
        text, mark, inner = str(text), keys[n] if n < len(keys) else None, ""
        if isinstance(mark, tuple) and text.startswith(mark[0]):
            inner = escape(mark[0]) + f'<span{_edit_mark(mark[1])}>{escape(text[len(mark[0]):])}</span>'
            mark = None
        out.append(f'<p{_edit_mark(mark if isinstance(mark, str) else None)} style="white-space:pre-line;'
                   f'font-size:{_cqw(size)};font-weight:{700 if bold else 400};color:#{subject_themes.hue(colour)}">'
                   f'{inner or escape(text)}</p>')
    return "".join(out)


def _edit_mark(key: str | None) -> str:
    from html import escape
    return f' data-lulia-edit="{escape(key)}"' if key else ""


def _part_mark(part: str) -> str:
    """Which part of the sheet a slide is (a question's number, or "title"), for the edit panel a click opens."""
    from html import escape
    return f' data-lulia-part="{escape(part)}"' if part else ""


def _html_panel(x, y, w, h, colour: str, shape: str = "rect") -> str:
    """`_panel` in the preview."""
    radius = {"round": "border-radius:1.2cqw;", "dot": "border-radius:50%;"}.get(shape, "")
    return _html_box(x, y, w, h, "", style=f"background:#{subject_themes.hue(colour)};{radius}")


def _html_answer(x, y, w, h, prompt: str = "Type your answer here.", *, top: bool = False) -> str:
    from html import escape
    style = "justify-content:flex-start;padding-top:0.9cqw" if top else ""
    return _html_box(x, y, w, h, f'<span style="font-size:{_cqw(20)}">{escape(prompt)}</span>', "ss-answer", style)


def student_slides_html(row: dict, *, texts: dict | None = None) -> tuple[str, int]:
    """`_student_slides_html` in the row's subject theme (Phase 178). Given ``texts`` (a dict), the words a teacher
    may type over on the preview are marked and ``texts`` gets each one's stored words by key (Phase 186)."""
    from src.lms_agents.tools.sheet_looks import theme_of_row
    with subject_themes.wearing(subject_themes.active() or theme_of_row(row)):
        page, count = _student_slides_html(row, texts)
        return subject_themes.worn(page), count


def _reading_keys(page: dict, reading: dict, editable, first: bool) -> list:
    """`_reading_text`'s paragraphs, each with the mark of the reading's own words it shows: the title on its first
    page and every paragraph the page shows whole (a paragraph cut across two slides is changed by message)."""
    keys = [editable("lesson:reading:title") if first and page["heading"] == reading.get("title") else None]
    if page["credit"]:
        keys.append(None)
    paragraphs = reading.get("paragraphs") or []
    for number, text in page["paragraphs"]:
        if number in page["breaks_before"]:
            keys.append(None)
        whole = 0 < number <= len(paragraphs) and text.strip() == str(paragraphs[number - 1]).strip()
        key = editable(f"lesson:reading:{number - 1}") if whole else None
        keys.append((f"{number}. ", key) if key else None)
    return keys


def _student_slides_html(row: dict, texts: dict | None = None) -> tuple[str, int]:
    """(a web page, slide count) of the same slides as ``build_student_slides_bytes``, for the
    preview on the material's page (Phase 105): the same parts in the same places, drawings
    in colour. No model; a diagram may be drawn once by the Mermaid browser. With ``texts``, the teacher's words
    carry a mark and their stored words go into ``texts`` (Phase 186); without it the page is as it was."""
    from html import escape

    from src.lms_agents.tools.student_slide_lesson import text_at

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
    css, body, theme = sheet_css(looks.meta_from(_work_order(row)), row.get("design_theme"))
    asked = [q for q in questions if q.get("visual")]
    if asked:
        try:
            from src.lms_agents.tools.mermaid_renderer import warm
            warm({"questions": [{"visual": q["visual"]} for q in asked]}, theme)
        except Exception as exc:  # noqa: BLE001 - a diagram that cannot be drawn falls back to HTML
            log.warning(f"[student_slides] diagrams not warmed for the preview: {exc}")

    width = SLIDE_W - 1.2
    order = row.get("work_order") or {}
    content = row["content_json"]
    math_work = practice.uses_math_work(content, order)
    grade = order.get("grade_level") or ""
    slides: list[str] = []
    lesson = content.get(LESSON_FIELD) if isinstance(content.get(LESSON_FIELD), dict) else {}

    def editable(key: str, raw: str | None = None) -> str | None:
        """The mark for words the teacher may type over, with their stored words kept in ``texts``."""
        if texts is None:
            return None
        if raw is None and key.startswith("lesson:"):
            raw = text_at(lesson, key[len("lesson:"):])
        if not isinstance(raw, str) or not raw.strip():
            return None
        texts[key] = raw
        return key

    def slide(inner: str, label: str = "", under: str = "", label_colour: str = CORAL, part: str = "") -> None:
        band = under + '<div class="ss-band"></div>'
        if label:
            band += _html_box(0.6, 0.3, SLIDE_W - 1.2, 0.5, _html_text([_band_text(label, label_colour)]))
        slides.append((band + inner, part))

    art, cover_caption = cover_for(row.get("content_json"), order, parts["title"])
    ink, quiet, head = (WHITE, SOFT, SOFT) if art else (INK, GREY, TEAL)       # a dark hero with a picture (Phase 178)
    cover_width = 7.1 if art else width
    title_size = _size_for(parts["title"], ((60, 34), (90, 29), (999, 24))) if art else 40
    cover = _html_box(0.6, 1.0, cover_width, 1.4, _html_text(
        [(parts["title"], title_size, True, ink)], [editable("title", str(content.get("title") or "").strip() or parts["title"])]))
    if art:
        cover += _html_box(8.0, 1.1, 4.7, 4.7, f'<img alt="" src="data:image/jpeg;base64,{art}" '
                           'style="width:100%;height:100%;object-fit:contain;border-radius:4%">')
    cover += _html_box(0.6, 2.5, 1.4, 0.7, _html_text([("Name", 22, True, ink)]), style="justify-content:center")
    cover += _html_answer(2.0, 2.5, 5.7 if art else 6.0, 0.7, "Type your name.")
    default_directions = practice.MATH_DIRECTIONS if math_work else "Read each slide. Type your answer in the box. Then turn it in."
    directions = parts.get("instructions") or default_directions
    cover += _html_box(0.6, 3.6, cover_width, 2.6, _html_text(
        [("Directions", 18, True, head), (directions, 22, False, ink)],
        [None, editable("instructions", str(content.get("instructions") or "").strip() or default_directions)]))
    if parts.get("word_bank"):
        words = content.get("word_bank") if isinstance(content.get("word_bank"), list) else []
        bank = editable("word_bank", " · ".join(w.strip() for w in words if w.strip())) \
            if words and all(isinstance(w, str) for w in words) else None
        cover += _html_box(0.6, 5.9, cover_width, 1.2, _html_text(
            [("Word bank: " + " · ".join(parts["word_bank"]), 18, False, GREY)], [("Word bank: ", bank) if bank else None]))
    from src.lms_agents.tools.slide_artwork import artwork_caption
    if cover_caption:
        cover += _html_box(8.0, 5.85, 4.7, 0.5, _html_text([(cover_caption, 12, False, quiet)]))
    slide(cover, under=_html_panel(0, 0, SLIDE_W, SLIDE_H, DARK) if art else "", part="title")

    pages, tutorial, examples = _lesson(parts, row, math_work)
    # Lulia's own reading for the slides is the teacher's to change; a passage or a source on the sheet is changed
    # by message, where the questions that quote it are checked again.
    for page in pages:
        keys = _reading_keys(page, lesson["reading"], editable, page["page"] == 1) if page.get("lesson_reading") else None
        slide(_html_box(0.6, 0.9, width, SLIDE_H - 1.3, _html_text(_reading_text(page), keys), "ss-reading"), "Read")

    def teaching_slide(label: str, lines: list[str], art: str = "", keys=None) -> None:
        text_w = width * 0.56 if art else width
        inner = _html_box(0.6, 1.05, text_w, SLIDE_H - 1.55, _html_text(_lesson_text(lines), keys))
        if art:
            inner += _html_box(0.9 + text_w, 1.05, width - text_w - 0.3, SLIDE_H - 1.55,
                               _html_art(art, "Illustration for this lesson", artwork_caption(
                                   order, (row["content_json"].get(LESSON_FIELD) or {}).get("image_description", ""))), "ss-pic")
        slide(inner, label)

    if plan := tutorial_plan(content, order):
        from src.lms_agents.tools.lesson_photos import CAPTION
        for item in plan:
            under = "".join(_html_panel(*panel) for panel in item["panels"])
            inner = "".join(_html_box(*box, _html_text(paragraphs, [editable(key) for key in keys]),
                                      style="justify-content:center" if anchor == "middle" else "")
                            for (box, paragraphs, anchor), keys in zip(item["texts"], item["keys"]))
            photos = item.get("photos") or [False] * len(item["pictures"])
            for (art, box), caption, photo in zip(item["pictures"], item.get("captions") or [CAPTION] * len(item["pictures"]),
                                                  photos):
                alt = "Photograph" if photo else CAPTION
                inner += _html_box(*box, f'<img alt="{escape(alt)}" src="data:image/jpeg;base64,{art}" '
                                   'style="width:100%;height:100%;object-fit:contain">')
                inner += _html_box(*_caption_box(box), _html_text([(caption, 11, False, item["caption_colour"])]))
            if item["notice"]:
                inner += _html_answer(*item["notice"], NOTICE_PROMPT)
            slide(inner, item["label"], under, item["label_colour"])
    elif tutorial and not (content.get(LESSON_FIELD) or {}).get("slides"):     # a tutorial written before Phase 174
        teaching_slide("Lesson tutorial", tutorial, encoded_art(content, TUTORIAL_FIELD),
                       [editable(f"lesson:tutorial:{j}") for j in range(len(tutorial))])
    stored = {str(q.get("question_number")): q.get("question_text") for q in content.get("questions") or []
              if isinstance(q, dict) and isinstance(q.get("question_text"), str)}
    for q in questions:
        if example := examples.get(str(q.get("number"))):
            teaching_slide("Worked example", example, keys=[editable(f"lesson:example:{q.get('number')}:{j}")
                                                           for j in range(len(example))])
            slides[-1] = (slides[-1][0], str(q.get("number")))
        drawing = ""
        if q.get("visual"):
            try:
                with tr.using_theme(theme):
                    drawing = render_visual(q["visual"]) or ""
            except Exception as exc:  # noqa: BLE001 - one bad drawing is left out, as in the file
                log.warning(f"[student_slides] preview drawing for question {q.get('number')} failed: {exc}")
        if not drawing:
            drawing = _html_art(question_art(content, q.get("number")), QUESTION_ART_LABEL,
                                artwork_caption(order, (content.get("instructional_image") or {}).get("description", "")))
        if not drawing:
            figures = week_figures.named(content, q.get("text"))
            drawing = _html_art(week_figures.question_art(content, q.get("text")),
                                " and ".join(f"Figure {f['letter']}" for f in figures))
        text = q.get("text") or ""
        if math_work:
            text_w = practice.math_prompt_width(width, text, bool(drawing))
            layout = practice.math_work_layout(text, parts["title"], grade=grade)
            question_height = layout.question_bottom - 0.9
            size = practice.math_prompt_size(text, text_w, question_height)
            response = math_work_html(layout)
            prompt = (0.6, 0.9, text_w, question_height)
            media = (0.9 + text_w, 0.9, width - text_w - 0.3, question_height)
        else:
            plan = _question_plan(q, content, bool(drawing), order=order)
            prompt, size, media = plan.prompt, plan.size, plan.art
            response = _html_answer(*plan.response, top=plan.top)
        inner = _html_box(*prompt, _html_text(
            [(text, size, False, INK)], [editable(f"q:{q.get('number')}", stored.get(str(q.get("number"))))]),
            "ss-prompt")
        if drawing:
            inner += _html_box(*media, drawing, "ss-pic")
        inner += response
        slide(inner, f"Question {q.get('number')}" if q.get("number") is not None else "Question",
              part=str(q.get("number")) if q.get("number") is not None else "")

    from src.lms_agents.tools.humanities_export import rubric_pages, rubric_title
    for rubric in rubric_pages(content):
        teaching_slide(rubric_title(content) + " — " + rubric["label"], rubric["lines"])

    slide(_html_box(0.6, 2.2, width, 2.5, _html_text([
        ("You're done!", 44, True, INK), (HAND_IN_PROMPT, 24, False, GREY),
    ]), style="text-align:center"))

    total = len(slides)
    deck = "".join(
        f'<section class="ss-slide"{_part_mark(part) if texts is not None else ""} aria-label="Slide {n} of {total}">'
        f'{inner}<span class="ss-num">{n} / {total}</span></section>'
        for n, (inner, part) in enumerate(slides, start=1)
    )
    page = (
        '<!DOCTYPE html><html><head><meta charset="utf-8">' + css + SCREEN_CSS
        + "<style>" + MATH_WORK_CSS + "html,body{margin:0!important;padding:0!important;background:#EFE9E1!important;}"
        ".ss-deck{display:flex;flex-direction:column;gap:18px;padding:18px;max-width:960px;margin:0 auto;}"
        ".ss-slide{position:relative;aspect-ratio:16/9;background:#fff;border-radius:10px;overflow:hidden;"
        "box-shadow:0 2px 10px rgba(60,40,20,.15);container-type:inline-size;font-family:Arial,Helvetica,sans-serif;}"
        f".ss-band{{position:absolute;left:0;top:0;right:0;height:{_pct(0.14, SLIDE_H)};background:#{TEAL};}}"
        ".ss-prompt{overflow-wrap:anywhere;}.ss-box{box-sizing:border-box;position:absolute;display:flex;flex-direction:column;overflow:hidden;}"
        ".ss-box p:last-child{margin-bottom:0;}.ss-box p{margin:0 0 .35em;line-height:1.2;white-space:pre-wrap;}"
        ".ss-reading p{white-space:pre-wrap!important;overflow-wrap:anywhere;}"
        f".ss-answer{{border:0.2cqw solid #{TEAL};border-radius:1cqw;background:#fff;padding:0 1.1cqw;"
        "justify-content:center;color:#6B625B;font-family:Arial,Helvetica,sans-serif;}"
        ".ss-pic{align-items:center;justify-content:center;}"
        ".ss-pic > *{max-width:100%;max-height:100%;margin:0!important;}"
        ".ss-pic .visual-table{font-size:2.2cqw!important;max-width:100%;line-height:1.2;overflow-wrap:anywhere;}"
        ".ss-pic .visual-table :is(td,th){padding:.32em .5em;}"
        ".ss-pic .visual-table:has(tr:nth-child(7),td:nth-child(4)){font-size:1.65cqw!important;}"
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
    from src.lms_agents.tools.office_pictures import uses_specimens
    content = row.get("content_json") or {}
    cover = ".illustrated" if encoded_art(content) else ".house-cover"
    if uses_specimens(row):
        cover += ".photo2"
    elif any(content.get(k) for k in ("slide_artwork", TUTORIAL_FIELD, TUTORIAL_PICTURES)):
        cover += ".art1"
    if _reading_edition(row):
        cover += ".read2"
    return f"assignments/{assignment_id}/v{version}/student-slides.s{_layout(row)}{cover}.pptx"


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

