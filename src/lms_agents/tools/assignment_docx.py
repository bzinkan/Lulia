"""A Word copy of a stored sheet (.docx), for teachers who edit in Word or Google Docs.

Built from the row's ``content_json`` and answer key with python-docx, never by
a model: the questions, passage, boxes and key the printed sheet has, in a plain
layout a teacher can change. Drawings go in as pictures (``visual_images``).
Google Docs opens the same file, so "Save to Google Drive" uploads it and lets
Google convert it.

``sheet_parts`` decides what the file holds and needs no browser; ``build_docx_bytes``
lays it out. Cached per (assignment, version, variant) like the PDF, plus a mark
for any key fix, because a key fix changes answers without a new version.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import re
from typing import Any

from src.lms_agents.tools import printed_support
from src.lms_agents.tools import unit_references
from src.lms_agents.tools.assignment_pdf import bucket_name, normalize_variant

log = logging.getLogger(__name__)

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
LAYOUT = 3          # ordinary and alternate text previously used 1 and 2
NOT_SHEETS = {"slide_deck": "A slide deck has a PowerPoint instead of a Word file.",
              "label_diagram": "This is an online activity, so it has no Word file.",
              "teacher_guide": "A teacher guide prints as a PDF, and its board pictures have a PowerPoint."}
KICKERS = {"worksheet": "Worksheet", "exit_ticket": "Exit Ticket", "warm_up": "Warm-up", "quiz_test": "Quiz", "task_cards": "Task Cards",
           "homework_packet": "Homework Packet", "study_guide": "Study Guide",
           "reading_comprehension": "Reading"}
SIZES = {"k2": 16, "g35": 13}          # body type size by grade band; 12 otherwise
TEAL, INK, GREY, PAPER = "2F6F78", "2B2622", "6B625B", "F4EEE4"


class DocxUnavailable(RuntimeError):
    """The row has no stored content to build a Word file from."""


# ---------------------------------------------------------------------------
# What the file holds
# ---------------------------------------------------------------------------
def _work_order(row: dict) -> dict:
    return row.get("work_order") if isinstance(row.get("work_order"), dict) else {}


def template_of(row: dict) -> str:
    return str(row.get("output_template_id") or _work_order(row).get("output_template_id") or "worksheet")


def check_exportable(row: dict) -> dict:
    """The stored content, or DocxUnavailable saying why there is none."""
    template = template_of(row)
    if template in NOT_SHEETS:
        raise DocxUnavailable(NOT_SHEETS[template])
    content = row.get("content_json")
    if template == "key_terms":         # a list of words, not questions (Phase 184)
        from src.lms_agents.tools.key_terms import terms_of
        if not isinstance(content, dict) or not terms_of(content):
            raise DocxUnavailable("These key terms have nothing stored, so they have no Word file. Use the PDF.")
        return content
    if not isinstance(content, dict) or not [q for q in content.get("questions") or [] if isinstance(q, dict)]:
        raise DocxUnavailable("This sheet is a fixed copy with no stored questions, so it has no Word file. Use the PDF.")
    return content


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(_text(v) for v in value if _text(v))
    return "\n".join(" ".join(line.split()) for line in str(value).strip().splitlines())


def _box(title: str, *, lines=None, items=None, steps=None, answer=None, write_lines: int = 0) -> dict:
    return {"title": title, "lines": [l for l in (lines or []) if l], "items": [i for i in (items or []) if i],
            "steps": [s for s in (steps or []) if s], "answer": answer or "", "write_lines": write_lines}


def _vocab_items(entries) -> list[str]:
    out = []
    for entry in entries or []:
        if isinstance(entry, dict) and entry.get("term"):
            out.append(_text(entry["term"]) + (f": {_text(entry.get('definition'))}" if entry.get("definition") else ""))
        elif isinstance(entry, str) and entry.strip():
            out.append(_text(entry))
    return out


def _example_box(example, title: str, teacher: bool) -> dict | None:
    if not isinstance(example, dict) or not (example.get("problem") or example.get("steps")):
        return None
    return _box(title, lines=[_text(example.get("problem"))], steps=[_text(s) for s in example.get("steps") or []],
                answer=_text(example.get("answer")))


def _boxes(scaffolds: dict, teacher: bool, *, sections: bool = False) -> tuple[list[dict], list[dict]]:
    """The boxes before and after the questions, as ``_render_scaffolds`` prints them.
    A study guide puts its vocabulary and worked examples in its sections instead."""
    from src.lms_agents.tools.template_renderer import organizer_wants_lines

    sc = scaffolds if isinstance(scaffolds, dict) else {}
    before: list[dict] = []
    if not sections:
        example = _example_box(sc.get("worked_example"), "Worked Example", teacher)
        if example:
            before.append(example)
        vocab = _vocab_items(sc.get("vocabulary_box"))
        if vocab:
            before.append(_box("Vocabulary", items=vocab))
    organizer = sc.get("graphic_organizer")
    if isinstance(organizer, dict) and organizer.get("steps"):
        asks = organizer_wants_lines(organizer["steps"])
        before.append(_box(_text(organizer.get("title")) or "Plan Your Work",
                           steps=[_text(s) for s in organizer["steps"]],
                           write_lines=1 if asks and not teacher else 0))
    after: list[dict] = []
    check = sc.get("self_check_prompt")
    if isinstance(check, (str, list)) and check:
        after.append(_box("Check Yourself", lines=[_text(s) for s in check] if isinstance(check, list) else [_text(check)]))
    cer = sc.get("cer_frame")
    if isinstance(cer, dict) and (cer.get("question") or cer.get("claim_starter")):
        lines = [_text(cer.get("question"))]
        for key, label in (("claim_starter", "Claim"), ("evidence_starter", "Evidence"), ("reasoning_starter", "Reasoning")):
            lines.append(f"{label}: {_text(cer.get(key))}".rstrip(": ") if cer.get(key) else f"{label}:")
        after.append(_box("Claim · Evidence · Reasoning", lines=lines, write_lines=0 if teacher else 2,
                          answer=_text(cer.get("exemplar")) if teacher else ""))
    return before, after


def uses_alternate_question_text(row: dict) -> bool:
    """Older and video-generated questions can store their prompt as text."""
    content = row.get("content_json")
    if not isinstance(content, dict):
        return False
    questions = content.get("questions") or []
    return any(isinstance(q, dict) and not _text(q.get("question_text")) and _text(q.get("text"))
               for q in questions)


def _question(q: dict, key: dict, teacher: bool, show_points: bool, *, grade=None,
              math_work: bool = False, study: bool = False) -> dict:
    from src.lms_agents.tools.template_renderer import _visual_for, answers_on_picture

    from src.lms_agents.tools.sheet_text import needs_written_work
    number = q.get("question_number")
    entry = key.get(str(number)) or {}
    visual = _visual_for(q, teacher) if isinstance(q.get("visual"), dict) else None
    lines = 0 if teacher or answers_on_picture(q, grade=grade) else (4 if math_work and needs_written_work(q) else 1)
    from src.lms_agents.tools.assessment_flow import printed_lines, scoring_guide, key_notes
    if show_points and lines:
        required = printed_lines(q)
        lines = max(lines, required) if required else 0
    if (lines and q.get("question_type") == "short_answer"
            and _text(q.get("question_text")).lower().startswith(("draw ", "sketch "))):
        lines = max(lines, 4)
    if study and lines and re.search(r"\b(explain|justify|describe)\b", _text(q.get("question_text")), re.I):
        lines = max(lines, 2)
    if entry.get("analytic_rubric") and not teacher:
        lines = 8
    return {
        "number": number,
        "text": _text(q.get("question_text")) or _text(q.get("text")),
        "visual": visual,
        "write_lines": lines,
        "ruled": bool((study or show_points) and q.get("response_mode") not in ("draw", "model")
                      and not re.search(r"\b(draw|sketch)\b", _text(q.get("question_text")), re.I)),
        "answer": _text(q.get("answer")) if teacher else "",
        "explanation": " ".join(filter(None, (_text(q.get("explanation")), scoring_guide(q) if show_points else "",
                                               key_notes(q, entry) if show_points else ""))) if teacher else "",
        "points": entry.get("points") if show_points else None,
    }


def _short(code) -> str:
    from src.lms_agents.tools.template_renderer import short_code
    return short_code(code)


def sheet_parts(row: dict, variant: str = "student") -> dict:
    """Everything the Word file prints, in order. No browser, no model."""
    from src.lms_agents.tools import sheet_looks as looks
    from src.lms_agents.tools.answer_rules import grading_key
    from src.lms_agents.tools.template_renderer import organizer_wants_lines, packet_days, passage_paragraphs
    from src.lms_agents.tools.humanities_export import cited_content, planner_prompts, rubric_criteria, rubric_lines, rubric_title
    from src.lms_agents.tools.humanities_sources import read_sources
    from src.lms_agents.tools.student_support import intro

    content = check_exportable(row)
    teacher = normalize_variant(variant) == "teacher"
    template = template_of(row)
    meta = looks.meta_from(_work_order(row))
    key = {str(item["question_number"]): item for item in grading_key({**row, "content_json": content}, source=True)}
    from src.lms_agents.tools.sheet_text import display_content, math_course, notation, secondary
    if teacher and template == "quiz_test":
        from src.lms_agents.tools.assessment_flow import without_old_explanations
        content = without_old_explanations(content, row.get("key_corrections"))
    content = display_content(content, meta.get("grade"))
    if secondary(meta.get("grade")) and not content.get("sources"):
        key = {n: {**entry, "correct_answer": notation(str(entry.get("correct_answer") or ""), meta.get("grade"))}
               for n, entry in key.items()}
    answers = {n: entry.get("correct_answer") for n, entry in key.items()} if teacher else None
    content = cited_content(content, teacher=teacher, answers=answers)
    questions = [q for q in content.get("questions") or [] if isinstance(q, dict)]

    shown = content
    if not teacher and template == "worksheet":     # grade-specific worksheet supports
        sc = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
        organizer = sc.get("graphic_organizer") if isinstance(sc.get("graphic_organizer"), dict) else {}
        token = looks.activate(meta, looks.base_theme(row.get("design_theme") or "retro_earth"))
        try:   # in a grade look, the helps that are for the teacher stay on the key
            shown = looks.student_view(content, organizer_wants_lines(organizer.get("steps")))
        finally:
            looks.deactivate(token)
    get_scaffolds = printed_support.study_scaffolds if template == "study_guide" else printed_support.scaffolds
    scaffolds = get_scaffolds(shown.get("scaffolds"), teacher)
    if template == "homework_packet" and unit_references.public_table(_work_order(row), content):
        scaffolds = unit_references.packet_scaffolds(content, teacher)
    glossary = content.get("standards_glossary") if isinstance(content.get("standards_glossary"), dict) else {}
    show_points = template == "quiz_test"
    from src.lms_agents.tools.assessment_flow import LABELS
    assessment_label = LABELS.get((_work_order(row).get("assessment_plan") or {}).get("purpose"), "Quiz")
    before, after = _boxes(scaffolds, teacher, sections=template == "study_guide")

    codes: list[str] = []
    for q in questions:
        code = str(q.get("standard_code") or "").strip()
        if code and code not in codes:
            codes.append(code)

    groups: list[dict] = []
    if template == "homework_packet":
        if glossary:
            before.insert(0, _box("This week we are learning",
                                  items=[f"{_short(c)}: {_text(glossary[c])}" for c in codes if glossary.get(c)]))
        for night in packet_days(questions, content.get("packet_nights")):
            night_codes = []
            for q in night["questions"]:
                code = str(q.get("standard_code") or "").strip()
                if code and code not in night_codes:
                    night_codes.append(code)
            note = "Mixed practice from this week." if night["review"] else \
                " ".join(_text(glossary.get(c)) or _short(c) for c in night_codes)
            groups.append({"heading": night["label"], "note": note,
                           "questions": [_question(q, key, teacher, False, grade=meta.get("grade")) for q in night["questions"]]})
    elif template == "study_guide":
        examples = scaffolds.get("worked_examples") if isinstance(scaffolds.get("worked_examples"), list) else []
        vocab = scaffolds.get("vocabulary_box") if isinstance(scaffolds.get("vocabulary_box"), list) else []
        for code in codes + [""]:
            in_section = [q for q in questions if str(q.get("standard_code") or "").strip() == code]
            boxes = []
            words = _vocab_items([v for v in vocab if isinstance(v, dict) and str(v.get("standard_code") or "").strip() == code]
                                 if code else [v for v in vocab if not (isinstance(v, dict) and v.get("standard_code"))])
            if words:
                boxes.append(_box("Words to Know", items=words))
            for example in examples:
                if isinstance(example, dict) and str(example.get("standard_code") or "").strip() == code:
                    box = _example_box(example, "How to", teacher)
                    if box:
                        visual = example.get("visual")
                        if isinstance(visual, dict) and visual.get("type") == "rectangle_grid":
                            box["visual"] = visual
                        boxes.append(box)
            if not in_section and not boxes:
                continue
            heading = (f"{_short(code)}: {_text(glossary.get(code))}" if glossary.get(code) else _short(code)) if code \
                else "More practice"
            groups.append({"heading": heading, "note": "Try it" if in_section else "", "boxes": boxes,
                           "questions": [_question(q, key, teacher, False, grade=meta.get("grade"), study=True)
                                         for q in in_section]})
    else:
        groups.append({"heading": "", "note": "", "questions": [_question(q, key, teacher, show_points, grade=meta.get("grade"), math_work=math_course(meta)) for q in questions]})

    title, source, paragraphs = passage_paragraphs(content.get("passage")) if content.get("passage") else ("", "", [])
    if section := intro(content):
        heading, text = section
        before.insert(0, _box(heading, lines=[text]))
    for prompt in planner_prompts(content, template):
        after.append(_box(prompt, write_lines=2))
    for criterion in rubric_criteria(content):
        after.append(_box(rubric_title(content) + " — " + criterion["label"], lines=rubric_lines(criterion)))
    instructions = _text(content.get("instructions"))
    reference = []
    if template == "study_guide" and isinstance(scaffolds.get("record_table"), dict):
        reference, _ = printed_support.quiz_table({"reference_visual": scaffolds["record_table"]}, teacher)
    if template == "quiz_test":
        if duration := printed_support.duration_label(content):
            instructions = " · ".join(filter(None, (duration, instructions)))
        reference, repeat = printed_support.quiz_table(content, teacher)
        # Keep each question's own drawing. Its table can already be the required reference.
        for item in groups[0]["questions"]:
            number = item["number"]
            if type(number) is int and number in repeat:
                visual = item.get("visual") or {}
                if not (visual.get("type") == "data_table" and visual.get("headers") == reference[0]
                        and visual.get("rows") == reference[1:]):
                    item["reference_table"] = reference
    if template in ("quiz_test", "study_guide") and after and after[0]["title"] == "Check Yourself":
        for group in reversed(groups):
            if group["questions"]:
                group["questions"][-1]["keep_with_check"] = True
                break
    total = sum(float(key.get(str(q.get("question_number")), {}).get("points") or 1) for q in questions) if show_points else None
    return {
        "template": template,
        "title": _text(content.get("title")) or _text(row.get("title")) or "Worksheet",
        "kicker": "Answer Key" if teacher else (assessment_label if template == "quiz_test" else KICKERS.get(template, "Worksheet")),
        "answer_key": teacher,
        "band": looks.look_band(meta.get("grade")),
        "grade": _text(meta.get("grade")),
        "subject": _text(meta.get("subject")),
        "course": looks.course_label(meta),
        "instructions": instructions,
        "reference_table": reference,
        "score_total": total if not teacher else None,
        "passage": {"title": _text(title), "source": _text(source), "paragraphs": paragraphs} if paragraphs else None,
        "sources": read_sources(content),
        "word_bank": [_text(w) for w in content.get("word_bank") or [] if _text(w)],
        "before": before,
        "groups": groups,
        "after": after,
        "cards": template == "task_cards",
        "signature": template == "homework_packet" and not teacher,
        "standards": [_short(c) for c in codes],
    }


# ---------------------------------------------------------------------------
# Laying it out
# ---------------------------------------------------------------------------
def _rgb(hex_color: str):
    from docx.shared import RGBColor
    return RGBColor.from_string(hex_color)


def _shade(cell, hex_color: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), hex_color)
    cell._tc.get_or_add_tcPr().append(shading)


def _bottom_rule(paragraph, *, ruled: bool = False) -> None:
    """A write-on line: the paragraph's bottom border, as wide as the column."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for attr, value in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "8C847C")):
        bottom.set(qn(attr), value)
    borders.append(bottom)
    if ruled:     # Word otherwise merges identical adjacent borders into a single bottom line.
        between = OxmlElement("w:between")
        between.attrib.update(bottom.attrib)
        borders.append(between)
    p_pr.append(borders)


