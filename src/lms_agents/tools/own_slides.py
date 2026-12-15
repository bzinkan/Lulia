"""A teacher's own Google Slides, graded from what students type in its boxes.

Teachers make their own Slides for Classroom ("Click inside each light box and type your
answer"), with several boxes on a slide, each beside a label ("Factors of 12:", "Explain:").
Once, the teacher lets Lulia open the file the class was given. Code finds every empty box a
student can type in and the line it belongs to (``find_boxes``). One model call drafts an
answer for each box from the slides' own words, and the teacher corrects it, sets points and
leaves out what is not graded. Nothing is graded until the teacher saves that key.

A turned-in copy is then read by comparing it with that file (``read_copy``), box by box, with
no model; the grader marks it like any typed copy (``grading_crew.grade_typed_copy``). A box
labelled Name is never read (decision 10).

The setup is an ``assignments`` row with template ``own_slides`` and status ``classroom``: it
has a key and gets papers, so Review and the Gradebook work, but it is not a sheet Lulia made,
so no list of finished sheets shows it (they all read ``complete`` or ``ready``).
"""
from __future__ import annotations

import json
import logging
import os
import re
import uuid
from difflib import SequenceMatcher
from typing import Any, Optional

from src.lms_agents.tools import slide_answers as sa
from src.lms_agents.tools.slide_answers import Answers, Shape, UnreadableSlides

log = logging.getLogger(__name__)

TEMPLATE = "own_slides"
FORM = "form"            # the same setup holding a teacher's own Google Form: ``kind`` in its meta (form_answers)
STATUS = "classroom"
LAYOUT = 1
MAX_BOXES = 120
MAX_ANSWER = 500
MAX_LINE = 4000          # a story or passage in one text box is kept whole (Phase 148; it was cut at 600)
PASSAGE_WORDS = 6000     # what the key draft reads of a slide with no boxes: the story the questions ask about
NOT_AN_ANSWER = "Lulia thinks students do not answer in this box, so it is not graded. Tick it to grade it."

NO_SLIDE = "This slide is not in the student's copy."
NOTHING = sa.NOTHING
PICTURE_ONLY = sa.PICTURE_ONLY
OUTSIDE = sa.OUTSIDE
MORE_TYPING = sa.MORE_TYPING

_NAME = re.compile(r"^\s*(?:student'?s?\s+|first\s+|last\s+|your\s+)?name\b", re.I)
_PLACEHOLDER = re.compile(r"^(?:(?:click|type|write)\b.{0,40}|.{0,30}\bhere)\.?$", re.I)


KEY_KEPT = {False: "The key is saved, so Lulia keeps these boxes. Change the answers instead.",
            True: "The key is saved, so Lulia keeps these questions. Change the answers instead."}


class OwnSlidesError(ValueError):
    """Something the teacher can fix, said plainly."""


# ---------------------------------------------------------------------------
# The boxes on the file the class was given
# ---------------------------------------------------------------------------
def _placeholder(text: str) -> bool:
    plain = " ".join(text.split())
    return bool(plain) and len(plain) <= 45 and not plain.endswith(":") and bool(_PLACEHOLDER.match(plain))


def _is_box(shape: Shape, slide: list[Shape]) -> bool:
    """An empty place to type: not a line, not a panel behind other words. A coloured badge with a
    question's number drawn on it by a text box of the same size is a panel too (Phase 148)."""
    if shape.kind != "text" or (shape.text and not _placeholder(shape.text)):
        return False
    if shape.w < 0.04 or shape.h < 0.03 or shape.w * shape.h > 0.45:
        return False
    table = _table_of(shape)
    return not any(other is not shape and other.text and not _placeholder(other.text) and sa._inside(other, shape)
                   and other.w * other.h <= shape.w * shape.h * 1.05
                   and (table is None or _table_of(other) != table)      # the cell beside it is not on it
                   for other in slide)


def _table_of(shape: Shape) -> Optional[str]:
    place = sa.cell_place(shape.name)
    return place[0] if place else None


