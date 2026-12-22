"""Read grade-specific agency tables from the Northeast."""
from __future__ import annotations

from collections import Counter
from functools import partial
from hashlib import sha256
import re


def _lines(body, pages, *, math=False):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for first, last in pages:
            for number in range(first, last + 1):
                # Word exports can place examples after the next heading in PDF
                # object order. Read in page order, then top to bottom and left to right.
                lines = []
                for block in pdf[number - 1].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
                    for line in block["lines"]:
                        parts = line["spans"]
                        first_span = parts[0]
                        x, y = map(round, first_span["bbox"][:2])
                        if math:
                            # Numerators above the baseline can precede their own
                            # standard number. Sort on the ordinary-size text.
                            normal = max(parts, key=lambda p: p["size"])
                            y = round(normal["bbox"][1])
                            if normal["size"] <= 9 or y >= 730:
                                continue
                        if y < 735 and (math or first_span["size"] >= 10):
                            lines.append((x, y, first_span["font"], first_span["size"], parts))
                for x, y, font, size, parts in sorted(lines, key=lambda r: (r[1], r[0])):
                    yield number, x, y, font, size, parts


def _join(parts):
    text = "\n".join(parts).replace("-\n", "-").replace("–\n", "–")
    return " ".join(text.split())


_ELA_PAGES = {"MA": ((34, 76), (93, 123)), "RI": ((7, 46), (52, 81))}
_BANDS = (*"K12345678", "9-10", "11-12")
_LATER = {"W.K.4", "W.K.9", "W.1.9", "W.2.9", "W.3.9", "L.K.3", "L.1.3"}


def _ela_slots(lines, state):
    grade = strand = current = None
    rows = {}
    for page, x, y, font, size, text in lines:
        if font == "Georgia-Bold":
            current = None
            if size >= 15:
                if match := re.match(r"(?:Kindergarten|Grades? ([\d–-]+)) ", text):
                    grade = (match[1] or "K").replace("–", "-")
                    strand = None
                # Kindergarten's [RF] is on the line below the heading.
                if match := re.search(r"\[(RL|RI|RF|W|SL|L)\]$", text):
                    strand = match[1]
            continue
        if 70 <= x <= 76 and (item := re.fullmatch(r"(\d+)\.(?: (.*))?", text)):
            current = f"{strand}.{grade}.{item[1]}"
            if current in rows or grade not in _BANDS or not strand:
                raise ValueError(f"{state} ELA page {page}: misplaced or duplicate {current}")
            rows[current] = [item[2]] if item[2] else []
            continue
        if (font.endswith("BoldItalic") or "Light" in font
                or (font == "Calibri-Bold" and x < 100)
                or text.startswith(("Connections", "See the pre-K", "See Rhode Island", "See the Rhode",
                                    "In math, instead", "present arguments", "Mathematics."))
                or (font == "Calibri-Italic" and re.match(r"^[1-8]\. ", text))):
            # Worked examples and math-practice links are separate from the
            # standard. A lettered subpart can resume after an example.
            continue
        # Three RI continuation lines return to the left margin.
        if x < 69 and not (state == "RI" and (page, y) in {(14, 729), (43, 622), (43, 638)}):
            current = None
        if current:
            rows[current].append(text)
    return rows


def _ela(body, state):
    def lines():
        for page, x, y, font, size, spans in _lines(body, _ELA_PAGES[state]):
            # Superscript numerals here refer to editorial footnotes.
            text = "".join(s["text"] for s in spans if s["size"] >= 9).replace("\xa0", " ").strip()
            if text:
                yield page, x, y, font, size, text

    rows = _ela_slots(lines(), state)
    expected = set()
    for band in _BANDS:
        for strand, count in (("RL", 10), ("RI", 10), ("RF", 4), ("W", 10), ("SL", 6), ("L", 6)):
            for i in range(1, count + 1):
                if strand == "RF" and (band not in tuple("K12345") or (band not in ("K", "1") and i < 3)):
                    continue
                expected.add(f"{strand}.{band}.{i}")
    if set(rows) != expected:
        raise ValueError(f"{state} ELA: unexpected grade or strand inventory")
    for code, parts in rows.items():
        strand, band, number = code.split(".")
        # RI PDF page 22 has a numbered W.2.9 sentence followed by a
        # later-grade note. Keep both verbatim and hold W.2.5–9 for review.
        text = _join(parts)
        placeholder = code in _LATER and (state, code) != ("RI", "W.2.9")
        if placeholder or (strand == "RL" and number == "8"):
            if not text.startswith(("(Begins in grade ", "(Not applicable.")):
                raise ValueError(f"{code}: expected an explicit placeholder")
            continue
        letters = "".join(re.findall(r"(?:^| )([a-z])\. ", text))
        if (not text.endswith((".", ".)")) or not text[0].isupper() or text.count("(") != text.count(")")
                or letters != "abcdefghij"[:len(letters)]):
            raise ValueError(f"{state} {code}: incomplete statement")
        yield tuple(band.split("-")), code, text


