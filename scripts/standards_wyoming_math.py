"""Wyoming 2023 mathematics content standards, February 2025 emendation."""

import hashlib
import re

_SHA256 = "ae281c2903fdcc6dae8e49e3baad205b797e0b92b5ccc8f7af3aa513ab7cc74b"
_COUNTS = {"K": 11, "1": 10, "2": 11, "3": 9, "4": 12, "5": 11, "6": 14, "7": 12, "8": 12, "HS": 39}
_HEADING = re.compile(r"(Kindergarten|Grade [1-8]|High School) Math Content & Performance Standards")
_ITEM = re.compile(r"([A-Z1-8]\.[A-Z]+\.\d+)([a-z]?)(?: (.*))?")


def _lines(doc):
    import pymupdf

    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for page in range(4, 35):
        parts = []
        for block in doc[page].get_text("dict", flags=flags)["blocks"]:
            for line in block.get("lines", []):
                text = " ".join("".join(s["text"] for s in line["spans"]).split())
                x, y = map(round, line["bbox"][:2])
                if text and y < 755:
                    parts.append((y, x, text))
        # 4.NF.3b has three separate text objects on the same baseline.
        for _, x, text in sorted(parts):
            yield x, text


def _read(lines):
    grade = current = None
    groups = {}
    seen = set()
    for x, text in lines:
        if heading := _HEADING.fullmatch(text):
            title = heading[1]
            grade = {"Kindergarten": "K", "High School": "HS"}.get(title, title[-1])
            current = None
        elif item := _ITEM.fullmatch(text):
            stem, letter, first = item.groups()
            code = stem + letter
            if not grade or (grade == "HS" and stem[0] in "K12345678"):
                raise ValueError("Unexpected Wyoming mathematics scope")
            if (grade != "HS" and stem[0] != grade) or code in seen:
                raise ValueError("Misplaced or duplicate Wyoming mathematics code")
            seen.add(code)
            items = groups.setdefault(grade, {})
            # The two time/money statements have no printed parent.
            if letter and stem != "1.MD.3":
                if stem not in items:
                    raise ValueError("Orphan Wyoming mathematics subpart")
                current = items[stem]
                current.append(code)
            else:
                current = items[code] = []
            if first:
                current.append(first)
        elif x < 92 or text.startswith("\u2022"):
            # Domain headings and performance level descriptors are separate.
            current = None
        elif current is not None:
            current.append(text)

    for grade, items in groups.items():
        scope = ("9", "10", "11", "12") if grade == "HS" else (grade,)
        for code, parts in items.items():
            if not parts:
                raise ValueError("Empty Wyoming mathematics statement")
            yield scope, code, " ".join(parts)


def wyoming_math(body):
    import pymupdf
    from collections import Counter

    if hashlib.sha256(body).hexdigest() != _SHA256:
        raise ValueError("Unexpected Wyoming mathematics edition")
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        rows = list(_read(_lines(doc)))
    if Counter("HS" if len(scope) > 1 else scope[0] for scope, _, _ in rows) != _COUNTS:
        raise ValueError("Incomplete Wyoming mathematics edition")
    return rows
