"""Read western agency publications, preserving subject, course and grade bands."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import re

from scripts.standards_mt_math import MONTANA_SHA, grade_tables


def _pages(body, digest, first, last):
    if sha256(body).hexdigest() != digest:
        raise ValueError("Unreviewed standards publication")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for number in range(first, last + 1):
            lines = []
            for block in doc[number - 1].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
                for line in block["lines"]:
                    spans = line["spans"]
                    text = " ".join("".join(s["text"] for s in spans).split())
                    if text:
                        x, y = line["bbox"][:2]
                        lines.append((round(x), round(y), spans[0]["size"], text))
            yield number, lines


def _join(parts):
    return " ".join("\n".join(parts).replace("-\n", "-").split())


_BANDS = {"K-2": tuple("K12"), "3-5": tuple("345"), "MS": tuple("678"), "HS": ("9", "10", "11", "12")}
_SCIENCE = re.compile(r"((K-2|3-5|K|[1-5]|MS|HS)-(?:PS|LS|ESS|ETS)\d-\d+)\.")
_COUNTS = {"K": 10, "1": 9, "2": 11, "3": 15, "4": 14, "5": 13, "K-2": 3, "3-5": 3, "MS": 59, "HS": 71}


def _expectations(pages):
    # Nevada prints the K–2 and 3–5 engineering pages after each elementary
    # grade. Its HS-LS1-7 statement alone crosses a page boundary.
    copies = {}
    for number, lines in pages:
        code = None
        if number == 159:
            if "HS-LS1-7" not in copies:
                raise ValueError("Missing Nevada science continuation")
            code = "HS-LS1-7"
        for x, y, size, text in lines:
            if x != 36 or not 90 <= y < 720 or size < 11:
                continue
            if match := _SCIENCE.match(text):
                code = match[1]
                copies.setdefault(code, []).append([])
                text = text[match.end():].strip()
            elif text.startswith(("The performance expectations", "Science and Engineering Practices")):
                code = None
            if code:
                head, bracket, _ = text.partition("[")
                if head.strip():
                    copies[code][-1].append(head.strip())
                if bracket:
                    code = None  # Examples and assessment boundaries follow the statement.
    if Counter(_SCIENCE.match(code + ".")[2] for code in copies) != _COUNTS:
        raise ValueError("Incomplete science grade inventory")
    for code, parts in copies.items():
        band = _SCIENCE.match(code + ".")[2]
        count = 3 if band in ("K-2", "3-5") else 1
        texts = {_join(lines) for lines in parts}
        if len(parts) != count or len(texts) != 1:
            raise ValueError(f"Science {code}: inconsistent copies")
        text = texts.pop().removesuffix("*").rstrip()  # Footnote marker for engineering.
        if len(text) < 40 or not text.endswith("."):
            raise ValueError(f"Science {code}: truncated statement")
        yield _BANDS.get(band, (band,)), code, text


def _nv_science(body):
    pages = _pages(body, "e1465079e0682ebe3307acd2b27fec4e3acdb5548a90519700fe2d0d4171798a", 5, 189)
    yield from _expectations(pages)


# Course identifiers distinguish e.g. two different financial literacy lists.
_NV_TABLES = (
    (8, 9, "K", 19), (10, 11, "1", 22), (12, 13, "2", 25),
    (14, 16, "3", 28), (17, 19, "4", 33), (20, 22, "5", 39),
    (23, 25, "6-8.EWC", 32), (26, 28, "6-8.WGGS", 35),
    (30, 32, "6-8.EUSH", 43), (33, 33, "6-8.FL", 11),
    (35, 37, "9-12.WH", 40), (39, 41, "9-12.US", 45),
    (43, 46, "9-12.CE", 53), (47, 47, "9-12.FL", 13),
)
_NV_PRINTED = {"SS.6-8.EWC.3": "SS.6.8.EWC.3", "SS.9-12.FL.7": "SS.912.FL.7"}


def _nv_social(body):
    pages = dict(_pages(body, "118c46c0bebb547c5ce3d361b76c2117e279cd2d403f1c124fddf25cf093a474", 8, 47))
    for first, last, course, count in _NV_TABLES:
        rows = {}
        for number in range(first, last + 1):
            code = None
            for x, _, _, text in pages[number]:
                if not 130 < x < 180:
                    continue  # Left column names the skill or theme.
                if text.startswith("SS."):
                    code = f"SS.{course}.{len(rows) + 1}"
                    code = _NV_PRINTED.get(code, code)
                    # Some identifiers have no trailing stop or no space after it.
                    if not text.startswith((code + ".", code + " ")):
                        raise ValueError(f"Nevada social studies page {number}: expected {code}")
                    rows[code] = []
                    text = text[len(code):].removeprefix(".").strip()
                if code:
                    rows[code].append(text)
        if len(rows) != count:
            raise ValueError(f"Nevada social studies: incomplete {course}")
        grades = _BANDS["MS"] if course.startswith("6-8.") else _BANDS["HS"] if course.startswith("9-12.") else (course,)
        for code, pieces in rows.items():
            text = _join(pieces)
            if not text.endswith(".") and not (code == "SS.6-8.EUSH.14" and text.endswith("immigrants")):
                raise ValueError(f"Nevada social studies: truncated {code}")
            yield grades, code, text


def montana_math(body):
    yield from _mt_math(body)
    yield from grade_tables(_pages(body, MONTANA_SHA, 41, 58))


_MT_COUNTS = {"K": (7, 6, 1, 5, 6), "1": (0, 9, 6, 5, 4), "2": (0, 4, 9, 11, 3)}


def _mt_math(body):
    # Pages 35–40 cover K–2. The later grades use a separate table and expression reader.
    pages = _pages(body, MONTANA_SHA, 35, 40)
    rows = {}
    for page, lines in pages:
        grade = "K12"[(page - 35) // 2]
        parts = []
        for x, _, _, line in lines:
            if x not in (54, 72, 90, 108):
                continue
            if (x == 54) != (not parts) or (x == 54 and not line.startswith("• ")):
                raise ValueError(f"Montana math page {page}: broken row")
            if x == 90:
                line = line.removeprefix("o ")  # A nested bullet, not the letter o.
            parts.append(line.removeprefix("• "))
            if match := re.search(r" \((MT\.([K12])\. ?[A-Z]+\.\d+)\)$", _join(parts)):
                code = match[1]
                if grade != match[2] or code in rows:
                    raise ValueError(f"Montana math: duplicate or misplaced {code}")
                text = _join(parts)[:match.start()]
                # The two italic occurrences of 'and' render as six identical
                # codepoints in the PDF text layer. Verified visually on pp. 37 and 39.
                if code in ("MT.1.NBT.3", "MT.2.NBT.4"):
                    text = text.replace(">, =, 𝑎𝑎𝑎𝑎𝑎𝑎 <", ">, =, and <")
                if "𝑎" in text or not text.endswith("."):
                    raise ValueError(f"Montana math: damaged {code}")
                rows[code] = ((grade,), code, text)
                parts = []
        if parts:
            raise ValueError(f"Montana math: incomplete page {page}")
    expected = {f"MT.{g}.{strand}.{i}" for g, counts in _MT_COUNTS.items()
                for strand, n in zip(("CC", "OA", "NBT", "MD", "G"), counts, strict=True)
                for i in range(1, n + 1)}
    # The first geometry code on page 38 has a printed space.
    expected.remove("MT.1.G.1")
    expected.add("MT.1. G.1")
    if rows.keys() != expected:
        raise ValueError("Montana math: incomplete inventory")
    yield from rows.values()


_WA_CODE = re.compile(r"((?:SSS|E\.?|[CHG])\d\.(K|[1-5]|6-8|9-10|11-12|9-12)\. ?\d+)\s+(.+)")
_WA_GRADES = {"9-12": _BANDS["HS"], "9-10": ("9", "10"), "11-12": ("11", "12")}
_WA_COUNTS = {"K": 36, "1": 48, "2": 58, "3": 54, "4": 58, "5": 74, "6-8": 84,
              "9-12": 19, "9-10": 40, "11-12": 73}


def _wa_rows(pages):
    rows = {}
    for page, lines in pages:
        active = False
        code = "C2.5.5" if page == 29 else None
        grade = None
        if code and code not in rows:
            raise ValueError("Missing WA social studies continuation")
        for x, _, size, text in lines:
            if x > 100:
                continue  # Sample questions occupy the right column.
            if page == 104 and text.startswith("The following themes"):
                active = False  # Unnumbered suggested eras, not part of the preceding component.
                continue
            if text == "C o m p o n e n t s" or (page == 104 and text.endswith("students will:")):
                active = True
                continue
            if not active:
                continue
            if round(size, 1) == 10.0 and x in (78, 86, 87, 94) and code:
                rows[code][1].append(text)
                continue
            if round(size, 1) != 10.5:
                break  # References to tribal curriculum are a separate crosswalk.
            if text.endswith("students will:"):
                grade = re.search(r"([678])th grade", text)
                code = None
            elif match := _WA_CODE.fullmatch(text):
                code, band, first = match.groups()
                if code in rows:
                    raise ValueError(f"WA social studies: duplicate {code}")
                if band == "6-8":
                    # Shared skills span grades 6–8. Each other strand has
                    # explicit World (6), Washington (7) and US (8) headings.
                    if not grade:
                        raise ValueError(f"WA social studies: missing middle school course for {code}")
                    grades = _BANDS["MS"] if code.startswith("SSS") else (grade[1],)
                else:
                    grades = _WA_GRADES.get(band, (band,))
                rows[code] = grades, [first]
            elif code:
                rows[code][1].append(text)
            elif not text.startswith("This component is taught"):
                raise ValueError(f"WA social studies: missing code on page {page}")
    return rows


def _wa_social(body):
    pages = _pages(body, "79453b137334441ba39f65fc3feeaa6e8b09d8cee9f0d1ea0e734f5a2c8d187b", 15, 109)
    rows = _wa_rows(pages)
    band_counts = Counter(c.split(".")[-2] for c in rows)
    if band_counts != _WA_COUNTS:
        raise ValueError("WA social studies: incomplete component inventory")
    for code, (grades, pieces) in rows.items():
        # The agency breaks words at line ends. Keep hyphens within year ranges.
        text = re.sub(r"(?<=[a-zA-Z])-\n(?=[a-z])", "", "\n".join(pieces))
        text = " ".join(text.replace("-\n", "-").split())
        if not text.endswith((".", ")", ".”")) and code not in {"C1.2.3", "H1.6-8.3"}:
            raise ValueError(f"WA social studies: truncated {code}")
        yield grades, code, text


WESTERN_READERS = {
    ("WA", "Social Studies"): _wa_social,
    ("NV", "Science"): _nv_science,
    ("NV", "Social Studies"): _nv_social, ("MT", "Math"): montana_math,
}