_MATH_PAGES = ((30, 31), (34, 35), (38, 39), (42, 44), (47, 50), (53, 56), (60, 63), (66, 69), (72, 74))
_MATH_DIGEST = {
    "MA": "fb49a07053ce37e5764a471371882c643e076b1d8eeac71134fabc6917881910",
    "RI": "d97dfaa7cb86c056b6a1f525df11b27e5958238663f22a8dd5098a98fa6851a4",
}


def _math_text(parts, code):
    fraction = any("∕" in p["text"] for p in parts)
    result = []
    for part in parts:
        value = part["text"]
        if not fraction and part["size"] < 9 and part["flags"] == 1 and value.strip().isdigit():
            # Distinguish printed powers from numerical footnote markers.
            if code in {"8.NS.A.2", "8.EE.A.2"}:
                value = value.translate(str.maketrans("23", "²³"))
            else:
                value = " "
        result.append(value)
    return "".join(result).replace("\xa0", " ").strip()


def _math_slots(lines, grade):
    domain = cluster = current = None
    example = False
    rows = {}
    for page, x, _, _, _, parts in lines:
        text = "".join(p["text"] for p in parts).replace("\xa0", " ").strip()
        if not text:
            continue
        if re.fullmatch(r"[K1-8]\.[A-Z]+", text):
            if text[0] != grade:
                raise ValueError(f"Unexpected grade on page {page}")
            domain = text
            cluster = current = None
        elif x <= 65:
            if match := re.match(r"^([A-Z])\. ", text):
                cluster = match[1]
            current = None
        elif x < 80 and (match := re.match(r"^(\d+)\. ", text)):
            current = f"{domain}.{cluster}.{match[1]}"
            if not domain or not cluster or current in rows:
                raise ValueError(f"Math page {page}: duplicate or unscoped standard {current}")
            rows[current] = []
            example = False
        if not current:
            continue
        if text.startswith("For example"):
            example = True
        if x >= 100 and re.match(r"^[a-z]\. ", text):
            example = False
        if not example:
            rows[current].append(_math_text(parts, current))
    return rows


def _math(body, state):
    # On MA page 72 and RI page 49 the square root is an inline picture.
    # Its transcription applies only to the exact files inspected visually.
    if sha256(body).hexdigest() != _MATH_DIGEST[state]:
        raise ValueError(f"{state}: recheck the math publication and inline symbols")
    offset = 23 if state == "RI" else 0
    pages = [(a - offset, b - offset) for a, b in _MATH_PAGES]
    counts = (22, 22, 26, 25, 28, 26, 29, 24, 28)
    content = list(_lines(body, pages, math=True))
    for grade, (start, end), count in zip("K12345678", pages, counts, strict=True):
        rows = _math_slots((line for line in content if start <= line[0] <= end), grade)
        if len(rows) != count:
            raise ValueError(f"{state} grade {grade}: expected {count} math standards")
        for code, parts in rows.items():
            text = re.sub(r"^\d+\. ", "", _join(parts))
            if code == "8.EE.A.2":
                if not text.endswith("Know that is irrational."):
                    raise ValueError(f"{state}: unexpected inline square root placement")
                text = text.replace("Know that is irrational.", "Know that √2 is irrational.")
            if (not text.endswith((".", ".)")) or not re.match(r"^(?:a\. )?[A-Z]", text)
                    or text.count("(") != text.count(")") or re.search(r"[\ue000-\uf8ff\ufffd]", text)):
                raise ValueError(f"{state} {code}: incomplete statement")
            yield (grade,), code, text


