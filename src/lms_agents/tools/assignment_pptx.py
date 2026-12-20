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

from src.lms_agents.tools import slide_layout, slide_practice as practice, subject_themes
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
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    meta = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
    return {
        "grade_level": wo.get("grade_level") or meta.get("grade") or "",
        "subject": wo.get("subject") or meta.get("subject") or "",
        "standards_ids": wo.get("standards_ids") or meta.get("codes") or [],
        **{k: wo.get(k) or meta[k] for k in ("art_subject", "topic", "humanities_activity") if wo.get(k) or meta.get(k)},
    }


def slides_export_variant(row: dict, variant: str) -> str:
    """The edition of a deck's cached and Google files: the variant, then each change earlier files predate,
    in this order: a student deck's math work space (MATH_DRIVE_SUFFIX), source readings ("-evidence") and
    responsive editable layouts ("-fit2") and drawn equations ("-eq1")."""
    content = row.get("content_json")
    from src.lms_agents.tools.humanities_export import revised_export
    from src.lms_agents.tools.math_notation import contains_math
    from src.lms_agents.tools.visual_images import structured_drawings
    edition = variant + ("-drawing3" if structured_drawings(row) else "")
    from src.lms_agents.tools.office_pictures import uses_picture_descriptions, uses_specimens
    if uses_picture_descriptions(row):
        edition += "-pictures1"
    if uses_specimens(row):
        edition += "-photo1"
    elif isinstance(content, dict) and (content.get("teaching_artwork") or content.get("slide_artwork")):
        edition += "-art1"
    math_work = variant != "teacher" and isinstance(content, dict) and practice.uses_math_work(content, deck_work_order(row))
    if math_work:
        edition += practice.MATH_DRIVE_SUFFIX
    if revised_export(row):
        edition += "-evidence"
    content = content if isinstance(content, dict) else {}
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    if deck.get("teach") or deck.get("worked_example") or (not math_work and content.get("questions")):
        edition += f"-fit{EDITABLE_LAYOUT}"
    if contains_math(content):
        edition += "-eq1"
    if variant == "classroom-deck" and len(edition) > 16:
        # Classroom draft uploads don't pass through the Drive route's varchar(16) shortening step.
        import hashlib
        return "class-d-" + hashlib.sha256(edition.encode()).hexdigest()[:8]
    return edition


def build_pptx_bytes(row: dict, variant: str = "student") -> tuple[bytes, int]:
    """`_build_pptx_bytes` in the row's subject theme (Phase 178)."""
    from src.lms_agents.tools.sheet_looks import theme_of_row
    with subject_themes.wearing(subject_themes.active() or theme_of_row(row)):
        return _build_pptx_bytes(row, variant)


def _build_pptx_bytes(row: dict, variant: str = "student") -> tuple[bytes, int]:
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
    from src.lms_agents.tools.visual_images import has_placeholder
    for index, doc in enumerate(docs, 1):
        if has_placeholder(doc["html"]):
            raise PptxUnavailable(f"The drawing on slide {index} could not be included. Check the drawing and try again.")
    from src.lms_agents.tools.math_notation import plain_math
    with tempfile.TemporaryDirectory(prefix="pptx_") as workdir:
        try:
            pngs = slides_html_to_pngs([d["html"] for d in docs], workdir, prefix="s")
        except slide_layout.SlideTooFull as exc:
            raise PptxUnavailable(str(exc)) from None
        out_path = os.path.join(workdir, "deck.pptx")
        images_to_pptx(pngs, out_path, title=str(row.get("title") or "Slides"),
                       notes=[plain_math(d["notes"]) for d in docs] if teacher else None)
        with open(out_path, "rb") as f:
            data = f.read()
    return data, len(pngs)


# ---------------------------------------------------------------------------
# The PowerPoint a teacher can edit (2026-11-24): the same slides in the same
# order as ``slide_html_builder.deck_slides``, as text boxes instead of one
# picture per slide, so the words can be changed in PowerPoint or Google Slides.
# Drawings are pictures (visual_images). ``style="pictures"`` keeps the exact look.
# ---------------------------------------------------------------------------
STYLES = ("editable", "pictures")
EDITABLE_LAYOUT = 2        # raise when the layout changes, so cached files are built again
SLIDE_W, SLIDE_H = practice.SLIDE_W, practice.SLIDE_H
TEAL, INK, GREY, CORAL, PAPER = "2F6F78", "2B2622", "6B625B", "C4553F", "F4EEE4"


