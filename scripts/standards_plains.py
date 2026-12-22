"""Reproduce agency statements from hash-pinned Plains standards editions."""
from __future__ import annotations

from collections import Counter
import re


def _pages(body, first, last):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as document:
        if len(document) < last:
            raise ValueError("Incomplete Plains edition")
        for number in range(first, last + 1):
            yield number, document[number - 1]


_KS_ELA = re.compile(r"((?:RF|RI|RL|W|SL)\.(K|[1-8]|9-10|11-12)\.\d+)(?:\.([a-z]))?")
_KS_PLACEHOLDER = re.compile(
    r"Not applicable (?:to|for) (?:literature|(?:second|third|fourth|fifth) grade)\."
    r"|Begins in (?:second|third|fourth) grade\."
)


def _ks_rows(cells, pattern):
    """The vertical chart interleaves grades. Attach every clause to its own parent."""
    parents = {}
    for code, text in cells:
        match = pattern.fullmatch(code)
        if not match or not text:
            raise ValueError(f"Check Kansas statement {code}")
        parent, band, part = match.groups()
        key = band, parent
        if not part:
            if key in parents:
                raise ValueError(f"Duplicate Kansas code {parent}")
            parents[key] = [text]
        elif key not in parents or ord(part) != ord("a") + len(parents[key]) - 1:
            raise ValueError(f"Out of order Kansas clause {code}")
        else:
            parents[key].append(f"{part}. {text}")
    for (band, code), terms in parents.items():
        yield tuple(band.split("-")), code, " ".join(terms)


def _ela_rows(blocks):
    cells = []
    for line in blocks:
        if line.startswith(("RF.", "RI.", "RL.", "W.", "SL.")):
            code, *words = line.split()
            cells.append((code, " ".join(words)))
    for grades, code, text in _ks_rows(cells, _KS_ELA):
        # Preserve the vertical chart as printed. The W.6.10 discrepancy
        # is held at the publication gate, not repaired from another chart.
        if not _KS_PLACEHOLDER.fullmatch(text):
            yield grades, code, text


def _kansas_ela(body):
    blocks = (entry[4].strip() for _, page in _pages(body, 4, 53)
              for entry in page.get_text("blocks"))
    rows = list(_ela_rows(blocks))
    expected = {"K": 44, "1": 44, "2": 44, "3": 46, "4": 47, "5": 47,
                "6": 45, "7": 45, "8": 45, "9": 45, "11": 45}
    if Counter(grades[0] for grades, _, _ in rows) != expected:
        raise ValueError("Check Kansas ELA grade and band totals")
    yield from rows


_ND_CODE = re.compile(
    r"(?P<plus>\(\+\) )?(?P<code>(?P<band>[K1-8]|9-10|11-12)\. *[A-Z]+(?:\.[A-Z]+)?\.\d+)"
    r"\*? (?P<body>.+\.)"
)


def _nd_entry(text):
    # On page 60 the first identifier runs directly into its sentence.
    text = text.replace("11-12.NO.1.Rewrite ", "11-12.NO.1 Rewrite ")
    match = _ND_CODE.fullmatch(text)
    if not match:
        raise ValueError("Check North Dakota math statement boundary")
    if match["plus"]:
        return None  # Advanced standards stay separate from general grade comparisons.
    # Preserve suspended compounds such as “one- and two-step”.
    body = re.sub(r"(?<=\w)- (?!and\b|or\b)(?=[a-z])", "-", match["body"])
    return tuple(match["band"].split("-")), match["code"].replace(" ", ""), body