def _run(paragraph, text: str, *, size=None, bold=False, italic=False, color=None, underline=False):
    from docx.shared import Pt
    run = paragraph.add_run(text)
    if size:
        run.font.size = Pt(size)
    run.bold, run.italic, run.underline = bold, italic, underline
    if color:
        run.font.color.rgb = _rgb(color)
    return run


def _blank(paragraph, width: int, size: int) -> None:
    """An underlined space to write on. No-break spaces, because Word drops plain
    spaces at the end of a line and the underline with them."""
    _run(paragraph, " " * width, size=size, underline=True)


def _write_lines(container, count: int, size: int, indent: float = 0.3, *,
                 keep_with_check: bool = False, ruled: bool = False, room: float = 0, comparison: bool = False) -> None:
    from docx.shared import Inches, Pt
    for index in range(count):
        p = container.add_paragraph()
        p.paragraph_format.left_indent = Inches(indent)
        # A stem and the first few lines should move to the next page together.
        if index < min(7 if room else 4, count) - 1 or (keep_with_check and count <= 6):
            p.paragraph_format.keep_with_next = True
        if comparison and not room:
            # Full-width paired diagrams need full-width ruling underneath.
            p.paragraph_format.line_spacing = Pt(max(22, size * 1.65))
            p.paragraph_format.space_after = Pt(0)
            _bottom_rule(p, ruled=ruled and count > 1)
            continue
        if room:
            # The PDF's single line is the requested height. On a ruled response the
            # extra blank area precedes the lines, so the pupil can also draw or calculate.
            height = (room if not index else 0) + (max(24, size * 1.5) if count > 1 else 0)
            p.paragraph_format.line_spacing = Pt(height)
        else:
            p.paragraph_format.space_before = Pt(size)
        p.paragraph_format.space_after = Pt(2)
        _bottom_rule(p, ruled=ruled and count > 1)