def _practice_visual(visual, teacher: bool):
    """The drawing a practice slide shows, as ``slide_html_builder._visual_col`` does:
    a labeling task for students, the answers on the teacher's deck."""
    from src.lms_agents.tools.mermaid_renderer import MERMAID_TYPES
    from src.lms_agents.tools.visual_renderer import LABEL_TASK_TYPES, for_answer_key
    if not isinstance(visual, dict) or not visual.get("type"):
        return None
    if not teacher and str(visual.get("type") or "").strip().lower() in LABEL_TASK_TYPES and visual.get("labels"):
        return {**visual, "hide_labels": True}
    if teacher and visual.get("blanks") and str(visual.get("type") or "").lower() in MERMAID_TYPES:
        return {**visual, "reveal": True}
    return for_answer_key(visual) if teacher else visual


def _plain_visual(visual):
    return visual if isinstance(visual, dict) and visual.get("type") else None


def deck_outline(content: dict, work_order: dict, *, teacher: bool = False) -> list[dict]:
    """The deck's slides as data, in ``deck_slides`` order: {kind, title, chip, notes, ...}."""
    from src.lms_agents.tools.humanities_export import cited_content, deck_readings, reading_label
    from src.lms_agents.tools.slide_artwork import question_art, teaching_art, teaching_caption, teaching_notes
    from src.lms_agents.tools.slide_html_builder import ANSWERS_PER_KEY_SLIDE, _short, band_for, shown_subject

    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    meta = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
    grade = str(work_order.get("grade_level") or meta.get("grade") or "")
    from src.lms_agents.tools.sheet_text import display_content
    content = display_content(content, grade)
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    content = cited_content(content, teacher=teacher)
    questions = [q for q in content.get("questions") or [] if isinstance(q, dict)]
    subject = shown_subject(work_order.get("subject") or meta.get("subject"))
    codes: list[str] = []
    for q in questions:
        c = _short(q.get("standard_code"))
        if c and c not in codes:
            codes.append(c)
    if not codes:
        codes = [_short(c) for c in (work_order.get("standards_ids") or meta.get("codes") or []) if c]
    title = deck.get("title") or content.get("title") or "Today's Lesson"
    sub = " · ".join(b for b in (f"Grade {grade}" if grade else "", subject, " · ".join(codes[:3])) if b)
    chip_meta = " · ".join(b for b in (f"Grade {grade}" if grade else "", subject) if b)
    out: list[dict] = []

    def add(kind, *, title="", chip="", notes="", **fields):
        out.append({"kind": kind, "title": str(title or ""), "chip": chip, "notes": str(notes or ""), **fields})

    add("title", title=title, sub=sub, notes=deck.get("title_notes") or "")
    objective = str(deck.get("objective") or "").strip()
    if objective:
        sc = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
        terms = [e.get("term") if isinstance(e, dict) else e for e in (sc.get("vocabulary_box") or [])]
        add("objective", title="Our goal", chip=f"Today · {chip_meta}".strip(" ·"), text=objective,
            terms=[str(t) for t in terms if t][:4], notes=deck.get("objective_notes") or "")

    for page in deck_readings(content, band_for(grade)):
        add("passage", title=page["heading"], chip=f"{reading_label(page)} · {chip_meta}".strip(" ·"),
            heading=page["heading"], paragraphs=page["paragraphs"], attribution=page["credit"], breaks_before=page["breaks_before"],
            notes=("Read aloud or have students read silently. " + page["credit"]).strip())

    teach = [t for t in (deck.get("teach") or []) if isinstance(t, dict)]
    for i, t in enumerate(teach, 1):
        label = str(title) if meta.get("plain") else f"Teach {i} of {len(teach)}"
        add("teach", title=t.get("title") or f"Teach {i}", chip=f"{label} · {chip_meta}".strip(" ·"),
            heading=str(t.get("title") or ""), bullets=[str(b) for b in (t.get("bullets") or []) if b],
            visual=_plain_visual(t.get("visual")), artwork=teaching_art(content, t),
            image_description=t.get("image_description", ""), artwork_caption=teaching_caption(content, t, work_order),
            notes=teaching_notes(content, t))

    we = deck.get("worked_example") if isinstance(deck.get("worked_example"), dict) else {}
    if we.get("problem"):
        we_title = str(we.get("title") or "").strip()
        add("worked", title=we.get("title") or "Try it together",
            chip="Try it together · " + (we_title if we_title and we_title.lower() != "try it together" else chip_meta),
            text=str(we.get("problem")), steps=[str(s) for s in (we.get("steps") or []) if s],
            answer=str(we.get("answer") or ""), visual=_plain_visual(we.get("visual")), notes=we.get("notes") or "")

    practice_notes = deck.get("practice_notes") if isinstance(deck.get("practice_notes"), dict) else {}
    for q in questions:
        n = q.get("question_number")
        note = practice_notes.get(str(n)) or ""
        if teacher:
            note = (f"Answer: {q.get('answer')}. " if q.get("answer") else "") + note
        add("practice", title=f"Practice {n}", chip=f"Practice {n} · {chip_meta}".strip(" ·"),
            text=str(q.get("question_text") or q.get("text") or ""), answer=str(q.get("answer") or "") if teacher else "",
            visual=_practice_visual(q.get("visual"), teacher), artwork=question_art(content, n),
            image_description=(content.get("instructional_image") or {}).get("description", ""), notes=note.strip())

    from src.lms_agents.tools.humanities_export import rubric_pages, rubric_title
    for page in rubric_pages(content):
        add("rubric", title=page["label"], heading=page["label"], chip=rubric_title(content), bullets=page["lines"])

    closing = deck.get("closing") if isinstance(deck.get("closing"), dict) else {}
    prompt = closing.get("prompt") or ""
    if not prompt:
        sc = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
        sp = sc.get("self_check_prompt")
        prompt = " ".join(sp) if isinstance(sp, list) else (sp or "")
    if prompt:
        add("closing", title=closing.get("title") or "Before you go", chip=f"Before you go · {chip_meta}".strip(" ·"),
            text=str(prompt), notes=closing.get("notes") if teacher else "")

    if teacher and questions:
        for start in range(0, len(questions), ANSWERS_PER_KEY_SLIDE):
            chunk = questions[start:start + ANSWERS_PER_KEY_SLIDE]
            label = "Answer key" + (f" ({start + 1}-{start + len(chunk)})" if len(questions) > ANSWERS_PER_KEY_SLIDE else "")
            add("answer_key", title=label, chip=f"{label} · teacher only",
                rows=[(q.get("question_number"), str(q.get("answer") or "")) for q in chunk],
                notes="Teacher only: do not show to students.")
    return out