def _cell_label(box: Shape, lines: list[Shape]) -> Optional[tuple[Optional[Shape], Optional[Shape]]]:
    """(the row's first cell, the column's heading) for a box that is a table cell; None for any other box.
    In a grid ("Tissue | ___ | ___" under "Word | Definition | Example") the heading is the top row's cell;
    otherwise it is the nearest words above in the column ("1. What job do gills do?" over its answer cell)."""
    table = _table_of(box)
    if table is None:
        return None
    mates = [line for line in lines if _table_of(line) == table]
    middle_x, middle_y = box.middle
    row = [line for line in mates if line.y <= middle_y <= line.y + line.h and line.x + line.w <= box.x + 0.005]
    above = [line for line in mates if line.x <= middle_x < line.x + line.w and line.y + line.h <= box.y + 0.005]
    row_head = min(row, key=lambda line: line.x, default=None)
    top_row = {sa.cell_place(line.name)[2] for line in mates if sa.cell_place(line.name)[1] == 0}
    columns = {sa.cell_place(line.name)[2] for line in mates} | {sa.cell_place(box.name)[2]}
    if row_head is not None and len(columns) > 1 and columns <= top_row:
        heading = min(above, key=lambda line: line.y, default=None)
    else:
        heading = max(above, key=lambda line: line.y, default=None)
    return row_head, heading


def _label_for(box: Shape, lines: list[Shape]) -> Optional[Shape]:
    """The line a box answers: just to its left on the same row, else just above it."""
    def left(line: Shape) -> Optional[float]:
        middle = box.y + box.h / 2
        if not (line.y - 0.02 <= middle <= line.y + line.h + 0.02):
            return None
        gap = box.x - (line.x + line.w)
        return gap if -0.03 <= gap <= 0.35 else None

    def above(line: Shape) -> Optional[float]:
        gap = box.y - (line.y + line.h)
        overlap = min(box.x + box.w, line.x + line.w) - max(box.x, line.x)
        return gap if -0.02 <= gap <= 0.3 and overlap > 0 else None

    beside = [(gap, line) for line in lines if (gap := left(line)) is not None]
    if beside:
        return min(beside, key=lambda item: item[0])[1]
    over = [(gap, line) for line in lines if (gap := above(line)) is not None]
    return min(over, key=lambda item: item[0])[1] if over else None


def _reading_order(shapes: list[Shape]) -> list[Shape]:
    """Top to bottom, and left to right along a row."""
    return sorted(shapes, key=lambda s: (round((s.y + s.h / 2) * 40), s.x))


def find_boxes(slides: list[list[Shape]]) -> dict:
    """``{"slides": [...], "boxes": [...]}``: each slide's own lines and drawings, and every box a
    student types in, numbered in reading order across the deck, with the line it answers."""
    out_slides, boxes = [], []
    for index, slide in enumerate(slides):
        found = [shape for shape in slide if _is_box(shape, slide)]
        lines = [shape for shape in slide if shape.kind == "text" and shape.text and shape not in found]
        names: list[dict] = []
        out_slides.append({
            "lines": [{"name": s.name, "text": s.text[:MAX_LINE], "box": [s.x, s.y, s.w, s.h]} for s in _reading_order(lines)],
            "pictures": sum(s.kind == "picture" for s in slide),
            "drawings": sum(s.kind == "drawing" for s in slide),
            "names": names,
        })
        for shape in _reading_order(found):
            cell = _cell_label(shape, lines)
            parts = [part for part in cell if part is not None] if cell is not None else []
            if cell is None and (label := _label_for(shape, lines)) is not None:
                parts = [label]
            words = [" ".join(part.text.split()) for part in parts]
            label_text = " — ".join(words)[:300]
            if any(_NAME.match(word) for word in words) or (not label_text and index == 0):
                # Where a student writes a name: never read, and kept so a copy's typing there is never read either.
                names.append({"name": shape.name, "box": [shape.x, shape.y, shape.w, shape.h]})
                continue
            entry = {"slide": index, "name": shape.name, "box": [shape.x, shape.y, shape.w, shape.h],
                     "prompt": shape.text if _placeholder(shape.text) else "", "label": label_text,
                     "label_name": parts[0].name if parts else ""}
            if len(parts) > 1:
                entry["label_lines"] = [part.text for part in parts]    # a cell's row and column, each a line
            boxes.append(entry)
    for number, box in enumerate(boxes[:MAX_BOXES], start=1):
        box["number"] = number
    return {"layout": LAYOUT, "slides": out_slides, "boxes": boxes[:MAX_BOXES]}


