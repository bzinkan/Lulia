"""Kansas grades 3–8 math tables in the reviewed 2017 standards (2025 PDF).

The source prints the Kansas identifier in the left column. Bracketed references
in the right column can identify a different standard, even in another grade.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import groupby
import re


# The PDF text layer duplicates italic glyphs and interleaves numerators with
# neighboring prose. These are the rendered math runs, in reading order, keyed
# to the exact edition. Preserve even erroneous examples for source comparison.
_SHA256 = "c36273f2c4b11a329e8053d98071224ad1780292b546bb4b8e7d6f007a72644c"
_FORMULAS = {
    "3.OA.1": ("⋅",),
    "3.OA.4": ("⋅", "∎ "),
    "3.OA.5": ("⋅",) * 14,
    "3.NBT.3": ("⋅", "⋅"),
    "3.NF.1": (" 1/b", " a/b", " 1/b"),
    "3.NF.2a": (" 1/b", " 1/b", "1/b"),
    "3.NF.2b": (" a/b", "1/b ", " a/b", "a/b ", " 1/b"),
    "3.NF.3b": ("½ ", " 2/4", " 4/6 ", " 2/3"),
    "3.NF.3c": ("3/1", "6/1", "4/4 "),
    "3.MD.2": ("cm³ ",),
    "3.MD.8c": ("• ", "•"),
    "3.G.2": ("¼ ",),
    "4.OA.1": ("⋅",),
    "4.NF.1": (" a/b", " (n⋅a)/(n⋅b)"),
    "4.NF.2": (" 1/2",),
    "4.NF.3": (" a/b", " 1/b."),
    "4.NF.4a": (" a/b", " 1/b", " 5/4", "1/4", " 5/4 =", "∙ 1/4"),
    "4.NF.4b": (" a/b", " 1/b", "3 ⋅ 2/5", "6 ⋅ 1/5", " 6/5", "n ⋅ a/b = (n⋅a)/b"),
    "4.NF.4c": (" 3/8",),
    "4.NF.5": (" 3/10", "30/100", " 3/10 + 4/100 = 34/100"),
    "4.NF.6": (" 6/100",),
    "4.MD.4": ("(1/2, 1/4, 1/8)",),
    "5.NBT.1": (" 1/10",),
    "5.NBT.3a": ("⋅ ", "⋅ ", " ⋅ 1/10 ", " 1/100 ⋅ ", " ⋅ 1/1000 "),
    "5.NF.1": (" 2/3 + 5/4 = 8/12 + 15/12 = 23/12.", " a/b + c/d = (ad+bc)/(bd)"),
    "5.NF.2": (" 2/5 + ½ = 3/7 ", " 3/7 < 1/2"),
    "5.NF.3": ("a/b", " 3/4", " 3/4", " 3/4"),
    "5.NF.4a": (" a/b ⋅ ", "⋅ ", " 2/3 ∙ 4 = 8/3", " 2/3 ∙ 4/5 = 8/15", " a/b ∙ c/d = (ac)/(bd)"),
    "5.NF.5a": ("1/2 ∙",),
    "5.NF.5b": (" a/b = (na)/(nb)", "a/b", " 3/4"),
    "5.NF.7a": (" 1/3 ÷ 4", " 1/3 ÷ 4 = 1/12 ", " 1/12 ⋅ 4 = 1/3"),
    "5.NF.7b": ("4 ÷ 1/5", "4 ÷ 1/5 = 20", "20 ⋅ 1/5 = 4"),
    "5.NF.7c": (" 1/2", "1/3 "),
    "5.MD.2": ("1/2, 1/4, 1/8, 1/16", " 1/4"),
    "5.MD.5b": (" ⋅ ", "∙ ", "⋅ "),
    "6.RP.2": (" a/b",),
    "6.RP.3b": (" 3/100",),
    "6.NS.7b": ("°",) * 4,
    "6.EE.2c": ("V = s³", "A = 6s² ", " 1/2."),
    "6.EE.3": ("3(2 + x)", "(6 + 3x)", "y + y + y", "3y"),
    "6.EE.7": ("x > c or x < c",) * 2,
    "6.EE.8b": ("d = 65t",),
    "6.G.2": ("V = lwh and V = Bh", "B"),
    "7.RP.1": (" 1/2", " 1/4", " (1/2)/(1/4) "),
    "7.NS.1c": ("− ", " +", "−"),
    "7.NS.2a": ("(−1)(−1) = 1",),
    "7.NS.2b": ("−(p/q) = (−p)/q = p/(−q)",),
    "7.EE.1": ("24x + 18y", "6(4x + 3y)"),
    "7.EE.2": ("a + 0.05a = 1.05a",),
    "7.EE.3": (" 1/10",),
    "7.EE.4a": ("px + q = r", "p(x + q) = r", "p, q", "r"),
    "7.EE.4b": ("px + q > r", "px + q < r", "p, q", "r", "p > 0"),
    "7.G.5a": ("V = Bh", "B", "h"),
    "7.G.5b": ("SA = 2B + Ph", "B", "P", "h"),
    "7.SP.5": (" 1/2",),
    "8.NS.2": ("π²", "√68"),
    "8.EE.1": ("x² = x³ = ", "√2"),
    "8.EE.2": ("3 × 10⁸", "7 × 10⁹"),
    "8.EE.5": ("m = (y₂−y₁)/(x₂−x₁)", "(x₁, y₁)", "(x₂, y₂)"),
    "8.EE.6": ("y = mx", "y = mx + b "),
    "8.EE.7a": ("x = a", "a = a", "a = b") * 2 + ("a", "b"),
    "8.F.3": ("y = mx + b", "A = s²"),
    "8.F.4": ("x, y",),
    "8.G.1a": (" 1/360",),
    "8.G.1b": ("n", "n"),
    "8.G.10": (" 1/6", "1/6 = 60/360"),
    "8.G.11a": ("V = 1/3 Bh",),
    "8.G.11b": ("SA = B + 1/2 Pl",),
}

# First page of each overview, expected parent and lettered clause counts.
_OVERVIEWS = {26: (3, 26, 12), 33: (4, 25, 7), 39: (5, 25, 14),
              45: (6, 28, 22), 51: (7, 24, 24), 57: (8, 29, 6)}
_CODE = re.compile(r"([3-8])\.[A-Z]+\.\d+[a-z]?")
_REFERENCES = re.compile(r"(?:\s*[\[(](?:[A-Z0-9]{1,3}\.[A-Z]+\.\d+[a-z]?|2017)[\])])+$")


def _statement(code, spans):
    """Read in baseline order, with each formula occupying one inline slot."""
    baselines = [y for x, y, font, text in spans if font.startswith("OpenSans")]
    if not baselines:
        raise ValueError(f"Missing Kansas text for {code}")
    lines = []
    for y in sorted(baselines):
        if not lines or y - lines[-1] > 2:
            lines.append(y)
    runs = []
    for x, y, font, text in spans:
        math = not font.startswith("OpenSans")
        if math:
            if font not in {"CambriaMath", "SymbolMT", "Arial-ItalicMT", "SourceSerifPro-Regular"}:
                raise ValueError(f"Unknown Kansas math font for {code}")
            # The nested fraction on p. 52 extends into both adjacent lines.
            if code == "7.RP.1" and 298 < x < 301:
                y = 199.8
        y = min(lines, key=lambda b: abs(y - b))
        runs.append((y, x, math, text))
    formulas = iter(_FORMULAS.get(code, ()))
    words = []
    prev = None
    for math, group in groupby(sorted(runs), key=lambda elem: elem[2]):
        run = list(group)
        if math:
            # A formula may wrap to another line. Insert its transcription
            # only once, between the adjacent text runs.
            formula = next(formulas, None)
            if not formula:
                raise ValueError(f"Unexpected Kansas formula for {code}")
            words.append(formula)
            prev = run[-1][0]
            continue
        for y, _, _, text in run:
            if prev is not None and y - prev > 4:
                words.append(" ")
            prev = y
            words.append(text)
    if next(formulas, None):
        raise ValueError(f"Missing Kansas formula for {code}")
    body = " ".join("".join(words).split())
    # Linked table numbers and one underlined phrase are separate runs.
    body = re.sub(r"Table ([12])(?=for |and |to )", r"Table \1 ", body)
    body = body.replace("numberby powers", "number by powers")
    if code in {"4.NBT.5", "5.MD.5a", "5.G.1", "6.RP.1", "6.G.4"}:
        body = re.sub(r"(?<=\w)- (?=[a-z])", "-", body)
    if code == "4.NF.4":
        body = re.sub(r",(?=\d\.[A-Z])", ", ", body)
    body = _REFERENCES.sub("", body)
    if code == "6.EE.3":
        body = body.removesuffix(" (")
    return body


def _cells(grade, data):
    markers, spans = [], []
    for block in data["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                text = span["text"].strip()
                if not text:
                    continue
                x, y = span["origin"]
                token, *rest = text.split(maxsplit=1)
                code = token.removesuffix(".")
                if x < 106 and (match := _CODE.fullmatch(code)):
                    if int(match[1]) != grade:
                        raise ValueError(f"Unexpected Kansas grade for {code}")
                    markers.append((y, code))
                    if rest:
                        # The first line of 5.NF.5a is merged into the code cell.
                        if code != "5.NF.5a":
                            raise ValueError(f"Unexpected Kansas merged cell {code}")
                        spans.append((124, y, span["font"], rest[0]))
                elif x < 106 and (span["size"] > 11 or text == "CODE"):
                    markers.append((y, ""))
                elif x >= 97 and y < 732:
                    spans.append((x, y, span["font"], span["text"]))
    markers.append((739, ""))
    markers.sort()
    for (start, code), (end, _) in zip(markers, markers[1:]):
        if not code:
            continue
        row = [s for s in spans if start - 7 < s[1] < end - 7]
        # Supplemental examples follow the closing crosswalk reference.
        if code in {"3.OA.8", "3.NF.2a", "3.MD.8d", "4.OA.3", "4.NF.3b"}:
            stops = [(x, y) for x, y, font, text in row if "xample" in text and "Semibold" in font]
            if len(stops) != 1:
                raise ValueError(f"Check Kansas example boundary for {code}")
            sx, sy = stops[0]
            row = [s for s in row if s[1] < sy - 7 or (abs(s[1] - sy) < 2 and s[0] < sx)]
        yield code, _statement(code, row)


def math_cells(body, pages):
    """Confirm both the chart of parent codes and all lettered parts."""
    if sha256(body).hexdigest() != _SHA256:
        raise ValueError("Kansas formula transcriptions require the reviewed 2025 PDF")
    rows = []
    chart = set()
    grade = None
    for number, page in pages(body, 26, 61):
        if number in _OVERVIEWS:
            grade, _, _ = _OVERVIEWS[number]
            for word in page.get_text("words"):
                token = word[4].rstrip(".,;:")
                if _CODE.fullmatch(token) and token.startswith(f"{grade}."):
                    chart.add(token)
            continue
        if grade is None:
            raise ValueError("Missing Kansas grade overview")
        # The final 't' in one line of 3.NF.3d is clipped by the text layer.
        data = page.get_text("dict", flags=0) if number == 29 else page.get_text("dict")
        rows.extend(_cells(grade, data))
    parents = [code for code, _ in rows if code[-1].isdigit()]
    parts = Counter(code[0] for code, _ in rows if code[-1].isalpha())
    if (set(parents) != chart or len(parents) != len(chart)
            or Counter(c[0] for c in parents) != {str(g): n for g, n, _ in _OVERVIEWS.values()}
            or parts != {str(g): n for g, _, n in _OVERVIEWS.values()}):
        raise ValueError("Check Kansas math grade and subpart totals against the overview")
    return rows