def _size_for(text: str, sizes: tuple[tuple[int, int], ...]) -> int:
    """The largest type size whose length limit the text is under; the last otherwise."""
    length = len(text or "")
    for limit, size in sizes:
        if length <= limit:
            return size
    return sizes[-1][1]


def _reading_size(page: dict, width: float, height: float) -> int:
    """The largest type, up to 24 pt, at which a reading page (`deck_outline`'s passage slide) fits its box.
    Reckoned as Arial at half an em a character, lines 1.2 em apart, each paragraph 0.35 em after (`_textbox`)
    and the box's own 0.1 in sides and 0.05 in top and bottom; a page holds what the deck's slide holds.
    PowerPoint draws the empty paragraph between stanzas a line of the reading's size high, not 8 pt."""
    from textwrap import wrap

    def tall(text: str, size: float) -> float:
        per_line = max(1, int((width - 0.2) * 72 / (size * 0.5)))
        lines = sum(len(wrap(line, per_line) or [""]) for line in str(text).split("\n"))
        return size * (1.2 * lines + 0.35)

    fixed = (tall(page["heading"], 28) if page["heading"] else 0) + (tall(page["attribution"], 15) if page["attribution"] else 0)
    stanzas = sum(1 for n, _ in page["paragraphs"] if n in page["breaks_before"])
    for size in (24, 22, 20, 18, 16, 14, 13):
        text = sum(tall(f"{n}  {line}", size) for n, line in page["paragraphs"]) + stanzas * (size * 1.2 + 8 * 0.35)
        if fixed + text <= (height - 0.1) * 72:
            return size
    return 12