def _nd_cells(page):
    # The source table puts expectations on the left and examples on the right.
    # Row rules avoid accidentally appending the next strand or an example.
    rules = sorted({round(r.y0, 1) for drawing in page.get_drawings()
                    if (r := drawing["rect"]).x0 < 47 and r.width >= 210 and r.height < 4})
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            left, top, _, bottom = line["bbox"]
            if left < 300 and top < 745:
                text = "".join(s["text"] for s in line["spans"]).strip()
                if text:
                    lines.append(((top + bottom) / 2, text))
    for start, end in zip(rules, rules[1:]):
        if end - start <= 7:
            continue
        text = " ".join(line for y, line in lines if start <= y < end)
        if re.match(r"(?:\(\+\) )?(?:[K1-8]|9-10|11-12)\.", text):
            yield text


def _north_dakota_math(body):
    rows = []
    advanced = 0
    for _, page in _pages(body, 11, 75):
        for text in _nd_cells(page):
            if row := _nd_entry(text):
                rows.append(row)
            else:
                advanced += 1
    expected = {"K": 20, "1": 29, "2": 28, "3": 30, "4": 33, "5": 25,
                "6": 26, "7": 21, "8": 29, "9": 69, "11": 49}
    if advanced != 41 or Counter(grades[0] for grades, _, _ in rows) != expected:
        raise ValueError("Check North Dakota general and advanced math totals")
    yield from rows


_KS_MATH = re.compile(r"(([K1-8])\.[A-Z]+\.\d+)([a-z]?)")


def _ks_cells(blocks):
    """Reassemble the primary math table without pictorial examples or crosswalks."""
    for x, y, _, _, text, *_ in blocks:
        if x > 90 or not re.match(r"[K12]\.[A-Z]+\.", text):
            continue
        code, *words = text.split()
        body = " ".join(words)
        # On p. 23 the left column clips both suffixes. The final references
        # supply the explicit subpart markers for these two rows only.
        if code == "2.NBT.":
            marker = re.search(r"\[(2\.NBT\.1[ab])\]$", body)
            if not marker:
                raise ValueError("Missing Kansas place value clause")
            code = marker[1]
        code = code.removesuffix(".")
        if not body:  # Three separate ID and description cells on page 14.
            matches = [b[4].strip() for b in blocks if b[0] > 110 and abs(b[1] - y) < 2
                       and b[4].strip().endswith(f"[{code}]")]
            if len(matches) != 1:
                raise ValueError(f"Missing or ambiguous Kansas math description for {code}")
            body = matches[0]
        elif code in ("1.NBT.5", "2.NBT.4", "1.G.3", "2.G.3"):
            # Each continues into a separate block. Exclude the two
            # fraction-notation notes, keeping the expectations after them.
            continuation = [b[4].strip() for b in blocks if b[0] > 110 and b[1] > y
                            and b[4].strip().endswith(f"[{code}]")]
            if len(continuation) != 1:
                raise ValueError(f"Missing or ambiguous Kansas math continuation for {code}")
            if code == "2.G.3":
                tails = [b[4].split("at this grade level.", 1)[1] for b in blocks
                         if b[1] > y and "at this grade level." in b[4]]
                if len(tails) != 1 or "Note: fraction notation" not in body:
                    raise ValueError("Check grade 2 fraction notation boundary")
                body = body.split("Note: fraction notation")[0] + tails[0]
            body += " " + continuation[0]
        body = re.sub(r"\s*(?:\[[K12]\.[A-Z]+\.\d+[a-z]?\]|\(2017\))$", "", body)
        yield code, " ".join(body.split())


def _kansas_math(body):
    from scripts.standards_kansas import math_cells

    cells = (entry for n, page in _pages(body, 13, 25) if n not in (16, 21)
             for entry in _ks_cells(page.get_text("blocks")))
    rows = list(_ks_rows(cells, _KS_MATH))
    if Counter(grades[0] for grades, _, _ in rows) != {"K": 22, "1": 21, "2": 27}:
        raise ValueError("Check Kansas primary math totals")
    rows.extend(_ks_rows(math_cells(body, _pages), _KS_MATH))
    yield from rows


PLAINS_READERS = {
    ("KS", "Math"): _kansas_math,
    ("ND", "Math"): _north_dakota_math,
    ("KS", "ELA"): _kansas_ela,
}
