"""What a student typed on their copy of the student slides (Phase 126). No model.

A turned-in copy is compared with the slides the class was given (``student_slides``):
the same file after the same trip through Google, so whatever Google does to a file it
does to both. A question is found by its "Question 3" label, never by its place in the
deck, because students add, copy and move slides. Its answer is what is left in the
answer box once the box's own words are gone; typing the student put somewhere else on
the slide is found too, and is always left for the teacher to check.

The cover slide, where the student types a name, is never read (decision 10).
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

from src.lms_agents.tools import slide_practice as practice

ANSWER_PROMPT = "Type your answer here."
ANSWER, STEP = "answer", "step"

NOTHING = "Nothing is typed in the answer box."
NOTHING_FINAL = "Nothing is typed in the final answer box."
STEPS_ONLY = "Nothing is typed in the final answer box, but the steps above it have typing."
PICTURE_ONLY = "Nothing is typed in the answer box, but there is a picture or drawing on this slide."
OUTSIDE = "Typed outside the answer box, so check that this is the answer."
MORE_TYPING = "There is more typing on this slide, outside the answer box."
NO_SLIDE = "This question's slide is not in the student's copy."
TWO_SLIDES = "The student's copy has this slide more than once."
PROMPT_LEFT = "Some of the box's own words may still be in this answer."
FRACTION_PARTIAL = "The final fraction is missing its numerator or denominator."
TWO_FINAL_ANSWERS = "The fraction and whole-number boxes both contain a final answer."

MAX_ANSWER = 2000
_LABEL = re.compile(r"^question(?:\s+(\S+))?$")


class UnreadableSlides(ValueError):
    """The file is not a copy of these student slides."""


def _norm(text: Optional[str]) -> str:
    return " ".join(str(text or "").replace("\x0b", " ").split()).casefold().strip()


_PROMPTS = {
    _norm(ANSWER_PROMPT).rstrip("."): ANSWER,
    _norm(practice.ANSWER_PLACEHOLDER).rstrip("."): ANSWER,
    _norm(practice.STEP_PLACEHOLDER).rstrip("."): STEP,
}


@dataclass
class Shape:
    name: str
    text: str
    x: float                # every measure is a share of the slide, so a resized deck still lines up
    y: float
    w: float
    h: float
    kind: str               # "text", "picture" or "drawing"

    @property
    def middle(self) -> tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2


@dataclass
class Response:
    boxes: tuple[Shape, ...]
    symbol: str = ""


@dataclass
class Question:
    number: int
    label: str
    prompt: str                                  # the question's own words
    answer: Response
    steps: list[Response]
    static: list[Shape]
    pictures: int
    drawings: int
    from_file: bool = True                       # False: built here, so its drawings are not known


@dataclass
class Answers:
    answers: dict[int, str] = field(default_factory=dict)
    work: dict[int, list[str]] = field(default_factory=dict)
    notes: dict[int, list[str]] = field(default_factory=dict)
    found: int = 0                               # question slides that are in the copy

    def note(self, number: int, text: str) -> None:
        if text not in self.notes.setdefault(number, []):
            self.notes[number].append(text)


# ---------------------------------------------------------------------------
# A deck as plain shapes
# ---------------------------------------------------------------------------
def _shape_text(shape) -> str:
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        return shape.text_frame.text.replace("\x0b", "\n").strip()
    return ""


# A table is read cell by cell, because teachers make answer boxes out of table cells (Phase 155): a cell is
# its own shape, named after its table and its place in it, so a student's copy of the cell is found by name.
_CELL = re.compile(r"^(.*) \[r(\d+)c(\d+)\]$")


def cell_place(name: str) -> Optional[tuple[str, int, int]]:
    """(the table's name, row, column) for a table cell, None for any other shape."""
    match = _CELL.match(name or "")
    return (match.group(1), int(match.group(2)), int(match.group(3))) if match else None


def _edges(sizes: list[int], start: float, whole: float) -> list[float]:
    """Where each row or column starts, and where the last one ends. Rows grow to fit their words, so when
    the table is taller than its rows say, the extra is shared out among them."""
    total = sum(sizes)
    if total <= 0:                                       # no sizes given: equal shares of the table
        sizes = [whole / max(len(sizes), 1)] * len(sizes)
        total = sum(sizes)
    stretch = whole / total if total and whole > total else 1.0
    out, at = [start], start
    for size in sizes:
        at += size * stretch
        out.append(at)
    return out


def _table_cells(shape, left: float, top: float, wide: float, tall: float, width: int, height: int,
                 scale=(1.0, 1.0)) -> list[Shape]:
    table = shape.table
    xs = _edges([(column.width or 0) * scale[0] for column in table.columns], left, wide)
    ys = _edges([(row.height or 0) * scale[1] for row in table.rows], top, tall)
    out: list[Shape] = []
    for r, row in enumerate(table.rows):
        for c, cell in enumerate(row.cells):
            if cell.is_spanned:                          # covered by a merged cell, which is read once
                continue
            down = r + (cell.span_height if cell.is_merge_origin else 1)
            across = c + (cell.span_width if cell.is_merge_origin else 1)
            down, across = min(down, len(ys) - 1), min(across, len(xs) - 1)
            text = cell.text_frame.text.replace("\x0b", "\n").strip()
            out.append(Shape(f"{shape.name or 'Table'} [r{r}c{c}]", text, xs[c] / width, ys[r] / height,
                             (xs[across] - xs[c]) / width, (ys[down] - ys[r]) / height, "text"))
    return out


def _flatten(shapes, width: int, height: int, scale=(1.0, 1.0), offset=(0.0, 0.0)) -> list[Shape]:
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    out: list[Shape] = []
    for shape in shapes:
        try:
            kind = shape.shape_type
        except (NotImplementedError, AttributeError):     # a shape python-pptx has no name for
            kind = None
        left, top = (shape.left or 0) * scale[0] + offset[0], (shape.top or 0) * scale[1] + offset[1]
        wide, tall = (shape.width or 0) * scale[0], (shape.height or 0) * scale[1]
        if kind == MSO_SHAPE_TYPE.GROUP:
            inner_scale, inner_offset = scale, offset
            xfrm = getattr(shape._element.grpSpPr, "xfrm", None)
            if xfrm is not None and xfrm.chExt is not None and xfrm.chOff is not None and xfrm.chExt.cx and xfrm.chExt.cy:
                inner_scale = (wide / xfrm.chExt.cx, tall / xfrm.chExt.cy)
                inner_offset = (left - xfrm.chOff.x * inner_scale[0], top - xfrm.chOff.y * inner_scale[1])
            out += _flatten(shape.shapes, width, height, inner_scale, inner_offset)
            continue
        if getattr(shape, "has_table", False) and shape.has_table:
            out += _table_cells(shape, left, top, wide, tall, width, height, scale)
            continue
        text = _shape_text(shape)
        if kind in (MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.LINKED_PICTURE):
            what = "picture"
            # A question containing a typeset equation keeps its readable prompt on the picture.
            if shape.name == "Typeset mathematics":
                text = shape._element.nvPicPr.cNvPr.get("descr", "")
        elif text or kind == MSO_SHAPE_TYPE.TEXT_BOX or (getattr(shape, "has_text_frame", False) and kind != MSO_SHAPE_TYPE.FREEFORM):
            what = "text"
        else:
            what = "drawing"
        out.append(Shape(shape.name or "", text, left / width, top / height, wide / width, tall / height, what))
    return out


def read_deck(data: bytes) -> list[list[Shape]]:
    """Every slide of a PowerPoint file as a list of shapes."""
    from pptx import Presentation

    try:
        prs = Presentation(io.BytesIO(data))
        width, height = prs.slide_width or 1, prs.slide_height or 1
        return [_flatten(slide.shapes, width, height) for slide in prs.slides]
    except Exception as exc:  # noqa: BLE001 - whatever was turned in, it is not a file Lulia can read
        raise UnreadableSlides("Lulia could not open this file as slides.") from exc


def _label_of(slide: list[Shape]) -> Optional[str]:
    """The question a slide is labelled with: "3", "" for a bare "Question", or None."""
    for shape in slide:
        if shape.kind == "text" and (match := _LABEL.match(_norm(shape.text))):
            return match.group(1) or ""
    return None


def _prompt_kind(text: str) -> Optional[str]:
    return _PROMPTS.get(_norm(text).rstrip("."))


# ---------------------------------------------------------------------------
# The slides the class was given
# ---------------------------------------------------------------------------
def question_numbers(row: dict) -> list[int]:
    """The number each question slide is graded under, in slide order (``grading_key`` numbering)."""
    from src.lms_agents.tools.assignment_docx import sheet_parts

    shown = [q for group in sheet_parts(row, "student")["groups"] for q in group["questions"]]
    out = []
    for index, question in enumerate(shown, start=1):
        try:
            out.append(int(str(question.get("number")).strip()))
        except (TypeError, ValueError):
            out.append(index)
    return out


def _responses_from_layout(slide: list[Shape], question: str) -> list[Response]:
    """Find the original input boxes by layout if Drive replaced their shape names."""
    for layout in (practice.math_work_layout(question), practice.math_work_layout(question, structured=False)):
        picked: set[int] = set()
        responses = []
        for row in layout.rows:
            inputs = []
            for part in row.parts:
                if part.symbol is not None:
                    continue
                expected = Shape(part.name, "", part.x / practice.SLIDE_W, part.y / practice.SLIDE_H,
                                 part.width / practice.SLIDE_W, part.height / practice.SLIDE_H, "text")
                found = _pick(expected, slide, picked, set())
                if found is None or slide[found].text:
                    break
                picked.add(found)
                inputs.append(slide[found])
            if len(inputs) != sum(p.symbol is None for p in row.parts):
                break
            responses.append(Response(tuple(inputs), next((p.symbol for p in row.parts if p.symbol), "")))
        if len(responses) == len(layout.rows):
            return responses
    return []


def template_questions(data: bytes, numbers: list[int], *, from_file: bool = True) -> list[Question]:
    """The question slides of the file the class was given. Empty when it is not that file."""
    slides = [(slide, label) for slide in read_deck(data) if (label := _label_of(slide)) is not None]
    if len(slides) != len(numbers):
        return []
    questions = []
    for (slide, label), number in zip(slides, numbers):
        boxes = [(shape, _prompt_kind(shape.text)) for shape in slide if shape.kind == "text"]
        legacy_answer = next((shape for shape, kind in boxes if kind == ANSWER), None)
        static = [shape for shape, kind in boxes if kind is None and shape.text]
        prompts = static + [shape for shape in slide if shape.kind == "picture" and shape.text]
        prompt = max((shape.text for shape in prompts if not _LABEL.match(_norm(shape.text))
                      and shape.y < practice.FRACTION_QUESTION_BOTTOM / practice.SLIDE_H),
                     key=len, default="")
        if legacy_answer is not None:
            answer = Response((legacy_answer,))
            steps = [Response((shape,)) for shape, kind in boxes if kind == STEP]
        else:
            if not any(_norm(shape.text) == _norm(practice.FINAL_ANSWER) for shape in static):
                return []
            responses = _responses_from_layout(slide, prompt)
            if not responses:
                return []
            *steps, answer = responses
        questions.append(Question(
            number, label, prompt, answer, steps, static,
            sum(shape.kind == "picture" for shape in slide), sum(shape.kind == "drawing" for shape in slide), from_file,
        ))
    return questions


def questions_for(row: dict, given: Optional[bytes], *, legacy_math: str | None = None) -> list[Question]:
    """What to look for on each slide: from the file the class was given when there is one,
    else from the same slides built again here."""
    numbers = question_numbers(row)
    if given:
        try:
            if questions := template_questions(given, numbers):
                return questions
        except UnreadableSlides:
            pass
    from src.lms_agents.tools.student_slides import build_student_slides_bytes

    built, _ = build_student_slides_bytes(row, pictures=False, legacy_math=legacy_math)
    return template_questions(built, numbers, from_file=False)


# ---------------------------------------------------------------------------
# One student's copy
# ---------------------------------------------------------------------------
def _overlap(a: Shape, b: Shape) -> float:
    """How much two shapes cover each other, 0 to 1."""
    wide = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    tall = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    if wide <= 0 or tall <= 0:
        return 0.0
    shared = wide * tall
    whole = a.w * a.h + b.w * b.h - shared
    return shared / whole if whole > 0 else 0.0


def _inside(shape: Shape, box: Shape) -> bool:
    """A shape sitting on a box: its middle is in it, with a little room around the edge."""
    x, y = shape.middle
    return (box.x - 0.02 <= x <= box.x + box.w + 0.02) and (box.y - 0.03 <= y <= box.y + box.h + 0.03)


def _pick(box: Shape, shapes: list[Shape], taken: set[int], own: set[str]) -> Optional[int]:
    """The student's copy of one of our boxes: the same name, else the same place. Never one of
    the slide's own lines (``own``), whatever it was moved onto."""
    open_ones = [i for i, shape in enumerate(shapes)
                 if i not in taken and shape.kind == "text" and not (shape.text and _norm(shape.text) in own)]
    named = [i for i in open_ones if box.name and shapes[i].name == box.name]
    if len(named) == 1 and (_overlap(box, shapes[named[0]]) > 0.1 or _prompt_kind(shapes[named[0]].text)):
        return named[0]
    if place := cell_place(box.name):
        # A table cell is the same cell wherever its rows grew to, whatever was typed in it: its name, else its
        # row and column when only one table on the slide has that cell.
        cells = [i for i, shape in enumerate(shapes) if shape.kind == "text" and (other := cell_place(shape.name))
                 and other[1:] == place[1:]]
        mine = [i for i in cells if shapes[i].name == box.name]
        if len(mine) == 1 and mine[0] not in taken:
            return mine[0]
        if not mine and len(cells) == 1 and cells[0] not in taken:
            return cells[0]
    best = max(open_ones, key=lambda i: _overlap(box, shapes[i]), default=None)
    return best if best is not None and _overlap(box, shapes[best]) >= 0.45 else None


def typed(text: str, prompt: str) -> tuple[str, bool]:
    """(what the student typed in a box, whether some of the box's own words may still be in it)."""
    if not prompt:
        return _tidy(text), False
    if _norm(text).rstrip(".") == _norm(prompt).rstrip("."):
        return "", False
    words = prompt.rstrip(".").split()
    whole = re.compile(r"\s+".join(re.escape(word) for word in words) + r"\.?", re.I)
    cleaned, removed = whole.subn(" ", text, count=1)
    if removed:
        return _tidy(cleaned), False
    for count in range(len(words) - 1, 1, -1):          # "Type your answer 45": part of the prompt is still there
        for pattern in (r"^\s*" + r"\s+".join(map(re.escape, words[:count])) + r"\b",
                        r"\b" + r"\s+".join(map(re.escape, words[-count:])) + r"\.?\s*$"):
            cleaned, removed = re.subn(pattern, " ", text, count=1, flags=re.I)
            if removed:
                return _tidy(cleaned), True
    return _tidy(text), False


def _tidy(text: str) -> str:
    return " ".join(text.replace("\x0b", " ").split())[:MAX_ANSWER]


def _extra(shape: Shape, static: list[Shape]) -> Optional[str]:
    """What a student added to one of the slide's own lines, "" for an untouched one, None when it is theirs."""
    text = _norm(shape.text)
    for line in static:
        own = _norm(line.text)
        if text == own:
            return ""
    for line in sorted(static, key=lambda s: -len(s.text)):
        own = _norm(line.text)
        if len(own) >= 8 and own in text:
            start = text.index(own)
            # The student's own letters, not the folded ones, when the line kept its spacing.
            plain = " ".join(shape.text.replace("\x0b", " ").split())
            if len(plain) == len(text):
                return _tidy(plain[:start] + " " + plain[start + len(own):])
            return _tidy(text.replace(own, " ", 1))
        if len(own) >= 8 and shape.name == line.name and SequenceMatcher(None, text, own).ratio() > 0.75:
            return ""                                    # one of our lines with a slip typed into it
    return None


def _slide_for(question: Question, slides: list[list[Shape]]) -> tuple[Optional[list[Shape]], bool]:
    """(the student's slide for a question, whether the copy has it more than once)."""
    labelled = [slide for slide in slides if _label_of(slide) == question.label]
    if not question.label and len(labelled) > 1:         # bare "Question" labels: tell them apart by their words
        labelled = [s for s in labelled if any(_norm(question.prompt) in _norm(shape.text) for shape in s)]
    if not labelled and len(_norm(question.prompt)) >= 8:
        labelled = [s for s in slides if any(_norm(question.prompt) in _norm(shape.text) for shape in s)]
    if not labelled:
        return None, False
    if len(labelled) == 1:
        return labelled[0], False
    best = max(labelled, key=lambda s: len(_read_slide(question, s, Answers())))
    return best, True


def _fraction_text(top: str, bottom: str) -> str:
    if not top and not bottom:
        return ""
    if "/" in top and not bottom:
        return top
    return f"{top}/{bottom}"


def _read_slide(question: Question, slide: list[Shape], out: Answers) -> str:
    """The answer on one slide. What the teacher should know about it goes in ``out``."""
    number = question.number
    taken: set[int] = set()
    own = {_norm(line.text) for line in question.static}

    def read_fields(response: Response) -> tuple[list[str], bool]:
        values = []
        prompt_left = False
        for box in response.boxes:
            found = _pick(box, slide, taken, own)
            if found is None:
                values.append("")
            else:
                taken.add(found)
                value, left = typed(slide[found].text, box.text)
                values.append(value)
                prompt_left |= left
        return values, prompt_left

    answer_values, prompt_left = read_fields(question.answer)
    partial = ""
    if len(answer_values) == 1:
        answer = answer_values[0]
    else:
        if question.answer.symbol == "or":
            top, bottom, integer = answer_values
        else:
            integer, top, bottom = answer_values
        fraction = _fraction_text(top, bottom)
        answer = _tidy(" ".join(value for value in (integer, fraction) if value))
        if question.answer.symbol == "or" and integer and fraction:
            partial, answer = _tidy(f"{fraction} or {integer}"), ""
            out.note(number, TWO_FINAL_ANSWERS)
        elif fraction and not (top and (bottom or "/" in top)):
            partial, answer = answer, ""
            out.note(number, FRACTION_PARTIAL)

    work = []
    for response in question.steps:
        values, _ = read_fields(response)
        if len(values) == 4:
            left = _fraction_text(*values[:2])
            right = _fraction_text(*values[2:])
            work.append(f"{left} {response.symbol} {right}" if left and right else left or right)
        elif len(values) == 3:
            result = _fraction_text(*values[1:])
            work.append(f"{values[0]} = {result}" if values[0] and result else values[0] or result)
        else:
            work.extend(values)
    if partial:
        work.append(f"Final answer: {partial}")

    loose: list[tuple[Shape, str]] = []
    for index, shape in enumerate(slide):
        if index in taken or shape.kind != "text" or not shape.text or _prompt_kind(shape.text):
            continue
        extra = _extra(shape, question.static)
        if extra is None:
            extra = _tidy(shape.text)
        if extra:
            loose.append((shape, extra))
    # Beside numbered steps only typing on the final answer's box can be the answer.
    near = [text for shape, text in loose if not question.steps or any(_inside(shape, box) for box in question.answer.boxes)]

    if answer:
        if prompt_left:
            out.note(number, PROMPT_LEFT)
        if near:
            out.note(number, MORE_TYPING)
    elif near and not partial:
        answer = _tidy(" ".join(near))
        out.note(number, OUTSIDE)
    elif not partial:
        pictures = sum(shape.kind == "picture" for shape in slide)
        drawings = sum(shape.kind == "drawing" for shape in slide)
        drew = question.from_file and (pictures > question.pictures or drawings > question.drawings)
        if any(work) or (question.steps and loose):
            out.note(number, STEPS_ONLY)
        elif drew:
            out.note(number, PICTURE_ONLY)
        else:
            out.note(number, NOTHING_FINAL if question.steps else NOTHING)
    if question.steps:
        placed = [text for shape, text in loose if text not in near]
        shown = [w for w in work if w] + placed
        if shown:
            out.work[number] = shown[:6]
    return answer


def read_answers(data: bytes, questions: list[Question]) -> Answers:
    """Every answer in one student's copy. Raises ``UnreadableSlides`` when it has none of the slides."""
    slides = read_deck(data)
    out = Answers()
    for question in questions:
        slide, twice = _slide_for(question, slides)
        if slide is None:
            out.answers[question.number] = ""
            out.note(question.number, NO_SLIDE)
            continue
        out.found += 1
        out.answers[question.number] = _read_slide(question, slide, out)
        if twice:
            out.note(question.number, TWO_SLIDES)
    if questions and not out.found:
        raise UnreadableSlides("This file does not have these question slides.")
    return out