_PA_SHA = "06088023b42275e8cb0d764f8e3d9be6355bac995335790f674cf4c90c1a3158"
_ME_SHA = "6db53892496965f44a6736f6469be93c79f5c1a8c4341eab2ab2d4b3aef2d7af"


def _table_lines(body, digest, pages):
    # Both agencies export tables in cell order. Keep that order, including
    # nested labels and superscripts, rather than interleaving columns by y.
    if sha256(body).hexdigest() != digest:
        raise ValueError("Recheck the publication, column layout and math symbols")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for first, last in pages:
            for number in range(first, last + 1):
                blocks = pdf[number - 1].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]
                for block in blocks:
                    for line in block["lines"]:
                        x, y = map(round, line["bbox"][:2])
                        spans = line["spans"]
                        yield number, x, y, spans[0]["font"], round(spans[0]["size"], 1), spans


_PA_BANDS = {"K-2": ("K", "1", "2"), "3-5": ("3", "4", "5"),
             "6-8": ("6", "7", "8"), "9-12": ("9", "10", "11", "12")}
_PA_COUNTS = {"K": 10, "1": 9, "2": 11, "3": 15, "4": 14, "5": 15,
              "K-2": 34, "3-5": 41, "6-8": 64, "9-12": 76}
_PA_NOTICES = {"Intentionally Blank", "Refer to other standards in this document to",
               "build a learning progression."}


def _pa_columns(lines):
    current = None
    rows = {}
    for page, x, _, font, size, spans in lines:
        # The State Board includes elementary technology in integrated science.
        # The two right columns on pp. 37–46 belong to a separate 6–12 framework.
        if x < 117 or size > 11 or (page >= 37 and x >= 575):
            continue
        text = "".join(s["text"] for s in spans).strip()
        if not text or text == str(page):
            continue
        if text in _PA_NOTICES:
            current = None
        elif font == "Calibri-Bold":
            m = re.fullmatch(r"3\.[1-5]\.([K1-5]|K-2|3-5|6-8|9-12)\.[A-Z]{1,2}", text)
            if not m or text in rows:
                raise ValueError(f"Check STEELS identifier on page {page}")
            current = text
            origin = x
            rows[current] = (m[1], [])
        elif not current or abs(x - origin) > 1:
            raise ValueError(f"Unscoped STEELS statement on page {page}")
        else:
            rows[current][1].append(text)
    return rows


def _pa_science(body):
    rows = _pa_columns(_table_lines(body, _PA_SHA, [(7, 46)]))
    counts = Counter(band for band, _ in rows.values())
    if counts != _PA_COUNTS:
        raise ValueError("Check STEELS grade and grade-band inventory")
    # These four entries end without a period in the coded agency file.
    unpunctuated = {"3.5.K-2.R", "3.5.K-2.S", "3.5.K-2.U", "3.5.3-5.Y"}
    for code, (band, parts) in rows.items():
        text = _join(parts)
        if len(text) < 20 or not text[0].isupper() or (not text.endswith(".") and code not in unpunctuated):
            raise ValueError(f"Incomplete STEELS standard {code}")
        yield _PA_BANDS.get(band, (band,)), code, text


_ME_PAGES = ((4, 25), (32, 48), (62, 69), (78, 92))
_ME_COUNTS = dict(zip("K12345678", (25, 25, 28, 37, 37, 40, 47, 43, 36), strict=True))
_ME_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def _me_text(spans):
    parts = []
    for span in spans:
        text = span["text"]
        if span["flags"] & 1 and span["size"] <= 4:
            text = " "  # The two fractional-operation footnotes.
        elif span["flags"] & 1 and round(span["size"]) == 8:
            text = text.translate(_ME_SUPERSCRIPT)
        parts.append(text)
    return "".join(parts).strip().replace("\uf0b0", "°")


