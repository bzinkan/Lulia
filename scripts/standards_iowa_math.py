"""Iowa's April 2024 math standards. Read the standard column, including stacked fractions."""
import re

from scripts.standards_appalachia import _join, _pages

_PAGES = {"3": (41, 47), "4": (50, 56), "5": (59, 65),
          "6": (71, 77), "7": (80, 85), "8": (88, 94)}
_COUNTS = (26, 24, 29, 25, 28, 26, 29, 24, 28)
_CODE = re.compile(r"([3-8]\.[A-Z]+\.[A-Z]\.\d+)\s+(.+)")
_FRACTIONS = {
    "3.NF.A.1": 3, "3.NF.A.2": 7, "3.NF.A.3": 7, "3.G.A.2": 1,
    "4.NF.A.2": 1, "4.NF.B.3": 17, "4.NF.B.4": 2, "4.NF.C.5": 5,
    "4.NF.C.6": 1, "4.MD.B.4": 17, "4.MD.C.5": 1,
    "5.OA.A.2": 6, "5.NBT.A.1": 1, "5.NF.A.1": 8, "5.NF.A.2": 2,
    "5.NF.B.3": 1, "5.NF.B.4": 10, "5.NF.B.5": 3, "5.NF.B.7": 10, "5.MD.B.2": 17,
    "6.RP.A.2": 1, "6.RP.A.3": 1, "6.NS.A.1": 17, "6.EE.A.2": 1,
    "7.RP.A.1": 5, "7.NS.A.2": 3, "7.EE.B.3": 3, "7.SP.C.5": 1, "7.SP.C.6": 1,
    "8.EE.A.1": 2, "8.SP.A.3": 1,
}
# Cambria Math's embedded text layer duplicates glyphs. Some distinct
# variables also have the same extraction, so scope repairs to their rows.
_SYMBOLS = {
    "𝑎": "a", "𝑎𝑎": "a", "𝑏𝑏": "b", "𝑐": "c", "𝑐𝑐": "c", "𝑑𝑑": "d",
    "𝑙𝑙": "l", "𝑛𝑛": "n", "𝑞𝑞": "q", "𝑤𝑤": "w", "𝑥𝑥": "x", "𝑦𝑦": "y",
    "ℎ": "h", "𝑉𝑉": "V", "𝐵𝐵": "B",
    "𝐴𝐴": "A", "𝐶𝐶": "C", "𝑝": "p", "𝑝𝑝": "p", "𝑞": "q", "𝑟𝑟": "r", "𝑠𝑠": "s", "𝑡𝑡": "t",
}
_PRINTED = {
    "4.NF.C.5": {"𝑎𝑎𝑎𝑎": "as"},  # p. 54
    "5.NF.A.1": {"𝑎𝑎𝑎𝑎": "ad", "𝑏𝑏𝑏𝑏": "bc", "𝑏𝑏𝑏": "bd"},  # p. 61
    "5.NF.B.4": {"𝑎𝑎𝑎": "ac", "𝑏𝑏𝑏𝑏": "bd"},  # p. 62
    "6.NS.A.1": {"𝑎𝑎𝑎": "ad", "𝑏𝑏𝑏𝑏": "bc"},  # p. 72
    "6.EE.A.4": {"𝑐𝑐𝑐𝑐": "cd"},
    "6.EE.B.7": {"𝑝𝑝𝑝𝑝": "px"},
    "6.G.A.2": {"𝑙𝑙𝑙𝑙ℎ": "lwh", "𝐵𝐵ℎ": "Bh"},
    "7.RP.A.2": {"𝑝𝑝𝑝𝑝": "pn"},  # p. 80
    "7.EE.B.4": {"𝑝𝑝𝑝𝑝": "px"},
    "8.EE.B.6": {"𝑚𝑚𝑚𝑚": "mx"},
    "8.F.A.3": {"𝑚𝑚𝑚𝑚": "mx"},
    "8.SP.A.3": {"𝑐𝑐𝑐": "cm", "ℎ𝑟𝑟": "hr"},
}
# Superscripts and one nested ratio are flattened in PDF reading order.
_LAYOUT = {
    "6.EE.A.2": {"s3": "s³", "s2": "s²"},
    "7.RP.A.1": {"complex fraction 1/2 1/4": "complex fraction (1/2)/(1/4)"},
    "8.EE.A.1": {"32 × 3−5 = 3−3 = 1/33": "3² × 3⁻⁵ = 3⁻³ = 1/3³"},
    "8.EE.A.2": {"x2 = p and x3 = p": "x² = p and x³ = p"},
    "8.EE.A.3": {"10 8": "10⁸", "10 9": "10⁹"},
    "8.F.A.3": {"s2": "s²"},
}
_NUM = re.compile(r"(?:\d+|a|c|ad|ac|cm|p|\(−p\)|\(ad \+ bc\)|n×a)")
_DEN = re.compile(r"([1-9]\d*|bd|bc|hr|q|\(−q\)|b|d|n×b)(.*)")


