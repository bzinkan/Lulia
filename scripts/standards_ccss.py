"""Read the publisher's standards for states with an explicit Common Core adoption."""
from __future__ import annotations

from collections import Counter
import re


# Printed page, strand and grade column sequence. The disciplinary literacy
# tables use their own three bands, including a 6–8 column.
_GRADE_GROUPS = {
    "primary": ("K", "1", "2"), "elementary": ("3", "4", "5"),
    "middle": ("6", "7", "8"), "high": ("9-10", "11-12"),
    "literacy": ("6-8", "9-10", "11-12"),
}
_PAGES = {
    "RL": (11, 12, (36, 37), 38),
    "RI": (13, 14, 39, 40),
    "RF": ((15, 16), 17),
    "W": (19, (20, 21), (42, 43, 44), (45, 46, 47)),
    "SL": (23, 24, 49, 50),
    "L": ((26, 27), (28, 29), (52, 53), (54, 55)),
}
_TABLES = {
    n: (strand, _GRADE_GROUPS[group])
    for strand, bands in _PAGES.items()
    for group, pages in zip(("primary", "elementary", "middle", "high"), bands)
    for n in (pages if isinstance(pages, tuple) else (pages,))
}
_TABLES[15] = "RF", ("K", "1")
_TABLES.update({61: ("RH", _GRADE_GROUPS["literacy"]), 62: ("RST", _GRADE_GROUPS["literacy"])})
_TABLES.update({p: ("WHST", _GRADE_GROUPS["literacy"]) for p in (64, 65, 66)})


def _ela_page(number, lines):
    strand, labels = _TABLES[number]
    columns = sorted({x for x, _, text in lines if re.fullmatch(r"\d+\.", text)})
    if len(columns) != len(labels):
        raise ValueError(f"Unexpected ELA grade columns on page {number}")
    for label, left in zip(labels, columns, strict=True):
        records = []
        # Keep the PDF's reading order. WHST.9-10.1 begins slightly above
        # its number, so a global top-to-bottom sort loses the first line.
        for x, _, text in lines:
            if x == left and re.fullmatch(r"\d+\.", text):
                records.append((f"{strand}.{label}.{text[:-1]}", []))
            elif records and left + 15 <= x <= left + 38:
                parts = records[-1][1]
                if parts and parts[-1].endswith("-"):
                    parts[-1] += text
                else:
                    parts.append(text)
        for code, parts in records:
            text = " ".join(parts)
            if text.startswith(("(Not applicable", "(Begins in grade", "(See note; not applicable")):
                continue
            grades = (label,)
            if "-" in label:
                first, last = map(int, label.split("-"))
                grades = tuple(map(str, range(first, last + 1)))
            yield grades, code, text


def _ela_tables(pages):
    records = [row for number in _TABLES for row in _ela_page(number, pages[number])]
    labels = ("K", *(str(n) for n in range(1, 13)))
    expected = dict(zip(labels, (41, 41, 40, 42, 43, 43, *([70] * 7)), strict=True))
    if (len(records) != 542 or len({code for _, code, _ in records}) != 542
            or Counter(grade for grades, _, _ in records for grade in grades) != expected
            or any(not text or not text[0].isupper() for _, _, text in records)):
        raise ValueError("Incomplete Common Core ELA standards")
    return records


def _lines(page):
    import pymupdf

    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block["lines"]:
            x, y, *_ = line["bbox"]
            text = "".join(span["text"] for span in line["spans"])
            if text.strip():
                yield round(x), round(y), " ".join(text.split())


def common_core_ela(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as document:
        if len(document) != 66:
            raise ValueError("Unexpected Common Core ELA edition")
        return _ela_tables({n: list(_lines(document[n - 1])) for n in _TABLES})


_MATH_PAGES = (
    11, 12, 15, 16, 19, 20, 23, 24, 25, 26, 29, 30, 31, 32, 35, 36, 37, 38,
    42, 43, 44, 45, 48, 49, 50, 51, 54, 55, 56, 60, 61, 64, 65, 66, 69, 70,
    71, 76, 77, 78, 81, 82, 83,
)
_DOMAIN = re.compile(r"(?:[K1-8]\.[A-Z]+|[ASFGN]-[A-Z]+)")


def _math_text(page, spans):
    # Small elevated figures can be notes, powers, degrees or a numerator.
    # Interpret only the publisher's known formats. Keep modeling stars.
    parts = []
    power = ""
    for span in spans:
        text = span["text"]
        if text == "Í" and span["font"] == "ZapfDingbatsITC":
            text = "□"  # blank number box on pages 15 and 23
        if page == 61 and span["font"] == "Gotham-BoldItalic":
            # Plain v is the scalar magnitude. The bold letters are vectors.
            text = {"v": "𝐯", "w": "𝐰"}[text]
        if span["size"] < 7 and text != "★":
            if page == 43 and text == "o":
                text = "°"
            elif page == 48 and text in ("1/2", "1/4"):
                text = f"({text})"
            elif page == 61 and text in ("x", "y"):
                text = f"_{text}"
            elif page in (44, 54, 60, 65, 66, 69, 70, 71) or (
                    page in (55, 64) and text != "1"):
                power += text.strip()
                continue
            elif text.isdigit() and span["flags"] & 1:
                continue  # page footnote marker
            else:
                raise ValueError(f"Unknown mathematical notation on page {page}")
        if power:
            parts.append(f"^({power})" if len(power) > 1 else f"^{power}")
            power = ""
        parts.append(text)
    if power:
        parts.append(f"^({power})" if len(power) > 1 else f"^{power}")
    return " ".join("".join(parts).split())


def _math_tables(lines):
    domain = None
    records = []
    for x, text in lines:
        if 350 <= x <= 410 and _DOMAIN.fullmatch(text):
            domain = text
        elif x == 81:
            number, sep, body = text.partition(".")
            if not domain or not number.isdigit() or not sep:
                raise ValueError("Unrecognized Common Core mathematics heading")
            records.append((domain, number, [body.strip()] if body.strip() else []))
        elif x in (96, 100, 115):
            if not records or records[-1][0] != domain:
                raise ValueError("Detached Common Core mathematics statement")
            parts = records[-1][2]
            if parts and parts[-1].endswith("-"):
                parts[-1] += text
            else:
                parts.append(text)

    for prefix, number, parts in records:
        grades = (prefix[0],) if "." in prefix else ("9", "10", "11", "12")
        yield grades, f"{prefix}.{number}", " ".join(parts)


def _math_lines(document):
    import pymupdf

    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for n in _MATH_PAGES:
        for block in document[n - 1].get_text("dict", flags=flags)["blocks"]:
            for line in block["lines"]:
                x = round(line["bbox"][0])
                if x in (81, 96, 100, 115) or 350 <= x <= 410:
                    yield x, _math_text(n, line["spans"])


def common_core_math(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as document:
        if len(document) != 93:
            raise ValueError("Unexpected Common Core mathematics edition")
        records = list(_math_tables(_math_lines(document)))
    expected = {"K": 22, "1": 21, "2": 26, "3": 25, "4": 28, "5": 26, "6": 29, "7": 24,
                "8": 28, "9": 156, "10": 156, "11": 156, "12": 156}
    if (len(records) != 385 or len({code for _, code, _ in records}) != 385
            or Counter(grade for grades, _, _ in records for grade in grades) != expected
            or any(not text for _, _, text in records)):
        raise ValueError("Incomplete Common Core mathematics standards")
    return records


COMMON_CORE_READERS = {"ELA": common_core_ela, "Math": common_core_math}