def _textbox(slide, x, y, w, h, paragraphs, *, align="left", anchor="top"):
    """A text box of (text, size, bold, color) paragraphs. Returns the shape."""
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Inches, Pt

    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE}[anchor]
    for i, (text, size, bold, color) in enumerate(paragraphs):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER}[align]
        p.space_after = Pt(size * 0.35)
        for line_number, line in enumerate(str(text).split("\n")):
            if line_number:
                p.add_line_break()
            run = p.add_run()
            run.text = line
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.name = "Arial"
            run.font.color.rgb = RGBColor.from_string(subject_themes.hue(color))
    return shape


def _answer_box(slide, x, y, w, h, prompt: str = "Type your answer here.", *, size: int = 20,
                top: bool = False, name: str = "", centered: bool = False):
    """A bordered native text shape the student can type in."""
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Inches, Pt

    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    box.adjustments[0] = 0.08
    box.fill.solid()
    box.fill.fore_color.rgb = RGBColor.from_string(subject_themes.hue("FFFFFF"))
    box.line.color.rgb = RGBColor.from_string(subject_themes.hue(TEAL))
    box.line.width = Pt(2)
    frame = box.text_frame
    frame.word_wrap = True
    if top:
        frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.margin_left = frame.margin_right = Inches(0.15)
    p = frame.paragraphs[0]
    if name:
        box.name = name
        frame.margin_top = frame.margin_bottom = Inches(0.035)
    if top and not name and not centered:
        p.alignment = PP_ALIGN.LEFT
        box.shadow.inherit = False
    if centered:
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        p.alignment = PP_ALIGN.CENTER
    p.font.size = Pt(size)
    p.font.name = "Arial"
    p.font.color.rgb = RGBColor.from_string(subject_themes.hue(INK))
    if prompt:
        run = p.add_run()
        run.text = prompt
        if top and prompt == "Type your answer here.":
            frame.margin_top = Inches(0.12)
            run.font.color.rgb = RGBColor.from_string(subject_themes.hue(GREY))
        else:
            run.font.color.rgb = RGBColor.from_string(subject_themes.hue("9C948C"))
    return box


def add_math_work(slide, layout: practice.MathWork, *, legacy: bool = False) -> None:
    """Place instructions and fraction bars beside independently editable shapes."""
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    margin, label_width = practice.WORK_MARGIN, practice.LABEL_WIDTH
    _textbox(slide, margin, layout.heading_top, label_width, 0.38, [(practice.WORK_HEADING, 19, True, TEAL)])
    for row in layout.rows:
        final = row.label == practice.FINAL_ANSWER
        _textbox(slide, margin, row.y, label_width, row.height,
                 [(row.label, 18 if final else 16, final, TEAL if final else INK)], anchor="middle")
        for part in row.parts:
            rect = (part.x, part.y, part.width, part.height)
            if part.symbol is None:
                prompt = (practice.ANSWER_PLACEHOLDER if final else practice.STEP_PLACEHOLDER) if legacy else ""
                _answer_box(slide, *rect, prompt, size=17, top=not final, name="" if legacy else part.name,
                            centered=part.width <= practice.FRACTION_WIDTH)
            elif part.symbol:
                _textbox(slide, *rect, [(part.symbol, 20, True, INK)], align="center", anchor="middle")
            else:
                bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *(Inches(v) for v in rect))
                bar.fill.solid()
                bar.fill.fore_color.rgb = RGBColor.from_string(subject_themes.hue(INK))
                bar.line.fill.background()


def _place_picture(slide, picture, x, y, w, h, *, visual=None) -> None:
    import io
    from pptx.util import Inches
    if picture is None:
        return
    scale = min(w / picture.width_in, h / picture.height_in, 2.2)
    pw, ph = picture.width_in * scale, picture.height_in * scale
    from src.lms_agents.tools.office_pictures import describe
    from src.lms_agents.tools.deck_assembler import set_picture_description
    shape = slide.shapes.add_picture(io.BytesIO(picture.png), Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2),
                                     Inches(pw), Inches(ph))
    set_picture_description(shape, describe(visual))


