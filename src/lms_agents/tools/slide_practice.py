"""Student-facing math practice prompts shared by the slide previews and exports."""
from __future__ import annotations

import re
from dataclasses import dataclass
from textwrap import wrap

WORK_HEADING = "Show your work"
FINAL_ANSWER = "Final answer"
STEP_PLACEHOLDER = "Type here."
ANSWER_PLACEHOLDER = "Type your final answer."
MATH_DIRECTIONS = "Fill in each step. Put your result in the Final answer section."
SLIDE_W, SLIDE_H = 13.333, 7.5
MATH_LAYOUT_MARKER = 'data-math-work="2"'
MATH_DRIVE_SUFFIX = "-2"
MATH_STUDENT_LAYOUT_OFFSET = 4
QUESTION_BOTTOM = 3.18
FRACTION_QUESTION_BOTTOM = 2.62
WORK_TOP = 3.32
WORK_MARGIN = 0.6
RESPONSE_LEFT = 5.0
STEP_FIELDS = ((3.72, 0.63), (4.47, 1.02), (5.61, 0.63))
ANSWER_FIELD = (6.36, 0.62)
RESPONSE_WIDTH = SLIDE_W - RESPONSE_LEFT - WORK_MARGIN
LABEL_WIDTH = RESPONSE_LEFT - WORK_MARGIN - 0.18
FRACTION_WIDTH = 1.18

_MATH_STANDARD = re.compile(
    r"^CCSS\.MATH\b|^(?:K|\d{1,2})\.(?:CC|OA|NBT|NF|MD|G|RP|NS|EE|SP|F)\.|^(?:A|F|G|N|S)-[A-Z]+[.\d]",
    re.I,
)
_MATH_TOPIC = re.compile(
    r"\b(?:arithmetic|algebra|geometry|integers?|decimals?|place value|addition|subtraction|multiplication|division|"
    r"equivalent ratios?|linear equations?|coordinate planes?|percentages?|perimeter)\b",
    re.I,
)
_FRACTION = re.compile(r"\bfractions?\b|\bdenominators?\b|\d+\s*[/⁄]\s*\d+", re.I)
_ADD = re.compile(r"\b(?:add(?:ing|ition)?|sum|in all|altogether)\b|\d\s*\+\s*[-−]?\d", re.I)
_SUBTRACT = re.compile(r"\b(?:subtract(?:ing|ion)?|difference|how much is left)\b|\d\s*[-−–]\s*[-−]?\d", re.I)
_MULTIPLY = re.compile(r"\b(?:multipl(?:y|ying|ication)|product)\b|\d\s*[×*]\s*\d", re.I)
_DIVIDE = re.compile(r"\b(?:divid(?:e|ing)|division|quotient)\b|\d\s*÷\s*\d", re.I)
_DENOMINATOR = re.compile(r"\d+\s*[/⁄]\s*(\d+)")
_MARK_DISTANCE = re.compile(
    r"\b(?:how far apart|distance between)\b[^.?!]{0,32}\b(?:marks|tick marks|marked values)\b", re.I,
)
_MEASURE = re.compile(r"\b(?:area|perimeter|volume|circumference|length|distance|measurements?)\b", re.I)
_EQUATION = re.compile(r"\bsolve\b[^.?!]{0,45}\b(?:for\s+[a-z]\b|equations?)|\blinear equations?\b", re.I)
_COMPARE = re.compile(
    r"\b(?:compare|order|least to greatest|greater|smaller|larger|less than|fewer)\b"
    r"|\bwhich\b[^.?!]{0,40}\bmore\b",
    re.I,
)
_DATA = re.compile(r"\b(?:graph|chart|table|data)\b", re.I)
_OPERATION = re.compile(
    r"\b(?:add(?:ing|ition)?|subtract(?:ing|ion)?|multiply|multiplying|multiplication|divide|"
    r"dividing|division|sum|product|quotient|difference)\b|\d\s*[+×÷−]\s*\d", re.I,
)


@dataclass(frozen=True)
class ResponsePart:
    """Position of an editable input, operator or fraction bar in slide inches."""
    name: str
    x: float
    y: float
    width: float
    height: float
    symbol: str | None = None


@dataclass(frozen=True)
class WorkRow:
    label: str
    y: float
    height: float
    parts: tuple[ResponsePart, ...]


@dataclass(frozen=True)
class MathWork:
    question_bottom: float
    heading_top: float
    rows: tuple[WorkRow, ...]


def _fraction(x: float, y: float, name: str) -> tuple[ResponsePart, ...]:
    return (
        ResponsePart(name + "-numerator", x, y, FRACTION_WIDTH, 0.41),
        ResponsePart("", x, y + 0.455, FRACTION_WIDTH, 0.035, ""),
        ResponsePart(name + "-denominator", x, y + 0.535, FRACTION_WIDTH, 0.41),
    )


