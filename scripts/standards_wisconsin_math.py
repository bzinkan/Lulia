"""Content standards from Wisconsin DPI's March 2026 reissue of the 2021 mathematics PDF."""

from __future__ import annotations

import re

from scripts.standards_gulf import _join


# Physical PDF page (cover = 1) and numbered standard counts per content table
# page. Excludes introductions, practice standards, appendices and high school.
# The HS pathway labels on p.137 describe years of study, not numbered grades.
_TABLES = {
    "K": (41, (5, 3, 5, 4, 6)),
    "1": (49, (4, 3, 3, 3, 4, 3)),
    "2": (58, (4, 4, 5, 6, 4, 3)),
    "3": (67, (3, 3, 2, 3, 3, 4, 3, 1, 2)),
    "4": (79, (4, 2, 6, 2, 1, 4, 4, 3, 3)),
    "5": (91, (3, 4, 3, 3, 3, 1, 2, 3, 4)),
    "6": (108, (3, 5, 1, 2, 4, 5, 4, 5)),
    "7": (119, (3, 2, 1, 4, 6, 4, 3, 1)),
    "8": (130, (2, 6, 2, 5, 5, 4, 4)),
}
_CODE = re.compile(r"M\.([K1-8])\.[A-Z]+\.[A-Z]\.[1-9]\d?")
_RAISED = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


def _line(spans):
    parts = []
    for span in spans:
        text = span["text"]
        if "\ufffd" in text:
            raise ValueError("Wisconsin math unreadable text")
        # Flattening the spans loses distinctions such as 3² vs 32.
        if span["flags"] & 1 and text.strip():
            if not re.fullmatch(r"-?[0-9]+", text.strip()):
                raise ValueError("Wisconsin math unexpected exponent")
            text = text.translate(_RAISED)
        parts.append(text)
    return "".join(parts).strip()


def _lines(page):
    for block in page.get_text("dict", flags=3)["blocks"]:
        for line in block["lines"]:
            x, y = line["bbox"][:2]
            if y < 550 and (text := _line(line["spans"])):
                yield round(x), round(y), text


def _table(number, grade, lines):
    # DPI writes cells in tagged order. Some fragments within a Standard cell
    # are out of reading order (pp.42 and 50). Sort *within* each cell only:
    # on p.124 the Notation sits below the first line of its statement.
    cells = {}
    column = None
    in_table = False
    code = None
    legacy = False
    for x, y, text in lines:
        # Some adjacent headers are combined into one extracted line.
        if (x < 175 and text == "Cluster Statement Notation") or (175 <= x < 245 and text == "Notation"):
            if legacy or column is not None:
                raise ValueError(f"Check Wisconsin table header on page {number}")
            column = y
            code = None
            continue
        if x < 175:
            continue  # Cluster statements and domain-level guidance.
        if x < 245:
            if legacy:
                if not re.fullmatch(rf"{grade}\.[A-Z]+\.[A-Z]\.\d\]", text):
                    raise ValueError(f"Check Wisconsin 2010 reference on page {number}")
                legacy = False
                continue
            if code and text == "[WI.2010.":
                legacy = True
                continue
            if (number, text) == (109, "M .6.NS.B.2"):
                text = "M.6.NS.B.2"
            match = _CODE.fullmatch(text)
            if not match or match[1] != grade or not in_table or column is not None or text in cells:
                raise ValueError(f"Check Wisconsin math notation on page {number}")
            code = text
            cells[code] = []
        elif text == "Standard" and column == y:
            column = None
            in_table = True
        elif code is None or text == "Standard":
            raise ValueError(f"Unassigned Wisconsin statement on page {number}")
        else:
            cells[code].append((y, x, text))
    if legacy or column is not None or not cells or not all(cells.values()):
        raise ValueError(f"Incomplete Wisconsin table on page {number}")
    # Preserve examples and lettered clauses with the printed identifier.
    return {key: _join(text for _, _, text in sorted(parts)) for key, parts in cells.items()}


def wisconsin_math(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 239 or doc.metadata.get("title") != "Wisconsin Standards for Mathematics":
            raise ValueError("Check Wisconsin math publication")
        for grade, (start, counts) in _TABLES.items():
            label = "Kindergarten" if grade == "K" else f"Grade {grade}"
            seen = set()
            for number, count in enumerate(counts, start):
                lines = list(_lines(doc[number - 1]))
                if number == start and not any(t == f"{label} Content Standards" for _, _, t in lines):
                    raise ValueError(f"Check Wisconsin grade heading on page {number}")
                table = _table(number, grade, lines)
                if len(table) != count or seen.intersection(table):
                    raise ValueError(f"Check Wisconsin grade {grade} identifiers on page {number}")
                seen.update(table)
                for code, statement in table.items():
                    yield (grade,), code, statement