def _place_art(slide, art: str, x: float, y: float, w: float, h: float, caption: str = "", *, top: bool = False,
               caption_colour: str = "", description: str = "", decorative: bool = False):
    """A base64 JPEG as large as fits the box, whole and centred (at the box's top when ``top``), with ``caption`` in a
    line just under it. Returns the picture's shape."""
    import base64
    import io
    from pptx.util import Inches

    raw = base64.b64decode(art)
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as image:
            ratio = image.width / image.height
    except Exception:  # noqa: BLE001 - an unreadable header is drawn square, as before
        ratio = 1.0
    room = h - (0.42 if caption else 0)
    pw, ph = (w, w / ratio) if w / ratio <= room else (room * ratio, room)
    py = y if top else y + (room - ph) / 2
    shape = slide.shapes.add_picture(io.BytesIO(raw), Inches(x + (w - pw) / 2), Inches(py),
                                     width=Inches(pw), height=Inches(ph))
    from src.lms_agents.tools.office_pictures import art_description, decorative_cover
    if decorative:
        decorative_cover(shape)
    else:
        from src.lms_agents.tools.deck_assembler import set_picture_description
        set_picture_description(shape, description or art_description(raw))
    if caption:
        _textbox(slide, x, py + ph + 0.02, w, 0.4, [(caption, 12, False, caption_colour or GREY)], align="center")
    return shape


def _deck_pictures(outline: list[dict], work_order: dict, row: dict) -> dict:
    """{slide index: Picture} for every slide with a drawing, in one browser."""
    from src.lms_agents.tools import template_renderer as tr
    from src.lms_agents.tools.mermaid_renderer import warm
    from src.lms_agents.tools.visual_images import draw, has_placeholder, sheet_css
    from src.lms_agents.tools.visual_renderer import render_visual

    wanted = [(i, s["visual"]) for i, s in enumerate(outline) if s.get("visual")]
    if not wanted:
        return {}
    css, body, theme = sheet_css({"grade": work_order.get("grade_level")}, row.get("design_theme"))
    css += ("<style>.library-diagram .diagram-colour{display:inline!important;}"
            ".library-diagram .diagram-ink{display:none!important;}</style>")
    with tr.using_theme(theme):
        try:
            warm({"questions": [{"visual": v} for _, v in wanted]}, theme)
        except Exception as exc:  # noqa: BLE001 - a diagram that cannot be drawn falls back to HTML
            log.warning(f"[assignment_pptx] diagrams not warmed: {exc}")
        htmls = []
        for _, visual in wanted:
            try:
                htmls.append(render_visual(visual) or "")
            except Exception as exc:  # noqa: BLE001 - report the exact missing graphic below
                log.warning(f"[assignment_pptx] drawing failed: {exc}")
                htmls.append("")
    drawn = draw(htmls, css=css, body_class=body, width_px=560)
    for i, item in enumerate(wanted):
        if i >= len(drawn) or drawn[i] is None or not htmls[i].strip() or has_placeholder(htmls[i]):
            raise PptxUnavailable(
                f"The drawing on slide {item[0]+1} could not be included. Check the drawing and try again."
            )
    return {i: pic for (i, _), pic in zip(wanted, drawn) if pic is not None}


def _align_markers(box, lines, size):
    """Use a native hanging indent. python-pptx has no paragraph property for this yet."""
    from pptx.util import Inches
    for paragraph, line in zip(box.text_frame.paragraphs, lines):
        width = Inches(slide_layout.hanging(line, size))
        props = paragraph._p.get_or_add_pPr()
        props.set("marL", str(width))
        props.set("indent", str(-width))


def _lesson_slide(slide, item: dict, picture: bool):
    worked = item["kind"] == "worked"
    if worked:
        heading, result = item["text"], item["answer"]
        lines = [f"{i}.  {step}" for i, step in enumerate(item["steps"], 1)]
    else:
        heading, result = item["heading"], ""
        lines = ["•  " + line for line in item["bullets"]]
    plan = slide_layout.lesson(heading, lines, picture, result=result)
    if heading:
        _textbox(slide, *plan.heading, [(heading, plan.title_size, True, INK)])
    body = [(line, plan.size, False, INK) for line in lines]
    if result:
        body.append((result, plan.size, True, TEAL))
    if body:
        _align_markers(_textbox(slide, *plan.body, body), lines, plan.size)
    return plan.art


