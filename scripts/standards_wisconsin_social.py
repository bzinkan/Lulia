"""Read Wisconsin's published social studies performance indicators by printed grade suffix."""
from __future__ import annotations

import re


_BANDS = {"e": ("K", "1", "2"), "i": ("3", "4", "5"), "m": ("6", "7", "8"),
          "h": ("9", "10", "11", "12"), "K-1": ("K", "1"), "1-2": ("1", "2"),
          "3-4": ("3", "4"), "4-5": ("4", "5")}
_CODE = re.compile(r"\bSS\.(?:Inq|BH|Econ|Geog|Hist|PS)[1-5]\.[a-z]\.(K-1|1-2|3-4|4-5|[1-5eimh])(?=\s|$)")
_COUNTS = (8, 8, 12, 8, 4, 8, 8, 4, 4, 8, 8, 4, 8, 2, 4, 4, 8, 4, 4, 8, 12, 4, 8, 4, 8,
           0, 0, 0, 8, 12, 12, 16, 4, 4, 8, 4, 8, 8, 8)


def _page(number, blocks):
    cells = []
    for left, top, _, _, text, *_ in blocks:
        # The first-column heading and the first grade label share a text
        # block on pp. 36 and 55. The printed suffix still identifies the grade.
        match = _CODE.search(text)
        if match:
            if _CODE.search(text, match.end()):
                raise ValueError(f"Merged Wisconsin social studies cells on page {number}")
            cells.append((match[0], match[1], [text[match.end():]]))
        elif left >= 180 and top >= 148 and text.strip() and not text.startswith("Performance Indicators"):
            if not cells or "SS." in text:
                raise ValueError(f"Unassigned Wisconsin social studies text on page {number}")
            cells[-1][2].append(text)
    for code, suffix, parts in cells:
        # Keep teacher-provided, place-based and student-developed hyphenated.
        text = re.sub(r"govern-\s*\nment", "government", " ".join(parts))
        text = " ".join(re.sub(r"-\s*\n", "-", text).split())
        if not text or not text[0].isupper() or not text.endswith((".", ")")):
            raise ValueError(f"Check Wisconsin social studies text for {code}")
        yield _BANDS.get(suffix, (suffix,)), code, text


def wisconsin_social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 62 or "Grade bands of K-2" not in doc[17].get_text():
            raise ValueError("Check Wisconsin social studies grade guidance")
        for page, count in enumerate(_COUNTS, 24):
            if not count:  # Historical context and sample eras, not performance indicators
                continue
            rows = list(_page(page, doc[page - 1].get_text("blocks")))
            if len(rows) != count:
                raise ValueError(f"Wisconsin social studies count changed on page {page}")
            yield from rows


WISCONSIN_SOCIAL_READERS = {("WI", "Social Studies"): wisconsin_social}