def slide_words(layout: dict, slide: int, limit: int = 700) -> str:
    """A slide's own words in reading order, for the key and the judge."""
    return " / ".join(line["text"].replace("\n", " ") for line in layout["slides"][slide]["lines"])[:limit]


def question_text(layout: dict, box: dict) -> str:
    """What a box asks, as the judge and Review show it: the box's own line first, then the slide's
    heading and directions (its other boxes' lines and bare numbers left out)."""
    labels = {_norm_line(text) for b in layout["boxes"] if b["slide"] == box["slide"]
              for text in [b.get("label"), *(b.get("label_lines") or [])]}
    context = [line["text"].replace("\n", " ") for line in layout["slides"][box["slide"]]["lines"]
               if _norm_line(line["text"]) not in labels and not line["text"].strip().isdigit()]
    label = box.get("label") or "The answer box"
    shown = " · ".join(context)[:600]
    return f"{label} ({shown})"[:900] if shown else label[:900]


def _norm_line(text: Any) -> str:
    return " ".join(str(text or "").split()).casefold()


# ---------------------------------------------------------------------------
# A draft key, from the slides' own words
# ---------------------------------------------------------------------------
KEY_SYSTEM = """You write answer keys for a teacher's own classroom slides. The teacher checks every answer you give.

You get the words on every slide in order, and the boxes students type in, each with its number and the line it answers. A slide with no boxes may hold a story, a passage or a word bank that later questions ask about: answer from it, quoting its details. For every box give:
- "n": the box number.
- "answer": what a full-credit answer is, as a student would type it. For a box that asks the student to explain, describe or answer in a sentence, what a full-credit answer must include.
- "kind": "exact" for a word, number or short answer that is right or wrong; "open" for a sentence, an explanation or an opinion.
- "alternatives": other answers that also earn full credit, at most 4.
- "unsure": a short note when the slides do not give enough to know the answer (a picture, or a passage or book that is not on these slides), else null.
- "not_an_answer": true when students do not type an answer in this box (a box on a title or directions slide, or one no question asks for), with an empty answer; else false.

Opinions ("Would you rather...") have no wrong choice: the answer says so and what the explanation must use.
Respond with ONLY JSON: {"answers": [{"n": 1, "answer": "", "kind": "exact", "alternatives": [], "unsure": null, "not_an_answer": false}]}"""


def key_model() -> str:
    return (os.environ.get("ANTHROPIC_OWN_SLIDES_MODEL") or os.environ.get("ANTHROPIC_SONNET_MODEL")
            or "claude-sonnet-5-5").strip()


def _clip(value: Any, limit: int) -> str:
    return " ".join(str(value if value is not None else "").split())[:limit]


def draft_key(layout: dict, *, roster=None, teacher_id: Optional[str] = None, client=None) -> dict[int, dict]:
    """``{box number: {answer, kind, alternatives, unsure}}`` for what the model could work out.
    Every name on the class lists is hidden first and put back after (decision 10). Empty when no
    model is set up or the call fails: the teacher types the key."""
    if not layout["boxes"]:
        return {}
    by_slide: dict[int, list[dict]] = {}
    for box in layout["boxes"]:
        by_slide.setdefault(box["slide"], []).append(box)
    # Every slide, so a story on a slide of its own reaches the questions about it (Phase 148).
    slides = []
    for index in range(len(layout["slides"])):
        boxes = by_slide.get(index, [])
        words = slide_words(layout, index, 1500 if boxes else PASSAGE_WORDS)
        if boxes or words:
            slides.append({"slide": index + 1, "words": words,
                           "boxes": [{"n": box["number"], "answers": box["label"] or "(no line beside it)"} for box in boxes]})
    return ask_key(KEY_SYSTEM, {"slides": slides}, {box["number"] for box in layout["boxes"]}, roster=roster,
                   teacher_id=teacher_id, client=client)


