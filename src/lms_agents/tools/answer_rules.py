"""What plain code can prove about a student's answer (Phase 53).

``score_answer`` compares one read answer with the key and decides only what it
can prove: numbers are exact fractions with no tolerance, the form a question
asks for is read from the question's own words, and a multiple-choice answer has
to be a real letter or the choice's own text. Anything else comes back with
``share`` None and goes to the judge (``answer_matcher.judge_answers``).

A right value in a form nobody asked for (key 1/2, student wrote 2/4) gets credit
and a flag, so the teacher decides (Brian, 2026-11-22). If the question asks for
the form, the other form gets no credit.

Working written beside an answer is read for its final answer only (``final_number``), so a child who
writes "2/8 + 3/8 = 5/8" is marked like one who writes "5/8". A question that asks for an answer and
something more (``second_ask``: an explanation, two ways) is never marked as one thing: code says whether
the value is there, the judge says whether the rest is, and each is half (Phase 134).

Every result carries a sentence for the TEACHER saying why. It is never shown to
a student. No database, no model, no student names.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from fractions import Fraction
from math import gcd
from typing import Any, Optional

from src.lms_agents.tools.math_notation import has_math, plain_fields, plain_math
from src.lms_agents.tools.quiz_key import ambiguous_selection, criteria_for, scoring_rules, selected_positions, teacher_scored

READ_SURE = 0.7                 # below this the reader is not sure what the page says

_VULGAR = {
    "½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5",
    "⅖": "2/5", "⅗": "3/5", "⅘": "4/5", "⅙": "1/6", "⅚": "5/6", "⅐": "1/7",
    "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8", "⅑": "1/9", "⅒": "1/10",
}
_PLAIN_MARKS = str.maketrans({"−": "-", "–": "-", "‐": "-", "‑": "-", "⁄": "/", "∕": "/"})

_BLANK_WORDS = {"blank", "no answer", "no response", "unanswered", "n/a", "left blank", "nothing written"}
_OPEN_KEYS = {"open response", "answers will vary", "answer will vary", "answers vary", "varies", "student answers vary"}
_SAME_WORD_GROUPS = ({"t", "true"}, {"f", "false"}, {"y", "yes"}, {"n", "no"})
_OPPOSITE_GROUPS = (({"t", "true"}, {"f", "false"}), ({"y", "yes"}, {"n", "no"}))
_SYMBOLS = {"<", ">", "=", "≤", "≥", "≠"}

_UNITS = {
    "in": ("in", "inch", "inches"), "ft": ("ft", "foot", "feet"), "yd": ("yd", "yard", "yards"),
    "mi": ("mi", "mile", "miles"),
    "mm": ("mm", "millimeter", "millimeters", "millimetre", "millimetres"),
    "cm": ("cm", "centimeter", "centimeters", "centimetre", "centimetres"),
    "m": ("m", "meter", "meters", "metre", "metres"),
    "km": ("km", "kilometer", "kilometers", "kilometre", "kilometres"),
    "oz": ("oz", "ounce", "ounces"), "lb": ("lb", "lbs", "pound", "pounds"), "ton": ("ton", "tons"),
    "mg": ("mg", "milligram", "milligrams"), "g": ("g", "gram", "grams"), "kg": ("kg", "kilogram", "kilograms"),
    "ml": ("ml", "milliliter", "milliliters", "millilitre", "millilitres"),
    "l": ("l", "liter", "liters", "litre", "litres"),
    "cup": ("cup", "cups"), "pt": ("pt", "pint", "pints"), "qt": ("qt", "quart", "quarts"),
    "gal": ("gal", "gallon", "gallons"),
    "sec": ("s", "sec", "secs", "second", "seconds"), "min": ("min", "mins", "minute", "minutes"),
    "hr": ("h", "hr", "hrs", "hour", "hours"), "day": ("day", "days"), "week": ("wk", "week", "weeks"),
    "month": ("month", "months"), "year": ("yr", "yrs", "year", "years"),
    "deg": ("°", "deg", "degree", "degrees"), "dollar": ("dollar", "dollars"),
    "cent": ("¢", "cent", "cents"), "unit": ("unit", "units"),
}
_UNIT_LOOKUP = {name: canon for canon, names in _UNITS.items() for name in names}

_DIGITS = r"\d{1,3}(?:,\d{3})+|\d+"
_MIXED_RE = re.compile(rf"([-+]?)\s*({_DIGITS})(?:\s+and\s+|\s+|-)(\d+)\s*/\s*(\d+)", re.I)
_FRACTION_RE = re.compile(rf"([-+]?)\s*({_DIGITS})\s*/\s*(\d+)")
_DECIMAL_RE = re.compile(rf"([-+]?)\s*({_DIGITS})?\.(\d+)")
_WHOLE_RE = re.compile(rf"([-+]?)\s*({_DIGITS})")
_LETTER_RE = re.compile(r"^\(?([A-Ha-h])\)?[.):]?$")
_LETTER_TEXT_RE = re.compile(r"^\(?([A-Ha-h])[.):]\s+(.+)$")
_CHOICE_MARK_RE = re.compile(r"(?:(?<=\s)|^|(?<=\())([A-H])[.)]\s+")

_ASKS = {
    "simplest": re.compile(r"simplest\s+(?:form|terms)|lowest\s+terms|\bsimplif(?:y|ied)\b"
                           r"|\breduced?\s+(?:the\s+|your\s+|this\s+)?(?:fraction|answer)|\breduced\s+form", re.I),
    "mixed": re.compile(r"\b(?:as|to|into|in)\s+(?:a\s+)?mixed\s+(?:number|numeral)"
                        r"|\bwrite\b[^.?!]*\bmixed\s+(?:number|numeral)", re.I),
    "improper": re.compile(r"\b(?:as|to|into)\s+(?:an\s+)?improper\s+fraction"
                           r"|\bwrite\b[^.?!]*\bimproper\s+fraction", re.I),
    "decimal": re.compile(r"\b(?:as|to|into|in)\s+(?:a\s+)?decimal\b|\bdecimal\s+form\b"
                          r"|\b(?:what|which)\s+decimal\b|\bwrite\b[^.?!]*\bdecimal\b", re.I),
    "percent": re.compile(r"\b(?:as|to|into)\s+(?:a\s+)?percent(?:age)?\b|\bpercent\s+form\b"
                          r"|\b(?:what|which)\s+percent\b", re.I),
    "fraction": re.compile(r"\b(?:as|to|into)\s+(?:a\s+)?fraction\b|\bfraction\s+form\b"
                           r"|\b(?:what|which)\s+fraction\b|\bwrite\b[^.?!]*\bfraction\b", re.I),
}
_FORM_WORDS = {"simplest": "simplest form", "mixed": "a mixed number", "improper": "an improper fraction",
               "decimal": "a decimal", "percent": "a percent", "fraction": "a fraction"}


# ---------------------------------------------------------------------------
# Reading text
# ---------------------------------------------------------------------------
def tidy(value: Any) -> str:
    """The answer as one clean line: plain minus and slash, no trailing punctuation."""
    if value is None:
        return ""
    text = str(value)
    for mark, plain in _VULGAR.items():
        text = text.replace(mark, f" {plain}")
    return " ".join(text.translate(_PLAIN_MARKS).split()).rstrip(" .,;:!?")


def _norm(text: Any) -> str:
    """Compare prose loosely, preserving decimal points and mathematical grouping."""
    value = re.sub("[\"'`“”‘’]", "", str(text or "").lower())
    punctuation = r"[,;:!?]" if re.search(r"[\d+*/^_=±×÷<>≤≥−-]", value) else r"[,;:!?()\[\]]"
    value = " ".join(re.sub(punctuation, " ", value).split()).rstrip(" .")
    return re.sub(r"^(?:the|a|an)\s+", "", value)


def key_numbers(key_text: Any) -> list[tuple[str, "Number"]]:
    """The numbers a key gives as its answer, each with its own text: "8/12 of the book" is 8/12, and
    "8/12 or 2/3" or "8/12 = 2/3" is both (Phase 136). A teacher fixing a key types it however it comes."""
    whole = parse_number(key_text)
    if whole is not None:
        return [(tidy(key_text), whole)]
    out = []
    # Commas and semicolons can separate *required* values, such as every
    # root of an equation. A single member cannot stand for the whole list.
    for part in re.split(r"\s+or\s+|\s*=\s*", tidy(key_text)):
        part = part.strip()
        number = parse_number(part)
        if number is None:
            lead, rest = _leading_number(part)
            if lead is not None and re.fullmatch(r"(?:\s+[A-Za-z'’]+){1,5}", rest or ""):
                number = lead
        if number is None:
            return []                        # one part is not a number: the key is a sentence, not a list of values
        out.append((part, number))
    return out


def has_key(answer: Any) -> bool:
    """True when the key states an answer ("(open response)" is not one)."""
    norm = _norm(answer)
    return (bool(norm) and norm not in _OPEN_KEYS) or str(answer).strip() in {".", ",", ";", ":", "?", "!", "'", '"'}


def _answer_text(value: Any) -> str:
    """A stored answer as text: shelf keys can hold a list or a dict of pairs."""
    if value is None:
        return ""
    if isinstance(value, dict):
        return ", ".join(f"{k}: {v}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return ", ".join(_answer_text(v) for v in value)
    return str(value).strip()


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Number:
    value: Fraction
    form: str                   # whole, decimal, fraction, mixed or percent
    unit: str = ""              # canonical unit, "" when none
    top: int = 0                # as written, for fractions and mixed numbers
    bottom: int = 1
    whole: int = 0
    places: int = 0             # digits after the point, for decimals


def canon_unit(text: str) -> Optional[str]:
    """``cm2`` for "square centimeters", None for anything that is not a known unit."""
    unit = text.lower().replace("²", "2").replace("³", "3").strip(" .")
    power = ""
    square = re.match(r"(?:sq\.?|square)\s+(.+)", unit)
    cubic = re.match(r"(?:cu\.?|cubic)\s+(.+)", unit)
    if square:
        power, unit = "2", square.group(1)
    elif cubic:
        power, unit = "3", cubic.group(1)
    elif len(unit) > 1 and unit[-1] in "23":
        power, unit = unit[-1], unit[:-1].strip()
    base = _UNIT_LOOKUP.get(unit)
    return f"{base}{power}" if base else None


def _int(digits: str) -> int:
    return int(digits.replace(",", ""))


def _leading_number(text: str) -> tuple[Optional[Number], str]:
    match = _MIXED_RE.match(text)
    if match:
        sign, whole, top, bottom = match.groups()
        if int(bottom) == 0:
            return None, ""
        value = _int(whole) + Fraction(int(top), int(bottom))
        return (Number(-value if sign == "-" else value, "mixed", top=int(top), bottom=int(bottom), whole=_int(whole)),
                text[match.end():])
    match = _FRACTION_RE.match(text)
    if match:
        sign, top, bottom = match.groups()
        if int(bottom) == 0:
            return None, ""
        value = Fraction(_int(top), int(bottom))
        return Number(-value if sign == "-" else value, "fraction", top=_int(top), bottom=int(bottom)), text[match.end():]
    match = _DECIMAL_RE.match(text)
    if match:
        sign, whole, part = match.groups()
        value = Fraction(f"{_int(whole) if whole else 0}.{part}")
        return Number(-value if sign == "-" else value, "decimal", places=len(part)), text[match.end():]
    match = _WHOLE_RE.match(text)
    if match:
        sign, whole = match.groups()
        value = Fraction(_int(whole))
        return Number(-value if sign == "-" else value, "whole"), text[match.end():]
    return None, ""


def parse_number(value: Any) -> Optional[Number]:
    """One number with an optional known unit, or None for anything else."""
    text = re.sub(r"^[a-z]\s*=\s*", "", tidy(value), flags=re.I)
    if not text:
        return None
    money = text.startswith("$")
    if money:
        text = text[1:].lstrip()
    number, rest = _leading_number(text)
    if number is None:
        return None
    rest = rest.strip()
    if money:
        return replace(number, unit="dollar") if not rest else None
    if rest.lower() in ("%", "percent"):
        return replace(number, value=number.value / 100, form="percent")
    if not rest:
        return number
    unit = canon_unit(rest)
    return replace(number, unit=unit) if unit else None


def _lowest(number: Number) -> bool:
    return gcd(abs(number.top), number.bottom) == 1


def _meets(number: Number, form: str) -> bool:
    if form == "simplest":
        if number.form == "fraction":
            return number.bottom != 1 and _lowest(number)
        if number.form == "mixed":
            return number.top < number.bottom and _lowest(number)
        return number.form == "whole"
    if form == "mixed":
        return number.form == "whole" or (number.form == "mixed" and number.top < number.bottom)
    if form == "improper":
        return number.form == "fraction" and abs(number.top) >= number.bottom
    if form == "decimal":
        return number.form in ("decimal", "whole")
    if form == "percent":
        return number.form == "percent"
    if form == "fraction":
        return number.form in ("fraction", "mixed")
    return True


def forms_asked(question_text: str, key: Optional[Number] = None) -> list[str]:
    """The forms the question asks for. A form its own key does not have is a word
    in the problem, not a request ("write the decimal 0.5 as a fraction")."""
    asked = [form for form, pattern in _ASKS.items() if pattern.search(question_text or "")]
    return [form for form in asked if key is None or _meets(key, form)]


def _required_forms(question: dict, key: Number, rules: dict) -> list[str]:
    forms = forms_asked(question.get("question_text"), key)
    if required := rules.get("required_form"):
        if required not in forms:
            forms.append(required)
    return forms


def _literal(text: Any, rules: dict) -> str:
    """Keep the distinctions the child is asked to demonstrate, including a final punctuation mark."""
    value = " ".join(str(text).split()).translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'}))
    if not rules["case_sensitive"]:
        value = value.casefold()
    return value if rules["punctuation_sensitive"] else value.rstrip(" .,;:!?")


def accepted_alternatives(question: dict, answer: str, values: list) -> list:
    """An alternative cannot undo an answer-format requirement, in a grade or on a Form."""
    if not values:
        return []
    rules = scoring_rules(question)
    strict = rules["case_sensitive"] or rules["punctuation_sensitive"]
    key = parse_number(plain_math(answer))
    forms = _required_forms(question, key, rules) if key else []
    kept = []
    for value in values:
        text = _answer_text(value)
        if not text or (strict and _norm(text) == _norm(answer) and _literal(text, rules) != _literal(answer, rules)):
            continue
        if key and (forms or rules["require_units"]):
            other = parse_number(plain_math(text))
            # An uploaded key may explicitly accept a fraction in words. Keep that spelling for
            # "what fraction ...?", without relaxing a notation or units requirement.
            if (forms == ["fraction"] and not rules.get("required_form") and not rules["require_units"]
                    and re.fullmatch(r"[a-z]+(?:[ -][a-z]+)*[ -](?:half|halves|(?:quarter|third|fourth|fifth|"
                                     r"sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|hundredth|thousandth)s?)",
                                     text, re.I)):
                kept.append(value)
                continue
            if not other or any(not _meets(other, form) for form in forms):
                continue
            if rules["require_units"] and (not other.unit or other.unit != key.unit):
                continue
        kept.append(value)
    return kept


def _written_alike(a: Number, b: Number) -> bool:
    plain = ("whole", "decimal")
    if a.form in plain and b.form in plain:
        return True
    if a.form != b.form:
        return False
    if a.form == "fraction":
        return (a.top, a.bottom) == (b.top, b.bottom)
    if a.form == "mixed":
        return (a.whole, a.top, a.bottom) == (b.whole, b.top, b.bottom)
    return True


def _rounds_to(exact: Number, shown: Number) -> bool:
    """A fraction and a decimal of at least two places that it rounds to (1/3, 0.33)."""
    if shown.form != "decimal" or shown.places < 2 or exact.form not in ("fraction", "mixed"):
        return False
    scale = 10 ** shown.places
    scaled = exact.value * scale
    floor = scaled.numerator // scaled.denominator
    nearest = floor + (1 if scaled - floor >= Fraction(1, 2) else 0)
    return Fraction(nearest, scale) == shown.value


def _squeeze(text: str) -> str:
    return re.sub(r"\s+", "", tidy(text))


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
def _decided(share: float, reason: str, review: bool = False) -> dict:
    return {"share": share, "decided_by": "rules", "reason": reason, "needs_review": review}


def _undecided(review: bool = False, note: str = "") -> dict:
    return {"share": None, "decided_by": None, "reason": note, "needs_review": review}


# ---------------------------------------------------------------------------
# The answer inside the working
# ---------------------------------------------------------------------------
_CHUNK_RE = re.compile(r"\s*;\s*|,\s+|[.!?]\s+|\s+or\s+|\s*\bso\b\s*", re.I)
_SAYS_RE = re.compile(r"\b(?:answer(?:\s+is)?|is|are|equals|get|got|left|read)\s*:?\s*(?=[-+]?[\d.])", re.I)
_WORKING_RE = re.compile(r"\d\s*[-+*x×÷]\s*\d|\d\s*/\s*\d+\s*[-+*x×÷]", re.I)


def _number_then_words(text: str) -> Optional[Number]:
    """A number, alone or with words after it ("5/8 because the bottom stays")."""
    whole = parse_number(text)
    if whole is not None:
        return whole
    number, rest = _leading_number(tidy(text))
    if number is None or not re.match(r"\s+[A-Za-z(]", rest) or _WORKING_RE.match(text):
        return None
    return number


def answers_in(value: Any) -> tuple[list[Number], bool]:
    """The answers a child's line states, in order, and whether an equation in it was left open.
    Working is not an answer: "3/8 + 2/8 = 5/8" states 5/8, and "3/8 + 2/8" states nothing."""
    found: list[Number] = []
    unfinished = False
    for chunk in _CHUNK_RE.split(tidy(value)):
        chunk = (chunk or "").strip().rstrip(" .!?")  # keep the point in a leading decimal
        if not chunk:
            continue
        if "=" in chunk and not re.match(r"^[a-z]\s*=\s*\S+$", chunk, re.I):
            number = _number_then_words(chunk.split("=")[-1].strip())
            if number is None:
                unfinished = True
            else:
                found.append(number)
            continue
        number = parse_number(chunk)
        if number is None and not _WORKING_RE.search(chunk):
            said = list(_SAYS_RE.finditer(chunk))
            number = _number_then_words(chunk[said[-1].end():]) if said else None
            if number is None and not said and re.match(r"^[-+]?[\d./]+\s+of\b", chunk, re.I):
                number = _number_then_words(chunk)
        if number is not None:
            found.append(number)
    return found, unfinished


def _written(text: str) -> set[tuple]:
    """The fractions and other numbers in a line, as they are written."""
    return {(int(top), int(bottom)) for top, bottom in re.findall(r"(\d+)\s*/\s*(\d+)", tidy(text))}         | {(int(n), 1) for n in re.findall(r"(?<![\d./])\d+(?![\d./]|\s*/)", tidy(text))}


def _about_this(question_text: str, read: str) -> bool:
    """False when there is working and not one number in it is the question's: it belongs to another question.
    Working in whole numbers is about the question when they are its fractions' tops or bottoms ("2 + 3 = 5")."""
    asked, used = _written(question_text), _written(read.rsplit("=", 1)[0])
    if not asked or not _WORKING_RE.search(read):
        return True
    if any(bottom != 1 for _, bottom in used):
        return bool(asked & used)
    parts = {(n, 1) for pair in asked for n in pair if n != 1 or pair == (1, 1)}
    return bool((asked | parts) & used)


