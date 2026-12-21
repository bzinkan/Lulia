"""Wyoming social studies, 2014 with the 2018 additions, pages 9–36.

The four columns have independent reading orders. Preserve the subparts of
each benchmark and exclude the other disciplines' cross-references below it.
"""
from __future__ import annotations

import re

_BANDS = (("K", "1", "2"), ("3", "4", "5"), ("6", "7", "8"), ("9", "10", "11", "12"))
_END = ("2", "5", "8", "12")
_PAGES = (9, 10, 11, 14, 15, 16, 19, 20, 23, 24, 25, 28, 29, 30, 35, 36)
_TAG = re.compile(r"^(SS[. ]?(2|5|8|12)\.\d\.\d)(\.?a(?:\.ii?)?\.?)?\s+(.*)")
_END_CELL = re.compile(r"^(?:CV|RL|RI|W\.|K-\d|link to ISTE|SL|FPA|MS-|HS-|HE\d|[0-9]+[-.]|Not assessed|\*)")


def _benchmarks(lines):
    for col, (left, right) in enumerate(((40, 140), (140, 246), (246, 377), (377, 568))):
        key = None
        words = []
        for x, _, text in sorted(lines, key=lambda item: item[1]):
            if not left <= x < right or not text:
                continue
            if tag := _TAG.match(text):
                if tag[2] != _END[col]:
                    raise ValueError("Wyoming grade column changed")
                if tag[3]:
                    if not key or tag[1].replace(" ", "") != key:
                        raise ValueError(f"Check Wyoming child {tag[1]}")
                    words.append(text)
                else:
                    if key:
                        yield _BANDS[col], key, " ".join(words).replace("- ", "-")
                    key, words = tag[1], [tag[4]]
            elif text.startswith("SS"):
                raise ValueError(f"Unknown Wyoming label {text[:16]}")
            elif key:
                if _END_CELL.match(text):
                    yield _BANDS[col], key, " ".join(words).replace("- ", "-")
                    key = None
                else:
                    words.append(text)
        if key:
            yield _BANDS[col], key, " ".join(words).replace("- ", "-")

def wyoming_social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 52 or "2018 ADDITIONS" not in " ".join(doc[0].get_text().upper().split()):
            raise ValueError("Unexpected Wyoming social studies publication")
        counts = dict.fromkeys(_BANDS, 0)
        for number in _PAGES:
            lines = []
            for block in doc[number - 1].get_text("dict", flags=0)["blocks"]:
                for line in block["lines"]:
                    text = " ".join("".join(s["text"] for s in line["spans"]).split())
                    x, y = line["bbox"][:2]
                    if text and y < 734:
                        lines.append((x, y, text))
            result = list(_benchmarks(lines))
            if not result:
                raise ValueError(f"Check Wyoming social studies page {number}")
            for grades, code, statement in result:
                if len(statement) < 22:
                    raise ValueError(f"Incomplete Wyoming statement {code}")
                counts[grades] += 1
                yield grades, code, statement
        if list(counts.values()) != [19, 26, 28, 28]:
            raise ValueError("Wyoming grade band totals changed")