def ask_key(system: str, payload: dict, wanted: set[int], *, roster=None, teacher_id: Optional[str] = None,
            client=None) -> dict[int, dict]:
    """The one model call behind a draft key, for slides and for a teacher's own Google Form (``form_answers``)."""
    from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
    from src.lms_agents.tools.llm_usage import usage_context

    if not wanted or (client is None and not llm_api_key()):
        return {}
    if roster is not None:
        payload = roster.hide_all(payload)
    try:
        model = client or get_client(api_key=llm_api_key())
        with usage_context(agent="own_slides_key", teacher_id=teacher_id):
            response = model.messages.create(
                model=key_model(), max_tokens=min(8000, 400 + 160 * len(wanted)), temperature=0,
                system=system,
                messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            )
        text = response_text(response)
        data = json.loads(text[text.find("{"):text.rfind("}") + 1])
    except Exception as exc:  # noqa: BLE001 - the teacher can type every answer
        log.warning(f"[own_slides] key draft failed: {exc}")
        return {}
    out: dict[int, dict] = {}
    for item in data.get("answers") or [] if isinstance(data, dict) else []:
        try:
            number = int(str(item.get("n")).strip())
        except (AttributeError, TypeError, ValueError):
            continue
        if number not in wanted:
            continue
        restore = roster.restore if roster is not None else (lambda v: v)
        alternatives = item.get("alternatives") if isinstance(item.get("alternatives"), list) else []
        picks = item.get("answers") if isinstance(item.get("answers"), list) else []
        out[number] = {
            "answer": _clip(restore(item.get("answer")), MAX_ANSWER),
            "kind": "open" if item.get("kind") == "open" else "exact",
            "alternatives": [a for a in (_clip(restore(a), 200) for a in alternatives[:4]) if a],
            "unsure": _clip(restore(item.get("unsure")), 200) or None,
            "not_an_answer": item.get("not_an_answer") is True,
            **({"answers": [str(restore(pick)) for pick in picks[:30] if pick]} if picks else {}),
        }
    return out


def _item(draft: Optional[dict]) -> dict:
    """One box as stored before the teacher checks it. A box Lulia thinks no one answers in starts
    unticked and says why, so the teacher sees it and can still grade it."""
    draft = draft or {}
    if draft.get("not_an_answer"):
        return {"answer": "", "kind": "exact", "alternatives": [], "unsure": None, "points": 1, "graded": False,
                "why_off": NOT_AN_ANSWER}
    return {"answer": draft.get("answer", ""), "kind": draft.get("kind", "exact"),
            "alternatives": draft.get("alternatives", []), "unsure": draft.get("unsure"), "points": 1, "graded": True}


OPEN_NOTES = "An open answer: full credit when it covers what the key describes, part credit for part of it."


def key_columns(layout: dict, items: dict[int, dict]) -> tuple[list[dict], dict]:
    """``(questions, answer_key)`` for the boxes that are graded, in the shapes ``grading_key`` reads."""
    questions, key = [], []
    for box in layout["boxes"]:
        item = items.get(box["number"]) or {}
        if not item.get("graded", True) or not float(item.get("points") or 0):
            continue
        question = {"question_number": box["number"], "question_text": question_text(layout, box),
                    "label": box["label"], "slide": box["slide"] + 1,
                    "question_type": "open" if item.get("kind") == "open" else "short"}
        if layout.get("kind") == FORM:          # a question of a Form is its own words, and its choices (form_answers)
            question["question_text"] = box["label"]
            if box.get("options"):
                question.update(options=box["options"], question_type="multi_select" if box["type"] == "multi" else "multiple_choice")
        questions.append(question)
        key.append({"question_number": box["number"], "correct_answer": _clip(item.get("answer"), MAX_ANSWER),
                    "acceptable_alternatives": list(item.get("alternatives") or [])[:6],
                    "points": float(item.get("points") or 1),
                    "scoring_notes": OPEN_NOTES if item.get("kind") == "open" else ""})
    return questions, {"answer_key": key}


# ---------------------------------------------------------------------------
# The setup, stored
# ---------------------------------------------------------------------------
def own_meta(row: dict) -> dict:
    content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
    meta = content.get("own_slides")
    return meta if isinstance(meta, dict) else {}