def final_number(value: Any, key: Number) -> Optional[Number]:
    """The one number an answer comes to, or None when it states none, or more than one. A whole number on
    the way to a fraction ("7 - 4 = 3; 3/10") is working."""
    found, unfinished = answers_in(value)
    if not found or unfinished:
        return None
    last = found[-1]
    rest = [n for n in found[:-1] if not (n.form == "whole" and last.form != "whole" and key.form != "whole")]
    return last if all(n.value == last.value for n in rest) else None


# ---------------------------------------------------------------------------
# A question that asks for an answer and something more
# ---------------------------------------------------------------------------
_WAYS_RE = re.compile(r"\b(?:two|three|2|3|another|a\s+second|a\s+different|more\s+than\s+one)\s+(?:different\s+|other\s+)?"
                      r"(?:ways?|methods?|strateg(?:y|ies))\b", re.I)
_EXPLAIN_RE = re.compile(r"\b(?:explain|justify|describe|defend|prove)\b|\bhow\s+(?:do|did|can|could)\s+you\s+know\b"
                         r"|\bgive\s+(?:a|one|your)\s+reason|\btell\s+(?:how|why)\b|\bshow\s+(?:how|why|that)\b"
                         r"|(?:^|[.?!;,]\s*|\band\s+)why\b", re.I)