def _add_box(doc, box: dict, size: int, teacher: bool, *, pictures=None) -> None:
    from docx.shared import Inches, Pt
    table = doc.add_table(rows=1, cols=1)
    table.autofit = True
    cell = table.cell(0, 0)
    _shade(cell, PAPER)
    first = cell.paragraphs[0]
    first.paragraph_format.keep_with_next = True
    _run(first, box["title"], size=size, bold=True, color=TEAL)
    for line in box["lines"]:
        _run(cell.add_paragraph(), line, size=size)
    if pictures and "picture" in box:
        _picture(cell, pictures.get(box["picture"]), 5.8, keep=bool(box["steps"]), visual=box.get("visual"))
    for item in box["items"]:
        p = cell.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.2)
        _run(p, "• " + item, size=size)
    for i, step in enumerate(box["steps"], 1):
        p = cell.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.2)
        _run(p, f"{i}. {step}", size=size)
        if box["write_lines"]:
            _write_lines(cell, box["write_lines"], size, indent=0.4)
    if box["write_lines"] and not box["steps"]:
        _write_lines(cell, box["write_lines"] * max(1, len(box["lines"]) - 1), size, indent=0.2)
    if box["answer"]:
        p = cell.add_paragraph()
        _run(p, ("Model answer: " if box["title"].startswith("Claim") else "Answer: "), size=size, bold=True, color=TEAL)
        _run(p, box["answer"], size=size)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _reference_table(container, record: list, size: int, *, keep: bool = False) -> None:
    """Editable measurements, kept together with the question and its diagram or response."""
    from docx.oxml import OxmlElement
    from docx.shared import Pt
    table = container.add_table(rows=len(record), cols=len(record[0]))
    table.style = "Table Grid"
    for i, (row, values) in enumerate(zip(table.rows, record)):
        props = row._tr.get_or_add_trPr()
        props.append(OxmlElement("w:cantSplit"))
        if not i:
            props.append(OxmlElement("w:tblHeader"))
        for cell, value in zip(row.cells, values):
            if not i:
                _shade(cell, PAPER)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.keep_with_next = keep or i < len(record) - 1
            _run(p, str(value), size=max(11, size - 1), bold=not i, color=TEAL if not i else INK)


