r"""A small, offline LaTeX vocabulary for explicitly marked \( … \) in authored text.

One parse supplies the native MathML for paper and pictures and the linear wording
for plain-text consumers. Unmarked prose (including prices) is never interpreted.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from html import escape

MATH_SPAN = re.compile(r"\\\(((?:(?!\\[()])[\s\S]){1,1024})\\\)")
_NAME = re.compile(r"[A-Za-z]+")
_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")
_SYMBOLS = {
    "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "div": "÷", "le": "≤", "leq": "≤",
    "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "approx": "≈", "infty": "∞",
    "to": "→", "rightarrow": "→", "leftrightarrow": "↔", "degree": "°",
}
_GREEK = dict(zip("alpha beta gamma delta theta lambda mu pi rho sigma phi omega Delta Omega".split(),
                  "αβγδθλμπρσφωΔΩ"))
_FUNCTIONS = {"log", "ln", "sin", "cos", "tan", "sec", "csc", "cot"}
_SUPER = dict(zip("0123456789+−-()", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁽⁾"))
_SUB = dict(zip("0123456789+−-()", "₀₁₂₃₄₅₆₇₈₉₊₋₋₍₎"))
_MAX_DEPTH = 20


@dataclass(frozen=True)
class _Part:
    html: str
    plain: str
    fraction: bool = False
    grouped: bool = False


def _leaf(tag: str, value: str) -> _Part:
    return _Part(f"<{tag}>{escape(value)}</{tag}>", value)


def plain_fields(value):
    """Copy JSON fields into a consumer's linear-text view without changing the source."""
    if isinstance(value, str):
        return plain_math(value)
    if isinstance(value, dict):
        return {key: plain_fields(child) for key, child in value.items()}
    if isinstance(value, list):
        return [plain_fields(child) for child in value]
    return value


def _factor(text: str) -> str:
    return text if re.fullmatch(r"[A-Za-zα-ωΑ-Ω]|[0-9]+(?:\.[0-9]+)?", text) else f"({text})"


def _script_text(value: str, upper: bool) -> str:
    table = _SUPER if upper else _SUB
    if all(char in table for char in value):
        return "".join(table[char] for char in value)
    return ("^" if upper else "_") + "(" + value + ")"


def _scripts(base: _Part, lower: _Part | None, upper: _Part | None) -> _Part:
    if not (lower or upper):
        return base
    tag = "msubsup" if lower and upper else "msub" if lower else "msup"
    plain = f"({base.plain})" if base.fraction or base.grouped else base.plain
    if lower:
        plain += _script_text(lower.plain, False)
    if upper:
        plain += _script_text(upper.plain, True)
    return _Part(f"<{tag}>{base.html}{lower.html if lower else ''}{upper.html if upper else ''}</{tag}>", plain)


def _row(parts: list[_Part]) -> _Part:
    if not parts:
        raise ValueError("empty group")
    if len(parts) == 1:
        return parts[0]
    words = []
    for i, part in enumerate(parts):
        word = part.plain
        if part.fraction:
            before = parts[i - 1].plain[-1:] if i else ""
            after = parts[i + 1].plain[:1] if i + 1 < len(parts) else ""
            if before.isalnum() or before in (")", "/", "÷") or after.isalnum() or after == "(":
                word = f"({word})"
        words.append(word)
    return _Part("<mrow>" + "".join(p.html for p in parts) + "</mrow>", "".join(words))


_CHEM_TOKEN = re.compile(r"[A-Z][a-z]?|[0-9]+|\^(?:\{[0-9]*[+-]\}|[0-9]*[+-])|<=>|->|[()+-]|\s+")


def _chem(source: str) -> _Part:
    """Chemical element counts, coefficients, groups, reaction arrows and explicit charges."""
    parts = []
    previous = ""
    counted_base = None
    count = None
    group_starts = []
    at = 0
    while at < len(source):
        token = _CHEM_TOKEN.match(source, at)
        if not token:
            raise ValueError("unsupported chemistry")
        value = token[0]
        at = token.end()
        if value in ("+", "-") and previous in ("element", "group", "count"):
            following = source[at:].lstrip()
            if not following or following.startswith(("+", "->", "<=>")):
                formula = source[:token.start()].split()[-1]
                if previous == "count" and re.fullmatch(r"\d*[A-Z][a-z]?\d+", formula):
                    raise ValueError("use an explicit charge after a single-element count")
                value = "^" + value
        if value.isdigit() and previous in ("element", "group"):
            counted_base, count = parts[-1], _leaf("mn", value)
            parts[-1] = _scripts(counted_base, count, None)
            previous = "count"
        elif value.startswith("^") and previous in ("element", "group", "count"):
            charge = value[1:].strip("{}").replace("-", "−")
            base = counted_base if previous == "count" else parts[-1]
            parts[-1] = _scripts(base, count if previous == "count" else None, _leaf("mtext", charge))
            previous = "charge"
        elif value[0].isupper():
            parts.append(_leaf("mtext", value))
            previous = "element"
        elif value.isdigit():
            parts.append(_leaf("mn", value))
            previous = "coefficient"
        elif value == "(":
            if len(group_starts) >= _MAX_DEPTH:
                raise ValueError("nesting")
            group_starts.append(len(parts))
            parts.append(_leaf("mo", value))
            previous = "operator"
        elif value == ")":
            if not group_starts:
                raise ValueError("unbalanced chemical group")
            start = group_starts.pop()
            parts.append(_leaf("mo", value))
            parts[start:] = [_row(parts[start:])]
            previous = "group"
        elif value in ("->", "<=>", "+"):
            parts.append(_leaf("mo", {"->": "→", "<=>": "⇌"}.get(value, value)))
            previous = "operator"
        elif value.isspace():
            parts.append(_Part('<mspace width="0.2em"/>', " "))
            previous = "space"
        else:
            raise ValueError("misplaced chemical charge")
    if group_starts:
        raise ValueError("unbalanced chemical group")
    return _row(parts)