def _practice_slide(slide, item: dict, picture: bool, teacher: bool, extra_space: bool):
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    answer = f"Answer: {item['answer']}" if teacher else ""
    plan = slide_layout.question(item["text"], picture, answer=answer, extra_space=extra_space)
    _textbox(slide, *plan.prompt, [(item["text"], plan.size, False, INK)])
    box = _answer_box(slide, *plan.response, answer or "Your answer", size=plan.response_size, top=True)
    box.text_frame.margin_top = Pt(9)
    run = box.text_frame.paragraphs[0].runs[0]
    run.font.size = Pt(plan.response_size)
    run.font.bold = teacher
    run.font.color.rgb = RGBColor.from_string(subject_themes.hue(TEAL if teacher else GREY))
    if teacher:
        box.fill.fore_color.rgb = RGBColor.from_string(subject_themes.hue(PAPER))
    return plan.art


def _key_slide(slide, rows, margin, top, width):
    half = (len(rows) + 1) // 2 if len(rows) > 5 else len(rows)
    columns = [[f"{n}.  {answer}" for n, answer in chunk] for chunk in (rows[:half], rows[half:]) if chunk]
    height = SLIDE_H - top - 0.4
    col_width = width / 2 - 0.2 if len(columns) == 2 else width
    size = slide_layout.key_size(columns, col_width, height)
    for col, lines in enumerate(columns):
        box = _textbox(slide, margin + col * (col_width + 0.4), top, col_width, height,
                       [(line, size, False, INK) for line in lines])
        _align_markers(box, lines, size)


def build_editable_pptx_bytes(row: dict, variant: str = "student", *, pictures: bool = True) -> tuple[bytes, int]:
    """`_build_editable_pptx_bytes` in the row's subject theme (Phase 178)."""
    from src.lms_agents.tools.sheet_looks import theme_of_row
    with subject_themes.wearing(subject_themes.active() or theme_of_row(row)):
        return _build_editable_pptx_bytes(row, variant, pictures=pictures)


