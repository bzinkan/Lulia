"""Verify Idaho's named secondary social studies tables against the pinned PDF.

From the project root, run python -m scripts.standards_idaho_courses <PDF>.
The CLI checks the installed fingerprints and never imports classroom data.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest


SOURCE = "id-social-2025"
INDEX = Path(__file__).resolve().parents[1] / "src/lms_agents/config/idaho_social_courses.json"

# The US History II table explicitly includes HT2 entries printed with the
# wider 6-12 prefix. Keep them in this course, with the printed identifiers.
_SECTIONS = {
    "World Geography": ("6-9", 28, 32, {"6-9.WG": (4, 16, 7, 1, 6, 3)}),
    "World History and Civilizations": ("6-9", 33, 36, {"6-9.WH": (12, 10, 5, 3, 4, 5)}),
    "United States History I": ("6-12", 37, 47, {"6-12.US1": 54, "6-12.HT1": 9}),
    "United States History II": ("9-12", 48, 56, {"9-12.US2": 48, "6-12.HT2": 9}),
    "American Government": ("9-12", 57, 63, {"9-12.GOV": 59}),
    "Economics": ("9-12", 64, 66, {"9-12.EC": 24}),
    "Foundations of Western Civilization": ("9-12", 68, 72, {"9-12.WC": 49}),
}

# Each continuation starts with a bullet before the next code on that page.
_CONTINUATIONS = {
    39: "6-12.US1.8", 40: "6-12.US1.14", 41: "6-12.US1.21", 42: "6-12.US1.24",
    43: "6-12.US1.28", 44: "6-12.US1.35", 45: "6-12.US1.41", 47: "6-12.US1.54",
    49: "9-12.US2.2", 50: "9-12.US2.10", 53: "9-12.US2.33", 54: "9-12.US2.39",
    58: "9-12.GOV.7",
}


def _codes(sequences):
    for prefix, counts in sequences.items():
        if isinstance(counts, int):
            yield from (f"{prefix}.{number}" for number in range(1, counts + 1))
        else:
            for i, count in enumerate(counts, 1):
                yield from (f"{prefix}.{i}.{number}" for number in range(1, count + 1))


def _lines(page):
    import pymupdf

    # Ignore the illustrated example rows above the real tables. The document
    # footer counts from page zero, whereas reader links use PDF page numbers.
    data = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
    for block in data["blocks"]:
        for line in block.get("lines", ()):
            x, y, _, _ = line["bbox"]
            text = " ".join("".join(s["text"] for s in line["spans"]).split())
            if text and y < 730:
                yield x, text


def _section(name, pages, expected):
    """Group material by the left-hand code column inside one course."""
    rows = {}
    continued = {}
    current = None
    first = True
    for number, lines in pages:
        if first:
            titles = {name, f"{name} Grades 9-12", f"{name} 9-12"}
            if not any(x < 75 and t in titles for x, t in lines):
                raise ValueError(f"Missing Idaho heading for {name}")
            first = False
        table = False
        for x, text in lines:
            if x < 75:
                table = False
            elif x < 100:
                if text == "Code":
                    table = True
                    continue
                if not table or text in rows:
                    raise ValueError(f"Duplicate or unmarked Idaho code on page {number}")
                current = text
                rows[current] = (number, [])
            elif text != "Standard":
                if not table or not current:
                    raise ValueError(f"Orphan Idaho description on page {number}")
                start, parts = rows[current]
                if number != start and number not in continued:
                    if (_CONTINUATIONS.get(number) != current or number != start + 1
                            or not text.startswith("•")):
                        raise ValueError(f"Check Idaho continuation on page {number}")
                    continued[number] = current
                parts.append(text)
        if number in _CONTINUATIONS and number not in continued:
            raise ValueError(f"Missing Idaho continuation on page {number}")
    if list(rows) != list(expected):
        raise ValueError(f"Check Idaho course boundaries and code order for {name}")
    result = {}
    for code, (number, parts) in rows.items():
        if not parts or parts[0].startswith("•"):
            raise ValueError(f"Missing Idaho statement for {code}")
        text = re.sub(r"(?<=\w)- (?=[A-Za-z])", "-", " ".join(parts))
        entry = {"page": number, "digest": wording_digest(text)}
        if continued.get(number + 1) == code:
            entry["through"] = number + 1
        result[code] = entry
    return result


def extract(body):
    import pymupdf

    source = PUBLICATIONS[SOURCE]
    if sha256(body).hexdigest() != source.sha256:
        raise ValueError("Idaho course PDF does not match the pinned edition")
    courses = {}
    with pymupdf.open(stream=body, filetype="pdf") as document:
        if len(document) != 73:
            raise ValueError("Incomplete Idaho social studies PDF")
        for name, (band, first, last, sequences) in _SECTIONS.items():
            pages = ((n, list(_lines(document[n - 1]))) for n in range(first, last + 1))
            courses[name] = {
                "grade_band": band, "statements": _section(name, pages, _codes(sequences)),
            }
    return {"source": SOURCE, "sha256": source.sha256, "courses": courses}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args()
    checked = extract(args.pdf.read_bytes())
    if checked != json.loads(INDEX.read_text(encoding="utf-8")):
        raise ValueError("Idaho course names, pages or statement wording changed")
    for name, course in checked["courses"].items():
        print(name, course["grade_band"], len(course["statements"]))


if __name__ == "__main__":
    main()