class _Parser:
    def __init__(self, source: str):
        self.source = source
        self.at = 0

    def peek(self) -> str:
        while self.at < len(self.source) and self.source[self.at].isspace():
            self.at += 1
        return self.source[self.at:self.at + 1]

    def sequence(self, depth: int = 0) -> _Part:
        if depth > _MAX_DEPTH:
            raise ValueError("nesting")
        parts = []
        while self.peek() not in ("", "}"):
            base = self.atom(depth)
            scripts = {}
            while self.peek() in ("_", "^"):
                mark = self.source[self.at]
                self.at += 1
                if mark in scripts:
                    raise ValueError("duplicate script")
                scripts[mark] = self.atom(depth + 1, one_digit=True)
            parts.append(_scripts(base, scripts.get("_"), scripts.get("^")))
        return _row(parts)

    def group(self, depth: int) -> _Part:
        if self.peek() != "{":
            raise ValueError("group required")
        self.at += 1
        content = self.sequence(depth + 1)
        if self.peek() != "}":
            raise ValueError("unclosed group")
        self.at += 1
        return _Part(content.html, content.plain, content.fraction, len(content.plain) > 1)

    def atom(self, depth: int, *, one_digit: bool = False) -> _Part:
        if depth > _MAX_DEPTH:
            raise ValueError("nesting")
        char = self.peek()
        if char == "{":
            return self.group(depth)
        if not char:
            raise ValueError("missing atom")
        self.at += 1
        if char == "\\":
            return self.command(depth)
        if char.isalpha():
            return _leaf("mi", char)
        number = _NUMBER.match(self.source, self.at - 1)
        if number:
            if one_digit and char.isdecimal():
                return _leaf("mn", char)
            self.at = number.end()
            return _leaf("mn", number[0])
        if char in "+-−=*/()[]|<>!,;:±×·÷≤≥≠≈∞→°":
            return _leaf("mo", "−" if char == "-" else char)
        raise ValueError("unsupported character")

    def command(self, depth: int) -> _Part:
        match = _NAME.match(self.source, self.at)
        if not match:
            char = self.source[self.at:self.at + 1]
            if char in (",", ";", " "):
                self.at += 1
                return _Part('<mspace width="0.2em"/>', " ")
            if char in ("{", "}", "%"):
                self.at += 1
                return _leaf("mo", char)
            raise ValueError("missing command")
        name = match[0]
        self.at = match.end()
        if name in ("frac", "dfrac", "tfrac"):
            top, bottom = self.group(depth), self.group(depth)
            return _Part(f"<mfrac>{top.html}{bottom.html}</mfrac>", f"{_factor(top.plain)}/{_factor(bottom.plain)}", True)
        if name == "sqrt":
            root = self.group(depth)
            return _Part(f"<msqrt>{root.html}</msqrt>", f"√({root.plain})")
        if name in ("mathrm", "text", "ce"):
            # Only charge groups can nest inside the otherwise literal chemistry argument.
            literal = re.compile(r"\{((?:[^{}\\]|\{[0-9]*[+-]\})+)\}").match(self.source, self.at)
            if not literal:
                raise ValueError("expected literal argument")
            self.at = literal.end()
            return _chem(literal[1]) if name == "ce" else _leaf("mtext", literal[1])
        if name in _FUNCTIONS:
            return _Part(f'<mi mathvariant="normal">{name}</mi>', name)
        if name in _SYMBOLS:
            return _leaf("mo", _SYMBOLS[name])
        if name in _GREEK:
            return _leaf("mi", _GREEK[name])
        if name in ("left", "right") and self.peek() in ("(", ")", "[", "]", "|"):
            return self.atom(depth + 1)
        if name in ("quad", "qquad"):
            return _Part(f'<mspace width="{1 if name == "quad" else 2}em"/>', " ")
        raise ValueError("unsupported command")


@lru_cache(maxsize=512)
def _parse(source: str) -> _Part | None:
    try:
        parser = _Parser(source)
        result = parser.sequence()
        if parser.at == len(source):
            return result
    except ValueError:
        pass
    return None


def math_runs(text: str) -> list[tuple[str, str | None]]:
    """Pairs of linear text and optional typeset markup. A bad span remains verbatim."""
    if r"\(" not in text:
        return [(text, None)]
    runs = []
    kept = 0
    for marker in MATH_SPAN.finditer(text):
        part = _parse(marker[1])
        if part:
            if kept < marker.start():
                runs.append((text[kept:marker.start()], None))
            markup = ('<math xmlns="http://www.w3.org/1998/Math/MathML" style="math-style:normal">'
                      + part.html + "</math>")
            runs.append((part.plain, markup))
            kept = marker.end()
    if kept < len(text):
        runs.append((text[kept:], None))
    return runs


def contains_math(value) -> bool:
    """Whether material JSON contains a supported expression needing a new export."""
    if isinstance(value, str):
        return has_math(value)
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, (list, tuple)):
        return False
    return any(contains_math(item) for item in value)


def has_math(text: str) -> bool:
    return r"\(" in text and any(markup for _, markup in math_runs(text))


def plain_math(text: str) -> str:
    return "".join(words for words, _ in math_runs(text)) if r"\(" in text else text


def html_math(text: str) -> str:
    return "".join(markup or escape(words) for words, markup in math_runs(text))