def _fraction_operations(question: str) -> list[str]:
    return [name for name, pattern in (
        ("Add", _ADD), ("Subtract", _SUBTRACT), ("Multiply", _MULTIPLY), ("Divide", _DIVIDE),
    ) if pattern.search(question)]


def math_work_layout(question: str, topic: str = "", *, grade: str = "", structured: bool = True) -> MathWork:
    from src.lms_agents.tools.answer_rules import forms_asked

    from src.lms_agents.tools.math_notation import plain_math
    question = plain_math(question)
    prompts = math_steps(question, topic, grade=grade)
    denominators = _DENOMINATOR.findall(question)
    operations = _fraction_operations(question)
    forms = forms_asked(question)
    fraction_task = (
        structured and len(denominators) == 2 and len(operations) == 1
        and not _COMPARE.search(question)
        and not re.search(r"\b\d+\s+\d+\s*[/⁄]\s*\d+", question)
        and not re.search(r"\b(?:decimal|percent|estimate|round|select|choices?)\w*\b", question, re.I)
    )
    if not fraction_task:
        steps = tuple(
            WorkRow(f"{n}. {prompt}", y, height, (ResponsePart(f"math-step{n}", RESPONSE_LEFT, y, RESPONSE_WIDTH, height),))
            for n, (prompt, (y, height)) in enumerate(zip(prompts, STEP_FIELDS), 1)
        )
        y, height = ANSWER_FIELD
        return MathWork(QUESTION_BOTTOM, WORK_TOP, steps + (
            WorkRow(FINAL_ANSWER, y, height, (ResponsePart("math-answer", RESPONSE_LEFT, y, RESPONSE_WIDTH, height),)),
        ))

    operation = operations[0]
    x = RESPONSE_LEFT
    y1, y2, y3, final_y = 3.2, 3.84, 4.91, 6.03
    if operation in ("Add", "Subtract"):
        same = denominators[0] == denominators[1]
        first = "Write the shared denominator." if same else "Find a common denominator."
        second = "Copy both fractions." if same else "Rewrite both fractions with that denominator."
        third = f"{operation} the numerators. Keep the denominator."
        op = "+" if operation == "Add" else "−"
        first_width = FRACTION_WIDTH
    else:
        first, second, third = (
            ("Write what you need to find.", "Write the fractions you are multiplying.",
             "Multiply the numerators and the denominators.")
            if operation == "Multiply" else
            ("Write the division expression.", "Rewrite as multiplication by the reciprocal.",
             "Multiply the numerators and the denominators.")
        )
        op = "×"
        first_width = RESPONSE_WIDTH

    whole = "math-answer-whole"
    if "mixed" in forms:
        final = (ResponsePart(whole, x, final_y + 0.26, FRACTION_WIDTH, 0.42),
                 *_fraction(x + 1.39, final_y, "math-answer"))
    else:
        final = (
            *_fraction(x, final_y, "math-answer"),
            ResponsePart("", x + 1.25, final_y + 0.26, 0.63, 0.42, "or"),
            ResponsePart(whole, x + 1.96, final_y + 0.26, FRACTION_WIDTH, 0.42),
            ResponsePart("", x + 3.2, final_y + 0.26, 2.3, 0.42, "whole number"),
        )
    return MathWork(FRACTION_QUESTION_BOTTOM, 2.77, (
        WorkRow(f"1. {first}", y1, 0.52, (ResponsePart("math-step1", x, y1, first_width, 0.52),)),
        WorkRow(f"2. {second}", y2, 0.945, (
            *_fraction(x, y2, "math-step2-left"),
            ResponsePart("", x + 1.23, y2 + 0.26, 0.54, 0.42, op),
            *_fraction(x + 1.82, y2, "math-step2-right"),
        )),
        WorkRow(f"3. {third}", y3, 0.945, (
            ResponsePart("math-step3", x, y3, RESPONSE_WIDTH - 1.88, 0.945),
            ResponsePart("", x + RESPONSE_WIDTH - 1.80, y3 + 0.26, 0.54, 0.42, "="),
            *_fraction(x + RESPONSE_WIDTH - FRACTION_WIDTH, y3, "math-step3-result"),
        )),
        WorkRow(FINAL_ANSWER, final_y, 0.945, final),
    ))


