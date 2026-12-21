"""Read the 2021 OSDE English language arts publication, printed pages 16–127.

The offline source checker pins the agency PDF before calling this reader.
Use the adopted PDF on the OSDE ELA page, excluding the proposed revision.
https://oklahoma.gov/education/services/standards-learning/english-language-arts/standards.html
https://oklahoma.gov/education/services/standards-learning/oklahoma-academic-standards/new-standards.html
"""
from __future__ import annotations

from collections import Counter
import re


# Grade, first and last page, and printed objective counts under standards 1 through 8.
_SECTIONS = (
    ("K", 16, 23, (6, 31, 4, 5, 5, 5, 2, 2)),
    ("1", 24, 33, (6, 24, 9, 7, 6, 6, 2, 2)),
    ("2", 34, 43, (6, 19, 10, 7, 9, 6, 2, 2)),
    ("3", 44, 52, (5, 18, 10, 7, 10, 6, 2, 2)),
    ("4", 53, 61, (5, 15, 10, 7, 12, 6, 2, 2)),
    ("5", 62, 71, (5, 13, 10, 7, 13, 6, 2, 2)),
    ("6", 72, 79, (5, 8, 11, 6, 13, 7, 2, 2)),
    ("7", 80, 87, (5, 8, 11, 6, 13, 7, 2, 2)),
    ("8", 88, 95, (5, 8, 11, 6, 13, 7, 2, 2)),
    ("9", 96, 103, (5, 7, 11, 6, 13, 7, 2, 2)),
    ("10", 104, 111, (5, 7, 11, 6, 13, 7, 2, 2)),
    ("11", 112, 119, (5, 7, 11, 6, 12, 7, 2, 2)),
    ("12", 120, 127, (5, 7, 11, 6, 12, 7, 2, 2)),
)
_CODE = re.compile(r"((?:[K1-9]|1[0-2])\.[1-8]\.[A-Z]+(?:\.\d+)?)(\*?)\s*(.*)")
_SUBHEADS = {
    "Listening", "Speaking", "Reading", "Writing", "Phonological Awareness",
    "Print Concepts", "Phonics and Word Study", "Spelling/Encoding", "Fluency",
}


def _lines(page):
    # Preserve the PDF's column order. Sorting by height interleaves reading and writing.
    for block in page.get_text("dict", flags=3)["blocks"]:
        for line in block["lines"]:
            text = "".join(span["text"] for span in line["spans"]).replace("\u200b", "").strip()
            if text:
                x, top = line["bbox"][:2]
                yield x, top, text


def _objectives(grade, number, lines):
    label = "Kindergarten" if grade == "K" else f"Grade {grade}"
    header = f"Oklahoma Academic Standards for English Language Arts {label}"
    if not any(text == header and top < 50 for _, top, text in lines):
        raise ValueError(f"Check Oklahoma ELA grade header on page {number}")

    # Some codes have no terminal number. An asterisk points to a note inside
    # the objective. Keep that note, the lettered skills and any mastery grade.
    code = None
    marker = ""
    parts = []
    for x, top, text in lines:
        match = _CODE.fullmatch(text)
        if match or top > 554 or text.startswith("Standard ") or text in _SUBHEADS:
            if code:
                yield _statement(code, marker, parts)
                code = None
        if match:
            code, marker, words = match.groups()
            if code.partition(".")[0] != grade or not 70 < top < 554 or min(abs(x - 41), abs(x - 400)) > 1:
                raise ValueError(f"Check Oklahoma ELA grade or column for {code} on page {number}")
            parts = [words] if words else []
        elif code:
            parts.append(text)
    if code:
        yield _statement(code, marker, parts)


def _statement(code, marker, parts):
    text = " ".join(parts)
    if not text.startswith("Students will ") or text.count("Students will ") != 1:
        raise ValueError(f"Check Oklahoma ELA wording for {code}")
    if bool(marker) != ("*sequential skills" in text):
        raise ValueError(f"Check Oklahoma ELA skill note for {code}")
    return code, text


def ok_ela_2021(body):
    """Yield only coded K–12 objectives. Exclude pre-K and uncoded review guidance."""
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 127:
            raise ValueError("Check Oklahoma ELA 2021 publication length")
        for grade, first, last, expected in _SECTIONS:
            counts = Counter()
            seen = set()
            for number in range(first, last + 1):
                lines = list(_lines(doc[number - 1]))
                for code, text in _objectives(grade, number, lines):
                    if code in seen:
                        raise ValueError(f"Repeated Oklahoma ELA code {code}")
                    seen.add(code)
                    counts[int(code.split(".")[1])] += 1
                    yield (grade,), code, text
            if tuple(counts[n] for n in range(1, 9)) != expected:
                raise ValueError(f"Check Oklahoma ELA objective totals in grade {grade}")