def _picture(container, picture, max_width_in: float, indent: float = 0.3, *,
             keep: bool = False, visual=None, after_table: bool = False) -> None:
    """``keep`` holds the drawing on the page of what follows it in the same question
    (the answer, or a write-on line). Never across questions: a chain of kept
    paragraphs pushes a whole sheet off its first page."""
    from docx.shared import Inches, Pt
    if picture is None:
        return
    width = min(picture.width_in, max_width_in)
    p = container.add_paragraph()
    p.paragraph_format.left_indent = Inches(indent)
    if after_table:
        p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.keep_with_next = keep
    from src.lms_agents.tools.office_pictures import describe
    image = p.add_run().add_picture(io.BytesIO(picture.png), width=Inches(width))
    if description := describe(visual):
        image._inline.docPr.set("descr", description)


def _add_question(container, q: dict, pictures: dict, size: int, teacher: bool, max_width_in: float,
                  *, indent: float = 0.3, room: float = 0, note_size: int | None = None) -> None:
    from docx.shared import Inches, Pt
    p = container.add_paragraph()
    p.paragraph_format.space_before = Pt(5 if q.get("comparison_work") else size * 0.8)
    p.paragraph_format.keep_with_next = True       # the stem stays with its drawing
    p.paragraph_format.left_indent = Inches(indent)
    p.paragraph_format.first_line_indent = Inches(-indent)
    _run(p, f"{q['number']}.\t" if q["number"] not in (None, "") else "", size=size, bold=True, color=TEAL)
    _run(p, q["text"], size=size)
    if q.get("points") is not None:
        points = float(q["points"])
        _run(p, f"  ({points:g} pt{'s' if points != 1 else ''})", size=size - 2, color=GREY)
    if q.get("ruled") or q.get("reference_table"):
        p.paragraph_format.keep_together = True
    if q.get("reference_table"):
        _reference_table(container, q["reference_table"], size, keep=True)
    drawn = pictures.get(q.get("picture"))
    if (q.get("paired_work") and drawn and drawn.width_in <= 3.3 and not room
            and not teacher and not q.get("generated_image")):
        # Give a short calculation its own column beside the full-size model.
        # Keep both in one row so a page break never separates them.
        from docx.oxml import OxmlElement
        work = container.add_table(rows=1, cols=2)
        work.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        left, right = work.rows[0].cells
        for cell in (left, right):
            cell.paragraphs[0].paragraph_format.line_spacing = Pt(1)
        _picture(left, drawn, 3.3, indent=0, visual=q["visual"])
        _write_lines(right, q["write_lines"], size, indent=0, ruled=q["ruled"])
        return
    _picture(container, drawn, max_width_in, indent,
             keep=teacher or q["write_lines"] > 0, visual=q.get("visual"), after_table=bool(q.get("reference_table")))
    if q.get("generated_image"):
        import base64
        image = container.add_paragraph()
        from src.lms_agents.tools.slide_artwork import QUESTION_ART_LABEL
        picture = image.add_run().add_picture(io.BytesIO(base64.b64decode(q["generated_image"])),
                                              width=Inches(min(max_width_in, 3)))
        picture._inline.docPr.set("descr", QUESTION_ART_LABEL)
        if q.get("caption"):
            image.paragraph_format.keep_with_next = True
            _run(container.add_paragraph(), q["caption"], size=size - 2, italic=True, color=GREY)
    if teacher:
        a = container.add_paragraph()
        a.paragraph_format.left_indent = Inches(indent)
        if q.get("keep_with_check"):
            a.paragraph_format.keep_with_next = True
        if "□" in q["answer"]:
            a.paragraph_format.keep_together = True
        _run(a, "Answer: ", size=size, bold=True, color=TEAL)
        _run(a, q["answer"] or "(no answer in the key)", size=size)
        if q.get("explanation"):
            e = container.add_paragraph()
            e.paragraph_format.left_indent = Inches(indent)
            if q.get("keep_with_check"):
                e.paragraph_format.keep_with_next = True
            explanation = q["explanation"]
            if "□" in explanation:
                e.paragraph_format.keep_together = True
                explanation = re.sub(r"(?<=[^\s□]) +(?=□(?: +□)+\n)", "\n", explanation)
            _run(e, explanation, size=note_size or size - 1, italic=True, color=GREY)
    else:
        _write_lines(container, q["write_lines"], size, indent, room=room, comparison=q.get("comparison_work", False),
                     keep_with_check=q.get("keep_with_check", False), ruled=q.get("ruled", False))


