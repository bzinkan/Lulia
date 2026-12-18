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
# A font with an OpenType MATH table spaces scripts, fractions and radicals by its own
# metrics; without one Chromium falls back to about 0.2em after every script ("H₂ SO₄").
# The image installs TeX Gyre Termes Math; Windows has Cambria Math and macOS STIX Two Math.
MATH_FONTS = "'TeX Gyre Termes Math','STIX Two Math','Cambria Math',math"
_NAME = re.compile(r"[A-Za-z]+")
_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")
_SYMBOLS = {
    "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "div": "÷", "le": "≤", "leq": "≤",
    "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "approx": "≈", "infty": "∞", "lt": "<", "gt": ">",
    "to": "→", "rightarrow": "→", "Rightarrow": "⇒", "leftarrow": "←", "leftrightarrow": "↔",
    "degree": "°", "circ": "∘", "angle": "∠", "triangle": "△", "cong": "≅", "sim": "∼",
    "perp": "⊥", "parallel": "∥", "cdots": "⋯", "ldots": "…", "dots": "…",
}
_GREEK = dict(zip(("alpha beta gamma delta epsilon varepsilon eta theta kappa lambda mu nu xi pi rho sigma "
                   "tau phi chi psi omega Gamma Delta Theta Lambda Sigma Pi Phi Psi Omega").split(),
                  "αβγδεεηθκλμνξπρστφχψωΓΔΘΛΣΠΦΨΩ"))