def _build_editable_pptx_bytes(row: dict, variant: str = "student", *, pictures: bool = True) -> tuple[bytes, int]:
    """(pptx bytes, slide count) with text boxes a teacher can edit. SYNC: call via asyncio.to_thread."""
    import io
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    content = row.get("content_json")
    if (row.get("output_template_id") or "") != DECK_TEMPLATE or not isinstance(content, dict) or not content.get("deck"):
        raise PptxUnavailable("Only a slide deck has a PowerPoint export. Say \"make slides for this\" on a sheet first.")
    from src.lms_agents.tools.slide_artwork import QUESTION_ART_LABEL, cover_for, painted_caption
    teacher = normalize_variant(variant) == "teacher"
    work_order = deck_work_order(row)
    outline = deck_outline(content, work_order, teacher=teacher)
    cover_art, cover_caption = cover_for(content, work_order, outline[0]["title"])
    math_work = not teacher and practice.uses_math_work(content, work_order)
    drawn = _deck_pictures(outline, work_order, row) if pictures else {}

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    prs.core_properties.title = str(row.get("title") or "Slides")
    prs.core_properties.author = "Lulia Lesson Lab"
    blank = prs.slide_layouts[6]
    margin, top = 0.6, 1.05
    width = SLIDE_W - 2 * margin

    for index, s in enumerate(outline):
        slide = prs.slides.add_slide(blank)
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.14))
        bar.fill.solid()
        bar.fill.fore_color.rgb = RGBColor.from_string(subject_themes.hue(TEAL))
        bar.line.fill.background()
        if s["chip"]:
            _textbox(slide, margin, 0.3, width, 0.5, [(s["chip"], 14, True, GREY)])
        picture = drawn.get(index)
        art = s.get("artwork")
        figure_description = ""
        if pictures and s["kind"] == "practice" and not (picture or art):
            from src.lms_agents.tools.office_pictures import MissingFigure, shared
            try:
                art, figure_description = shared(content, s["text"])
            except MissingFigure as exc:
                raise PptxUnavailable(f"Slide {index + 1}. {exc}") from None
        media = None
        kind = s["kind"]
        show_work = math_work and kind in ("practice", "closing")

        if show_work:
            text_w = practice.math_prompt_width(width, s["text"], bool(picture or art))
            layout = practice.math_work_layout(s["text"], content.get("title") or "", grade=work_order["grade_level"])
            question_height = layout.question_bottom - top
            size = practice.math_prompt_size(s["text"], text_w, question_height)
            _textbox(slide, margin, top, text_w, question_height, [(s["text"], size, False, INK)])
            add_math_work(slide, layout)
            media = (margin + text_w + 0.3, top, width - text_w - 0.3, question_height)
        elif kind == "title":
            title_width = 6.8 if cover_art else width
            sizes = ((40, 42), (80, 34), (999, 28)) if cover_art else ((40, 54), (80, 44), (999, 36))
            _textbox(slide, margin, 2.2, title_width, 2.4, [(s["title"], _size_for(s["title"], sizes), True, INK),
                                                    (s["sub"], 24, False, GREY)], align="center", anchor="middle")
            if cover_art:
                _place_art(slide, cover_art, 7.8, 0.9, 4.8, 5.3, cover_caption, decorative=True)
            _textbox(slide, margin, 6.5, width, 0.5, [("Lulia Lesson Lab", 16, True, TEAL)], align="center")
        elif kind == "objective":
            paras = [("Our goal", 26, True, TEAL), (s["text"], _size_for(s["text"], ((90, 40), (160, 34), (999, 28))), False, INK)]
            if s["terms"]:
                paras.append(("Words to know: " + "   ·   ".join(s["terms"]), 24, False, GREY))
            _textbox(slide, margin + 0.4, 1.6, width - 0.8, 4.8, paras, align="center", anchor="middle")
        elif kind == "passage":
            paras = [(s["heading"], 28, True, INK)] if s["heading"] else []
            size = _reading_size(s, width, SLIDE_H - top - 0.4)
            for n, text in s["paragraphs"]:
                if n in s["breaks_before"]:
                    paras.append(("", 8, False, INK))
                paras.append((f"{n}  {text}", size, False, INK))
            if s["attribution"]:
                paras.insert(1, (s["attribution"], 15, False, GREY))
            _textbox(slide, margin, top, width, SLIDE_H - top - 0.4, paras)
        elif kind in ("teach", "rubric", "worked", "practice", "answer_key"):
            try:
                if kind == "practice":
                    media = _practice_slide(slide, s, bool(picture or art), teacher, bool(content.get("_extra_answer_space")))
                elif kind == "answer_key":
                    _key_slide(slide, s["rows"], margin, top, width)
                else:
                    media = _lesson_slide(slide, s, bool(picture or art))
            except slide_layout.SlideTooFull as exc:
                raise PptxUnavailable(f"Slide {index + 1}. {exc}") from None
        elif kind == "closing":
            _textbox(slide, margin + 0.4, 1.6, width - 0.8, 4.8,
                     [(s["text"], _size_for(s["text"], ((90, 40), (180, 32), (999, 26))), True, INK)], align="center", anchor="middle")
        if picture:
            _place_picture(slide, picture, *media, visual=s.get("visual"))
        elif figure_description:
            _place_art(slide, art, *media, description=figure_description)
        elif art:
            _place_art(slide, art, *media, s.get("artwork_caption") or painted_caption(work_order, s.get("image_description", "")),
                       description=QUESTION_ART_LABEL if kind == "practice" else "")
        if teacher and s["notes"]:
            from src.lms_agents.tools.math_notation import plain_math
            slide.notes_slide.notes_text_frame.text = plain_math(s["notes"])

    from src.lms_agents.tools.slide_math import typeset_slide_math
    typeset_slide_math(prs, pictures=pictures)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue(), len(outline)


