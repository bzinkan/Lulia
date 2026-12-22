"""NYSED grades 9–12 key ideas and conceptual understandings in the 2017 revision."""
from __future__ import annotations

from hashlib import sha256
import re

from scripts.standards_eastern import _join, _pages, _social


_SHA = "a59960a93b502f83a69dced34d406e8028b1977a94173f94b9383c084af9aa46"
_GRADES = {page: grade for grade, pages in (
    ("9", range(12, 19)), ("10", range(21, 29)), ("11", range(35, 45)),
    ("12", range(46, 52)),
) for page in pages}
_START = re.compile(r"((?:9|10|11|12)\. ?[GE]?\d+)(?: ?([a-z])\b)?[.:]? +")


def _key_ideas(pages):
    groups = {}
    for page, lines in pages:
        # Retain the agency's reading order. On pages 14 and 37 the first
        # two lines cross in vertical coordinates because of heading spans.
        code = {28: "10.10", 47: "12.G2b"}.get(page)
        if code and code not in groups:
            raise ValueError(f"Missing cross-page NY statement {code}")
        indent = 108 if page == 47 else 72
        for x, _, _, text in lines:
            if x == 33 or (x == 503 and text.startswith("Page ")):
                continue
            if x in (72, 90, 92, 104, 108) and (m := _START.match(text)):
                code = m[1].replace(" ", "") + (m[2] or "")
                if code in groups or code.split(".")[0] != _GRADES[page] or bool(m[2]) == (x == 72):
                    raise ValueError(f"Check NY grade placement and indentation for {code}")
                indent = x
                groups[code] = [text[m.end():]]
            elif code and abs(x - indent) < 3 and not text.startswith("(Standard"):
                groups[code].append(text)
            else:
                code = None
    return {code: _join(parts) for code, parts in groups.items()}


# Number of conceptual understandings under each numbered key idea.
_COUNTS = {"9.": "3244323355", "10.": "2443534243", "11.": "34342333433",
           "12.G": "65454", "12.E": "4354"}


def new_york_social(body):
    if sha256(body).hexdigest() != _SHA:
        # The earlier grade file has its own independent digest check.
        yield from _social(body)
        return
    statements = _key_ideas(_pages(body, _SHA, _GRADES))
    expected = {
        f"{prefix}{index}{letter}" for prefix, counts in _COUNTS.items()
        for index, count in enumerate(counts, 1) for letter in ("", *"abcdef"[:int(count)])
    }
    if statements.keys() != expected:
        raise ValueError("Missing New York high school key ideas or conceptual understandings")
    for code, text in statements.items():
        if not text.endswith(".") or len(text) < 30 or "" in text:
            raise ValueError(f"Check New York {code} statement boundary")
        yield (code.split(".")[0],), code, text
