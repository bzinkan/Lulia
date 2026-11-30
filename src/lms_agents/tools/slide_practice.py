"""Student-facing math practice prompts shared by the slide previews and exports."""
from __future__ import annotations

import re
from textwrap import wrap

WORK_HEADING = "Show your work"
FINAL_ANSWER = "Final answer"
STEP_PLACEHOLDER = "Type here."
ANSWER_PLACEHOLDER = "Type your final answer."
MATH_DIRECTIONS = "Fill in each step. Type your final answer in the last box."
QUESTION_BOTTOM = 3.18
WORK_TOP = 3.32
WORK_MARGIN = 0.6
RESPONSE_LEFT = 5.0
STEP_FIELDS = ((3.72, 0.63), (4.47, 1.02), (5.61, 0.63))
ANSWER_FIELD = (6.36, 0.62)

_MATH_STANDARD = re.compile(
    r"^CCSS\.MATH\b|^(?:K|\d{1,2})\.(?:CC|OA|NBT|NF|MD|G|RP|NS|EE|SP|F)\.|^(?:A|F|G|N|S)-[A-Z]+[.\d]",
    re.I,
)
_MATH_TOPIC = re.compile(
    r"\b(?:arithmetic|algebra|geometry|integers?|place value|multiplication|division|"
    r"equivalent ratios?|linear equations?|coordinate planes?|percentages?|perimeter)\b",
    re.I,
)
_FRACTION = re.compile(r"\bfractions?\b|\bdenominators?\b|\d+\s*[/⁄]\s*\d+", re.I)
_ADD = re.compile(r"\b(?:add(?:ing|ition)?|sum|in all|altogether)\b|\d\s*\+\s*[-−]?\d", re.I)
_SUBTRACT = re.compile(r"\b(?:subtract(?:ing|ion)?|difference|how much is left)\b|\d\s*[-−–]\s*[-−]?\d", re.I)
_MULTIPLY = re.compile(r"\b(?:multipl(?:y|ying|ication)|product)\b|\d\s*[×*]\s*\d", re.I)
_DIVIDE = re.compile(r"\b(?:divid(?:e|ing)|division|quotient)\b|\d\s*÷\s*\d", re.I)
_DENOMINATOR = re.compile(r"\d+\s*[/⁄]\s*(\d+)")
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


def uses_math_work(content: dict, work_order: dict) -> bool:
    """Prefer the course subject. Recognize math metadata on older unclassified material."""
    from src.lms_agents.tools.fraction_worksheet import uses_fraction_layout
    from src.lms_agents.tools.standards_match import standards_subject

    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    meta = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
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

    if _COMPARE.search(question):
        return ("Write the values you need to compare.", "Show how you compared them.",
                "Record what your comparison tells you.")
    if _FRACTION.search(question):
        operations = [name for name, pattern in (
            ("Add", _ADD), ("Subtract", _SUBTRACT), ("Multiply", _MULTIPLY), ("Divide", _DIVIDE),
        ) if pattern.search(question)]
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
