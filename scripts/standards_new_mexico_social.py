"""Read the February 2022 New Mexico Social Studies Standards performance tables."""

from __future__ import annotations

import re


_HIGH = ("9", "10", "11", "12")
_GRADE_COUNTS = dict(zip("K12345678", (26, 24, 31, 30, 28, 33, 54, 79, 105), strict=True))
_COURSE_COUNTS = {"Civ": 49, "Econ": 58, "Geo": 33, "NMH": 45, "US": 136, "WH": 37, "ECI": 22}
_CODE = re.compile(r"([K1-8]|9-12[. ][a-zA-Z]+)\.(\d+)\.?\s+(.+)")


def _performance_column(lines):
    # Only the right-hand column contains performance statements. Anchor labels
    # often interrupt a wrapped sentence in the PDF's internal reading order.
    rows = []
    for _, x, text in sorted(lines):
        if not 208 <= x <= 225:
            # On p. 97 only, the bullet is part of the same line as the code.
            if x == 195 and text.startswith("● 9-12.WH.17. "):
                text = text[2:]
            else:
                continue
        if match := _CODE.fullmatch(text):
            prefix, number, body = match.groups()
            rows.append((prefix, int(number), [body]))
        elif rows and rows[-1][2][-1].endswith("-"):
            rows[-1][2][-1] += text
        elif rows:
            rows[-1][2].append(text)
        else:
            raise ValueError("Orphan New Mexico social studies continuation")
    if not rows:
        raise ValueError("Missing New Mexico performance standards")
    for prefix, number, parts in rows:
        grades = _HIGH if prefix.startswith("9-12") else (prefix,)
        yield grades, f"{prefix}.{number}", " ".join(parts)


def new_mexico_social(body):
    import pymupdf

    lines = []
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 105 or "February 2022" not in " ".join(doc[0].get_text().split()):
            raise ValueError("Unexpected New Mexico social studies edition")
        flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        for page in range(11, 102):
            # pp. 94–95 are optional World History topics without codes.
            if page in (94, 95):
                continue
            for block in doc[page].get_text("dict", flags=flags)["blocks"]:
                for line in block["lines"]:
                    x, y, *_ = line["bbox"]
                    text = "".join(span["text"] for span in line["spans"])
                    if text.strip():
                        lines.append(((page, y), round(x), " ".join(text.split())))
    # Economics 54 continues on the next page.
    rows = list(_performance_column(lines))

    counts = {**_GRADE_COUNTS, **{f"9-12.{course}": n for course, n in _COURSE_COUNTS.items()}}
    expected = {f"{prefix}.{n}" for prefix, size in counts.items() for n in range(1, size + 1)}
    # Keep both published space separators verbatim for individual review.
    for code in ("9-12.Civ.23", "9-12.US.131"):
        expected.remove(code)
        expected.add(code.replace(".", " ", 1))
    if len(rows) != len(expected) or {code for _, code, _ in rows} != expected:
        raise ValueError("Incomplete New Mexico social studies code sequence")
    return rows
