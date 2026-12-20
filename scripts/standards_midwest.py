"""Read the pinned Missouri DESE workbooks and Iowa core literacy PDF offline."""
from __future__ import annotations

from collections import Counter
from io import BytesIO
import re

from scripts.standards_appalachia import _join, _pages


_BANDS = {"6-8": ("6", "7", "8"), "9-12": ("9", "10", "11", "12"),
          "9-10": ("9", "10"), "11-12": ("11", "12")}
_MO_COUNTS = {
    "ELA": (94, 112, 112, 119, 108, 116, 40, 40, 40, 38, 38, 38, 38),
    "Mathematics": (28, 30, 35, 45, 37, 45, 50, 50, 52),
    "Science": (14, 11, 13, 14, 18, 19, 54, 54, 54, 71, 71, 71, 71),
    "Social Studies": (26, 29, 43, 55, 51, 52),
}


def _checked(rows, totals):
    seen, counts = set(), Counter()
    for label, code, text in rows:
        grades = _BANDS.get(label, (label,))
        if not text or "\ufffd" in text or code.upper() in seen:
            raise ValueError(f"Missing text, unknown glyph or repeated identifier {code}")
        seen.add(code.upper())
        counts.update(grades)
        yield grades, code, text
    expected = {"K" if n == 0 else str(n): v for n, v in enumerate(totals)}
    if counts != Counter(expected):
        raise ValueError(f"Unexpected grade counts {counts}")


def _sheet(body, name):
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True)
    try:
        for values in book[name].iter_rows(min_row=2, values_only=True):
            if any(v is not None for v in values):
                yield tuple(" ".join(str(v).split()) if v is not None else "" for v in values)
    finally:
        book.close()


def _with_part(stem, suffix, detail, code):
    if not stem or bool(suffix) != bool(detail):
        raise ValueError(f"Incomplete expectation {code}")
    return f"{stem} {detail}" if detail else stem


def _mo_ela(row, grade):
    code, suffix = row[1], row[11].lower()
    # Column L agrees with the full identifier in B. J incorrectly says g on
    # rows 386 and 566. The elementary PDF confirms f on pages 25 and 7.
    parts = [grade, row[3], row[5], row[7]]
    if suffix:
        parts.append(suffix)
    elif re.fullmatch(r"(?:[6-8]|9-10|11-12)\.W\.1\.A\.[ab]", code):
        # The two research expectations are separate complete sentences in K.
        parts.append(code[-1])
    if code != ".".join(parts):
        raise ValueError(f"Inconsistent Missouri literacy identifier {code}")
    return code, _with_part(row[10], suffix, row[12], code)


def _mo_math(row, grade):
    code, suffix, detail = row[10], row[9], row[13]
    if code != ".".join([grade, row[4], row[6], row[8] + suffix]) or suffix != row[12]:
        raise ValueError(f"Inconsistent Missouri math identifier {code}")
    if code == "8.EEI.A.2a":
        # The plain-text workbook loses the exponents shown on secondary PDF page 6.
        if "x2 = p and x3 = p" not in detail:
            raise ValueError("Review Missouri grade 8 exponents")
        detail = detail.replace("x2 = p and x3 = p", "x² = p and x³ = p")
    return code, _with_part(row[11], suffix, detail, code)


def _mo_science(row, grade):
    code = row[1].replace(" ", "")
    expected = ".".join([grade, row[5], row[7], row[9]])
    # DESE elementary PDF page 31 and the separate columns in the workbook
    # both retain the separator missing in the two full engineering codes.
    code = {"2.ETS1.B1": "2.ETS1.B.1", "4.ETS1B.1": "4.ETS1.B.1"}.get(code, code)
    if code != expected:
        raise ValueError(f"Inconsistent Missouri science identifier {code}")
    # The workbook repeats two resilience codes for interdependence. Secondary
    # PDF pages 12–13 distinguish the A and C components by task and heading.
    if code in {"6-8.LS2.C.1", "6-8.LS2.C.2"} and row[8] == "Interdependent Relationships in Ecosystems":
        code = f"6-8.LS2.A.{row[9]}"
    return code, row[10]  # Keep clarifications. Assessment boundaries are a separate column.


