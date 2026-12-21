"""Vermont's adopted C3 Framework. Only indicators in the four core dimensions."""
from __future__ import annotations

import re

_BANDS = {"K-2": ("K", "1", "2"), "3-5": ("3", "4", "5"), "6-8": ("6", "7", "8"),
          "9-12": ("9", "10", "11", "12")}
# PDF page numbers. Include the printed K–2 placeholder in the raw page count.
_PAGES = {24: 8, 25: 12, 32: 24, 33: 16, 34: 15, 36: 8, 37: 27, 38: 15, 39: 8, 41: 12, 42: 12, 43: 12,
          44: 12, 46: 12, 47: 13, 48: 19, 49: 13, 54: 8, 55: 6, 60: 12, 61: 8, 62: 12}
_CODE = re.compile(r"(D(?:[134]|2\.(?:Civ|Eco|Geo|His))\.\d+\.(K-2|3-5|6-8|9-12))\.\s*")
_PLACEHOLDER = "D2.Civ.4.K-2"


def _indicators(page, blocks):
    """One block may contain several adjacent cells, including a 'Begins in' notice."""
    for block in blocks:
        for part in re.split(r"(?=D[1-4]\.)", block)[1:]:
            match = _CODE.match(part)
            if not match:
                raise ValueError(f"Vermont indicator label changed on page {page}")
            code, band = match.groups()
            text = part[match.end():].strip()
            if page == 32 and code == _PLACEHOLDER and not text:
                continue
            # These tables use end-of-line hyphens for typesetting. Preserve
            # embedded hyphens and exact punctuation inside each statement.
            text = " ".join(re.sub(r"(?<=\w)-[ \t]*\r?\n(?=[a-z])", "", text).split())
            if (not text or code == _PLACEHOLDER or not text[0].isupper() or not text.endswith(".")
                    or "Begins in grades" in text):
                raise ValueError(f"Vermont wording for {code} on page {page} needs review")
            yield _BANDS[band], code, text


def vermont_social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 114 or "Begins in grades 3–5" not in doc[31].get_text():
            raise ValueError("Check the published C3 Framework and grade limits")
        for number, count in _PAGES.items():
            blocks = [b[4] for b in doc[number - 1].get_text("blocks")]
            rows = list(_indicators(number, blocks))
            if len(rows) != count - (number == 32):
                raise ValueError(f"Vermont indicator count changed on page {number}")
            yield from rows


VERMONT_READERS = {("VT", "Social Studies"): vermont_social}