def uses_math_work(content: dict, work_order: dict) -> bool:
    """Prefer the course subject. Recognize math metadata on older unclassified material."""
    from src.lms_agents.tools.fraction_worksheet import uses_fraction_layout
    from src.lms_agents.tools.standards_match import standards_subject

    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    meta = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
    if (work_order.get("student_support") or meta.get("student_support") or content.get("student_support")) in ("questions_only", "reading", "tutorial"):
        return False  # Independent questions have an answer box instead of procedural hints.
    subject = standards_subject(work_order.get("subject") or meta.get("subject") or content.get("subject"))
    if subject == "Math":
        return True
    if subject in ("Science", "ELA", "Social Studies"):
        return False
    questions = [q for q in content.get("questions") or [] if isinstance(q, dict)]
    codes = [q.get("standard_code") for q in questions] + list(work_order.get("standards_ids") or [])
    topic = f'{work_order.get("topic") or ""} {content.get("title") or ""}'
    return (
        any(_MATH_STANDARD.search(str(code or "")) for code in codes)
        or bool(_MATH_TOPIC.search(topic))
        or uses_fraction_layout(content)
    )


def math_prompt_width(width: float, text: str, picture: bool) -> float:
    if not picture:
        return width
    # Short number-line questions need the horizontal space for readable ticks on a projector.
    if len(text) <= 65 and (_MARK_DISTANCE.search(text) or re.search(r"\bnumber[ -]line\b", text, re.I)):
        return width * 0.40
    return width * (0.67 if len(text) > 160 else 0.55)


def math_prompt_size(text: str, width: float, height: float) -> int:
    """Reserve room for wrapped and explicitly broken lines above the work boxes."""
    for size in (30, 26, 22, 19, 16, 14, 12):
        characters = max(1, int((width - 0.24) * 72 / (size * 0.56)))
        lines = sum(max(1, len(wrap(line, width=characters))) for line in text.split("\n"))
        if lines * size * 1.24 <= (height - 0.18) * 72:
            return size
    return 12


def math_steps(question: str, topic: str = "", *, grade: str = "") -> tuple[str, str, str]:
    """Give students things to fill in, without reading the stored answer."""
    from src.lms_agents.tools.pedagogy_director import _grade_to_band

    if grade and _grade_to_band(grade) == "k2":
        if _COMPARE.search(question):
            return ("Draw or write both amounts.", "Mark which is more, less, or the same.",
                    "Use your drawing or numbers to tell how you know.")
        if _MEASURE.search(question):
            return ("Mark what you need to measure.", "Show how you counted or measured.", "Write the unit you used.")
        return ("Draw or write what you know.", "Show the next step with pictures or numbers.",
                "Count again or use your picture to check.")

    if re.search(r"\b(?:which|what) two (?:numbers|values) are (?:marked|shown|labeled) on (?:the|this) number line\b",
                 question, re.I):
        return ("Find the value of one interval.", "Read the mark on the left.", "Read the mark on the right.")
    if _MARK_DISTANCE.search(question):
        return ("Check the scale.", "Show how you found the gap.", "Check the distance and its unit.")
    if _COMPARE.search(question):
        return ("Write the values you need to compare.", "Show how you compared them.",
                "Record what your comparison tells you.")
    if _FRACTION.search(question):
        operations = _fraction_operations(question)
        if operations in (["Add"], ["Subtract"]):
            denominators = _DENOMINATOR.findall(question)
            shared = len(denominators) > 1 and len(set(denominators)) == 1
            first = "Write the shared denominator." if shared else "Find a common denominator."
            second = "Write the numerators." if shared else "Rewrite each fraction with that denominator."
            return first, second, f"{operations[0]} the numerators. Keep the denominator."
        if operations == ["Multiply"]:
            return ("Write the fractions you need to multiply.", "Multiply the numerators and the denominators.",
                    "Show whether the product can be simplified.")
        if operations == ["Divide"]:
            return ("Write the division expression.", "Rewrite it as multiplication by the reciprocal.",
                    "Show the multiplication and simplify.")
    if _EQUATION.search(question):
        return ("Write the equation.", "Show what you do to both sides.", "Check by substituting your result.")
    if _MEASURE.search(question):
        return ("Label the measurements you know.", "Show the calculation or draw a model.",
                "Check what units your answer needs.")
    if _DATA.search(question):
        return ("Find and write the values you need.", "Show how you used those values.",
                "Check your work against the graph or table.")
    if _OPERATION.search(question):
        return ("Write the numbers and the operation.", "Show your calculation or draw a model.",
                "Check whether your result makes sense.")
    if _FRACTION.search(question) and (_ADD.search(topic) or _SUBTRACT.search(topic)):
        return ("Write the fractions from the problem.", "Show how you used the denominators.",
                "Check if you can simplify the result.")
    return ("Write what is given and what you need to find.", "Use an equation, drawing, or table.",
            "Use your work to check your result.")
