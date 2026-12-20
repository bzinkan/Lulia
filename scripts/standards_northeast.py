"""Read the separately published Massachusetts and Rhode Island grade standards."""
from __future__ import annotations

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
        # RI page 22 numbers W.2.5–9 inconsistently with its own example.
        # Do not renumber or represent this grade as a complete list.
        if state == "RI" and band == "2":
            continue
        text = _join(parts)
        if code in _LATER or (strand == "RL" and number == "8"):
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


NORTHEAST_READERS = {
    (state, subject): partial(reader, state=state)
    for state in ("MA", "RI")
    for subject, reader in (("ELA", _ela), ("Math", _math))
}