def _pictures_for(parts: dict, row: dict) -> dict:
    """{picture number: Picture} for every question with a drawing, in one browser.
    Each such question gets its ``picture`` number here."""
    from src.lms_agents.tools import sheet_looks as looks
    from src.lms_agents.tools.mermaid_renderer import warm
    from src.lms_agents.tools.visual_images import draw, has_placeholder, sheet_css
    from src.lms_agents.tools.visual_renderer import render_visual

    asked = [q for g in parts["groups"] for q in g["questions"] if q.get("visual")]
    asked.extend(box for g in parts["groups"] for box in g.get("boxes", []) if box.get("visual"))
    if not asked:
        return {}
    meta = looks.meta_from(_work_order(row))
    css, body, theme = sheet_css(meta, row.get("design_theme"))
    from src.lms_agents.tools import template_renderer as tr
    with tr.using_theme(theme):
        try:
            warm({"questions": [{"visual": q["visual"]} for q in asked]}, theme)
        except Exception as exc:  # noqa: BLE001 - a diagram that cannot be drawn falls back to HTML
            log.warning(f"[assignment_docx] diagrams not warmed: {exc}")
        htmls = []
        for q in asked:
            try:
                htmls.append(render_visual(q["visual"]) or "")
            except Exception as exc:  # noqa: BLE001 - report the exact missing graphic below
                log.warning(f"[assignment_docx] drawing for question {q.get('number')} failed: {exc}")
                htmls.append("")
    drawn = draw(htmls, css=css, body_class=body)
    for i, q in enumerate(asked):
        if i >= len(drawn) or drawn[i] is None or not htmls[i].strip() or has_placeholder(htmls[i]):
            location = "the worked example" if "title" in q else f"question {q.get('number') or i + 1}"
            raise DocxUnavailable(f"The drawing on {location} could not be included. Check the drawing and try again.")
    for n, q in enumerate(asked):
        q["picture"] = n
    return {n: pic for n, pic in enumerate(drawn) if pic is not None}