def _me_columns(lines):
    rows, active = {}, {}
    fraction = []
    for page, x, y, font, size, spans in lines:
        if y >= 540 or x < 110:
            continue
        text = _me_text(spans)
        if not text:
            continue
        if size >= 14:
            active.clear()  # A new strand or standard group begins.
            continue
        # Childhood tables use three columns. Each can continue independently
        # onto the next page. The early-adolescence table spans the whole page.
        col = 0 if x < 275 else 1 if x < 475 else 2
        if page == 21 and x in (340, 346):
            if active.get(0) != "7.RP.A.1":
                raise ValueError("Unexpected Maine fraction location")
            if font == "CambriaMath":
                fraction.append(text)
                continue
            if fraction != ["1", "2", "1", "4"] or not text.startswith("miles per hour"):
                raise ValueError("Recheck the stacked Maine fraction")
            text = "(1/2) / (1/4) " + text
            col = 0
        # Keep separately numbered subparts. The PDF prints 4.Md.C.5a in mixed case.
        match = re.fullmatch(r"([K1-8]\.[A-Za-z]+\.[A-Z]\.\d+[a-z]?):\s*(.*)", text)
        if match:
            code, text = match.groups()
            if code in rows:
                raise ValueError(f"Duplicate Maine standard {code}")
            rows[code] = []
            active[col] = code
        if col in active:
            rows[active[col]].append(text)
    return rows


def _me_math(body):
    # High-school pathways, modeling stars and advanced (+) content need
    # separate course review. Only use K–8 performance expectations here.
    rows = _me_columns(_table_lines(body, _ME_SHA, _ME_PAGES))
    if Counter(code[0] for code in rows) != _ME_COUNTS:
        raise ValueError("Check Maine mathematics grade inventory")
    for code, parts in rows.items():
        # Preserve a minus sign at a line break separately from a hyphen.
        text = " ".join(re.sub(r"(?<=\w)-\n", "-", "\n".join(parts)).split())
        if (not text or re.search(r"[\ue000-\uf8ff\ufffd]", text)
                or (code == "7.RP.A.1" and "(1/2) / (1/4)" not in text)):
            raise ValueError(f"Recheck Maine math notation in {code}")
        yield (code[0],), code, text


_ME_SCIENCE_SHA = "29309e8785f9fc8a75e34cb110d5247d535534bc3d538188eef26f3d3bd5fdc0"
_ME_SCIENCE_COUNTS = {"K": 10, "1": 9, "2": 11, "3": 15, "4": 14, "5": 13,
                      "K-2": 3, "3-5": 3, "MS": 59, "HS": 71}
_ME_SCIENCE_BANDS = {"K-2": ("K", "1", "2"), "3-5": ("3", "4", "5"),
                     "MS": ("6", "7", "8"), "HS": ("9", "10", "11", "12")}
_ME_SCIENCE_LABEL = re.compile(r"((K-2|3-5|MS|HS|[K1-5])-(?:PS|LS|ESS|ETS)\d-\d+)\s+(.+)")


def _me_science_slots(lines):
    rows, active = {}, {}
    for page, x, y, font, _, spans in lines:
        if page == 3 and y < 435:  # The code diagram above the first real table is an example.
            continue
        text = "".join(part["text"] for part in spans).strip()
        if not text:
            continue
        match = _ME_SCIENCE_LABEL.fullmatch(text)
        # Each column can continue on a new page while the adjacent column
        # has already switched to explanatory text. Track the two independently.
        if match:
            code, band, start = match.groups()
            if code in rows or font != "Arial-BoldMT":
                raise ValueError(f"Check Maine science expectation {code}")
            rows[code] = (band, [start])
            active[x] = code
        elif font == "Arial-BoldMT":
            if x not in active:
                raise ValueError(f"Unscoped Maine science text on page {page}")
            rows[active[x]][1].append(text)
        else:
            active.pop(x, None)  # Explanations and topic labels are not expectations.
    return rows


def _me_science(body):
    rows = _me_science_slots(_table_lines(body, _ME_SCIENCE_SHA, [(3, 64)]))
    if Counter(band for band, _ in rows.values()) != _ME_SCIENCE_COUNTS:
        raise ValueError("Check Maine science grade inventory")
    for code, (band, parts) in rows.items():
        text = _join(parts)
        if (len(text) < 38 or not text[0].isupper() or "further explanation" in text.casefold()
                or (not text.endswith(".") and code not in {"HS-LS3-1", "MS-ESS2-1"})):
            raise ValueError(f"Incomplete Maine science statement {code}")
        yield _ME_SCIENCE_BANDS.get(band, (band,)), code, text


NORTHEAST_READERS = {
    (state, subject): partial(reader, state=state)
    for state in ("MA", "RI")
    for subject, reader in (("ELA", _ela), ("Math", _math))
} | {("PA", "Science"): _pa_science, ("ME", "Math"): _me_math, ("ME", "Science"): _me_science}
