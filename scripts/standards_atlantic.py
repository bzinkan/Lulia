"""Grade and band references from the NJ and Oregon social studies publications."""
from __future__ import annotations

import re

_NJ_BANDS = {"2": ("K", "1", "2"), "5": ("3", "4", "5"), "8": ("6", "7", "8")}
_NJ_ID = re.compile(r"^(6\.[123]\.(2|5|8)\.[A-Za-z0-9.]+)(?::\s*|\s+)(.+)")
_OR_BANDS = {"6/7": ("6", "7"), "HS": ("9", "10", "11", "12")}
_OR_ID = re.compile(r"^([1-58]|6/7|HS)[./][A-Z]+\.(?:[A-Z]+\.\d+|\d+\.[A-Z]+)$")


def _pages(body, ranges):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for first, last in ranges:
            for n in range(first, last + 1):
                # Expand typographic ligatures (e.g. ﬁ) to their printed letters.
                blocks = pdf[n - 1].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]
                yield [(line["bbox"][0], "".join(s["text"] for s in line["spans"]).strip())
                       for block in blocks for line in block["lines"]]


def _nj_social(body):
    # 6.1, 6.2 and 6.3 alternate with high school sections. The high school
    # publication reuses two codes for different statements. Leave it out.
    pending = None
    for lines in _pages(body, ((31, 52), (74, 79), (90, 95))):
        for x, text in lines:
            if not 290 <= x <= 330 or text in ("", "•", "Performance Expectations"):
                continue
            match = _NJ_ID.match(text)
            if match:
                if pending:
                    yield pending[0], pending[1], " ".join(pending[2])
                pending = _NJ_BANDS[match[2]], match[1], [match[3]]
            elif pending and not text.startswith("6."):
                pending[2].append(text)
            else:
                raise ValueError("Unrecognized New Jersey performance expectation")
    if pending:
        yield pending[0], pending[1], " ".join(pending[2])


def _oregon_row(code, parts):
    match = _OR_ID.fullmatch(code)
    if not match or not parts:
        raise ValueError("Unrecognized Oregon social science row")
    return _OR_BANDS.get(match[1], (match[1],)), code, " ".join(parts)


def _or_social(body):
    # Kindergarten reuses K.G.GR.2 for two expectations. Use grades 1–12 only.
    # Exclude the recurring practice overviews and the separate examples column.
    for lines in _pages(body, ((16, 19), (21, 26), (28, 33), (35, 41),
                               (43, 50), (53, 66), (68, 78), (81, 102))):
        code, parts = "", []
        for x, text in lines:
            if not text or not 155 <= x < 480 or text == "Standard":
                continue
            if x < 226:
                if text == "Code":
                    continue
                if code.endswith("."):  # Wrapped ID on pp. 62, 69 and 70.
                    code += text
                    continue
                if not re.match(r"^(?:[1-58]|6/7|HS)[./]", text):
                    if code:
                        raise ValueError("Unexpected Oregon code column")
                    continue
                if code:
                    yield _oregon_row(code, parts)
                # Some codes share a text run with the start of the statement.
                code, *parts = text.replace("HS.WR.CP. 11", "HS.WR.CP.11").split(maxsplit=1)
            elif code:
                parts.append(text)
        if code:
            yield _oregon_row(code, parts)


READERS = {
    ("NJ", "Social Studies"): _nj_social,
    ("OR", "Social Studies"): _or_social,
}
