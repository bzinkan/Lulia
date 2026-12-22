"""Agency statement readers for the Western United States.

Only public, hash-pinned documents reach these readers. Subject and grade
boundaries come from the agency documents rather than local catalog entries.
"""
from __future__ import annotations

from collections import Counter
import re


def _pages(body, start, end):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        if len(pdf) < end:
            raise ValueError("Missing standards pages")
        for n in range(start, end + 1):
            yield n, pdf[n - 1]


def _joined(lines):
    # Preserve hyphenated compounds. A soft hyphen only marks a line wrap.
    text = "\n".join(lines)
    text = re.sub(r"\xad\s*", "", text)
    return " ".join(text.split())


_UT_PAGES = {
    "Science": (18, 59, (10, 11, 11, 14, 13, 13, 16, 22, 21)),
    "Social Studies": (13, 45, (14, 16, 23, 22, 26, 29, 21)),
    "ELA": (21, 60, (16, 17, 20, 20, 20, 20, 18, 18, 18, 18)),
}
# Keep grade 2’s printed 2.R13 spelling on PDF page 29 of the ELA edition.
_UT_CODE = re.compile(r"\x84\s+Standard ((?:K|[1-8]|7–8|9–10|11–12)\.(?:[1-6]|R|SL|W)\.\d+|2\.R13):?\s*(.*)")
_UT_HEADER = re.compile(r"Strand\b|Strand2 :|[A-Z]+(?: GRADE)? STRAND |STANDARDS: |GRADE \d$|(?:[A-Z]+ GRADE|KINDERGARTEN)$")


def _utah_rows(lines_in_order):
    """Join wrapped statements, stopping at the next standard or strand."""
    code, lines = None, []
    for line in lines_in_order:
        m = _UT_CODE.fullmatch(line)
        if line.startswith("\x84") and not m:
            raise ValueError("Unexpected Utah standard heading")
        if m or _UT_HEADER.match(line):
            if code:
                yield tuple(code.split(".")[0].split("–")), code, _joined(lines)
            code, lines = (m[1], [m[2]]) if m else (None, [])
        elif code:
            lines.append(line)
    if code:
        yield tuple(code.split(".")[0].split("–")), code, _joined(lines)


def _utah(body, subject):
    first, last, totals = _UT_PAGES[subject]
    counts = Counter()
    # In each edition the first two lines are running heads. A new page
    # can continue a code's text, e.g. elementary social studies 2.1.5.
    lines = (s.strip() for _, page in _pages(body, first, last)
             for s in page.get_text().splitlines()[2:] if s.strip())
    for grades, code, text in _utah_rows(lines):
        if subject == "ELA" and re.fullmatch(r"(?:Mastered in (?:preschool|grade [35])|Begins in grade [124])\.", text):
            continue
        counts[grades[0]] += 1
        yield grades, code, text
    headings = ("K", "1", "2", "3", "4", "5", "6", "7", "9", "11") if subject == "ELA" else (
        "K", *(str(n) for n in range(1, len(totals))))
    if counts != dict(zip(headings, totals, strict=True)):
        raise ValueError(f"Check Utah {subject} grade and band totals: {counts}")


_ID_SCIENCE = re.compile(
    r"^((K|[1-5]|MS|HS)-(?:PS|ESS|LS|PSC|PSP)-\d\.\d+)(\*?) Students who demonstrate understanding can:\s*"
    r"(.*?)\s*(?=Supporting Content)", re.M | re.S)
_ID_BANDS = {"MS": ("6", "7", "8"), "HS": ("9", "10", "11", "12")}
_ID_SOCIAL = re.compile(r"(([K1-5])\.SS\.[1-5]\.\d+)\s+(.+)", re.S)


def _idaho_science(body):
    counts = Counter()
    for page, pdf_page in _pages(body, 7, 89):
        text = pdf_page.get_text()
        found = list(_ID_SCIENCE.finditer(text))
        if len(found) != text.count("Students who") or not found:
            raise ValueError(f"Check Idaho science performance expectations on page {page}")
        for m in found:
            code, band, marker, statement = m.groups()
            if marker:
                if code != "HS-PSC-3.4" or not statement.endswith("---OPTIONAL"):
                    raise ValueError(f"Check Idaho science optional expectation {code}")
                continue
            counts[band] += 1
            yield _ID_BANDS.get(band, (band,)), code, _joined(statement.splitlines())
    if counts != {"K": 10, "1": 10, "2": 11, "3": 12, "4": 14, "5": 16, "MS": 54, "HS": 70}:
        raise ValueError("Check Idaho science totals")


def _idaho_social(body):
    # Grades 6–12 are course lists. Do not assign them to individual grades.
    counts = Counter()
    for page, pdf_page in _pages(body, 8, 27):
        code, blocks = None, []
        for x, _, _, _, text, *_ in pdf_page.get_text("blocks"):
            text = text.strip()
            m = _ID_SOCIAL.fullmatch(text)
            if m:
                if code:
                    yield (code[0],), code, _joined(blocks)
                code, blocks = m[1], [m[3]]
                counts[m[2]] += 1
            elif 188 <= x <= 198 and code:
                # Lettered examples and lists printed in the statement column.
                blocks.append(text)
            elif ".SS." in text:
                raise ValueError(f"Check Idaho social studies code on page {page}")
        if code:
            yield (code[0],), code, _joined(blocks)
    if counts != {"K": 12, "1": 16, "2": 20, "3": 22, "4": 30, "5": 37}:
        raise ValueError("Check Idaho social studies totals")


WEST_READERS = {
    ("UT", "Science"): lambda body: _utah(body, "Science"),
    ("UT", "Social Studies"): lambda body: _utah(body, "Social Studies"),
    ("UT", "ELA"): lambda body: _utah(body, "ELA"),
    ("ID", "Science"): _idaho_science,
    ("ID", "Social Studies"): _idaho_social,
}