def _first_items(layout: dict, drafted: dict[int, dict]) -> dict[int, dict]:
    if layout.get("kind") == FORM:
        from src.lms_agents.tools import form_answers
        return form_answers.own_items(layout, drafted)
    return {box["number"]: _item(drafted.get(box["number"])) for box in layout["boxes"]}


def create(cur, *, teacher_id: str, class_id: str, title: str, file_id: str, course_id: str, coursework_id: str,
           layout: dict, drafted: dict[int, dict]) -> str:
    """Store the setup: every box with Lulia's draft answer, not yet checked by the teacher."""
    from psycopg2.extras import Json

    items = _first_items(layout, drafted)
    form = layout.get("kind") == FORM
    questions, key = key_columns(layout, items)
    meta = {"file_id": file_id, "course_id": course_id, "coursework_id": coursework_id, "checked": False,
            "items": {str(n): item for n, item in items.items()}, **layout}
    aid = str(uuid.uuid4())
    cur.execute(
        """INSERT INTO assignments (assignment_id, class_id, teacher_id, title, output_template_id, output_format,
                                    questions, answer_key, content_json, status, visibility, renderer, version, created_at)
           VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, 'private', 'own', 1, NOW())""",
        (aid, class_id, teacher_id, _clip(title, 200) or ("My quiz" if form else "My slides"), TEMPLATE,
         "google_form" if form else "google_slides", Json(questions), Json(key),
         Json({"title": _clip(title, 200), "questions": questions, "own_slides": meta}), STATUS),
    )
    return aid


def redo(cur, row: dict, layout: dict, drafted: dict[int, dict]) -> None:
    """Read the slides again into the same setup: new boxes and a new draft (Phase 148). Only before
    the key is saved, because nothing is graded until then and a saved key is the teacher's."""
    from psycopg2.extras import Json

    meta = own_meta(row)
    if meta.get("checked"):
        raise OwnSlidesError(KEY_KEPT[meta.get("kind") == FORM])
    items = _first_items(layout, drafted)
    questions, key = key_columns(layout, items)
    fresh = {"file_id": meta.get("file_id"), "course_id": meta.get("course_id"), "coursework_id": meta.get("coursework_id"),
             "checked": False, "items": {str(n): item for n, item in items.items()}, **layout}
    content = dict(row.get("content_json") or {})
    content.update(questions=questions, own_slides=fresh)
    cur.execute("UPDATE assignments SET questions=%s, answer_key=%s, content_json=%s, key_corrections='{}'::jsonb "
                "WHERE assignment_id=%s::uuid", (Json(questions), Json(key), Json(content), row["assignment_id"]))


def save_key(cur, row: dict, edits: list[dict]) -> dict:
    """The teacher's key: each box's answer, points, and whether it is graded. Marks the setup checked."""
    from psycopg2.extras import Json

    meta = dict(own_meta(row))
    form = meta.get("kind") == FORM
    word = "question" if form else "box"
    boxes = {box["number"]: box for box in meta.get("boxes") or []}
    items = {int(n): dict(item) for n, item in (meta.get("items") or {}).items()}
    for edit in edits:
        number = int(edit["number"])
        if number not in boxes:
            raise OwnSlidesError("That question is not in this Form." if form else "That box is not on these slides.")
        item = items.setdefault(number, {})
        item["answer"] = _clip(edit.get("answer"), MAX_ANSWER)
        item["graded"] = bool(edit.get("graded", True))
        item["kind"] = "open" if edit.get("kind") == "open" else "exact"
        try:
            points = float(edit.get("points", 1))
        except (TypeError, ValueError):
            points = 1.0
        item["points"] = min(100.0, max(0.5, round(points * 2) / 2))
        item["alternatives"] = [a for a in (_clip(a, 200) for a in (edit.get("alternatives") or [])[:6]) if a]
        if form and boxes[number].get("options"):          # its key is the choices ticked, in the Form's own words
            from src.lms_agents.tools import form_answers
            ticked = set(edit.get("answers") or [])
            item["answers"] = [option for option in boxes[number]["options"] if option in ticked]
            item.update(form_answers.pick_key(boxes[number]["type"], item["answers"]), kind="exact")
    graded = [n for n, item in items.items() if item.get("graded", True)]
    if not graded:
        raise OwnSlidesError(f"Grade at least one {word}.")
    missing = [n for n in graded if not items[n].get("answer")]
    if missing:
        raise OwnSlidesError(f"Give an answer for {word} {missing[0]}, or leave it ungraded.")
    layout = {"kind": meta.get("kind"), "slides": meta.get("slides") or [], "boxes": meta.get("boxes") or []}
    questions, key = key_columns(layout, items)
    meta.update(items={str(n): item for n, item in items.items()}, checked=True)
    content = dict(row.get("content_json") or {})
    content.update(questions=questions, own_slides=meta)
    cur.execute("UPDATE assignments SET questions=%s, answer_key=%s, content_json=%s, key_corrections='{}'::jsonb "
                "WHERE assignment_id=%s::uuid", (Json(questions), Json(key), Json(content), row["assignment_id"]))
    return {**row, "questions": questions, "answer_key": key, "content_json": content}