def _mo_social(row, grade):
    code = row[1].replace(" ", "")
    # Keep the publisher's full MLS code. The component column differs for
    # kindergarten economics and the grade 4 dispute resolution expectation.
    strand = row[3]
    if grade == "K" and strand == "E.4" and row[5] == "A":
        strand = "EG.4"
    elif code == "4.GS.3.B.a" and strand == "GS.2":
        strand = "GS.3"
    if code != ".".join([grade, strand, row[5], row[7]]):
        raise ValueError(f"Inconsistent Missouri social studies identifier {code}")
    return code, row[8]


def _missouri(body, subject, reader):
    def rows():
        # Do not turn the separate history/geography courses into grade assignments.
        tab = "K-5" if subject == "Social Studies" else "Sheet1"
        for row in _sheet(body, tab):
            if row[int(subject == "Mathematics")] != subject:
                raise ValueError(f"Expected Missouri {subject} workbook")
            grade = row[2].replace(" to ", "-")
            if subject == "Mathematics" and grade in {"A1", "G", "A2"}:
                continue
            code, text = reader(row, grade)
            yield grade, code, text
    return _checked(rows(), _MO_COUNTS[subject])


_IA_COUNTS = (42, 42, 41, 43, 44, 44, 41, 41, 41, 41, 41, 41, 41)
_IA_CODE = re.compile(r"\(((?:RL|RI|RF|WF|W|SL|L)\.\s*([K1-8]|9-10|11-12)\.(\d+))\)")
_IA_EMPTY = re.compile(r"\((?:Not applicable to literature|Begins in grade [234])\)")


def _ia_entries(body):
    # Numbered statements precede their identifiers. Carry lettered provisions
    # over page breaks and stop before the separate disciplinary literacy section.
    grade, parts = None, []
    for page, lines in _pages(body, 82, 14, 71):
        if page in {26, 32, 36, 43, 52, 61, 66}:  # Anchor standards and section divider
            continue
        for x, y, line in lines:
            if not 50 < y < 730:
                continue
            if round(x) in (36, 54) and parts:
                raise ValueError(f"Missing Iowa identifier before page {page} heading or item")
            if round(x) == 36:
                if line == "Kindergarten":
                    grade = "K"
                elif match := re.fullmatch(r"Grades? ([1-8]|9–10|11–12)", line):
                    grade = match[1].replace("–", "-")
            elif round(x) == 54 or parts:
                parts.append(line)
                text = _join(parts)
                if match := _IA_CODE.search(text):
                    code = match[1].replace(" ", "")
                    number = match[3] + ". "
                    if match[2] != grade or not text.startswith(number):
                        raise ValueError(f"Misplaced Iowa identifier {code} on page {page}")
                    statement = text[len(number):match.start()].strip()
                    if not _IA_EMPTY.fullmatch(statement):
                        yield grade, code, statement
                    parts = []
    if parts:
        raise ValueError("Unfinished Iowa statement")


_IA_MATH_COUNTS = (26, 24, 29)
_IA_MATH_PAGES = {"K": range(19, 24), "1": range(26, 31), "2": range(33, 39)}
_IA_MATH = re.compile(r"([K12]\.[A-Z]+\.(?:IA\.)?[A-Z]\.\d+)\s+(.+)")


