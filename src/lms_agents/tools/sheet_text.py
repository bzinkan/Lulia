"""Paper and Office presentation of secondary worksheet text. Stored questions stay editable."""
import re

from src.lms_agents.tools.grade_levels import grade_to_int


# Recognizable whole formulas in stored work. New chemistry uses explicit equation spans.
_FORMULAS = {"CO2": "CO₂", "H2O": "H₂O", "O2": "O₂", "C6H12O6": "C₆H₁₂O₆", "H2SO4": "H₂SO₄",
             "NH3": "NH₃", "Fe2O3": "Fe₂O₃", "Ca(OH)2": "Ca(OH)₂", "SO4^2-": "SO₄²⁻"}
_FORMULA = re.compile(r"(?<!\w)(\d*)(" + "|".join(map(re.escape, _FORMULAS)) + r")(?!\w|\^)")
_POWER = re.compile(r"(?<=[\w)])\^([23])(?!\w|\.\d)")
_TRIG = re.compile(r"\b(sine|cosine|tangent)(?=\s+(?:[A-Zθ]\b|\d+(?:\.\d+)?\s*°))")
_LETTER = re.compile(r"(?<!\S)([A-Z])[.)](?=\s+\S)")
_WRITING = re.compile(r"\b(?:prov(?:e|ing)|explain|justify|derive|describe (?:how|why|the changes)|show (?:your|the) (?:steps|work)|"
                      r"by substitution|using (?:substitution|the quadratic formula))\b", re.I)


def secondary(grade, *, minimum=6):
    number = grade_to_int(str(grade or "").lower().removeprefix("grade").strip())
    return number is not None and minimum <= number <= 12


def notation(text, grade=9):
    from src.lms_agents.tools.math_notation import MATH_SPAN
    if r"\(" in text:
        # Legacy word substitutions apply only outside explicitly authored expressions.
        parts, end = [], 0
        for span in MATH_SPAN.finditer(text):
            parts.extend((_legacy_notation(text[end:span.start()], grade), span[0]))
            end = span.end()
        return "".join(parts) + _legacy_notation(text[end:], grade)
    return _legacy_notation(text, grade)


def _legacy_notation(text, grade):
    text = _FORMULA.sub(lambda m: m[1] + _FORMULAS[m[2]], text)
    text = _POWER.sub(lambda m: "²" if m[1] == "2" else "³", text)
    if not secondary(grade, minimum=9):
        return text
    return _TRIG.sub(lambda m: {"sine": "sin", "cosine": "cos", "tangent": "tan"}[m[1]], text)


def _lettered(text):
    """(stem, lettered lines) when a question's words end in a complete, recognizable list of choices
    ("...? A. x B. y C. z"), else None."""
    marks = list(_LETTER.finditer(text))
    if len(marks) < 2 or [m[1] for m in marks] != list("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[:len(marks)]):
        return None
    prefix = text[:marks[0].start()].rstrip()
    first_on_line = not text[:marks[0].start()].rsplit("\n", 1)[-1].strip()
    separated_labels = all(re.search(r"\s{2,}$|\n\s*$", text[:m.start()]) for m in marks[1:])
    if not prefix or not (prefix.endswith(("?", ":")) or (first_on_line and separated_labels)
                          or re.search(r"\b(?:circle|select|choose|mark) one[.!]$", prefix, re.I)):
        return None
    return prefix, [text[m.start():marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip()
                    for i, m in enumerate(marks)]


def lettered_choices(text):
    """(stem, choices without their letters) for a question whose choices are written into its own words, which
    is where a sheet's writer puts them (it has no field for choices). None when the words hold no such list, or
    when something follows the last choice on a line of its own ("Explain your choice."): that is more than a
    pick, and a Google Form's choice question would lose it."""
    found = _lettered(str(text or "").strip())
    if not found:
        return None
    choices = [line[2:].strip() for line in found[1]]
    if not all(choices) or any("\n" in choice or "\r" in choice for choice in choices):
        return None
    return found[0], choices


def question_lines(text, options=(), *, form=False):
    """Keep authored newlines. Only unwrap a complete, recognizable choice sequence."""
    text = str(text or "").strip()
    if isinstance(options, (list, tuple)) and len(options) >= 2:
        # The historic writer folded structured choices beside a drawing using this exact separator.
        labels = [str(o).strip() for o in options]
        prefix, sep, suffix = text.rpartition(" Choose one: ")
        if sep and [item.strip() for item in suffix.split("|")] == labels:
            return prefix if form else prefix + "\nChoose one:\n" + "\n".join(labels)
    found = _lettered(text)
    if not found:
        return text
    prefix, lines = found
    if form and options:
        # Drop choices only if every word is already represented by the structured form field.
        values = [line[2:].strip() for line in lines]
        if list(options) in (values, lines):
            return prefix
    return prefix + "\n" + "\n".join(lines)


_PRINT_FIELDS = {"title", "instructions", "questions", "question_text", "text", "answer", "solution_work", "explanation",
                 "scaffolds", "worked_example", "worked_examples", "problem", "steps", "self_check_prompt",
                 "cer_frame", "question", "exemplar", "claim_starter", "evidence_starter", "reasoning_starter",
                 "deck", "teach", "bullets", "objective"}


def has_print_lines(value):
    if isinstance(value, dict):
        return any(has_print_lines(v) for k, v in value.items() if k in _PRINT_FIELDS)
    if isinstance(value, list):
        return any(has_print_lines(v) for v in value)
    return isinstance(value, str) and "\n" in value


def display_content(content, grade):
    """Normalize only printable wording; visual specifications, keys/codes and image data keep their types."""
    if not secondary(grade) or content.get("sources"):
        return content

    def words(value):
        if isinstance(value, str):
            return notation(value, grade)
        if isinstance(value, list):
            return [words(v) for v in value]
        if isinstance(value, dict):
            return {k: words(v) if k in _PRINT_FIELDS and k != "questions" else v for k, v in value.items()}
        return value

    from src.lms_agents.tools.math_figures import secondary_math_question
    shown = words(content)
    shown["questions"] = []
    for q in content.get("questions") or ():
        if isinstance(q, dict):
            q = dict(secondary_math_question(q))
            key = "question_text" if q.get("question_text") else "text"
            if q.get(key):
                q[key] = question_lines(q[key], q.get("options"))
            q = words(q)
        shown["questions"].append(q)
    return shown


def math_course(meta):
    return secondary(meta.get("grade")) and bool(re.search(
        r"\b(?:math\w*|algebra|geometry|calculus|trigonometry|statistics)\b", str(meta.get("subject") or ""), re.I))


def needs_written_work(q):
    stem = str(q.get("question_text") or "")
    if _WRITING.search(stem):
        return True
    visual = q.get("visual") or {}
    return bool(re.search(r"\bsolve\b", stem, re.I) and not
                (isinstance(visual, dict) and visual.get("type") == "coordinate_grid"))