_CLAUSE_RE = re.compile(r"\.\s+|;|,\s|:\s|\s+-\s+|\bbecause\b|\bsince\b", re.I)
_YES_NO = {"yes", "no", "true", "false"}


def _leading_value(key_text: str) -> Any:
    """What a key states before it goes on: a number, a choice letter, or yes / no. None when it is a sentence."""
    first = _CLAUSE_RE.split(tidy(key_text))[0].strip()
    number = parse_number(first)
    if number is not None:
        return number
    if _LETTER_RE.match(first):
        return _LETTER_RE.match(first).group(1).upper()
    return _norm(first) if _norm(first) in _YES_NO else None


def second_ask(question_text: str, key_text: str) -> Optional[str]:
    """``explain`` or ``ways`` when the question wants that as well as an answer; None when it wants one thing
    (a "why" question whose key is a sentence wants one thing)."""
    if _leading_value(key_text) is None:
        return None
    if _WAYS_RE.search(question_text or ""):
        return "ways"
    return "explain" if _EXPLAIN_RE.search(question_text or "") else None


def _value_there(read: str, key_text: str, alternatives: list[str]) -> Optional[bool]:
    """Whether the answer states the key's value. None when code cannot tell."""
    want = _leading_value(key_text)
    if isinstance(want, Number):
        wants = [want, *(n for n in (parse_number(a) for a in alternatives) if n is not None)]
        found, unfinished = answers_in(read)
        if not found:
            return None if unfinished or re.search(r"\d", read) else False
        right = [any(n.value == w.value for w in wants) for n in found]
        if right[-1]:                        # the last thing written is what the child came to
            return True
        return False if not any(right) else None
    if want in _YES_NO:
        first = re.match(r"[a-z]+", _norm(read))
        word = first.group(0) if first else ""
        return True if word == want else False if word in _YES_NO else None
    picked = _letter_of(read) or (re.match(r"^\(?([A-Ha-h])[.):;,]", read) or [None, None])[1]
    return None if not picked else picked.upper() == want


