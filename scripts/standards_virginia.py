"""Read West Virginia's four final state filings, restricted to graded sections."""
from __future__ import annotations

from functools import partial
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile


# Final Word documents attached to the active rules in the WV Secretary of
# State's register. The dates are effective dates, not submission dates.
_RULES = {
    "ELA": ("English Language Arts", "2520.1A", "August 10, 2020", (41,) * 13),
    "M": ("Mathematics", "2520.2B", "July 1, 2024", (25, 23, 27, 27, 28, 26, 29, 26, 31)),
    "S": ("Science", "2520.3C", "July 1, 2022", (13, 12, 14, 18, 16, 17, 21, 23, 19)),
    "SS": ("Social Studies", "2520.4", "July 1, 2025", (22, 23, 21, 23, 19, 28, 24, 24, 26)),
}
_ORDINALS = ("", "First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth")
_SUPERSCRIPT = str.maketrans("0123456789–-o", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁻°")
_VAL = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val"


def _heading(prefix, index):
    if prefix == "SS":
        return (_ORDINALS[index] + " Grade" if index else "Kindergarten") + " Standards"
    grade = f"Grade {index}" if index else "Kindergarten"
    return _RULES[prefix][0] + (" - " if prefix == "S" else " – ") + grade


def _numbers(prefix, index, count):
    # ELA includes numbered literacy foundations before the 41 Arabic numbers.
    if prefix == "ELA" and index < 9:
        yield from ("I", "II", "III", "IV", "V")[:5 if index < 2 else 3]
    yield from map(str, range(1, count + 1))


def _text(element):
    return " ".join("".join(t.text or "" for t in element.findall(".//{*}t")).split())


def _run(run):
    # Paragraph mark formatting doesn't delete a paragraph. Only omit text
    # struck out in the run itself. In SS.3.1 a deleted hyphen separates words.
    strike = run.find("{*}rPr/{*}strike")
    if strike is not None and strike.get(_VAL, "1") not in {"false", "0", "off"}:
        return " " if _text(run) == "-" else ""
    chunks = []
    for node in run:
        tag = node.tag.rsplit("}", 1)[-1]
        if tag == "t":
            chunks.append(node.text or "")
        elif tag == "tab":
            chunks.append(" ")
        elif tag == "noBreakHyphen":
            chunks.append("‑")
        elif tag not in {"rPr", "lastRenderedPageBreak"}:
            raise ValueError(f"Check West Virginia Word element {tag}")
    value = "".join(chunks)
    aligned = run.find("{*}rPr/{*}vertAlign")
    if aligned is not None and value.strip():
        if aligned.get(_VAL) != "superscript" or not re.fullmatch(r"(?:[–-]?[0-9]+|o|th|st)", value.strip()):
            raise ValueError("Check West Virginia superscript")
        value = value.translate(_SUPERSCRIPT)
    return value


def _statement(cell):
    # Retain each paragraph, including every bullet, example and instructional note.
    pieces = []
    for p in cell.findall("{*}p"):
        if any(n.tag.rsplit("}", 1)[-1] not in {"pPr", "r", "bookmarkStart", "bookmarkEnd", "proofErr"}
               for n in p):
            raise ValueError("Check West Virginia paragraph markup")
        pieces.append("".join(_run(run) for run in p.findall("{*}r")))
    return " ".join(" ".join(pieces).split())


def _west_virginia(body, *, prefix):
    with ZipFile(BytesIO(body)) as package:
        root = ET.fromstring(package.read("word/document.xml")).find("{*}body")
    if root is None:
        raise ValueError("Missing West Virginia document body")
    subject, policy, effective, counts = _RULES[prefix]
    intro = " ".join(_text(p) for p in list(root)[:20])
    if (f"STANDARDS FOR {subject.upper()} ({policy})" not in intro
            or f"1.4. Effective Date. -- {effective}." not in intro):
        raise ValueError("Check West Virginia policy or effective date")
    headings = {_heading(prefix, n): n for n in range(len(counts))}
    index, grade = -1, None
    expected = []
    for block in root:
        if block.tag.endswith("}p"):
            title = _text(block)
            if title in headings:
                if expected or headings[title] != index + 1:
                    raise ValueError(f"Check West Virginia grade order or missing standards before {title}")
                index += 1
                grade = str(index) if index else "K"
                expected = [f"{prefix}.{grade}.{n}" for n in _numbers(prefix, index, counts[index])]
            continue
        # Only the leading cells of standard tables contain grade identifiers.
        # Named high school courses, library media and Appendix A are separate.
        for row in block.findall("{*}tr"):
            cells = row.findall("{*}tc")
            if not cells:
                continue
            code = _text(cells[0])
            if not re.match(rf"^{prefix}\.(?:K|\d+)\.", code):
                continue
            if not expected or code != expected.pop(0) or len(cells) != 2:
                raise ValueError(f"Check West Virginia grade, sequence or table for {code}")
            statement = _statement(cells[1])
            if not statement or "\ufffd" in statement:
                raise ValueError(f"Check West Virginia wording for {code}")
            yield (grade,), code, statement
    if expected or index != len(counts) - 1:
        raise ValueError("Missing West Virginia grade or standard")


VIRGINIA_READERS = {
    ("WV", subject): partial(_west_virginia, prefix=prefix)
    for prefix, subject in (("ELA", "ELA"), ("M", "Math"), ("S", "Science"), ("SS", "Social Studies"))
}
