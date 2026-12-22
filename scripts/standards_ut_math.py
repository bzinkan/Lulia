"""Utah's published January 2016 mathematics tables for K–5 and 6–8."""
from collections import Counter
import re


# The page footer sometimes names the next grade, even inside a table.
# Use the standard's prefix within the numbered grade's table instead.
_TABLES = {
    56: {"K": (14, 17, 22), "1": (20, 23, 22), "2": (26, 29, 26),
         "3": (32, 37, 25), "4": (40, 45, 28), "5": (48, 53, 26)},
    40: {"6": (15, 21, 29), "7": (24, 29, 24), "8": (32, 37, 29)},
}
_STANDARD = re.compile(r"^(?:\x84\s+){1,2}Standard ([K1-8]\.[A-Z]+\.\d+)\s+(.+)$")
_CARRY = {
    (36, "3.MD.2"), (43, "4.NF.2"), (45, "4.MD.5"), (51, "5.NF.3"),
    (20, "6.EE.9"), (34, "8.EE.3"), (37, "8.SP.4"),
}


def _line(page, spans):
    pieces = []
    for span in spans:
        text = span["text"]
        # Middle school p. 33 visibly prints π² in 8.NS.2. The handwriting
        # font's text map returns a product symbol and a hair space.
        if page == 33 and span["font"] == "LucidaHandwriting-Italic" and text == "∏\u2009":
            text = "π"
        if span["flags"] & 1:
            if not re.fullmatch(r"–?\d+", text):
                raise ValueError("Unexpected Utah math superscript")
            text = "^(" + text.replace("–", "-") + ")"
        pieces.append(text)
    return "".join(pieces).strip()


def _blocks(pdf, first, last):
    import pymupdf

    for page in range(first, last + 1):
        content = pdf[page - 1].get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
        for block in content["blocks"]:
            x, y = block["bbox"][:2]
            if not (69 <= x < 120 and y > 68):
                continue
            lines = [_line(page, line["spans"]) for line in block["lines"]]
            text = "\n".join(lines)
            # Keep compounds and suspended hyphens. Rejoin broken words only
            # at a line boundary between letters, never on a subtraction sign.
            text = re.sub(r"\b(half|whole|non)-\n(?=circles|number|overlapping|linear)", r"\1-", text)
            text = re.sub(r"(?<=[a-z])-\n(?!and\b)(?=[a-z])", "", text)
            if text.strip():
                yield page, x, " ".join(text.split())


def _grade(grade, blocks):
    records = {}
    current = None
    for page, x, text in blocks:
        if text.startswith("\x84"):
            match = _STANDARD.fullmatch(text)
            if not match or match[1][0] != grade or match[1] in records:
                raise ValueError(f"Check Utah math identifier on page {page}")
            current = match[1]
            records[current] = [match[2]]
        elif x >= 95:
            if not current or not (re.match(r"^[a-z]\.", text) or (page, current) in _CARRY):
                raise ValueError(f"Unexpected Utah math continuation on page {page}")
            records[current].append(text)
        else:
            current = None
    practices = {code for code in records if ".MP." in code}
    if practices != {f"{grade}.MP.{i}" for i in range(1, 9)}:
        raise ValueError(f"Check Utah grade {grade} practice standards")
    for code, parts in records.items():
        if code in practices:
            continue
        text = " ".join(parts)
        if not text.endswith((".", "?", ")", "”", '"', "…")) or "\x84" in text:
            raise ValueError(f"Incomplete Utah statement {code}")
        yield (grade,), code, text


def utah_math(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        tables = _TABLES.get(len(pdf))
        if not tables:
            raise ValueError("Unknown Utah mathematics document")
        rows = [row for grade, (start, end, _) in tables.items()
                for row in _grade(grade, _blocks(pdf, start, end))]
    if Counter(g for (g,), _, _ in rows) != {g: t[2] for g, t in tables.items()}:
        raise ValueError("Utah mathematics grade totals differ")
    return rows