def _bare(read: str) -> bool:
    """Only a value is there ("1/4", "3/12 = 1/4", "B"): nothing is explained and no way is shown."""
    if _LETTER_RE.match(read) or _norm(read) in _YES_NO:
        return True
    parts = [p.strip() for p in re.split(r"=|;|,\s", read) if p.strip()]
    return bool(parts) and all(parse_number(p) is not None for p in parts)


MORE = {"explain": "an explanation", "ways": "more than one way"}


def _two_things(question_text: str, key_text: str, alternatives: list[str], read: str, ask: str) -> dict:
    value = _value_there(read, key_text, alternatives)
    if _bare(read) and value is not None:
        want = _CLAUSE_RE.split(tidy(key_text))[0].strip()
        said = f'Read "{read}". The answer is {"right" if value else f"not the key, {want}"}'
        return _decided(0.5 if value else 0.0, f"{said}, and {MORE[ask]} was asked for but is not there.", True)
    return {**_undecided(), "asks": ask, "value": value}


# ---------------------------------------------------------------------------
# Comparing
# ---------------------------------------------------------------------------
def _compare_units(question_text: str, key_text: str, read: str, key: Number, got: Number,
                   rules: dict) -> Optional[dict]:
    """Credit for a right number with its unit in question, or None when the units agree."""
    if key.unit and got.unit and key.unit != got.unit:
        return _undecided(True, "Check the unit against the key.")
    if key.unit and not got.unit:
        if rules["require_units"]:
            return _decided(0.0, f'Read "{read}". The number is right, but the question asks for the unit ({key_text}).')
        if key.unit == "dollar":
            return None
        return _decided(1.0, f'Read "{read}". The number matches {key_text}, but the unit is missing. Credit given.', True)
    if got.unit and not key.unit:
        named = {_UNIT_LOOKUP[w] for w in re.findall("[a-z°]+", (question_text or "").lower())
                 if w in _UNIT_LOOKUP and len(w) > 2}
        base = got.unit.rstrip("23")
        if named and base not in named:
            return _decided(1.0, f'Read "{read}". The number matches the key, but the question uses a different unit. '
                                 "Credit given.", True)
    return None


