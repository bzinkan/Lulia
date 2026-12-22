"""Illinois social science. Read shared inquiry and core disciplinary tables."""

from __future__ import annotations

import re


# ISBE's May 2025 layout has two tables on page 10 with different columns.
# Positions are the left margins of the records (points from the left edge).
_LAYOUT = {
    10: ("IS", 26, ((125,), (278, 311), (436, 470), (576, 616), (717, 763), (859, 911))),
    11: ("IS", 22, (125, 290, 455, 620, 785, 950)),
    13: ("CV", 16, (125, 274, 423, 572, 721, 937)),
    14: ("CV", 26, (125, 361, 589, 859)),
    15: ("EC", 20, (125, 274, 423, 574, 749, 941)),
    16: ("EC", 36, (124, 270, 435, 615)),
    17: ("G", 19, (125, 299, 474, 649, 824, 999)),
    18: ("G", 29, (125, 271, 435, 615)),
    19: ("H", 16, (125, 300, 475, 650, 824, 999)),
    20: ("H", 26, (125, 271, 435, 615)),
}
_ELEMENTARY = ("K", "1", "2", "3", "4", "5")
_SECONDARY = ("6-8.LC", "6-8.MdC", "6-8.MC", "9-12")
_BANDS = {"K-2": _ELEMENTARY[:3], "3-5": _ELEMENTARY[3:],
          "6-8": ("6", "7", "8"), "9-12": ("9", "10", "11", "12")}
# Retain literal punctuation and spacing, including the irregular identifiers
# printed on pages 11, 14, 15, 16, 18 and 19. Do not infer corrected aliases.
_CODE = re.compile(
    r"^(S{1,2}[. ] ?(K-2|3-5|6-8|9-12|[K1-5])[ .](IS|CV|EC|G|H)"
    r"(?:\.FL)?\.?\d+(?:\.(LC|MdC|MC[ab]?))?)\.(?: |$)"
)
_SKIP = re.compile(r"No standard(?:, see SS\.6-8\.IS\.1\.(?:LC|MdC|MC))?\.|"
                   r"Begins in Grades? (?:3-5|[1-5])|None in Grade [35]|SS\.9-12\.EC\.FL\.6\. No standard\.")


def _lines(page):
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block["lines"]:
            spans = line["spans"]
            text = " ".join("".join(s["text"] for s in spans).split())
            style = spans[0]["font"].rsplit("-", 1)[-1]
            if not text or style in {"Demi", "Bold"}:
                continue
            if style == "Ital" and _SKIP.fullmatch(text):
                continue
            if style != "Regu":
                raise ValueError("Review Illinois table styling or an unfamiliar exception")
            yield round(line["bbox"][0]), text


def _table(number, lines):
    strand, count, margins = _LAYOUT[number]
    labels = (("K-2", "3-5", *_SECONDARY) if strand == "IS"
              else _ELEMENTARY if number % 2 else _SECONDARY)
    columns = dict(zip(labels, margins, strict=True))
    rows = []
    left = None
    for x, line in lines:
        match = _CODE.match(line)
        if match:
            code, band, domain, level = match.groups()
            label = band + "." + level.rstrip("ab") if level else band
            expected = columns.get(label, ())
            if isinstance(expected, int):
                expected = (expected,)
            if domain != strand or x not in expected or code == "SS.9-12.EC.FL.6":
                raise ValueError(f"Check Illinois code or column on page {number}: {code}")
            rows.append((_BANDS.get(band, (band,)), code, [line[match.end():]]))
            left = x
        elif left == x and not line.startswith(("S.", "SS.", "SS ")):
            rows[-1][2].append(line)
        else:
            raise ValueError(f"Unexpected Illinois line on page {number}")
    if len(rows) != count:
        raise ValueError(f"Check Illinois statement count on page {number}")
    for grades, code, parts in rows:
        # Broken lines in these tables retain the hyphen in compound words.
        statement = "".join(p if p.endswith("-") else p + " " for p in parts).strip()
        if not statement:
            raise ValueError(f"Missing text for {code}")
        yield grades, code, statement


def illinois_social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 23 or "Illinois Learning Standards for Social Science" not in doc[0].get_text():
            raise ValueError("Unexpected Illinois social science document")
        for number in _LAYOUT:  # Page 21 is supplementary coursework, outside the common core.
            yield from _table(number, _lines(doc[number - 1]))


ILLINOIS_READERS = {("IL", "Social Studies"): illinois_social}