def _statement(code, parts):
    def symbol(match):
        token = match[0]
        value = _PRINTED.get(code, {}).get(token, _SYMBOLS.get(token))
        if not value:
            raise ValueError(f"Unknown Iowa math symbol in {code}")
        return value

    lines = iter(re.sub(r"[𝑎-𝑧𝐴-𝑍ℎ]+", symbol, t) for t in parts)
    result, count = [], 0
    for line in lines:
        if _NUM.fullmatch(line):
            match = _DEN.fullmatch(next(lines, ""))
            if not match:
                raise ValueError(f"Missing Iowa denominator in {code}")
            bottom, rest = match.groups()
            if code == "4.NF.C.6" and rest.startswith("and "):
                rest = " " + rest
            if line == "n×a":
                line, bottom = f"({line})", f"({bottom})"
            line = f"{line}/{bottom}{rest}"
            count += 1
        result.append(line)
    if count != _FRACTIONS.get(code, 0):
        raise ValueError(f"Check Iowa fractions in {code}")
    text = re.sub(r" +([,.)])", r"\1", _join(result))
    for raw, printed in _LAYOUT.get(code, {}).items():
        if text.count(raw) != 1:
            raise ValueError(f"Check Iowa formula in {code}")
        text = text.replace(raw, printed)
    return re.sub(r"\( +", "(", text)


def _tables(body, start, end):
    if start != 80:
        yield from _pages(body, 178, start, end)
        return

    import pymupdf

    # Only these two printed parentheses on page 81 have missing glyphs.
    # Keep the shared reader strict for every other line and page.
    yield from _pages(body, 178, 80, 80)
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        lines = []
        repairs = {(75, 475, "then −\ufffd"): "then −(", (112, 475, "𝑞𝑞\ufffd="): "𝑞𝑞)="}
        for block in doc[80].get_text("dict", flags=3)["blocks"]:
            for line in block["lines"]:
                text = "".join(span["text"] for span in line["spans"]).strip()
                x, y = line["bbox"][:2]
                if "\ufffd" in text:
                    text = repairs.pop((round(x), round(y), text), None)
                    if not text:
                        raise ValueError("Unrecognized Iowa character on page 81")
                if text:
                    lines.append((x, y, text))
        if repairs:
            raise ValueError("Check Iowa parentheses on page 81")
        yield 81, lines
    yield from _pages(body, 178, 82, end)


def _upper(body):
    for grade, (start, end) in _PAGES.items():
        for number, lines in _tables(body, start, end):
            groups = {}
            parts = None
            for x, _, line in lines:
                if not 38 <= x < (365 if number < 66 else 350) or line == "Standard":
                    parts = None
                elif match := _CODE.fullmatch(line):
                    code, text = match.groups()
                    if code[0] != grade or code in groups or x > 42:
                        raise ValueError(f"Misplaced Iowa identifier {code}")
                    groups[code] = parts = [text]
                elif parts is None:
                    raise ValueError(f"Unexpected Iowa line on page {number}")
                else:
                    parts.append(line)
            for code, parts in groups.items():
                yield grade, code, _statement(code, parts)


def iowa_math(body):
    from itertools import chain
    from scripts.standards_midwest import _checked, _ia_math_entries

    return _checked(chain(_ia_math_entries(body), _upper(body)), _COUNTS)