def _compare_numbers(question: dict, key_text: str, read: str, key: Number, got: Number) -> dict:
    question_text = str(question.get("question_text") or "")
    rules = scoring_rules(question)
    if got.value == key.value:
        for form in _required_forms(question, key, rules):
            if not _meets(got, form):
                return _decided(0.0, f'Read "{read}". It equals {key_text}, but the question asks for {_FORM_WORDS[form]}.')
        by_unit = _compare_units(question_text, key_text, read, key, got, rules)
        if by_unit:
            return by_unit
        if not _written_alike(key, got):
            return _decided(1.0, f'Read "{read}". It equals the key, {key_text}, but is written differently. Credit given.',
                            True)
        return _decided(1.0, f'Read "{read}", which equals the key.')

    # The same number with or without its percent sign.
    if key.form == "percent" and got.form in ("whole", "decimal") and got.value == key.value * 100:
        return _decided(1.0, f'Read "{read}". It matches {key_text} but has no percent sign. Credit given.', True)
    if got.form == "percent" and key.form in ("whole", "decimal") and got.value * 100 == key.value:
        if "percent" in forms_asked(question_text):
            return _decided(1.0, f'Read "{read}", which equals the key.')
        return _decided(1.0, f'Read "{read}". It matches {key_text} but adds a percent sign. Credit given.', True)

    # A mixed number written close together reads as a fraction ("1 1/2" as "11/2").
    if {key.form, got.form} == {"mixed", "fraction"} and _squeeze(key_text) == _squeeze(read):
        return _decided(1.0, f'Read "{read}", which could be {key_text} written close together. Check the page.', True)
    if _rounds_to(got, key) or _rounds_to(key, got):
        return _decided(1.0, f'Read "{read}". It rounds to the key, {key_text}. Credit given.', True)
    if key.unit and got.unit and key.unit != got.unit:
        return _undecided(True, "The number and unit differ from the key.")
    return _decided(0.0, f'Read "{read}". The key is {key_text}.')