def view(row: dict) -> dict:
    """The setup for the teacher: each slide's words and its boxes with their answers."""
    meta = own_meta(row)
    items = meta.get("items") or {}
    slides: list[dict] = []
    for index, slide in enumerate(meta.get("slides") or []):
        boxes = [box for box in meta.get("boxes") or [] if box["slide"] == index]
        if not boxes:
            continue
        slides.append({"slide": index + 1, "words": [line["text"] for line in slide["lines"]][:20], "boxes": [{
            "number": box["number"], "label": box["label"], **{k: (items.get(str(box["number"])) or {}).get(k, d)
                                                              for k, d in (("answer", ""), ("kind", "exact"),
                                                                           ("alternatives", []), ("unsure", None),
                                                                           ("points", 1), ("graded", True),
                                                                           ("why_off", None))},
            **({"type": box["type"], "options": box.get("options") or [],
                **{k: (items.get(str(box["number"])) or {}).get(k, d) for k, d in (("answers", []), ("from_form", False))}}
               if meta.get("kind") == FORM else {}),
        } for box in boxes]})
    return {"assignment_id": str(row["assignment_id"]), "title": row.get("title"), "checked": bool(meta.get("checked")),
            "kind": FORM if meta.get("kind") == FORM else "slides",
            "slides": slides, "boxes": len(meta.get("boxes") or []), "as_assigned": meta.get("as_assigned"),
            "changed_after": bool(meta.get("changed_after"))}


# ---------------------------------------------------------------------------
# One student's copy
# ---------------------------------------------------------------------------
def _shape(entry: dict) -> Shape:
    x, y, w, h = entry["box"]
    return Shape(entry.get("name") or "", entry.get("prompt") or entry.get("text") or "", x, y, w, h, "text")


def _likeness(lines: list[str], slide: list[Shape]) -> float:
    if not lines:
        return 0.0
    theirs = [sa._norm(s.text) for s in slide if s.kind == "text" and s.text]
    found = sum(1 for line in lines if any(line == t or (len(line) >= 8 and line in t) for t in theirs))
    return found / len(lines)


def _slide_for(index: int, lines: list[str], slides: list[list[Shape]]) -> Optional[list[Shape]]:
    """The student's copy of one slide: the same place in the deck when it still has its words, else
    the slide with most of them."""
    if 0 <= index < len(slides) and _likeness(lines, slides[index]) >= 0.6:
        return slides[index]
    best = max(slides, key=lambda s: _likeness(lines, s), default=None)
    return best if best is not None and _likeness(lines, best) >= 0.6 else None