def _study_record(row: dict, teacher: bool) -> list:
    """Only show an explicit measurement table matching the approved unit, never its notes."""
    from src.lms_agents.tools import lesson_collection, rectangle_plate
    order = _work_order(row)
    shared = order.get("lesson_collection")
    if (order.get("package_mode") != "unit" or not isinstance(shared, dict)
            or shared.get("teacher_only") or not rectangle_plate.supports(shared)):
        return []
    record = lesson_collection.table_fields(shared)["record"]
    sc = printed_support.scaffolds(row["content_json"].get("scaffolds"), teacher)
    for key, value in sc.items():
        if (key.endswith(("_record", "_table")) and isinstance(value, dict)
                and value.get("columns") == record[0] and value.get("rows") == record[1:]):
            return record
    return []


def build_docx_bytes(row: dict, variant: str = "student", *, pictures: bool = True) -> bytes:
    """The Word file for a sheet row. SYNC: call via asyncio.to_thread."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt

    if template_of(row) == "key_terms":
        from src.lms_agents.tools.key_terms import docx_bytes
        return docx_bytes(row, variant)
    parts = sheet_parts(row, variant)
    teacher = parts["answer_key"]
    from src.lms_agents.tools.template_renderer import TEXT_SIZES, WORK_SPACES, page_layout
    content = row["content_json"]
    layout = page_layout(content, parts["template"])
    base = SIZES.get(parts["band"] or "", 12)
    size = math.ceil(base * TEXT_SIZES.get(layout.get("text_size"), 1))
    # Enlarge the tasks and correct answers on both copies. Long private grading
    # commentary uses body type so it stays on the same page as the answer.
    note_size = base if size > base and teacher and parts["template"] == "quiz_test" else None
    room = float(WORK_SPACES.get(layout.get("work_space"), "0in").removesuffix("in")) * 72
    if record := unit_references.public_table(_work_order(row), content):
        if parts["template"] == "worksheet":
            for item in parts["groups"][0]["questions"]:
                if item["number"] in content["reference_visual"]["repeat_with_questions"]:
                    item["reference_table"] = record
        elif parts["template"] == "homework_packet":
            parts["reference_table"] = record
            for group in parts["groups"]:
                group["night_table"] = unit_references.night_rows(record, group["questions"])
        if not teacher:
            for group in parts["groups"]:
                for q in group["questions"]:
                    if not q["write_lines"] or (q.get("visual") or {}).get("type") != "rectangle_grid":
                        continue
                    if re.search(r"\bsketch\b", q["text"], re.I):
                        q.update(write_lines=max(q["write_lines"], 4), ruled=False)
                    elif re.search(r"\b(explain|justify|describe)\b", q["text"], re.I):
                        q.update(write_lines=max(q["write_lines"], 3), ruled=True)
                    q["paired_work"] = not q["visual"].get("compare") and q["write_lines"] <= 4
                    q["comparison_work"] = (parts["template"] == "homework_packet" and bool(q["visual"].get("compare"))
                                             and q["ruled"] and q["write_lines"] >= 2)
    if parts["template"] == "study_guide":
        parts["reference_table"] = parts["reference_table"] or _study_record(row, teacher)
        # In a single-topic guide, put the model before its guided practice.
        if len(parts["groups"]) == 1 and parts["before"]:
            boxes = parts["groups"][0]["boxes"]
            organizer = parts["before"][-1]
            if organizer["steps"] and any(b["title"] == "How to" for b in boxes):
                boxes.append(parts["before"].pop())
    if teacher and parts["template"] == "quiz_test" and not row.get("key_corrections"):
        notes = content.get("teacher_scoring_notes")
        if isinstance(notes, str) and notes.strip():
            parts["before"].append(_box("Scoring guidance", lines=[_text(notes)]))
    drawn = _pictures_for(parts, row) if pictures else {}
    if pictures:
        from src.lms_agents.tools.slide_artwork import artwork_caption, question_art
        for group in parts["groups"]:
            for question in group["questions"]:
                if image := question_art(content, question["number"]):
                    question["generated_image"] = image
                    question["caption"] = artwork_caption(_work_order(row), content["instructional_image"]["description"])

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    for side in ("left_margin", "right_margin"):
        setattr(section, side, Inches(0.75))
    section.top_margin = Inches(0.6)
    # A bottom paragraph border extends below the last baseline in desktop Word.
    section.bottom_margin = Inches(0.9)
    section.footer_distance = Inches(0.4)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(size)
    normal.font.color.rgb = _rgb(INK)
    normal.paragraph_format.space_after = Pt(2)
    doc.core_properties.title = parts["title"] + (" - Answer Key" if teacher else "")
    doc.core_properties.author = "Lulia Lesson Lab"

    kicker = doc.add_paragraph()
    _run(kicker, f"LULIA LESSON LAB · {parts['kicker'].upper()}", size=9, bold=True, color=TEAL)
    title = doc.add_paragraph()
    _run(title, parts["title"] + (" - Answer Key" if teacher else ""), size=base + 10, bold=True)
    chips = [b for b in (f"Grade {parts['grade']}" if parts["grade"] else "", parts["course"] or parts["subject"],
                         " · ".join(parts["standards"][:4])) if b]
    if chips:
        _run(doc.add_paragraph(), " · ".join(chips), size=9, color=GREY)
    if not teacher:
        name = doc.add_paragraph()
        name.paragraph_format.space_before = Pt(6)
        _run(name, "Name ", size=size)
        _blank(name, max(12, 40 - 4 * (size - base)), size)
        _run(name, "   Date ", size=size)
        _blank(name, max(8, 16 - 2 * (size - base)), size)
        if parts["score_total"]:
            _run(name, "   Score ", size=size)
            _blank(name, 6, size)
            _run(name, f" / {parts['score_total']:g}", size=size)
    if parts["instructions"]:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        if parts["reference_table"]:
            p.paragraph_format.keep_with_next = True
        _run(p, parts["instructions"], size=size, italic=True)
    if parts["reference_table"]:
        _reference_table(doc, parts["reference_table"], size)
    if pictures:        # the week's figures, in grey with their letters, as the sheet prints them (Phase 175)
        from src.lms_agents.tools.office_pictures import MissingFigure, shared
        try:
            art, description = shared(content)
        except MissingFigure as exc:
            raise DocxUnavailable(str(exc)) from None
        if art:
            import base64
            from PIL import Image
            figures = base64.b64decode(art)
            with Image.open(io.BytesIO(figures)) as im:
                wide = im.width
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            shape = p.add_run().add_picture(io.BytesIO(figures), width=Inches(min(6.5, wide / 210)))
            if description:
                shape._inline.docPr.set("descr", description)

    from src.lms_agents.tools.humanities_export import source_credit, source_heading
    for source in parts["sources"]:
        passage = {"title": source_heading(source), "source": source_credit(source), "paragraphs": source["units"]}
        if passage["title"]:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            _run(p, passage["title"], size=size + 2, bold=True)
        for i, paragraph in enumerate(passage["paragraphs"], 1):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.3)
            if source.get("origin") != "legacy":
                p.paragraph_format.right_indent = Inches(1.4)  # annotation margin
            p.paragraph_format.first_line_indent = Inches(-0.3)
            p.paragraph_format.space_after = Pt(0 if source["unit"] == "line" else 6)
            if i in source.get("breaks_before", []):
                p.paragraph_format.space_before = Pt(size)
            _run(p, f"{i}\t", size=size - 1, bold=True, color=TEAL)
            _run(p, paragraph, size=size)
        if passage["source"]:
            _run(doc.add_paragraph(), passage["source"], size=size - 2, italic=True, color=GREY)

    if parts["word_bank"]:
        _add_box(doc, _box("Word Bank", lines=["     ".join(parts["word_bank"])]), size, teacher)
    for box in parts["before"]:
        _add_box(doc, box, note_size or size, teacher)

    max_width = 6.8
    for group in parts["groups"]:
        if group.get("heading"):
            h = doc.add_paragraph()
            if group.get("night_table"):
                h.paragraph_format.page_break_before = True
            h.paragraph_format.space_before = Pt(12)
            h.paragraph_format.keep_with_next = True
            _run(h, group["heading"], size=size + 3, bold=True, color=TEAL)
        for box in group.get("boxes") or []:      # a study guide's words and example come before "Try it"
            _add_box(doc, box, size, teacher, pictures=drawn)
        if group.get("note"):
            n = doc.add_paragraph()
            n.paragraph_format.keep_with_next = True
            _run(n, group["note"], size=size - 1, italic=True, color=GREY)
        if group.get("night_table"):
            _reference_table(doc, group["night_table"], size, keep=True)
        if parts["cards"]:
            questions = group["questions"]
            table = doc.add_table(rows=(len(questions) + 1) // 2, cols=2)
            table.style = "Table Grid"
            for i, q in enumerate(questions):
                cell = table.cell(i // 2, i % 2)
                head = cell.paragraphs[0]
                _run(head, f"Card {q['number']}", size=size - 1, bold=True, color=TEAL)
                _add_question(cell, {**q, "number": "", "write_lines": 0}, drawn, size, teacher, 3.0, indent=0)
        else:
            for q in group["questions"]:
                _add_question(doc, q, drawn, size, teacher, max_width, room=room, note_size=note_size)

    if parts["cards"] and not teacher:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14)
        _run(p, "Recording Sheet", size=size + 2, bold=True, color=TEAL)
        numbers = [q["number"] for g in parts["groups"] for q in g["questions"]]
        table = doc.add_table(rows=len(numbers) + 1, cols=2)
        table.style = "Table Grid"
        table.autofit = False
        _run(table.cell(0, 0).paragraphs[0], "Card", size=size, bold=True)
        _run(table.cell(0, 1).paragraphs[0], "My answer", size=size, bold=True)
        for i, number in enumerate(numbers, 1):
            _run(table.cell(i, 0).paragraphs[0], str(number), size=size)
        for row_cells in table.rows:          # Word keeps a width only when every cell carries it
            row_cells.cells[0].width = Inches(0.9)
            row_cells.cells[1].width = Inches(6.0)
            row_cells.height = Inches(0.38)

    for box in parts["after"]:
        _add_box(doc, box, size, teacher)
    if parts["after"] and size > base:
        # Word requires a paragraph after the last table. Its empty line must
        # not grow with large print and carry just the footer onto a new page.
        end = doc.paragraphs[-1].paragraph_format
        end.line_spacing = Pt(1)
        end.space_after = Pt(0)
    if parts["signature"]:
        s = doc.add_paragraph()
        s.paragraph_format.space_before = Pt(14)
        _run(s, "Parent signature ", size=size)
        _blank(s, 44, size)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run(footer, "Made with Lulia Lesson Lab" + (" · " + " · ".join(parts["standards"][:6]) if parts["standards"] else ""),
         size=8, color=GREY)

    from src.lms_agents.tools.math_docx import add_word_equations
    add_word_equations(doc, pictures=pictures)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


# ---------------------------------------------------------------------------
# Cached copy
# ---------------------------------------------------------------------------
def docx_key(assignment_id: str, row: dict, variant: str) -> str:
    try:
        version = max(1, int(row.get("version") or 1))
    except (TypeError, ValueError):
        version = 1
    fixes = row.get("key_corrections") if isinstance(row.get("key_corrections"), dict) else {}
    mark = "." + hashlib.sha1(json.dumps(fixes, sort_keys=True).encode()).hexdigest()[:8] if fixes else ""
    layout = LAYOUT + 1 if uses_alternate_question_text(row) else LAYOUT
    from src.lms_agents.tools.sheet_text import secondary
    from src.lms_agents.tools.visual_images import structured_drawings
    suffix = ".secondary" if secondary(_work_order(row).get("grade_level")) else ""
    if structured_drawings(row):
        suffix += ".drawing3"
    from src.lms_agents.tools.office_pictures import uses_picture_descriptions, uses_specimens
    if uses_picture_descriptions(row):
        suffix += ".pictures1"
    if uses_specimens(row):
        suffix += ".photo1"
    if template_of(row) == "quiz_test":
        suffix += ".assessment3"
    elif template_of(row) == "study_guide":
        suffix += ".study3"
    elif normalize_variant(variant) == "student" and isinstance(row.get("content_json"), dict):
        sc = row["content_json"].get("scaffolds")
        if isinstance(sc, dict) and sc != printed_support.scaffolds(sc, False):
            suffix += ".public-boxes"
    from src.lms_agents.tools.template_renderer import page_layout
    content = row.get("content_json")
    if unit_references.public_table(_work_order(row), content):
        suffix += ".measurements1"
    if page_layout(content, template_of(row)).keys() & {"text_size", "work_space"}:
        suffix += ".spacing1"
    if (template_of(row) == "quiz_test" and normalize_variant(variant) == "teacher"
            and isinstance(content, dict) and content.get("teacher_scoring_notes")):
        suffix += ".guidance1"
    if template_of(row) == "homework_packet" and isinstance(row.get("content_json"), dict):
        from src.lms_agents.tools.template_renderer import PACKET_WEEK, packet_night_codes
        nights = packet_night_codes(row["content_json"].get("packet_nights"))
        if nights != PACKET_WEEK:
            suffix += ".nights-" + "-".join(nights)
    from src.lms_agents.tools.math_notation import contains_math
    if contains_math([row.get("content_json"), row.get("answer_key"), fixes]):
        suffix += ".math"
    from src.lms_agents.tools.humanities_export import revised_export
    if revised_export(row):
        suffix += ".evidence2"
    return f"assignments/{assignment_id}/v{version}/{normalize_variant(variant)}.w{layout}{suffix}{mark}.docx"


def ensure_docx(assignment_id: str, row: dict, variant: str = "student", *, download_name: str | None = None,
                force: bool = False) -> dict[str, Any]:
    """Build (or reuse) the Word file and return ``{key, url, cached, variant, version}``."""
    from src.lms_agents.tools import storage

    variant = normalize_variant(variant)
    check_exportable(row)
    key = docx_key(assignment_id, row, variant)
    bucket = bucket_name()
    cached = (not force) and storage.exists(bucket, key)
    if not cached:
        data = build_docx_bytes(row, variant)
        storage.put_bytes(bucket, key, data, content_type=DOCX_MIME)
        log.info(f"[assignment_docx] built {key} ({len(data)} bytes)")
    url = storage.presigned_get(bucket, key, download_name=download_name)
    return {"key": key, "url": url, "cached": cached, "variant": variant, "version": row.get("version") or 1}


def docx_bytes_cached(assignment_id: str, row: dict, variant: str = "student") -> bytes:
    """The file's bytes, built once and kept with the others (for Save to Google Drive)."""
    from src.lms_agents.tools import storage

    key = docx_key(assignment_id, row, variant)
    bucket = bucket_name()
    if storage.exists(bucket, key):
        buffer = io.BytesIO()
        storage.get_to_fileobj(bucket, key, buffer)
        if buffer.getvalue():
            return buffer.getvalue()
    data = build_docx_bytes(row, variant)
    storage.put_bytes(bucket, key, data, content_type=DOCX_MIME)
    return data