def _choices(question: dict, *, format_text=tidy) -> dict[str, str]:
    """``{"A": "text", ...}`` from lettered choices in the question, else its options."""
    text = str(question.get("question_text") or "")
    marks, want = [], "A"
    for mark in _CHOICE_MARK_RE.finditer(text):
        if mark.group(1) == want:
            marks.append(mark)
            want = chr(ord(want) + 1)
    if len(marks) >= 2:
        return {m.group(1): format_text(text[m.end():(marks[i + 1].start() if i + 1 < len(marks) else len(text))])
                for i, m in enumerate(marks)}
    visual = question.get("visual") if isinstance(question.get("visual"), dict) else {}
    out: dict[str, str] = {}
    for index, option in enumerate(question.get("options") or visual.get("options") or []):
        label = option if isinstance(option, str) else (option or {}).get("label") or (option or {}).get("text") \
            if isinstance(option, (str, dict)) else None
        if label and index < 8:
            out[chr(65 + index)] = format_text(re.sub(r"^\(?[A-H][.)]\s+", "", str(label)))
    return out


def _letter_of(read: str) -> Optional[str]:
    match = _LETTER_RE.match(read) or _LETTER_TEXT_RE.match(read)
    return match.group(1).upper() if match else None


def _compare_choice(question: dict, key_text: str, read: str) -> Optional[dict]:
    choices = _choices(question)
    picked = _letter_of(read)
    key_match = _LETTER_RE.match(key_text)
    if key_match:
        key_letter = key_match.group(1).upper()
        if picked:
            if picked == key_letter:
                return _decided(1.0, f'Chose {picked}, which matches the key.')
            return _decided(0.0, f"Chose {picked}. The key is {key_letter}.")
        for letter, text in choices.items():
            if text and _norm(read) == _norm(text):
                if letter == key_letter:
                    return _decided(1.0, f'Read "{read}", which is choice {letter}, the key.')
                return _decided(0.0, f'Read "{read}", which is choice {letter}. The key is {key_letter}.')
        return None
    if choices:
        key_letter = next((l for l, t in choices.items() if t and _norm(t) == _norm(key_text)), None)
        if key_letter:
            if picked and picked in choices:
                if picked == key_letter:
                    return _decided(1.0, f"Chose {picked}, which is the key: {key_text}.")
                return _decided(0.0, f"Chose {picked}. The key is {key_letter}: {key_text}.")
            for letter, text in choices.items():
                if letter != key_letter and text and _norm(read) == _norm(text):
                    return _decided(0.0, f'Read "{read}", which is choice {letter}. The key is {key_text}.')
    return None


def _literal_mark(question: dict, key_text: str, response: Any, alternatives: list, rules: dict) -> dict:
    """Compare before tidy or _norm erase the very distinction being tested."""
    def literal(value):
        return _literal(value, rules)

    choices = _choices(question, format_text=literal)
    if choices:
        def choice(value):
            letter = _letter_of(str(value).strip())
            if letter in choices:
                return choices[letter]
            return literal(value)
        actual, expected = choice(response), choice(key_text)
    else:
        actual, expected = literal(response), literal(key_text)
    if actual == expected or any(actual == literal(a) for a in alternatives):
        return _decided(1.0, "The response matches the required wording.")
    feature = " and ".join(label for label, field in (("capitalization", "case_sensitive"),
                                                      ("punctuation", "punctuation_sensitive")) if rules[field])
    if _norm(actual) == _norm(expected) or actual in choices.values() and expected in choices.values():
        return _decided(0.0, f"The response differs from the key. Check {feature}.", True)
    return _undecided(True, f"Check {feature} before approving this mark.")


def _decide(question: dict, key_item: dict, key_text: str, read: str) -> dict:
    if not has_key(key_text):
        return _undecided(True, "This question has no key answer.")
    question_text = str(question.get("question_text") or "")
    # tidy() already normalizes the response's dash, minus and fraction slash.
    # Apply the same substitutions to the key before comparing mixed words and math.
    key_text = key_text.translate(_PLAIN_MARKS)
    if (_norm(read) == _norm(key_text) and not (second_ask(question_text, key_text) and _bare(read))
            and not (read != key_text and parse_number(key_text) and parse_number(read))):
        return _decided(1.0, f'Read "{read}", which matches the key.')
    alternatives = [_answer_text(a) for a in accepted_alternatives(question, key_text,
                                                                  key_item.get("acceptable_alternatives") or [])]
    ask = second_ask(question_text, key_text)
    if ask:
        return _two_things(question_text, key_text, alternatives, read, ask)
    if any(_norm(read) == _norm(a.translate(_PLAIN_MARKS)) and not (read != a and parse_number(a) and parse_number(read))
           for a in alternatives):
        return _decided(1.0, f'Read "{read}", an answer the key also accepts.')

    got_word, key_word = _norm(read), _norm(key_text)
    if any(got_word in group and key_word in group for group in _SAME_WORD_GROUPS):
        return _decided(1.0, f'Read "{read}", which matches the key, {key_text}.')
    if any((got_word in a and key_word in b) or (got_word in b and key_word in a) for a, b in _OPPOSITE_GROUPS):
        return _decided(0.0, f'Read "{read}". The key is {key_text}.')
    if read in _SYMBOLS and key_text.strip() in _SYMBOLS:
        return _decided(0.0, f'Read "{read}". The key is {key_text.strip()}.')

    choice = _compare_choice(question, key_text, read)
    if choice:
        return choice
    letter = _leading_value(key_text)
    picked = (re.match(r"^\(?([A-Ha-h])\)?\s*[.):;,]\s+\S", read) or [None, None])[1]
    if isinstance(letter, str) and len(letter) == 1 and picked and len(_choices(question)) >= 2:
        if picked.upper() == letter:                 # the choice is the answer: working beside it does not lower it
            return _decided(1.0, f'Read "{read}". Chose {letter}, the key.')
        return _decided(0.0, f'Read "{read}". Chose {picked.upper()}; the key is {letter}.')

    stated = key_numbers(key_text)                 # "8/12 or 2/3": the second is an answer the key accepts too
    key_number = stated[0][1] if stated else None
    alternatives.extend(accepted_alternatives(question, stated[0][0], [text for text, _ in stated[1:]]) if stated else [])
    got = parse_number(read)
    if got is not None:
        for alternative in alternatives:
            other = parse_number(alternative)
            if other is not None and other.value == got.value and other.unit == got.unit and _written_alike(other, got):
                return _decided(1.0, f'Read "{read}", an answer the key also accepts.')
    if got is not None and key_number is not None:
        return _compare_numbers(question, key_text, read, key_number, got)
    if got is None and _about_this(question_text, read):       # working with an answer in it: only a right one is settled here
        right = []
        for wanted, text in [(key_number, key_text), *((parse_number(a), a) for a in alternatives)]:
            last = final_number(read, wanted) if wanted is not None else None
            if last is not None:
                right += [r for r in [_compare_numbers(question, text, read, wanted, last)] if r["share"] == 1.0]
        if right:
            best = min(right, key=lambda r: r["needs_review"])
            return {**best, "reason": f"{best['reason']} The final answer in the working was marked."}
    return _undecided()


