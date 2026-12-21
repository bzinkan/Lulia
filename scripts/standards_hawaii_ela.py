"""Read Hawaiʻi DOE's 2025–26 ELA grade columns from the published Word export."""

from __future__ import annotations

from collections import Counter
from io import BytesIO
import re
from xml.etree import ElementTree
from zipfile import ZipFile


_COUNTS = dict(zip("K12345678", (42, 42, 41, 40, 40, 40, 36, 36, 36), strict=True))
_COUNTS.update({"9/10": 35, "11/12": 35})
_CODE = re.compile(r"(K|[1-8]|9/10|11/12)\.(?:RF|RI|RL|WF|W|SL|L)\.\d+")


def _cell(cell):
    # The lettered requirements and integrated skills belong to the enclosing
    # standard. Keep all paragraphs in reading order, including nested tables.
    parts = []
    for p in cell.findall(".//{*}p"):
        text = "".join(el.text or "" for el in p.findall(".//{*}t"))
        text = " ".join(text.split())
        if text and text != "Return to Table of Contents":
            parts.append(text)
    return " ".join(parts)


def _grade_table(table):
    rows = table.findall("{*}tr")
    headers = [_cell(cell) for cell in rows[0].findall("{*}tc")]
    grades = ["/".join(re.findall(r"K|\d+", header)) for header in headers]
    if not grades or not set(grades) <= _COUNTS.keys():
        raise ValueError("Unknown Hawaiʻi ELA grade column")

    records, current = [], []
    for row in rows[1:]:
        cells = [_cell(c) for c in row.findall("{*}tc")]
        if len(cells) <= len(grades):
            continue  # Repeated grade headers and section titles.
        if not cells[0]:
            # RI.2 and W.6 use separate follow-up rows. The coding cell is
            # vertically merged. Some grades have no lettered part on that row.
            if not any(cells):
                continue
            widths = [len(cells) // len(grades)] * len(grades)
            if grades == ["K", "1", "2"] and len(cells) == 8:
                widths = [2, 3, 3]
            if sum(widths) != len(cells) or len(current) != len(grades):
                raise ValueError("Unmatched Hawaiʻi ELA continuation")
            start = 0
            for n, width in enumerate(widths):
                if cells[start] or width not in (2, 3):
                    raise ValueError("Misaligned Hawaiʻi ELA continuation")
                current[n][2].extend(filter(None, cells[start + 1:start + width]))
                start += width
            continue
        if len(cells) != 2 * len(grades):
            raise ValueError("Unexpected Hawaiʻi ELA row width")
        current = []
        for n, grade in enumerate(grades):
            code, text = cells[2 * n:2 * n + 2]
            match = _CODE.fullmatch(code)
            if not match or match[1] != grade or not text:
                raise ValueError(f"Missing or misaligned Hawaiʻi ELA statement {code}")
            current.append((grade, code, [text]))
        records.extend(current)
    for grade, code, parts in records:
        text = " ".join(parts)
        if not text.startswith("(Not addressed in "):
            yield tuple(grade.split("/")), code, text


def hawaii_ela(body):
    with ZipFile(BytesIO(body)) as package:
        document = ElementTree.fromstring(package.read("word/document.xml"))
    tables = document.findall(".//{*}body/{*}tbl")
    # The first seven tables are the index and ungraded anchor statements.
    rows = [row for table in tables[7:] for row in _grade_table(table)]
    codes = [code for _, code, _ in rows]
    if len(codes) != len(set(codes)) or Counter(c.split(".")[0] for c in codes) != _COUNTS:
        raise ValueError("Incomplete Hawaiʻi ELA grade tables")
    return rows