def _left_over(shape: Shape, lines: list[dict]) -> tuple[Optional[str], Optional[dict]]:
    """(what a student added to one of the slide's own lines, that line); ("", line) when it is untouched,
    (None, None) when the shape is the student's own."""
    text = sa._norm(shape.text)
    for line in lines:
        if text == sa._norm(line["text"]):
            return "", line
    plain = " ".join(shape.text.replace("\x0b", " ").split())
    for line in sorted(lines, key=lambda l: -len(l["text"])):
        own = " ".join(line["text"].split())
        if len(own) >= 2 and plain.casefold().startswith(own.casefold()) and (len(own) >= 8 or shape.name == line["name"]
                                                                               or own.endswith(":")):
            return sa._tidy(plain[len(own):]), line
        if len(own) >= 8 and own.casefold() in plain.casefold():
            start = plain.casefold().index(own.casefold())
            return sa._tidy(plain[:start] + " " + plain[start + len(own):]), line
        if len(own) >= 8 and shape.name == line["name"] and SequenceMatcher(None, text, sa._norm(own)).ratio() > 0.75:
            return "", line
    return None, None


def _nearest(shape: Shape, boxes: list[dict]) -> Optional[dict]:
    x, y = shape.middle
    def distance(box: dict) -> float:
        bx, by, bw, bh = box["box"]
        dx = max(bx - x, 0, x - (bx + bw))
        dy = max(by - y, 0, y - (by + bh))
        return (dx * dx + dy * dy) ** 0.5
    best = min(boxes, key=distance, default=None)
    return best if best is not None and distance(best) <= 0.12 else None


def read_copy(data: bytes, layout: dict, numbers: Optional[set[int]] = None) -> Answers:
    """Every graded box's answer in one student's copy. Raises ``UnreadableSlides`` when it has none
    of the slides. ``numbers`` are the graded boxes (default: all)."""
    slides = sa.read_deck(data)
    boxes = [box for box in layout["boxes"] if numbers is None or box["number"] in numbers]
    out = Answers()
    by_slide: dict[int, list[dict]] = {}
    for box in boxes:
        by_slide.setdefault(box["slide"], []).append(box)
    for index, slide_boxes in sorted(by_slide.items()):
        own = layout["slides"][index]
        lines = own["lines"]
        theirs = _slide_for(index, [sa._norm(line["text"]) for line in lines], slides)
        if theirs is None:
            for box in slide_boxes:
                out.answers[box["number"]] = ""
                out.note(box["number"], NO_SLIDE)
            continue
        out.found += 1
        taken: set[int] = set()
        statics = {sa._norm(line["text"]) for line in lines}
        names = own.get("names") or []
        for spot in names:                                  # the Name box is never an answer, nor near one
            if (place := sa._pick(_shape(spot), theirs, taken, statics)) is not None:
                taken.add(place)
        typed: dict[int, str] = {}
        for box in slide_boxes:
            place = sa._pick(_shape(box), theirs, taken, statics)
            if place is None:
                typed[box["number"]] = ""
                continue
            taken.add(place)
            typed[box["number"]] = sa.typed(theirs[place].text, box.get("prompt") or "")[0]
        # Typing anywhere else on the slide: after a box's own line, or in a box the student added. Not on a slide
        # with a Name box, where that typing may be the student's name (decision 10).
        extra: dict[int, list[str]] = {}
        for at, shape in enumerate(theirs):
            if names or at in taken or shape.kind != "text" or not shape.text or _placeholder(shape.text):
                continue
            added, line = _left_over(shape, lines)
            if added == "":
                continue
            text = added if added is not None else sa._tidy(shape.text)
            target = None
            if line is not None:
                target = next((b for b in slide_boxes if b.get("label_name") == line["name"]
                               or sa._norm(b.get("label")) == sa._norm(line["text"])), None)
            target = target or _nearest(shape, slide_boxes)
            if target is not None and text:
                extra.setdefault(target["number"], []).append(text)
        pictures = sum(s.kind == "picture" for s in theirs)
        drawings = sum(s.kind == "drawing" for s in theirs)
        drew = pictures > int(own.get("pictures") or 0) or drawings > int(own.get("drawings") or 0)
        for box in slide_boxes:
            number = box["number"]
            answer, near = typed.get(number, ""), extra.get(number, [])
            if answer:
                if near:
                    out.note(number, MORE_TYPING)
            elif near:
                answer = sa._tidy(" ".join(near))
                out.note(number, OUTSIDE)
            else:
                out.note(number, PICTURE_ONLY if drew else NOTHING)
            out.answers[number] = answer
    if boxes and not out.found:
        raise UnreadableSlides("This file does not have these slides.")
    return out
