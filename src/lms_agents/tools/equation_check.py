"""Whether the arithmetic a page states is true (Phase 119). Exact fractions, no model.

A teacher guide is full of number sentences ("5/8 − 2/8 = 3/8") that a class will copy down. Code works every one it
can read. What it cannot read (a letter, a blank, a unit, a percent, a remainder) it leaves alone: it never guesses,
so a sentence it calls false is false.
"""
from __future__ import annotations

import re
from fractions import Fraction
from typing import Any, Optional

from src.lms_agents.tools.math_notation import MATH_SPAN, plain_math

_TOKEN = re.compile(
    r"(?P<mixed>\d{1,6}\s+\d{1,4}\s?[/⁄]\s?\d{1,4}(?![\d.]))"
    r"|(?P<frac>\d{1,6}[/⁄]\d{1,6}(?![\d.]))"
    r"|(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"|(?P<rel><=|>=|!=|[=<>≤≥≠])"
    r"|(?P<op>[+\-−–×*·÷/⁄()])"
    r"|(?P<word>[^\W\d_]+)"
    r"|(?P<space>\s+)"
    r"|(?P<other>.)",
    re.S,
)
_OPERATORS = {"−": "-", "–": "-", "×": "*", "·": "*", "÷": "/", "⁄": "/"}
_RELATIONS = {"≤": "<=", "≥": ">=", "≠": "!="}
# A number next to one of these is not a number sentence by itself ("half of 10 = 5", "= 1 ten").
_BEFORE_NOT = {"of", "times", "plus", "minus", "by", "per", "over", "divided", "multiplied", "than", "root", "percent"}
_AFTER_FINE = {"and", "so", "because", "is", "which", "that", "but", "or", "then", "not", "too", "now", "since", "means",
               "when", "if", "as", "we", "you", "they", "the", "with", "check", "also", "therefore"}
_OPENS, _CLOSES = set("\"'“‘([{:;,.!?…—•|"), set("\"'”’)]};:,.!?…—•|")


def _literal(kind: str, text: str) -> Optional[Fraction]:
    try:
        if kind == "mixed":
            whole, rest = re.split(r"\s+", text, maxsplit=1)
            top, bottom = re.split(r"\s?[/⁄]\s?", rest)
            return int(whole) + Fraction(int(top), int(bottom))
        if kind == "frac":
            top, bottom = re.split(r"[/⁄]", text)
            return Fraction(int(top), int(bottom))
        return Fraction(text.replace(",", ""))
    except (ValueError, ZeroDivisionError):
        return None


class _Bad(Exception):
    pass


def _value(tokens: list[tuple[str, Any]]) -> Optional[Fraction]:
    """The value of one side: + − × ÷ and brackets, in the usual order. None when it is not an expression."""
    at = 0

    def peek():
        return tokens[at] if at < len(tokens) else (None, None)

    def take():
        nonlocal at
        at += 1
        return tokens[at - 1]

    def atom():
        kind, value = peek()
        if kind == "op" and value == "-":
            take()
            return -atom()
        if kind == "op" and value == "(":
            take()
            inner = total()
            if peek() != ("op", ")"):
                raise _Bad
            take()
            return inner
        if kind != "value":
            raise _Bad
        return take()[1]

    def product():
        out = atom()
        while peek()[0] == "op" and peek()[1] in "*/":
            sign = take()[1]
            other = atom()
            if sign == "/" and other == 0:
                raise _Bad
            out = out * other if sign == "*" else out / other
        return out

    def total():
        out = product()
        while peek()[0] == "op" and peek()[1] in "+-":
            out = out + product() if take()[1] == "+" else out - product()
        return out

    try:
        answer = total()
    except _Bad:
        return None
    return answer if at == len(tokens) else None


def _compare(left: Fraction, relation: str, right: Fraction) -> bool:
    return {"=": left == right, "<": left < right, ">": left > right, "<=": left <= right, ">=": left >= right,
            "!=": left != right}[relation]


def _arithmetic_text(value: Any) -> str:
    # An unknown operator ends a legacy prose number sentence. Inside a marked formula,
    # checking just the preceding fragment can turn e.g. "120 = 5!" into a false finding.
    def expression(match):
        words = plain_math(match[0])
        return words if re.fullmatch(r"[0-9.,+\-−×*·÷/⁄()=<>≤≥≠\s]+", words) else " [expression] "

    text = str(value or "")
    return MATH_SPAN.sub(expression, text) if r"\(" in text else text


def number_sentences(text: Any) -> list[dict]:
    """Every number sentence in a text that code can work: [{"text", "true"}]."""
    source = re.sub(r"(?<=[\d)])\s+[xX]\s+(?=[\d(])", " × ", _arithmetic_text(text).replace("$", " "))
    found = [(m.lastgroup, m.group(), m.start(), m.end()) for m in _TOKEN.finditer(source)]
    out: list[dict] = []
    run: list[tuple[str, str, int, int]] = []

    def close():
        kept = [t for t in run if t[0] != "space"]
        run.clear()
        if not any(t[0] == "rel" for t in kept):
            return
        start, end = kept[0][2], kept[-1][3]
        before, after = source[:start], source[end:]
        if before and not before[-1].isspace() and before[-1] not in _OPENS:
            return
        if after and not after[0].isspace() and after[0] not in _CLOSES:
            return
        if (before[-2:-1].isdigit() and before[-1] in ":.,") or (after[1:2].isdigit() and after[0] in ":.,"):
            return          # a time or a ratio, 8:30
        last = re.search(r"([^\W\d_]+)\W*$", before)
        if last and not re.search(r"[.!?:;“”\"(]\s*$", before) and last.group(1).lower() in _BEFORE_NOT:
            return
        following = re.match(r"\s+([^\W\d_]+)", after)
        if following and following.group(1).lower() not in _AFTER_FINE:
            return
        sides: list[list[tuple[str, Any]]] = [[]]
        relations: list[str] = []
        for kind, word, *_ in kept:
            if kind == "rel":
                relations.append(_RELATIONS.get(word, word))
                sides.append([])
            elif kind == "op":
                sides[-1].append(("op", _OPERATORS.get(word, word)))
            else:
                value = _literal(kind, word)
                if value is None:
                    return
                sides[-1].append(("value", value))
        values = [_value(side) for side in sides]
        if any(v is None for v in values):
            return
        out.append({"text": source[start:end].strip(),
                    "true": all(_compare(values[i], relations[i], values[i + 1]) for i in range(len(relations)))})

    for token in found:
        if token[0] in ("word", "other"):
            close()
        else:
            run.append(token)
    close()
    return out


def false_sentences(text: Any) -> list[str]:
    return [s["text"] for s in number_sentences(text) if not s["true"]]


def holds(statement: Any) -> Optional[bool]:
    """True or False for a whole number sentence, None when code cannot read all of it."""
    text = _arithmetic_text(statement).strip().rstrip(".")
    found = number_sentences(text)
    if len(found) != 1 or re.sub(r"\s", "", found[0]["text"]) != re.sub(r"\s", "", re.sub(
            r"(?<=[\d)])\s+[xX]\s+(?=[\d(])", " × ", text.replace("$", " "))):
        return None
    return found[0]["true"]


def numbers_in(text: Any) -> set[int]:
    """The whole numbers written in a text, the tops and bottoms of its fractions included."""
    return {int(n) for n in re.findall(r"(?<![\d.])\d{1,4}(?![\d.]\d)", str(text or ""))}