def _math_spelling(text) -> str:
    # Retain every operator (including !), letter case and significant spaces between words.
    words = " ".join(plain_math(str(text)).translate(_PLAIN_MARKS).split())
    return re.sub(r"\s*([+*/^_=()!<>±×÷−-])\s*", r"\1", words)


def _score_symbolic(question: dict, key_item: dict, response) -> dict:
    # A different expression could be equivalent. Only an exact spelling can earn credit here.
    read = _math_spelling(response)
    choices = _choices(question, format_text=_math_spelling)
    picked = _LETTER_RE.fullmatch(read)
    given = choices.get(picked[1].upper(), read) if picked else read
    expected = [key_item["correct_answer"], *key_item.get("acceptable_alternatives", [])]
    if any(given == _math_spelling(answer) for answer in expected):
        return _decided(1.0, f'Read "{read}", which matches the key.')
    return _undecided(note="Check the expression against the key.")


def score_answer(question: dict, key_item: dict, response: Any, confidence: Optional[float] = None) -> dict:
    """``{"share", "decided_by", "reason", "needs_review"}`` for one answer.

    ``share`` is 0 to 1, or None when plain code cannot prove it and the judge
    must look. ``confidence`` is the reader's (None for a typed answer, which has
    no reading to doubt). A blank, a skipped question or an unclear read is
    flagged, never a silent zero.
    """
    if key_item.get("analytic_rubric"):
        # This score waits for the teacher's criterion selections, including an apparently blank response.
        return {"share": 0.0, "decided_by": "none", "needs_review": True, "reason": "Score the writing rubric."}
    if ambiguous_selection(question or {}, response):
        return {"share": 0.0, "decided_by": "none", "needs_review": True,
                "reason": "The response could refer to two choices. Check the original response and enter the mark."}
    if key_item.get("review_criteria"):
        return {"share": 0.0, "decided_by": "none", "needs_review": True,
                "reason": "The key changed. Review the scoring criteria and enter the mark."}
    question = question or {}
    if teacher_scored(question):
        return {"share": 0.0, "decided_by": "none", "needs_review": True,
                "reason": "Check the demonstration or work and enter the mark."}
    rules = scoring_rules(question)
    read = tidy(response)
    if rules["punctuation_sensitive"] and response is not None:
        read = str(response).strip()
    if not read or _norm(read) in _BLANK_WORDS:
        return _decided(0.0, "Lulia found no answer here. Check the page in case it is written lightly.", True)
    key_text = _answer_text(key_item.get("correct_answer"))
    whole = re.sub(r"(?<=[\d%])\s*[-+=*×÷]+$", "", read)     # "3/10 +": a sign with nothing after it
    if question.get("criteria"):
        criteria = criteria_for(question)
        if not criteria or sum(c["points"] for c in criteria) != key_item.get("points"):
            return {"share": 0.0, "decided_by": "none", "needs_review": True,
                    "reason": "Check the scoring criteria and enter the mark."}
        result = {**_undecided(), "asks": "criteria", "criteria": criteria}
    elif key_item.get("symbolic_answer"):
        result = _score_symbolic(question or {}, key_item, response)
    elif (question.get("question_type") in ("multiple_choice", "multi_select") and
          (right := selected_positions(question, key_text)) is not None and
          (picked := selected_positions(question, response)) is not None):
        if picked == right:
            result = _decided(1.0, "The selection matches the key.")
        elif picked & right:
            result = _decided(0.0, "Only part of the selection matches. Check for partial credit.", True)
        else:
            result = _decided(0.0, "The selection does not match the key.")
    elif question.get("question_type") == "multi_select":
        result = _undecided(True, "Check the full selection against the key.")
    elif (rules["case_sensitive"] or rules["punctuation_sensitive"]) and has_key(key_text):
        alternatives = accepted_alternatives(question, key_text, key_item.get("acceptable_alternatives") or [])
        result = _literal_mark(question, key_text, response, alternatives, rules)
    elif (key := parse_number(key_text)) and ((rules["require_units"] and not key.unit)
                                             or not _meets(key, rules.get("required_form", ""))):
        result = _undecided(True, "The key does not show the requested form or unit. Check the answer.")
    else:
        result = _decide(question or {}, key_item or {}, key_text, whole)
    if whole != read and result["share"] is not None:
        result = {**result, "needs_review": True, "reason": f"{result['reason']} The page has more after it: \"{read}\"."}
    if confidence is not None and confidence < READ_SURE:
        note = "Lulia was not sure it read this correctly."
        result = {**result, "needs_review": True, "reason": f"{result['reason']} {note}".strip()}
    return result


