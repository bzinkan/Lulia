"""Read Wyoming's adopted 2012 ELA grade tables, including their lettered skills."""
from __future__ import annotations

import re


# Physical PDF pages. The first ten pages of the Wyoming file precede the
# adopted text. Ignore college readiness anchors and content-area literacy.
_PAGES = {
    "RL": (21, 22, 46, 47, 48), "RI": (23, 24, 49, 50), "RF": (25, 26, 27),
    "W": (29, 30, 31, 52, 53, 54, 55, 56, 57), "SL": (33, 34, 59, 60),
    "L": (36, 37, 38, 39, 62, 63, 64, 65),
}
_COLUMNS = {
    ("K", "1"): (77, 401), ("K", "1", "2"): (77, 293, 509),
    ("3", "4", "5"): (77, 293, 509), ("6", "7", "8"): (77, 293, 509),
    ("9-10", "11-12"): (77, 401),
}
_BANDS = {"9-10": ("9", "10"), "11-12": ("11", "12")}


def _lines(page):
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block["lines"]:
            spans = line["spans"]
            text = " ".join("".join(s["text"] for s in spans).split())
            if text:
                yield text, round(line["bbox"][0]), round(line["bbox"][1]), spans[0]["font"]


def _table(strand, lines):
    if {s.upper() for s, x, y, _ in lines if x > 660 and y < 80} != {strand}:
        raise ValueError(f"Check Wyoming {strand} page label")
    headings = []
    floor = 0
    for text, _, y, font in lines:
        if font != "Gotham-Bold" or y <= 50:
            continue
        if text == "Kindergartners:":
            headings.append("K")
        elif match := re.fullmatch(r"Grades? ([1-8]|9–10|11–12) students:", text):
            headings.append(match[1].replace("–", "-"))
        else:
            raise ValueError("Unexpected Wyoming grade heading")
        floor = max(floor, y)
    margins = _COLUMNS.get(tuple(headings))
    if not margins:
        raise ValueError("Check Wyoming grade columns")
    rows = []
    left = None
    for text, x, y, font in lines:
        # Do not include section headings or the sound notation footnote on p. 25.
        if x == 30 or y <= floor or font == "Gotham-Medium" or (x == 72 and y >= 524):
            continue
        if font not in {"Gotham-Book", "Gotham-BookItalic"}:
            raise ValueError("Unexpected Wyoming table style")
        if match := re.fullmatch(r"([1-9]|10)\.", text):
            col = min(range(len(margins)), key=lambda i: abs(x - margins[i]))
            if abs(x - margins[col]) > 10:
                raise ValueError("Check Wyoming standard number placement")
            rows.append((headings[col], match[1], []))
            left = x
        elif left is not None and left <= x <= left + 50:
            rows[-1][2].append(text)
        else:
            raise ValueError("Detached text in Wyoming grade table")
    for label, number, parts in rows:
        statement = "".join(p if p.endswith("-") else p + " " for p in parts).strip()
        if not statement:
            raise ValueError("Missing Wyoming grade statement")
        if re.fullmatch(r"\((?:Not applicable to literature|Begins in grade [234])\)", statement):
            continue
        yield _BANDS.get(label, (label,)), f"{strand}.{label}.{number}", statement


def wyoming_ela(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 76 or "WYOMING LANGUAGE ARTS" not in doc[0].get_text():
            raise ValueError("Expected Wyoming's 2012 ELA publication")
        for strand, pages in _PAGES.items():
            for number in pages:
                yield from _table(strand, list(_lines(doc[number - 1])))
