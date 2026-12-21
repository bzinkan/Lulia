"""Read pinned Arkansas, Illinois and South Carolina agency publications offline."""
from __future__ import annotations

from collections import Counter
import re


def _pages(body, expected, start, end):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != expected:
            raise ValueError(f"Expected {expected} publication pages")
        for number in range(start, end + 1):
            lines = []
            for block in doc[number - 1].get_text("dict", flags=3)["blocks"]:
                for line in block["lines"]:
                    text = "".join(span["text"] for span in line["spans"]).strip()
                    if "\ufffd" in text:
                        raise ValueError(f"Unrecognized character on page {number}")
                    if text:
                        x, y = line["bbox"][:2]
                        lines.append((x, y, text))
            yield number, lines


def _join(parts):
    return " ".join(re.sub(r"-\n", "-", "\n".join(parts)).split())


_AR_CODE = re.compile(r"((?:[K1-9]|1[012])\.[A-Z]+\.\d+(?:\.[A-Z]+)?):\s*(.*)")
_AR_FIRST = (7, 11, 16, 20, 24, 28, 32, 37, 42, 47, 52, 57, 62)
_AR_COUNTS = (66, 79, 76, 73, 69, 64, 64, 67, 66, 64, 62, 63, 63)


def _arkansas(body):
    rows = {}
    parts = None
    counts = Counter()
    for page, lines in _pages(body, 66, 7, 66):
        index = sum(first <= page for first in _AR_FIRST) - 1
        grade = str(index) if index else "K"
        heading = ("Kindergarten" if not index else f"Grade {grade}") + " English Language Arts Standards"
        if not any(y < 60 and text == heading for _, y, text in lines):
            raise ValueError(f"Check Arkansas grade header on page {page}")
        if page == _AR_FIRST[index]:
            parts = None
        for x, y, text in lines:
            if not 65 < y < 740:
                continue
            if match := _AR_CODE.fullmatch(text):
                # Preserve the printed 1.RF.24.F and the shorter vocabulary codes.
                code = match[1]
                if code.split(".")[0] != grade or x >= 65 or code in rows:
                    raise ValueError(f"Check Arkansas code {code} on page {page}")
                counts[index] += 1
                parts = [match[2]] if match[2] else []
                rows[code] = parts
            elif 100 <= x <= 130:
                # Wrapped wording includes lists and can continue on the next page.
                if parts is None:
                    raise ValueError(f"Unscoped Arkansas continuation on page {page}")
                parts.append(text)
            else:
                parts = None  # unnumbered heading, introductory text or navigation
    if tuple(counts[i] for i in range(len(_AR_FIRST))) != _AR_COUNTS:
        raise ValueError("Check Arkansas grade counts")
    for code, words in rows.items():
        statement = _join(words)
        if not statement or not statement[0].isupper() or statement.endswith("•"):
            raise ValueError(f"Check Arkansas wording for {code}")
        yield (code.split(".")[0],), code, statement


_SC_CODE = re.compile(r"([K1-8]-(?:PS|LS|ESS|ETS)\d-\d+)\.\s*(.*)")
_SC_SECTIONS = (
    # First and last PDF pages for each grade, including any continuation pages.
    ("K", 14, 23, 10), ("1", 26, 35, 9), ("2", 38, 49, 12),
    ("3", 52, 67, 15), ("4", 70, 84, 14), ("5", 87, 100, 13),
    ("6", 103, 121, 16), ("7", 124, 147, 19), ("8", 150, 169, 19),
)


