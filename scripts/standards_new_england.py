"""Offline comparisons with pinned Connecticut, Massachusetts and Rhode Island agency PDFs."""
from __future__ import annotations

from collections import Counter
import re

# Grades refer to the assigned year, including engineering standards that
# retain a wider grade band in the printed Massachusetts identifier.
_CT = re.compile(r"^([K1-8]\.(?:Inq|Civ|Eco|Geo|His)\.\d+\.[a-z])\.?(?:\s|$)")
_CT_END = re.compile(r"^(?:•|CT Core|Key academic|Dimension )")
_MA = re.compile(r"^([K1-8](?:\.(?:MS|K-2|3-5))?-(?:PS|LS|ESS|ETS)\d-\d[a-z]?(?:\(MA\))?)\. ")
_MA_END = re.compile(r"^(?:•|State Assessment|Clarification|\[|(?:ESS|LS|PS|ETS)\d\.|(?:Kindergarten|Grade \d):)")
_RI = re.compile(r"^(SS([K1-8])\.\d+\.\d+)(?::|\s|$)")


def _join(parts):
    # Restore words broken across lines. Keep hard hyphens (Main-Danube,
    # Afro-Eurasian) but remove the discretionary breaks used by CT.
    return "\n".join(parts).replace("\xad\n", "").replace("-\n", "-").replace("\n", " ")


def _numbered(lines, pattern, stop):
    code, parts = "", []
    for line in lines:
        # CT's PDF has tab markers and invisible word-break artifacts.
        # 3.His.3.a yields one or two U+200B characters depending on MuPDF.
        text = line.replace("\x07", "").replace("\u200b", "").strip()
        if not text:
            continue
        match = pattern.match(text)
        if code and (match or stop.match(text)):
            yield code, _join(parts)
            code, parts = "", []
        if match:
            code, text = match[1], text[match.end():].strip()
        if code and text:
            parts.append(text)
    if code:
        yield code, _join(parts)


def _grade_pages(body, layout, pattern, stop):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for grade, (start, end, expected) in zip("K12345678", layout, strict=True):
            count = 0
            for page in range(start, end + 1):
                lines = pdf[page - 1].get_text(flags=pymupdf.TEXT_PRESERVE_WHITESPACE).splitlines()
                for code, statement in _numbered(lines, pattern, stop):
                    # The asterisk marks an engineering connection in MA.
                    statement = statement.removesuffix("*")
                    if code[0] != grade or not statement.endswith(".") or not statement[0].isupper():
                        raise ValueError(f"{code}: unexpected grade or incomplete statement on PDF page {page}")
                    count += 1
                    yield (grade,), code, statement
            if count != expected:
                raise ValueError(f"Grade {grade}: expected {expected} standards, found {count}")


def _ct_social(body):
    # Inquiry and content expectations. Omit introductory outlines, related
    # literacy standards, vocabulary and high school course sections.
    return _grade_pages(body, (
        (16, 18, 20), (20, 22, 38), (24, 26, 35), (28, 30, 40), (32, 34, 35),
        (36, 39, 48), (41, 43, 35), (45, 49, 40), (51, 54, 51),
    ), _CT, _CT_END)


def _ma_science(body):
    # Do not import bracketed cross-grade references, clarifications,
    # assessment boundaries or the separately assigned secondary courses.
    return _grade_pages(body, (
        (35, 36, 10), (37, 38, 10), (39, 41, 12), (44, 47, 17), (48, 50, 15),
        (51, 53, 15), (57, 62, 22), (63, 68, 28), (69, 74, 23),
    ), _MA, _MA_END)


def _ri_pages(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for page in range(18, 194):
            blocks = pdf[page - 1].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]
            yield [(round(line["bbox"][0]), line["spans"][0]["font"],
                    "".join(span["text"] for span in line["spans"]).strip())
                   for block in blocks for line in block["lines"]]


def _ri_entries(pages):
    # Each grade has an introductory list and a separate page for each
    # expectation. Only take the instruction under the bold topic heading.
    index, entries = Counter(), Counter()
    for lines in pages:
        code, parts = "", []
        for x, font, text in lines:
            if not text:
                continue
            match = _RI.match(text)
            if x == 72 and match:
                index[match[1]] += 1
            if x != 78:
                continue
            if match:
                if code:
                    raise ValueError("Multiple Rhode Island statements on one detail page")
                code = match[1]
            elif code:
                if text.startswith("Guiding Questions"):
                    break
                if font in {"TimesNewRomanPSMT", "TimesNewRomanPS-ItalicMT"}:
                    parts.append(text)
                elif parts or not font.startswith("Calibri-Bold"):
                    raise ValueError(f"{code}: check the topic and statement boundary")
        if code:
            if not parts:
                raise ValueError(f"{code}: missing Rhode Island instruction")
            entries[code] += 1
            yield (code[2],), code, _join(parts)
    if not entries or entries != index or any(n != 1 for n in entries.values()):
        raise ValueError("Rhode Island code lists and detail pages disagree")


def _ri_social(body):
    yield from _ri_entries(_ri_pages(body))


READERS = {
    ("CT", "Social Studies"): _ct_social,
    ("MA", "Science"): _ma_science,
    ("RI", "Social Studies"): _ri_social,
}
