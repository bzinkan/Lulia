"""Pennsylvania Core. Read the Department's 2014 grade columns, omitting assessment references."""
from __future__ import annotations

import re

# The 2014 SAS PDFs give some codes unusual punctuation. Keep what the teacher
# can actually find in the document and leave possible aliases for review.
_CODE = re.compile(r"C{1,2}\.([12])\.[1-5]\.(PreK|PK|K|9–10|11–12|[1-8]|HS)\.?[A-Z](?:\.\d+)?")
_ASSESSMENT = re.compile(r"(?:[ME]0\d|[A-Z]\d\.|L\.[NF]\.|G\.\d|M\d\d\.|C\.[EP]\.)")
_LAYOUTS = {
    # (subject, PDF length): first and last table pages, expected count of eligible cells
    ("Math", 17): (5, 16, 104),
    ("ELA", 33): (4, 33, 332),
    ("ELA", 30): (4, 30, 270),
}


def _lines(page):
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block["lines"]:
            x, y = line["bbox"][:2]
            if line["dir"][0] < 0.9 or x < 66 or y > 546:
                continue
            raw = "".join(span["text"] for span in line["spans"])
            text = " ".join(raw.lstrip("•\uf0b7 ").split())
            if text and text != "Intentionally Blank":
                yield round(x, 1), round(y, 1), text


def _cells(lines, subject):
    # Table boundaries vary from page to page. A code starts a new cell
    # in its own column. Bullet text can be indented inside that column.
    latest, cells = {}, []
    for x, y, text in sorted(lines, key=lambda v: (round(v[1]), v[0])):
        if match := _CODE.fullmatch(text):
            if match[1] != ("2" if subject == "Math" else "1"):
                raise ValueError("Unexpected Pennsylvania subject")
            if match[2] in ("PreK", "PK", "HS"):
                continue
            col = next((c for c in latest if abs(c - x) < 8), x)
            latest[col] = (tuple(match[2].split("–")), text, [])
            cells.append(latest[col])
        elif latest and not _ASSESSMENT.match(text):
            col = min(latest, key=lambda c: abs(c - x))
            if abs(col - x) < 48:
                latest[col][2].append(text)
    for grades, code, parts in cells:
        text = ""
        for part in parts:
            join = text.endswith(("-", "/")) and not part.startswith(("and ", "or "))
            text += ("" if not text or join else " ") + part
        if len(text) < 15 or not (text.endswith((".", ".)")) or code == "CC.1.4.2.Q"):
            raise ValueError(f"{code}: incomplete Pennsylvania standard")
        yield grades, code, text


def _read(body, subject):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        layout = _LAYOUTS.get((subject, len(doc)))
        title = " ".join(doc[0].get_text().split())
        if not layout or ("Mathematics" if subject == "Math" else "English Language Arts") not in title:
            raise ValueError("Unexpected Pennsylvania Core document")
        first, last, expected = layout
        cells = [row for n in range(first - 1, last) for row in _cells(_lines(doc[n]), subject)]
        if len(cells) != expected:
            raise ValueError("Incomplete Pennsylvania table")
        return cells


def pennsylvania_math(body):
    return _read(body, "Math")


def pennsylvania_ela(body):
    return _read(body, "ELA")


PENNSYLVANIA_READERS = {("PA", "Math"): pennsylvania_math, ("PA", "ELA"): pennsylvania_ela}