def _south_carolina(body):
    by_page = {p: grade for grade, start, end, _ in _SC_SECTIONS for p in range(start, end + 1)}
    seen = set()
    counts = Counter()
    for page, lines in _pages(body, 279, 14, 169):
        # Some pages only continue the previous expectation's supporting columns.
        entries = [(j, match) for j, (_, _, text) in enumerate(lines) if (match := _SC_CODE.fullmatch(text))]
        if not entries:
            continue
        grade = by_page.get(page)
        if len(entries) != 1:
            raise ValueError(f"Check South Carolina row count on page {page}")
        pos, match = entries[0]
        code, start = match.groups()
        if code[0] != grade:
            raise ValueError(f"Check South Carolina grade for {code} on page {page}")
        if code in seen:
            raise ValueError(f"Repeated South Carolina code {code}")
        seen.add(code)
        parts = [start]
        for _, _, text in lines[pos + 1:]:
            if text.lower().startswith(("clarification statement", "state assessment boundary",
                                        "science and engineering")):
                break
            parts.append(text)
        else:
            raise ValueError(f"Missing South Carolina section boundary for {code}")
        statement = _join(parts)
        if not statement.endswith(".") or not statement[0].isupper():
            raise ValueError(f"Check South Carolina wording for {code}")
        counts[grade] += 1
        yield (grade,), code, statement
    if counts != {g: total for g, _, _, total in _SC_SECTIONS}:
        raise ValueError("Check South Carolina grade counts")


_IL_CODE = re.compile(r"((K-2|3-5|[K1-5]|MS|HS)-(?:PS|LS|ESS|ETS)\d-\d+)\.\s*(.*)")
_IL_SCOPES = {
    # First page, last page, expected codes, grades covered by the published prefix.
    "K": (5, 9, 10, ("K",)), "1": (11, 14, 9, ("1",)), "2": (16, 20, 11, ("2",)),
    "K-2": (21, 21, 3, ("K", "1", "2")), "3": (23, 29, 15, ("3",)),
    "4": (31, 36, 14, ("4",)), "5": (38, 45, 13, ("5",)),
    "3-5": (46, 46, 3, ("3", "4", "5")), "MS": (49, 74, 59, ("6", "7", "8")),
    "HS": (77, 103, 71, ("9", "10", "11", "12")),
}


def _illinois_page(page, lines):
    # Restrict extraction to the performance expectations table. Codes recur in
    # cross-references and subject connections farther down the same page.
    opened = False
    rows = []
    for _, _, text in lines:
        if text.startswith("Students who demonstrate understanding"):
            if opened:
                raise ValueError(f"Repeated Illinois header on page {page}")
            opened = True
        elif opened and text.startswith("The performance expectations"):
            if not rows:
                raise ValueError(f"Empty Illinois table on page {page}")
            break
        elif match := _IL_CODE.fullmatch(text):
            if not opened:
                raise ValueError(f"Missing Illinois table header on page {page}")
            rows.append((match[1], match[2], [match[3]]))
        elif opened:
            if not rows:
                raise ValueError(f"Unscoped Illinois wording on page {page}")
            rows[-1][2].append(text)
    else:
        if opened:
            raise ValueError(f"Missing Illinois table boundary on page {page}")
    for code, prefix, parts in rows:
        start, end, _, grades = _IL_SCOPES[prefix]
        # Keep the engineering asterisk. Brackets introduce clarifications or
        # assessment limits, which are separate from the performance expectation.
        text = _join(parts).split("[", 1)[0].strip()
        if not start <= page <= end or not text.endswith((".", ".*")) or not text[0].isupper():
            raise ValueError(f"Check Illinois scope or wording for {code} on page {page}")
        yield prefix, grades, code, text


def _illinois(body):
    counts = Counter()
    seen = set()
    for page, lines in _pages(body, 103, 5, 103):
        for prefix, grades, code, text in _illinois_page(page, lines):
            if code in seen:
                raise ValueError(f"Repeated Illinois code {code}")
            seen.add(code)
            counts[prefix] += 1
            yield grades, code, text
    if counts != {key: row[2] for key, row in _IL_SCOPES.items()}:
        raise ValueError("Check Illinois grade and band counts")


APPALACHIA_READERS = {
    ("AR", "ELA"): _arkansas,
    ("IL", "Science"): _illinois,
    ("SC", "Science"): _south_carolina,
}