_FUNCTIONS = {"log", "ln", "exp", "sin", "cos", "tan", "sec", "csc", "cot", "min", "max"}
# A mark over a group: the MathML accent, and the combining character the plain text puts after each letter.
_ACCENTS = {"overline": ("‾", "\u0305"), "bar": ("¯", "\u0304"), "vec": ("→", "\u20d7"), "hat": ("^", "\u0302")}
_ROOTS = {"2": "√", "3": "∛", "4": "∜"}
_LITERALS = {"frac", "dfrac", "tfrac", "sqrt", "mathrm", "text", "ce", "left", "right", "quad", "qquad"}
# Every command name the parser reads: the closed vocabulary the writer is told to use.
GREEK = frozenset(_GREEK)
COMMANDS = frozenset(_LITERALS | set(_SYMBOLS) | set(_GREEK) | _FUNCTIONS | set(_ACCENTS))
# The degree sign is a raised ring: "45^\circ" reads 45° in plain text.
_SUPER = dict(zip("0123456789+−-()∘", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁽⁾°"))
_SUB = dict(zip("0123456789+−-()", "₀₁₂₃₄₅₆₇₈₉₊₋₋₍₎"))
_MAX_DEPTH = 20
# A writer that escapes \( but not \frac sends "\f" + "rac": JSON reads a form feed. Each of
# JSON's letter escapes, with the letter it ate.
_LOST = {"\x0c": "f", "\x08": "b", "\t": "t", "\r": "r", "\n": "n"}
_LOST_RE = re.compile("([\x0c\x08\t\r\n])([A-Za-z]*)")


def _repair(source: str, lost: str = "".join(_LOST)) -> str:
    """Give a command its backslash back when JSON turned it into a control character
    ("\\x0crac" is \\frac), but only where the letters then spell a command the parser knows."""
    if not any(char in source for char in lost):
        return source
    return _LOST_RE.sub(lambda m: "\\" + _LOST[m[1]] + m[2] if m[1] in lost and _LOST[m[1]] + m[2] in COMMANDS
                        else m[0], source)


def restore_backslashes(text):
    """The text with the backslashes JSON ate given back, for a reader that squeezes
    whitespace (a form feed and a tab are whitespace, so "\\frac" would become " rac").
    Inside \\( \\) every lost command comes back; outside only a form feed or a backspace,
    which no writer means: a tab or a line break outside math is prose."""
    if not isinstance(text, str) or not any(char in text for char in _LOST):
        return text
    out, kept = [], 0
    for marker in MATH_SPAN.finditer(text):
        out += [_repair(text[kept:marker.start()], "\x0c\x08"), "\\(" + _repair(marker[1]) + "\\)"]
        kept = marker.end()
    return "".join(out) + _repair(text[kept:], "\x0c\x08")


@dataclass(frozen=True)
class _Part:
    html: str
    plain: str
    fraction: bool = False
    grouped: bool = False


def _leaf(tag: str, value: str) -> _Part:
    if tag == "mo" and value in _FENCES:
        # With a math font Chromium stretches a bracket to its row, which spaced "Ca ( OH )₂" and
        # dropped the ")" of "(x+1)²"; a bar mid-row took operator space ("= | x − 3|"). Only
        # \left and \right ask for brackets that grow.
        return _Part(f'<mo stretchy="false" lspace="0" rspace="0">{escape(value)}</mo>', value)
    return _Part(f"<{tag}>{escape(value)}</{tag}>", value)


_FENCES = frozenset("()[]{}|")
_OPENERS = ("(", "[", "|")
_RIGHT = re.compile(r"\\right\s*([)\]|])")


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
            if (parts[i - 1].plain.isdigit() if i else False) and re.fullmatch(r"\d+/\d+", word) \
                    and not (after.isalnum() or after == "("):
                word = " " + word                  # a mixed number, 2½: "2 1/2", which the grader reads
            elif before.isalnum() or before in (")", "/", "÷") or after.isalnum() or after == "(":
                word = f"({word})"
        words.append(word)
    return _Part("<mrow>" + "".join(p.html for p in parts) + "</mrow>", "".join(words))


_CHEM_TOKEN = re.compile(r"\((?:aq|s|l|g)\)|e(?:\^\{-\}|\^?-)|[A-Z][a-z]?|[0-9]+"
                         r"|\^(?:\{[0-9]*[+-]\}|[0-9]*[+-])|<=>|->|[()+-]|\s+")


def _chem(source: str) -> _Part:
    """Chemical element counts, coefficients, groups, reaction arrows, explicit charges,
    state symbols such as (aq) and the electron e⁻."""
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
        if value.startswith("(") and value.endswith(")") and len(value) > 2 and previous in ("element", "group", "count", "charge"):
            parts.append(_leaf("mtext", value))         # a state symbol stays on the line: NaCl(aq)
            previous = "state"
            continue
        if value.startswith("e") and value.endswith(("-", "-}")):
            parts.append(_scripts(_Part('<mi mathvariant="normal">e</mi>', "e"), None, _leaf("mo", "−")))
            previous = "charge"
            continue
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

    def at_right(self) -> bool:
        return self.peek() == "\\" and _RIGHT.match(self.source, self.at) is not None

    def sequence(self, depth: int = 0) -> _Part:
        if depth > _MAX_DEPTH:
            raise ValueError("nesting")
        parts = []
        while self.peek() not in ("", "}") and not self.at_right():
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
        if char in "+-−=*/()[]|<>!,;:.±×·÷≤≥≠≈∞→°∠△≅⊥∥":
            return _leaf("mo", "−" if char == "-" else char)
        if char == "'":
            return _Part("<mo>′</mo>", "'")            # f'(x)
        if char == "%":
            return _leaf("mtext", char)                # 50% as a writer types it, though TeX wants \%
        raise ValueError("unsupported character")

    def command(self, depth: int) -> _Part:
        match = _NAME.match(self.source, self.at)
        if not match:
            char = self.source[self.at:self.at + 1]
            if char in (",", ";", ":", " "):
                self.at += 1
                return _Part('<mspace width="0.2em"/>', " ")
            if char == "!":
                self.at += 1
                return _Part("", "")
            if char in ("{", "}"):
                self.at += 1
                return _leaf("mo", char)
            if char in ("%", "$"):
                self.at += 1
                return _leaf("mtext", char)       # not an operator: no space between 5 and %
            raise ValueError("missing command")
        name = match[0]
        self.at = match.end()
        if name in ("frac", "dfrac", "tfrac"):
            top, bottom = self.group(depth), self.group(depth)
            return _Part(f"<mfrac>{top.html}{bottom.html}</mfrac>", f"{_factor(top.plain)}/{_factor(bottom.plain)}", True)
        if name == "sqrt":
            index = None
            if self.peek() == "[":
                closing = self.source.find("]", self.at)
                index = _parse(self.source[self.at + 1:closing]) if closing > self.at + 1 else None
                if index is None:
                    raise ValueError("unreadable root index")
                self.at = closing + 1
            root = self.group(depth)
            if index is None or index.plain == "2":
                return _Part(f"<msqrt>{root.html}</msqrt>", f"√({root.plain})")
            sign = _ROOTS.get(index.plain) or _script_text(index.plain, True) + "√"
            return _Part(f"<mroot>{root.html}{index.html}</mroot>", f"{sign}({root.plain})")
        if name in _ACCENTS:
            mark, combining = _ACCENTS[name]
            under = self.group(depth)
            plain = "".join(char + combining if not char.isspace() else char for char in under.plain)
            if name == "overline":
                # No overline character stretches across "AB" in the math font: draw the line.
                return _Part(f'<mrow style="border-top:0.06em solid currentColor;padding-top:0.06em">{under.html}</mrow>', plain)
            return _Part(f'<mover accent="true">{under.html}<mo>{escape(mark)}</mo></mover>', plain)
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
        if name == "left" and self.peek() in _OPENERS:
            # \left( … \right) is one group, so its brackets grow together and a script after
            # \right belongs to the whole of it, as in TeX.
            opening = self.source[self.at]
            self.at += 1
            inside = self.sequence(depth + 1)
            right = _RIGHT.match(self.source, self.at)
            if not right:
                raise ValueError("\\left without \\right")
            self.at = right.end()
            closing = right[1]
            html = (f'<mrow><mo lspace="0" rspace="0">{escape(opening)}</mo>{inside.html}'
                    f'<mo lspace="0" rspace="0">{escape(closing)}</mo></mrow>')
            return _Part(html, opening + inside.plain + closing)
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
        part = _parse(_repair(marker[1]))
        if part:
            if kept < marker.start():
                runs.append((text[kept:marker.start()], None))
            markup = (f'<math xmlns="http://www.w3.org/1998/Math/MathML" style="math-style:normal;font-family:{MATH_FONTS}">'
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


# LaTeX the page would print as it is: a command outside \( \), an unmatched marker, or
# TeX between dollar signs. A price ("$5 and $6") has no command, script or brace in it.
_STRAY = re.compile(r"\\(?:[A-Za-z]+|[()\[\]])")
# Leave the closing dollar available to start another span, e.g. "$___ then $2^3$".
_DOLLAR_TEX = re.compile(r"(?=(\$[^$\n]{0,80}?(?:\\[A-Za-z]|[\^_{}])[^$\n]{0,80}?\$))")
_PRICE = re.compile(r"\$[ \t]*[+−-]?(?:\d|\.\d|_{2,}(?!\w))")
_RESPONSE_BLANK = re.compile(r"(?<![\w\\])_{2,}(?!\w)")


def _dollar_math(text):
    for match in _DOLLAR_TEX.finditer(text):
        source = match[1]
        # A response line between two literal prices is not a subscript.
        # Only ignore standalone blanks. Real commands, braces, powers and
        # subscripts in the same passage must still stop the page.
        if ("__" in source and _PRICE.match(source) and _PRICE.match(text, match.end(1) - 1)
                and not _DOLLAR_TEX.match(_RESPONSE_BLANK.sub(" ", source))):
            continue
        yield _show(source)


def _show(text: str) -> str:
    shown = "".join("\\" + _LOST[c] if c in "\x0c\x08" else c for c in text)
    return shown if len(shown) <= 60 else shown[:57] + "…"


def unreadable_math(text) -> list[str]:
    """What in this text would print as raw LaTeX: a marked span outside the closed
    vocabulary (or broken), LaTeX written outside \\( \\), or a backslash JSON ate
    from a command. Empty when every expression typesets. No model."""
    if not isinstance(text, str) or not any(c in text for c in "\\$\x0c\x08\t\r\n"):
        return []
    found, outside, kept = [], [], 0
    for marker in MATH_SPAN.finditer(text):
        outside.append(text[kept:marker.start()])
        kept = marker.end()
        if _parse(_repair(marker[1])) is None:
            found.append(_show(marker[0]))
    outside.append(text[kept:])
    rest = " ".join(outside)
    found += [m[0] for m in _STRAY.finditer(rest)]
    found.extend(_dollar_math(rest))
    # Outside a span a tab or a line break before "an" is prose; a form feed or a backspace never is.
    found += ["\\" + _LOST[m[1]] + m[2] for m in _LOST_RE.finditer(rest) if m[1] in "\x0c\x08"]
    return list(dict.fromkeys(found))


def unreadable_fields(value) -> list[str]:
    """``unreadable_math`` over every string in a JSON value, each found once."""
    if isinstance(value, str):
        return unreadable_math(value)
    items = value.values() if isinstance(value, dict) else value if isinstance(value, (list, tuple)) else ()
    return list(dict.fromkeys(found for item in items for found in unreadable_fields(item)))