def _board_pictures(assignment_id: str, row: dict, *, download_name: str | None, force: bool) -> dict[str, Any]:
    """A teacher guide's board pictures as a PowerPoint (Phase 119): one picture a slide, with what to say as notes."""
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.teacher_guide_pages import board_pptx, measured_guide

    content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
    if not content.get("guide"):
        raise PptxUnavailable("This guide has no board pictures yet.")
    version = row.get("version") or 1
    measured = measured_guide(content, row.get("work_order"))
    edition = "board-grid-v1.pptx" if measured is not content else "board-v2.pptx"
    key = pptx_key(assignment_id, version, "teacher").replace("teacher.pptx", edition)
    bucket, slide_count = bucket_name(), None
    cached = (not force) and storage.exists(bucket, key)
    if not cached:
        try:
            from src.lms_agents.tools.sheet_looks import theme_of_row
            with subject_themes.wearing(theme_of_row(row)):       # the guide's subject theme (Phase 178)
                data, slide_count = board_pptx(measured, str(row.get("title") or "Board pictures"))
        except ValueError as exc:
            raise PptxUnavailable(str(exc)) from None
        storage.put_bytes(bucket, key, data, content_type=PPTX_MIME)
    return {"key": key, "url": storage.presigned_get(bucket, key, download_name=download_name), "cached": cached,
            "variant": "teacher", "version": version, "slide_count": slide_count}


def ensure_pptx(
    assignment_id: str,
    row: dict,
    variant: str = "student",
    *,
    download_name: str | None = None,
    force: bool = False,
    style: str = "pictures",
) -> dict[str, Any]:
    """Build (or reuse) the PPTX for ``row`` and return ``{key, url, cached, variant, version, slide_count}``.
    ``style`` is "pictures" (one picture per slide, the exact look) or "editable" (text boxes)."""
    from src.lms_agents.tools import storage

    variant = normalize_variant(variant)
    if (row.get("output_template_id") or "") == "teacher_guide":
        return _board_pictures(assignment_id, row, download_name=download_name, force=force)
    if (row.get("output_template_id") or "") != DECK_TEMPLATE:
        raise PptxUnavailable("Only a slide deck has a PowerPoint export. Say \"make slides for this\" on a sheet first.")
    editable = style == "editable"
    version = row.get("version") or 1
    key = pptx_key(assignment_id, version, variant)
    from src.lms_agents.tools.slide_artwork import encoded_art
    if not encoded_art(row.get("content_json")):
        key = key.removesuffix(".pptx") + ".house-cover.pptx"
    export_variant = slides_export_variant(row, variant)
    if "-drawing3" in export_variant:
        key = key.removesuffix(".pptx") + ".drawing3.pptx"
    if "-pictures1" in export_variant:
        key = key.removesuffix(".pptx") + ".pictures1.pptx"
    if practice.MATH_DRIVE_SUFFIX in export_variant:
        key = key.removesuffix(".pptx") + ".math2.pptx"
    if "-evidence" in export_variant:
        key = key.removesuffix(".pptx") + ".evidence2.pptx"
    if export_variant.endswith("-eq1"):
        key = key.removesuffix(".pptx") + ".eq1.pptx"
    from src.lms_agents.tools.sheet_text import secondary
    if secondary(deck_work_order(row).get("grade_level")):
        key = key.removesuffix(".pptx") + ".secondary.pptx"
    if editable:
        key = key.removesuffix(".pptx") + f".edit{EDITABLE_LAYOUT}.pptx"
    elif f"-fit{EDITABLE_LAYOUT}" in export_variant:
        key = key.removesuffix(".pptx") + f".fit{EDITABLE_LAYOUT}.pptx"
    bucket = bucket_name()
    cached = (not force) and storage.exists(bucket, key)
    slide_count = None
    if not cached:
        data, slide_count = (build_editable_pptx_bytes if editable else build_pptx_bytes)(row, variant)
        storage.put_bytes(bucket, key, data, content_type=PPTX_MIME)
        log.info(f"[assignment_pptx] built {key} ({len(data)} bytes, {slide_count} slides)")
    else:
        content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
        slide_count = ((content.get("deck") or {}).get("slide_count")) if isinstance(content.get("deck"), dict) else None
    url = storage.presigned_get(bucket, key, download_name=download_name)
    return {"key": key, "url": url, "cached": cached, "variant": variant, "version": version, "slide_count": slide_count}


def pptx_bytes(assignment_id: str, row: dict, variant: str = "student", style: str = "editable") -> bytes:
    """The file's bytes, built once and kept with the others (for Save to Google Drive)."""
    import io
    from src.lms_agents.tools import storage

    info = ensure_pptx(assignment_id, row, variant, style=style)
    buffer = io.BytesIO()
    storage.get_to_fileobj(bucket_name(), info["key"], buffer)
    return buffer.getvalue()
