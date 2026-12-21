"""North Dakota grade statements from the English and social studies PDFs."""

from __future__ import annotations

import re

_ELA_BANDS = {
    "Kindergarten": ("K", 34), "First Grade": ("1", 31), "Second Grade": ("2", 31),
    "Third Grade": ("3", 33), "Fourth Grade": ("4", 35), "Fifth Grade": ("5", 35),
    "Sixth Grade": ("6", 27), "Seventh Grade": ("7", 27), "Eighth Grade": ("8", 27),
    "Ninth and Tenth Grades": ("9-10", 27), "Eleventh and Twelfth Grades": ("11-12", 27),
}
_ELA_CODE = re.compile(r"((K|[1-8]|9-10|11-12)\.(?:C|F|W|R|L|IR)\.\d+[ab]?)\.?\s+(.+)")
_ELA_HEADING = re.compile(
    r"[A-Z ]+ \([A-Z]+\)|Print Concepts|Phonological and Phonemic Awareness|Phonics and Word Study|"
    r"Fluency|Foundations of Writing|Presentational Communication|Collaboration|Comprehension|"
    r"Text Analysis|Text Types and Structure|Writing Process and Craft|Language Usage \(L\)"
)
_SOCIAL_BANDS = {"K_2": ("K", "1", "2"), "3_5": ("3", "4", "5")}
_SOCIAL_CODE = re.compile(r"(([CEGH])\.(K_2|3_5)\.(\d+))\s+(.+)")
# Grade-band lists end where the repeated teaching tables begin.
_SOCIAL_PAGES = {11: ("C", 316, (7, 7)), 13: ("E", 307, (5, 8)),
                 15: ("G", 261, (2, 8)), 17: ("H", 313, (5, 10))}


def _pages(body, pages):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for page in pages:
            yield page, pdf[page - 1].get_text("blocks")


def _lines(blocks):
    for block in blocks:
        for line in block[4].splitlines():
            if line.strip():
                yield line.strip()


def _ela_page(page, lines):
    labels = [line for line in lines if line in _ELA_BANDS]
    if len(labels) != 1:
        raise ValueError(f"Check North Dakota ELA grade on page {page}")
    band, _ = _ELA_BANDS[labels[0]]
    grades = tuple(band.split("-"))  # High school standards have two consecutive grades.
    # Lettered subparts and bulleted examples stay with their parent. Exclude
    # mastery notices, explanatory footnotes and the later progression tables.
    code, text = None, ""
    for line in [*lines, ""]:
        match = _ELA_CODE.fullmatch(line)
        if match or not line or _ELA_HEADING.fullmatch(line) or line.startswith(("Standard ", "Standards ", "*")):
            if code:
                yield grades, code, text
                code = None
            if match:
                code, printed, text = match.groups()
                if printed != band:
                    raise ValueError(f"{code}: grade differs from North Dakota ELA page {page}")
        elif code:
            text += ("" if text.endswith("-") else " ") + line


def _ela(body):
    counts = dict.fromkeys(dict(_ELA_BANDS.values()), 0)
    for page, blocks in _pages(body, range(10, 41)):
        for grades, code, text in _ela_page(page, list(_lines(blocks))):
            counts["-".join(grades)] += 1
            yield grades, code, text
    if counts != dict(_ELA_BANDS.values()):
        raise ValueError("Check North Dakota ELA grade totals")


def _social(body):
    for page, blocks in _pages(body, _SOCIAL_PAGES):
        strand, bottom, expected = _SOCIAL_PAGES[page]
        counts = dict.fromkeys(_SOCIAL_BANDS, 0)
        rows = _lines(block for block in blocks if round(block[1]) < bottom)
        code, band, text = None, "", ""
        for line in [*rows, ""]:
            match = _SOCIAL_CODE.fullmatch(line)
            if match or not line:
                if code:
                    yield _SOCIAL_BANDS[band], code, text.removesuffix("♦").rstrip()
                if match:
                    code, area, band, number, text = match.groups()
                    counts[band] += 1
                    if area != strand or str(counts[band]) != number:
                        raise ValueError(f"{code}: check North Dakota social studies list on page {page}")
            elif code:
                text += " " + line
        if tuple(counts.values()) != expected:
            raise ValueError(f"Check North Dakota social studies totals on page {page}")


DAKOTA_READERS = {
    ("ND", "ELA"): _ela,
    ("ND", "Social Studies"): _social,
}
