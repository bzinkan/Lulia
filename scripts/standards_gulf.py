"""Offline readers for agency editions from Alabama, Louisiana and Mississippi. See STANDARDS_REVIEW.md."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
import re
from zipfile import ZipFile


_GRADES = "K12345678"
_AL_SCIENCE = ((27, 29, 11), (30, 31, 9), (32, 33, 11), (39, 42, 15), (44, 47, 15),
               (49, 51, 15), (57, 60, 11), (62, 65, 17), (66, 69, 18))
_LA_SCIENCE = (10, 9, 11, 15, 14, 13, 19, 16, 19)
_LA_FOLDER = "k-12-louisiana-student-standards-for-science"


def _pages(body, first, last, *, whole_file=False):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) < last or (whole_file and len(doc) != last):
            raise ValueError("Check publication page count")
        for number in range(first, last + 1):
            lines = []
            for block in doc[number - 1].get_text("dict", flags=3)["blocks"]:
                for line in block["lines"]:
                    text = "".join(part["text"] for part in line["spans"]).replace("\u200b", "").strip()
                    if "\ufffd" in text:
                        raise ValueError(f"Unrecognized character on page {number}")
                    if text:
                        x, y = line["bbox"][:2]
                        lines.append((x, y, round(line["spans"][0]["size"]), text))
            yield number, lines


def _join(parts):
    # Keep hyphens in compounds divided at line breaks.
    return " ".join(re.sub(r"-\n", "-", "\n".join(parts)).split())


def _al_science(body):
    for grade, (start, end, expected) in zip(_GRADES, _AL_SCIENCE, strict=True):
        title = "Kindergarten" if grade == "K" else f"Grade {grade}"
        index = 0
        for page, lines in _pages(body, start, end):
            if not any(y < 50 and x > 600 and text == title for x, y, _, text in lines):
                raise ValueError(f"Check Alabama grade on page {page}")
            rows = []
            for x, y, size, text in lines:
                # Center column, excluding first-page introductions, 18 pt topic
                # headings, outside concept columns and page furniture.
                if not (160 <= x <= 263 and 60 < y < 550 and size in (11, 12)):
                    continue
                entry = re.fullmatch(r"(\d+)\.\s*(.*)", text)
                if entry:
                    index += 1
                    if x > 175 or entry[1] != str(index):
                        raise ValueError(f"Check Alabama numbering on page {page}")
                    # The grade prefix is a catalog key. Only the integer is printed.
                    rows.append((f"{grade}.{index}", []))
                    text = entry[2]
                if rows and text:
                    rows[-1][1].append(text)
            for code, parts in rows:
                statement = _join(parts)
                if (not statement or not statement[0].isupper() or
                        not statement.split("Example")[0].strip().endswith(".")):
                    raise ValueError(f"Check Alabama wording for {code}")
                yield (grade,), code, statement
        if index != expected:
            raise ValueError(f"Check Alabama science count for grade {grade}")


def _la_expectation(grade, page, lines):
    headings = [text for _, _, _, text in lines]
    codes = [text for x, y, _, text in lines if x > 600 and 45 < y < 67]
    if (len(codes) != 1 or "MARCH 2017" not in headings or
            not any(text == grade and y < 32 for _, y, _, text in lines) or
            headings.count("Performance Expectation") != 1 or headings.count("Clarification Statement") != 1):
        raise ValueError(f"Check Louisiana grade {grade} science headers on page {page}")
    code = codes[0]
    prefix = f"{grade}-MS-" if grade in "678" else f"{grade}-"
    # The primary publication prints an extra hyphen on kindergarten p. 5.
    if (grade, page) == ("K", 5):
        valid = code == "K-LS-1-1"
    else:
        valid = re.fullmatch(prefix + r"(?:PS|LS|ESS)\d-\d+", code)
    if not valid:
        raise ValueError(f"Check Louisiana science code {code} for grade {grade}")
    start = headings.index("Performance Expectation") + 1
    end = headings.index("Clarification Statement")
    cells = lines[start:end]
    if not cells or any(abs(x - 274) > 1 for x, _, _, _ in cells) or not cells[-1][3].endswith("."):
        raise ValueError(f"Check Louisiana performance expectation for {code}")
    return code, _join(headings[start:end])


def _la_science(body):
    # Only the grade-specific PDFs. The bundle also includes course, appendix
    # and metadata files, which are never extracted to the filesystem.
    with ZipFile(BytesIO(body)) as bundle:
        for grade, count in zip(_GRADES, _LA_SCIENCE, strict=True):
            label = "Kindergarten" if grade == "K" else f"Grade {grade}"
            index = 0 if grade == "K" else int(grade)
            name = f"{_LA_FOLDER}/{index:02d} Science Standards - {label}.pdf"
            if bundle.namelist().count(name) != 1:
                raise ValueError(f"Check Louisiana grade file {name}")
            seen = set()
            for page, lines in _pages(bundle.read(name), 1, count, whole_file=True):
                code, text = _la_expectation(grade, page, lines)
                if code in seen:
                    raise ValueError(f"Repeated Louisiana science code {code}")
                seen.add(code)
                yield (grade,), code, text


_ELA_SECTIONS = {
    "Reading Standards for Literature": ("RL", 10),
    "Reading Standards for Informational Text": ("RI", 10),
    "Reading Standards for Foundational Skills": ("RF", 4),
    "Writing Standards": ("W", 10),
    "Speaking and Listening Standards": ("SL", 6),
    "Language Standards": ("L", 6),
}
_ELA_GRADES = (*_GRADES, "9-10", "11-12")
_ELA_STARTS = (4, 8, 13, 18, 23, 28, 33, 38, 43, 48, 53, 58)
_ELA_COUNTS = (41, 41, 40, 42, 43, 43, 41, 41, 41, 41, 41)


def _ela_grade(grade, pages):
    # The agency's code guide on page 3 uses strand, grade and statement number.
    # Preserve continuation lines across pages and all lettered subparts.
    title = "Kindergarten" if grade == "K" else f"Grade {grade}"
    if "-" in grade:
        title = "Grades " + grade.replace("-", " – ")
    sections = {}
    rows = parts = None
    for page, lines in pages:
        if not any(y < 75 and text == title for _, y, _, text in lines):
            raise ValueError(f"Check Louisiana ELA grade on page {page}")
        for x, y, _, text in lines:
            if not 87 <= y < 752:
                continue
            if text in _ELA_SECTIONS:
                strand, total = _ELA_SECTIONS[text]
                if strand in sections:
                    raise ValueError(f"Repeated Louisiana ELA strand {strand}")
                rows = sections[strand] = []
                parts = None
            elif x <= 43 and (entry := re.fullmatch(r"(\d+)\.\s*(.*)", text)):
                if rows is None or int(entry[1]) != len(rows) + 1 or len(rows) >= total:
                    raise ValueError(f"Check Louisiana ELA sequence on page {page}")
                parts = [entry[2]]
                rows.append(parts)
            elif x <= 43 and not re.match(r"[a-z]\. ", text):
                parts = None  # category heading or introductory paragraph
            elif parts is not None:
                parts.append(text)

    for strand, expected in _ELA_SECTIONS.values():
        if strand == "RF" and grade not in _GRADES[:6]:
            if strand in sections:
                raise ValueError(f"Unexpected reading foundations for grade {grade}")
            continue
        if len(sections.get(strand, ())) != expected:
            raise ValueError(f"Missing Louisiana ELA objectives in {strand}.{grade}")
        for index, fragments in enumerate(sections[strand], 1):
            statement = _join(fragments)
            if statement == "(Not applicable to literature)" or re.fullmatch(
                    r"(?:Begins|Mastered) in grade [1-4]\.?", statement):
                continue
            if not statement.endswith((".", ")")):
                raise ValueError(f"Check Louisiana ELA wording in {strand}.{grade}.{index}")
            yield tuple(grade.split("-")), f"{strand}.{grade}.{index}", statement


def _la_ela(body):
    for i, grade in enumerate(_ELA_GRADES):
        pages = _pages(body, _ELA_STARTS[i], _ELA_STARTS[i + 1] - 1)
        rows = list(_ela_grade(grade, pages))
        if len(rows) != _ELA_COUNTS[i]:
            raise ValueError(f"Check Louisiana ELA totals for {grade}")
        yield from rows


_SOCIAL_STARTS = (9, 12, 15, 18, 22, 26, 30, 35, 40, 47)
_SOCIAL_COUNTS = (23, 32, 27, 28, 19, 14, 12, 14, 17)


def _la_social(body):
    # Keep grade-level content and subparts. Separate SP tables introduce
    # grade bands, and the last chapters contain named high school courses.
    for i, grade in enumerate(_GRADES):
        rows = []
        for page, lines in _pages(body, _SOCIAL_STARTS[i], _SOCIAL_STARTS[i + 1] - 1):
            for x, y, _, text in lines:
                if y >= 710:
                    continue
                if text.startswith("●"):
                    entry = re.fullmatch(r"● ([K1-8]\.\d+) (.+)", text)
                    if not entry or entry[1] != f"{grade}.{len(rows) + 1}":
                        raise ValueError(f"Check Louisiana social studies sequence on page {page}")
                    rows.append((entry[1], [entry[2]]))
                elif rows and x >= 71:
                    rows[-1][1].append(text)
        if len(rows) != _SOCIAL_COUNTS[i]:
            raise ValueError(f"Check Louisiana social studies totals for {grade}")
        for code, parts in rows:
            yield (grade,), code, _join(parts)


# 7 Miss. Admin. Code, part 134 (2025), grade/course introductions included.
# Kindergarten has its own evidence checks for repeated identifiers.
_MS_SECTIONS = (
    (37, 45, 41), (46, 53, 40), (54, 64, 42), (65, 75, 43), (76, 86, 43),
    (88, 97, 41), (98, 107, 41), (108, 118, 41), (126, 136, 41),
    (137, 147, 41), (155, 166, 41), (167, 178, 41),
)


def _ms_entries(pages):
    """Read two-column tables in document order, including rows spanning page breaks."""
    rows, notes, starts = {}, {}, {}
    code = None
    for page, lines in pages:
        marker = None
        for x, y, _, text in lines:
            if not 55 < y < 720:
                continue
            if 70 <= x <= 74 and re.fullmatch(r"[A-Z]+\.(?:K|\d+)\.\d+", text):
                if text in rows:
                    raise ValueError(f"Repeated Mississippi ELA code {text} on page {page}")
                code = text
                rows[code] = []
                starts[code] = page
            elif 137 <= x <= 177 and text != "Standard":
                if code is None:
                    raise ValueError(f"Unscoped Mississippi ELA wording on page {page}")
                rows[code].append(text)
            elif 85 <= x <= 87:
                # Each note has its own marker and continuation in the left margin.
                if text[0] in "*^ǂ":
                    marker = text[0]
                    if marker in notes:
                        raise ValueError(f"Repeated Mississippi note on page {page}")
                    notes[marker] = []
                if not marker:
                    raise ValueError(f"Unscoped Mississippi note on page {page}")
                notes[marker].append(text)
    for code, parts in rows.items():
        statement = _join(parts)
        if _MS_PLACEHOLDER.fullmatch(statement):
            yield starts[code], code, statement
            continue
        if not re.search(r"[.)]\s*[*^ǂ]?$", statement) or not statement[0].isupper():
            raise ValueError(f"Check Mississippi ELA wording for {code}")
        for symbol in "*^ǂ":
            if symbol in statement:
                note = _join(notes.get(symbol, ()))
                if not note.endswith("."):
                    raise ValueError(f"Missing Mississippi footnote for {code}")
                statement += " " + (note[1:].strip() if statement.endswith(symbol) else note)
        yield starts[code], code, statement


_MS_PLACEHOLDER = re.compile(r"Not applicable to literature|Begins in Grade [234]|Not applicable in Grade [2-5]\.")
_MS_K_TITLES = {
    28: "Kindergarten", 29: "Reading Literature (RL)", 30: "Reading Informational Text (RI)",
    31: "Reading Foundational Skills (RF)", 32: "\uf084 Fluency", 33: "Writing (W)",
    34: "Speaking and Listening (SL)", 35: "Language (L)", 36: "Identifier",
}
# Each pair binds the literal statements on PDF pages 29 and 30, including
# the literature placeholder for RL.K.8. Never assign RI codes to these rows.
_MS_K_READINGS = {
    "RL.K.7": ("89b13a3e3f6a894723449930b744464f3b354d7d8255c5cb65d0432796367bc7",
               "9dfd9fe2781c633256833574900c6d3e757bcac0a9b7e5fc3abc37d2eae54d2d"),
    "RL.K.8": ("fbed0d615d6bdcae68d2483062fe83502daffdc0f3c066db34fafe321f14c0c2",
               "085c6d882d6aa5ef7e32162fddd642a820db0e35f0c6819843f6cab9ef4b036b"),
    "RL.K.9": ("e5aa0ad5d1f2c32b31b1ece20879c46368b98f6e7b6e57d328ee1c1dd830ab10",
               "cbe2786052524afac6969a6655af4ad540f369b642f41f5d7b3f9534bf7b3810"),
}
# The ordered (first page, identifier, text) list also protects the page
# break within L.K.5 and every column and placeholder outside reading.
_MS_K_DIGEST = "ff1033228ddb96b1f0df2b4af63b203d1be6fa8524bc3926b88fc488b624048d"


def _ms_tables(pages):
    for _, code, statement in _ms_entries(pages):
        yield code, None if _MS_PLACEHOLDER.fullmatch(statement) else statement


def ms_kindergarten_evidence(body):
    """Read all 46 printed rows in order, including five placeholder notices."""
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW, wording_digest

    name = "ms-ela-2025"
    if sha256(body).hexdigest() != PUBLICATIONS[name].sha256:
        raise ValueError("Check the Mississippi ELA publication")
    if not _MS_K_READINGS.keys() <= SOURCE_REVIEW.get(name, frozenset()):
        raise ValueError("Restore all three Mississippi kindergarten reading holds")
    pages = list(_pages(body, 28, 36))
    if [p for p, _ in pages] != list(_MS_K_TITLES):
        raise ValueError("Check Mississippi kindergarten page order")
    for page, lines in pages:
        if (not any(70 <= x <= 74 and 55 < y < 104 and text == _MS_K_TITLES[page] for x, y, _, text in lines)
                or (page != 28 and not any(x > 450 and y < 45 and text == "K I N D E R G A R T E N"
                                           for x, y, _, text in lines))):
            raise ValueError(f"Check Mississippi kindergarten heading on page {page}")
    # Do not weaken the normal duplicate guard. Read the two separate
    # tables independently and check both against their own page.
    rows = [row for section in (pages[1:2], pages[2:3], pages[3:]) for row in _ms_entries(section)]
    for code, (first, second) in _MS_K_READINGS.items():
        pair = [(p, wording_digest(text)) for p, printed, text in rows if printed == code]
        if pair != [(29, first), (30, second)]:
            raise ValueError(f"Check both Mississippi readings for {code} on pages 29 and 30")
    encoded = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(rows) != 46 or len({code for _, code, _ in rows}) != 43 or sha256(encoded).hexdigest() != _MS_K_DIGEST:
        raise ValueError("Check Mississippi kindergarten identifiers, pages and wording")
    return rows


def _ms_kindergarten(body):
    # One comparison slot per literal identifier. For RL.K.8 the only
    # substantive statement is on page 30. Both readings remain on hold.
    unique = {}
    for _, code, text in ms_kindergarten_evidence(body):
        if not _MS_PLACEHOLDER.fullmatch(text):
            unique.setdefault(code, text)
    if len(unique) != 39:
        raise ValueError("Check Mississippi kindergarten availability")
    for code, text in unique.items():
        yield ("K",), code, text


def _ms_ela(body):
    for grade, (first, last, count) in enumerate(_MS_SECTIONS, 1):
        pages = iter(_pages(body, first, last))
        _, introduction = next(pages)
        title = f"Grade {grade}" if grade <= 8 else "English " + ("I", "II", "III", "IV")[grade - 9]
        if not any(x < 100 and y < 105 and text == title for x, y, _, text in introduction):
            raise ValueError(f"Check Mississippi ELA introduction on page {first}")
        # Printed identifiers assign the grade even in English I–IV. Exclude
        # the separate literacy and writing chapters, electives and appendices.
        strands = (("RL", 10), ("RI", 10), ("RF", 4 if grade <= 5 else 0), ("W", 10), ("SL", 6), ("L", 6))
        expected = [f"{strand}.{grade}.{n}" for strand, length in strands for n in range(1, length + 1)]
        rows = list(_ms_tables(pages))
        if [code for code, _ in rows] != expected or sum(text is not None for _, text in rows) != count:
            raise ValueError(f"Check Mississippi ELA identifiers and availability for grade {grade}")
        for code, text in rows:
            if text is not None:
                yield (str(grade),), code, text
    yield from _ms_kindergarten(body)


GULF_READERS = {
    ("AL", "Science"): _al_science,
    ("MS", "ELA"): _ms_ela,
    ("LA", "Science"): _la_science,
    ("LA", "ELA"): _la_ela,
    ("LA", "Social Studies"): _la_social,
}
