"""Florida B.E.S.T. high school mathematics, the full 9–12 strand tables."""
from __future__ import annotations

from collections import Counter
import re


_STRANDS = {"AR": 71, "DP": 48, "C": 45, "GR": 44, "LT": 30, "FL": 27, "NSO": 26, "F": 23, "T": 23}
_CODE = re.compile(r"^(MA\.912\.[A-Z]+\.\d+\.\d+)\b\s*(.*)$")


def _properties(parts):
    """The PDF stores each integral followed by its upper and then lower limit."""
    rendered = []
    for part in parts:
        if part.startswith("\uf0b7 "):
            rendered.append("• " + part[2:])
        elif part in {"𝑎", "𝑏", "𝑐"}:
            if not rendered or "∫" not in rendered[-1]:
                raise ValueError("Unpaired Florida calculus bound")
            upper = rendered.pop()
            formula, marker, bound = upper.partition("∫")
            if bound.startswith("^"):
                rendered.append(f"{formula}{marker}_{{{part}}}{bound}")
            else:
                rendered.append(f"{formula}{marker}^{{{part}}} {bound}")
        elif part == ".":
            rendered[-1] += "."
        else:
            rendered.append(part)
    text = " ".join(rendered)
    if (text.count("•") != 6 or text.count("∫") != 13
            or len(re.findall(r"∫_\{[𝑎𝑏𝑐]\}\^\{[𝑎𝑏𝑐]\}", text)) != 13):
        raise ValueError("Check the six Florida definite integral properties")
    return text


def _page(number, lines):
    for i, (size, flags, line) in enumerate(lines):
        match = _CODE.match(line)
        if not match:
            continue
        code, text = match.groups()
        expected_size = 11 if (number, code) == (159, "MA.912.GR.4.3") else 12
        if (size, flags) != (expected_size, 4):
            raise ValueError(f"{code}: unexpected Florida benchmark label")
        props, fractions = [], []
        for size, flags, tail in lines[i + 1:]:
            if tail.startswith("MA."):
                break
            if code == "MA.912.C.4.6" and (props or tail.startswith("\uf0b7 ")):
                props.append(tail)
                continue
            if (size, flags) == (9, 4):
                fractions.append(tail)
                if len(fractions) == 2:
                    top, bottom = fractions
                    if ((code, top) not in {("MA.912.T.2.3", "𝜋"), ("MA.912.C.5.3", "𝑑𝑦")}
                            or not bottom.startswith(("6,", "3 and", "4", "𝑑𝑡="))):
                        raise ValueError(f"{code}: unexpected Florida fraction")
                    text += f" {top}/{bottom}"
                    fractions.clear()
                continue
            if (size, flags) != (12, 4):
                break
            text += ("" if text.endswith("-") else " ") + tail
        if code == "MA.912.C.4.6":
            text += " " + _properties(props)
        text = " ".join(text.split())
        if fractions or not text.endswith(".") or not text[0].isupper():
            raise ValueError(f"{code}: incomplete Florida benchmark")
        yield ("9", "10", "11", "12"), code, text


def florida_high_math(body):
    import pymupdf

    output = []
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 234 or "9-12 Number Sense and Operations Strand" not in doc[123].get_text():
            raise ValueError("Unexpected Florida high school mathematics scope")
        flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        for page in range(124, 188):
            lines = []
            for block in doc[page - 1].get_text("dict", flags=flags)["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(s["text"] for s in line["spans"]).strip()
                    if text and line["bbox"][1] < 720:
                        first = next(s for s in line["spans"] if s["text"].strip())
                        lines.append((round(first["size"]), first["flags"], text))
            output.extend(_page(page, lines))
    if Counter(code.split(".")[2] for _, code, _ in output) != _STRANDS or len({x[1] for x in output}) != len(output):
        raise ValueError("Florida high school mathematics benchmark inventory changed")
    return output