# ---------------------------------------------------------------------------
# One key, whatever shape it was stored in
# ---------------------------------------------------------------------------
def _question_number(value: Any) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def rubric_applies(rubric, number) -> bool:
    """Stored sheets may use a numeric string for their question number."""
    target = _question_number(rubric.get("question_number")) if isinstance(rubric, dict) else None
    return target is not None and target == _question_number(number)


def _points(value: Any) -> float:
    try:
        points = float(value)
    except (TypeError, ValueError):
        return 1.0
    return points if points > 0 else 1.0


# A number, a fraction or a mixed number, with an optional "x =" before it and an optional unit after.
_PLAIN_NUMBER_KEY = re.compile(
    r"(?:[A-Za-z]\s*=\s*)?[+−-]?\$?(?:\d+\s+(?=\d+/))?(?:\d+(?:\.\d+)?|\.\d+)(?:/[+−-]?\d+)?"
    r"(?:\s*(?:%|°[CF]?|[A-Za-z][A-Za-z ]*))?")


def grading_key(assignment: dict, *, source: bool = False) -> list[dict]:
    """One entry per question, the same way for every kind of sheet.

    A generated sheet keeps a rubric (``{"answer_key": [{question_number,
    correct_answer, ...}]}``), a shelf copy a plain list (``[{n, answer, points}]``
    joined on ``n``, because its stored content renumbers around art-only items),
    and an accommodation copy only the answers on its questions. A teacher's fix to
    a wrong answer (``key_corrections``) wins over all of them. Returns
    ``[{question_number, question, correct_answer, acceptable_alternatives, points,
    scoring_notes}]`` in question order. Editors and rich exports request the original math with source=True.
    """
    questions = assignment.get("questions")
    if not isinstance(questions, list) or not questions:
        content = assignment.get("content_json")
        questions = content.get("questions") if isinstance(content, dict) else None
    questions = [q for q in (questions or []) if isinstance(q, dict)]

    stored = assignment.get("answer_key")
    entries = stored.get("answer_key") if isinstance(stored, dict) else stored
    rubric: dict[int, dict] = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        number = _question_number(entry.get("question_number", entry.get("n")))
        if number is not None:
            rubric.setdefault(number, entry)

    content = assignment.get("content_json") or {}
    analytic = content.get("analytic_rubric") if isinstance(content, dict) else None
    corrections = assignment.get("key_corrections")
    corrections = corrections if isinstance(corrections, dict) else {}
    out: list[dict] = []
    for index, question in enumerate(questions, start=1):
        number = _question_number(question.get("question_number"))
        number = index if number is None else number
        entry = rubric.get(number, {})
        answer = entry.get("correct_answer", entry.get("answer"))
        if not has_key(_answer_text(answer)):
            answer = question.get("answer", answer)
        corrected = str(number) in corrections
        review = corrected and bool(question.get("criteria"))
        if corrected:
            answer = corrections[str(number)]
            # The old key's model answer, criteria and notes cannot justify credit after a correction.
            from src.lms_agents.tools.quiz_key import ANSWER_DETAILS
            question = {k: v for k, v in question.items() if k not in ANSWER_DETAILS}
            question["answer"] = answer
        alternatives = None if corrected else entry.get("acceptable_alternatives")
        item = {
            "question_number": number,
            "question": question,
            "correct_answer": _answer_text(answer),
            "acceptable_alternatives": accepted_alternatives(question, _answer_text(answer), alternatives)
            if isinstance(alternatives, list) else [],
            "points": _points(entry.get("points", question.get("points"))),
            "scoring_notes": "" if corrected else str(entry.get("scoring_notes") or ""),
            **({"review_criteria": True} if review else {}),
        }
        if not source:
            symbolic = has_math(item["correct_answer"]) or any(has_math(str(a)) for a in item["acceptable_alternatives"])
            item = plain_fields(item)
            # A key whose math only wrote a number ("x = \(\frac{3}{4}\)", "\(2\frac{1}{2}\) cups") is marked
            # by the number rules as the same key typed plainly is. Anything else is an expression the
            # number parser would misread (it strips sentence punctuation, and "5!" is not 5).
            if symbolic and not _PLAIN_NUMBER_KEY.fullmatch(item["correct_answer"]):
                item["symbolic_answer"] = True
        out.append(item)
        if rubric_applies(analytic, number):
            out[-1].update(analytic_rubric=analytic, points=analytic["total_points"])
    return out


def key_is_usable(items: list[dict]) -> bool:
    """False when no question has an answer to grade against."""
    return any(has_key(item.get("correct_answer")) for item in items)
