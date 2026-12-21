"""Read the Minnesota Department of Education's 2019 science benchmark tables."""
from __future__ import annotations

from collections import Counter
import re


_CODE = re.compile(r"([0-9])([EPLC])(?:\.\d+){4}")
_COURSES = {"E": "EarthandSpaceScience", "L": "LifeScience", "C": "Chemistry", "P": "Physics"}
_COUNTS = dict(zip("K12345678", (12, 12, 11, 11, 13, 14, 15, 20, 22), strict=True))
_COURSE_COUNTS = {"9E": 21, "9L": 20, "9C": 16, "9P": 14}


def _benchmarks(lines):
    # Page 6 is an instructional example. On the following pages align each
    # grade cell with the corresponding benchmark by the top of the table row.
    labels, cells = [], []
    for y, x, text in sorted(lines):
        if x == 50 and text:
            if text in _COUNTS or text == "9-12":
                labels.append([y, text, ""])
            elif labels:
                labels[-1][2] += text
            else:
                raise ValueError("Unexpected Minnesota science grade column")
        elif x == 461 and text:
            code, _, rest = text.partition(" ")
            if _CODE.fullmatch(code):
                cells.append((y, code, [rest]))
            elif cells:
                cells[-1][2].append(text)
            else:
                raise ValueError("Missing Minnesota science benchmark code")

    if not cells or len(cells) != len(labels):
        raise ValueError("Incomplete Minnesota science benchmark table")
    for (y, label, course), (top, code, lines) in zip(labels, cells, strict=True):
        expected = {"0": "K", "9": "9-12"}.get(code[0], code[0])
        if abs(y - top) > 2 or label != expected:
            raise ValueError(f"{code}: Minnesota science grade mismatch")
        if (label == "9-12" and course != _COURSES[code[1]]) or (label != "9-12" and (course or code[1] == "C")):
            raise ValueError(f"{code}: Minnesota science course mismatch")
        grades = ("9", "10", "11", "12") if label == "9-12" else (label,)
        text = " ".join(" ".join(lines).split()).replace("human- made", "human-made")
        # Practice, crosscutting concepts and core ideas are framework references.
        # The practice label on page 29 omits the colon. Stars are footnote markers.
        match = re.fullmatch(
            r"(.+?)\s*(?:\*+\s*)*\(P:? ?\d+, ?CC ?: ?\d+[,.] ?(?:CI: ?)?[^()]+\)", text,
        )
        if not match or len(match[1]) < 20:
            raise ValueError(f"{code}: incomplete Minnesota science statement")
        yield grades, code, match[1]


def minnesota_science(body):
    import pymupdf

    output = []
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 104 or "9 = 9-12 benchmarks" not in doc[5].get_text():
            raise ValueError("Unexpected Minnesota science publication")
        for number in range(7, 105):
            page = doc[number - 1]
            lines = [(round(line["bbox"][1]), round(line["bbox"][0]),
                      "".join(span["text"] for span in line["spans"]).strip())
                     for block in page.get_text("dict")["blocks"] for line in block.get("lines", ())]
            if not any(x == 578 and text == "Benchmark" for _, x, text in lines):
                raise ValueError(f"Minnesota science table header missing on page {number}")
            output.extend(_benchmarks(lines))
    counts = Counter(code[:2] if code.startswith("9") else grades[0] for grades, code, _ in output)
    if counts != {**_COUNTS, **_COURSE_COUNTS} or len({code for _, code, _ in output}) != len(output):
        raise ValueError("Unexpected Minnesota science benchmark inventory")
    return output
