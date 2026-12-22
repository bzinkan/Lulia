"""Grade-level statements from pinned coastal and Arkansas publications, offline only."""

from __future__ import annotations

from collections import Counter
import re

from scripts.standards_appalachia import _join, _pages

_AR_COUNTS = (22, 26, 29, 33, 34, 30, 42, 37, 37)
_SC_ELA_COUNTS = (53, 43, 39, 33, 35, 35, 34, 34, 34)
_MS_COUNTS = (14, 12, 14, 14, 11, 10, 16, 9, 10)


def _arkansas_lines(body):
    """The cubic units on page 22 and exponents on page 32 use raised font runs."""
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 43:
            raise ValueError("Expected 43 Arkansas math pages")
        for number in range(7, 35):
            lines = []
            for block in doc[number - 1].get_text("dict", flags=3)["blocks"]:
                for line in block["lines"]:
                    spans = []
                    for run in line["spans"]:
                        text = run["text"]
                        if run["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT and text.strip():
                            if text not in ("2", "3"):
                                raise ValueError(f"Unknown superscript on page {number}")
                            text = "²" if text == "2" else "³"
                        spans.append(text)
                    text = "".join(spans).strip()
                    if text:
                        lines.append((*line["bbox"][:2], text))
            yield number, lines


def _start(rows, code, expected_grade, page):
    grade = code.removeprefix("ELA.").split(".")[0]
    if code in rows or expected_grade != grade:
        raise ValueError(f"Repeated or misplaced code {code} on page {page}")
    rows[code] = parts = []
    return parts


def _checked(rows, expected, offset=0):
    counts = Counter()
    for code, parts in rows.items():
        grade = code.split(".")[offset]
        text = _join(parts)
        if not text or "\ufffd" in text:
            raise ValueError(f"Missing statement or unknown glyph for {code}")
        counts[grade] += 1
        yield (grade,), code, text
    if counts != Counter(dict(zip("K12345678", expected, strict=True))):
        raise ValueError(f"Unexpected grade totals {counts}")


def _grade(page, starts):
    return "K12345678"[sum(n <= page for n in starts) - 1]


def _ar_math(body):
    rows = {}
    parts = None
    for page, lines in _arkansas_lines(body):
        grade = _grade(page, (7, 9, 12, 15, 18, 21, 24, 28, 32))
        # Grade 4 angle measurement continues below the page 20 heading.
        if page != 20:
            parts = None
        elif not rows.get("4.GM.1") or parts is not rows["4.GM.1"]:
            raise ValueError("Missing Arkansas angle continuation")
        for x, y, text in lines:
            if y < 55 or y >= 735:
                continue
            if x < 67:
                parts = None
                # K.CAR.1 alone has a full stop before the colon on page 7.
                if page == 7 and text == "K.CAR.1.:":
                    text = "K.CAR.1:"
                if match := re.fullmatch(r"([K1-8]\.[A-Z]+\.\d+):\s*(.*)", text):
                    parts = _start(rows, match[1], grade, page)
                    if match[2]:
                        parts.append(match[2])
            elif parts is not None and 106 < x < 146:
                parts.append(text)
    yield from _checked(rows, _AR_COUNTS)


def _sc_ela(body):
    rows = {}
    parts = None
    for page, lines in _pages(body, 224, 31, 121):
        grade = _grade(page, (31, 42, 53, 64, 75, 85, 95, 104, 113))
        for x, y, text in lines:
            if y >= 720:
                continue
            if x < 90:
                parts = None
                if x < 75 and re.fullmatch(r"ELA\.[K1-8]\.[A-Z]+\.\d+(?:\.\d+)?", text):
                    parts = _start(rows, text, grade, page)
            elif parts is not None and round(x) in (180, 198):
                parts.append(text)
            if page == 44 and (note := re.fullmatch(
                r"(ELA\.1\.F\.3\.[48]) (\*with prompting and support\.)", text
            )):
                if not any("*" in line for line in rows.get(note[1], ())):
                    raise ValueError(f"Unmatched instructional note for {note[1]}")
                marked = rows[note[1]]
                if marked[-1].endswith("*"):
                    marked[-1] = marked[-1].rstrip("*").rstrip()
                marked.append(note[2])
    # Blank progression cells print identifiers but assign no work at that grade.
    placeholder = re.compile(
        r"(?:There is not an indicator for|Instruction of this indicator begins in) "
        r"(?:first|second|third|fourth|fifth) grade\.\.?"
    )
    active = {code: lines for code, lines in rows.items() if not placeholder.fullmatch(_join(lines))}
    yield from _checked(active, _SC_ELA_COUNTS, offset=1)


def _ms_social(body):
    rows = {}
    # The left column contains the standards. The right column lists objectives.
    continuations = {31: "1.CR.2", 38: "2.CR.1", 70: "6.16"}
    for page, lines in _pages(body, 230, 21, 102):
        # Pages 80–91 give a separate compacted grade 7 course.
        if 78 <= page < 94:
            continue
        grade = _grade(page, (21, 29, 35, 41, 49, 55, 63, 73, 94))
        previous = continuations.get(page)
        parts = rows.get(previous)
        if previous and not parts:
            raise ValueError(f"Missing Mississippi continuation for {previous}")
        for x, y, text in lines:
            if x > 110:
                continue
            if re.fullmatch(r"[K1-8]\.(?:[A-Z]+\.)?\s*\d+", text):
                parts = _start(rows, text.replace(" ", ""), grade, page)
            elif text.isupper() or text in ("Standard", "Standards") or text.endswith(" Continued"):
                continue
            elif parts is not None:
                parts.append(text)
    yield from _checked(rows, _MS_COUNTS)


_SC_MATH_COUNTS = (18, 30, 27, 30, 33, 26, 39, 33, 39)


def _sc_math(body):
    # Grade-coded indicators occupy the first two columns. The third is guidance.
    rows = {}
    for page, lines in _pages(body, 183, 18, 99):
        if 82 <= page < 94:
            continue
        grade = _grade(page, (18, 24, 32, 40, 51, 60, 68, 77, 94))
        parts = None
        for x, y, text in lines:
            if y >= 710:
                continue
            if x < 120:
                parts = None
                if match := re.fullmatch(r"([K1-8]\.[A-Z]+\.\d+\.\d+)(?:\s+(.*))?", text):
                    parts = _start(rows, match[1], grade, page)
                    if match[2]:
                        parts.append(match[2])
            elif parts is not None and x < 340:
                parts.append(text)
    # PDF page 55 prints a stacked fraction in the indicator column.
    if fraction := rows.get("4.NR.2.6"):
        for i, line in enumerate(fraction):
            if line == "1" and fraction[i + 1:i + 2] == ["2, and 1"]:
                fraction[i:i + 2] = ["1/2, and 1"]
                break
        else:
            raise ValueError("Check the fraction in 4.NR.2.6")
    yield from _checked(rows, _SC_MATH_COUNTS)


COASTAL_READERS = {
    ("AR", "Math"): _ar_math,
    ("MS", "Social Studies"): _ms_social,
    ("SC", "ELA"): _sc_ela,
    ("SC", "Math"): _sc_math,
}