def _ia_math_entries(body):
    # K–2 have plain-text quantities. Later grades need stacked fraction readers.
    for grade, pages in _IA_MATH_PAGES.items():
        for page, lines in _pages(body, 178, pages.start, pages.stop - 1):
            groups = {}
            parts = None
            for x, _, line in lines:
                if not 38 <= round(x) <= 84:
                    parts = None  # Skip domain headings, rigor and practice columns.
                elif match := _IA_MATH.fullmatch(line):
                    code, text = match.groups()
                    if code[0] != grade or code in groups:
                        raise ValueError(f"Misplaced Iowa math identifier {code} on page {page}")
                    if code == "2.MD.IA.C.2":
                        # This table row joins the adjacent rigor column in PDF text order.
                        text = text.removesuffix(" Conceptual")
                    groups[code] = parts = [text]
                elif parts is None:
                    raise ValueError(f"Unassigned Iowa math text on page {page}")
                else:
                    parts.append(line)
            for code, parts in groups.items():
                yield grade, code, _join(parts)


_ID_COUNTS = (21, 21, 27, 29, 29, 30, 29, 29, 29, 27, 27, 27, 27)
_ID_SUBSTRANDS = {
    "FR": ("PC", "PA", "PH"), "RC": ("TC", "V", "TE", "RF", "L", "NF"),
    "VD": ("WB", "AV"), "RS": ("IP", "DR"), "W": ("RW", "HWK"),
    "ODC": ("OC", "DC"), "GC": ("GU", "M"),
}


def _id_entries(body):
    # Page 9 gives the coding scheme. Use the grade/strand at the top right,
    # the parenthesized sub-strand and the numbered statement, retaining subparts.
    entries = {}
    grade = strand = sub = parts = None
    for page, lines in _pages(body, 61, 10, 61):
        for x, y, line in lines:
            if y > 730:
                continue
            if page == 61 and line == "References":
                break
            if line == "Kindergarten" or re.fullmatch(r"Grades? (?:[1-8]|9/10|11/12)", line):
                grade = "K" if line == "Kindergarten" else line.split()[-1]
                strand = sub = parts = None
            elif match := re.fullmatch(r"(K|[1-8]|9/10|11/12)\.([A-Z]+)-", line):
                if match[1] != grade:
                    raise ValueError(f"Misplaced Idaho literacy heading on page {page}")
                strand = match[2]
                sub = parts = None
            elif match := re.fullmatch(r".+ \(([A-Z]{1,4})\)", line):
                sub = match[1]
                if sub not in _ID_SUBSTRANDS.get(strand, ()):
                    raise ValueError(f"Misplaced Idaho literacy sub-strand on page {page}")
                parts = None
            elif round(x) <= 55 or line.endswith("Strand"):
                parts = None  # Notes about grade progression are outside the statement column.
            elif match := re.fullmatch(r"(\d+)\.\s+(.+)", line):
                code = f"{grade}.{strand}-{sub}.{match[1]}"
                if not sub or code in entries:
                    raise ValueError(f"Invalid Idaho literacy code {code}")
                entries[code] = parts = [match[2]]
            elif parts is not None:
                parts.append(line)
            else:
                raise ValueError(f"Unassigned Idaho literacy text on page {page}")
    for code, parts in entries.items():
        text = _join(parts)
        # Exclude nine future-grade slots and the two grades 9/10 writing
        # entries explicitly left to teacher discretion. Keep the printed slash.
        if (re.fullmatch(r"\(.+ begins? in grade [123]\.\)", text)
                or code in {"9/10.W-RW.2", "9/10.W-RW.4"} and text.endswith("discretion.)")):
            continue
        yield code.split(".")[0].replace("/", "-"), code, text


MIDWEST_READERS = {
    ("ID", "ELA"): lambda body: _checked(_id_entries(body), _ID_COUNTS),
    ("IA", "Math"): lambda body: _checked(_ia_math_entries(body), _IA_MATH_COUNTS),
    ("IA", "ELA"): lambda body: _checked(_ia_entries(body), _IA_COUNTS),
    ("MO", "ELA"): lambda body: _missouri(body, "ELA", _mo_ela),
    ("MO", "Math"): lambda body: _missouri(body, "Mathematics", _mo_math),
    ("MO", "Science"): lambda body: _missouri(body, "Science", _mo_science),
    ("MO", "Social Studies"): lambda body: _missouri(body, "Social Studies", _mo_social),
}
