"""Read Wisconsin ELA grade columns and New York science performance expectations."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import re


def _pages(body, digest, numbers):
    if sha256(body).hexdigest() != digest:
        raise ValueError("Unreviewed standards publication")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for number in numbers:
            lines = []
            for block in pdf[number - 1].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
                for line in block["lines"]:
                    spans = line["spans"]
                    text = " ".join("".join(s["text"] for s in spans).split())
                    if text:
                        lines.append((line["bbox"][0], spans[0]["font"], spans[0]["size"], text))
            yield number, lines


def _join(lines):
    return " ".join("\n".join(lines).replace("-\n", "-").split())


# Each strand restarts with K–2, 3–5, 6–8, then two high school columns.
_WI_BANDS = (tuple("K12"), tuple("345"), tuple("678"), ("9-10", "11-12"))
_WI_PAGES = {
    "RF": ((26, 28), (29, 30)),
    "R": ((33, 34), (35, 37), (38, 40), (41, 43)),
    "W": ((46, 49), (50, 53), (54, 58), (59, 62)),
    "SL": ((65, 66), (67, 68), (69, 71), (72, 73)),
    "L": ((76, 80), (81, 86), (87, 90), (91, 93)),
}
_WI_CODE = re.compile(r"(RF|R|W|SL|L)\.(K|[1-8]|9-10|11-12|9\.10)\.(\d+)(?=\s|$)")
_WI_BAND_GRADES = {"9-10": ("9", "10"), "11-12": ("11", "12")}


def _wi_column(number, strand, band, lines, rows):
    code = None
    if number in (55, 60):
        # Split writing rows repeat the code and opening sentence only.
        code = f"W.{band}.2"
        if (len(lines) < 3 or lines[0] != code or code not in rows
                or not _join(rows[code]).startswith(lines[1] + " a.")
                or not lines[2].startswith("b." if number == 55 else "c.")):
            raise ValueError(f"WI ELA: inconsistent continuation of {code}")
        lines = lines[2:]
    elif number == 70:  # SL.6.1 through SL.8.1 resume at subpart d without repeating the code.
        code = f"SL.{band}.1"
        if code not in rows or not lines or not lines[0].startswith("d."):
            raise ValueError(f"WI ELA: missing continuation of {code}")
    for text in lines:
        if match := _WI_CODE.match(text):
            code = match[0]
            # Both the 2020 original (p. 52) and the reissue (p. 62) print
            # W.9.10.9. Preserve it verbatim in the 9–10 column only.
            printed_band = "9-10" if code == "W.9.10.9" else match[2]
            if strand != match[1] or band != printed_band or code in rows:
                raise ValueError(f"WI ELA page {number}: duplicate or misplaced {code}")
            rows[code] = []
            text = text[match.end():].strip()
        if not code:
            if number == 26 and band == "2" and text == "Not applicable in grade 2.":
                continue
            raise ValueError(f"WI ELA page {number}: missing code")
        if text:
            rows[code].append(text)


_WI_TABLES = {page: (strand, _WI_BANDS[i]) for strand, sections in _WI_PAGES.items()
              for i, (start, end) in enumerate(sections) for page in range(start, end + 1)}


def _wi_rows(pages):
    rows = {}
    for page, lines in pages:
        strand, bands = _WI_TABLES[page]
        columns = [[] for _ in bands]
        started = False
        for x, font, size, text in lines:
            if font == "Lato-Black" and size < 12:
                started = True
            if started and font == "Lato-Regular":
                # Grade 3 subparts include 8pt text. Retain all body sizes.
                i = int(x > 336) if len(bands) == 2 else int(x > 230) + int(x > 430)
                columns[i].append(text)
        for band, column in zip(bands, columns, strict=True):
            _wi_column(page, strand, band, column, rows)
    return rows


def _wi_ela(body):
    rows = _wi_rows(_pages(body, "a23b381e0460eaffba2ceef6aac1741c9228833e145a3f4eb17e279905552d99", _WI_TABLES))
    expected = {f"{strand}.{band}.{n}" for group in _WI_BANDS for band in group
                for strand, count in (("R", 9), ("W", 9), ("SL", 5), ("L", 6))
                for n in range(1, count + 1)}
    expected.remove("W.9-10.9")
    expected.add("W.9.10.9")
    expected.update(f"RF.{g}.{n}" for g, first in zip("K12345", (1, 1, 2, 3, 3, 3), strict=True)
                    for n in range(first, 5))
    if set(rows) != expected:
        raise ValueError("WI ELA: incomplete grade inventory")
    for code, lines in rows.items():
        band = "9-10" if code == "W.9.10.9" else _WI_CODE.fullmatch(code)[2]
        text = _join(lines)
        if not text.endswith((".", ")")):
            raise ValueError(f"WI ELA: truncated {code}")
        yield _WI_BAND_GRADES.get(band, (band,)), code, text


# The high school Earth and Space Science pages include four literal
# dot-prefixed identifiers. Two physics labels run directly into the verb.
_NY_CODE = re.compile(r"((K-2|3-5|[K1-5]|MS|HS)(?:-|\. ?(?=ESS[23]-))(?:PS|LS|ESS|ETS)\d-\d+)"
                      r"(?:\.(?=[A-Z])|\.?(?=\s|$))")
_NY_BANDS = {"K-2": tuple("K12"), "3-5": tuple("345"), "MS": tuple("678"), "HS": ("9", "10", "11", "12")}
_NY_COUNTS = {"K": 11, "1": 9, "2": 11, "K-2": 3, "3": 16, "4": 14, "5": 13, "3-5": 3, "MS": 62, "HS": 79}
_NY_GRADES = {n: band for band, start, end in (
    ("K", 4, 7), ("1", 9, 11), ("2", 12, 14), ("K-2", 15, 15),
    ("3", 16, 19), ("4", 20, 24), ("5", 25, 28), ("3-5", 29, 29),
    ("MS", 30, 52), ("HS", 54, 83),
) for n in range(start, end + 1)}


def _ny_rows(pages):
    rows = {}
    for page, lines in pages:
        code = None
        for x, font, size, text in lines:
            if text.startswith(("The performance expectations above", "Science and Engineering Practices")):
                break
            if font != "Tahoma-Bold" or size < 8:
                continue  # Connections on intervening pages refer back to the codes.
            if match := _NY_CODE.match(text):
                code, band = match.groups()
                if x > 75 or code in rows or _NY_GRADES.get(page) != band:
                    raise ValueError(f"NY science page {page}: duplicate or misplaced {code}")
                rows[code] = []
                text = text[match.end():].strip()
            if code:
                statement, bracket, _ = text.partition("[")
                if statement.strip():
                    rows[code].append(statement.strip())
                if bracket:
                    code = None  # Clarifications and assessment boundaries are separate.
    return rows


def _ny_science(body):
    rows = _ny_rows(_pages(body, "673499b3a712830b56117d4cfd69cf53bc23bd7f37a123f1a030924f07527670", _NY_GRADES))
    if Counter(_NY_CODE.fullmatch(c)[2] for c in rows) != _NY_COUNTS:
        raise ValueError("NY science: incomplete grade inventory")
    for code, lines in rows.items():
        band = _NY_CODE.fullmatch(code)[2]
        text = _join(lines)
        # Page 64 has no period before the LS1-3 clarification. Do not add one.
        unpunctuated = code == "HS-LS1-3" and text.endswith("maintain homeostasis")
        if len(text) < 40 or not (unpunctuated or text.endswith((".", "*"))):
            raise ValueError(f"NY science: truncated {code}")
        yield _NY_BANDS.get(band, (band,)), code, text


NORTH_READERS = {("WI", "ELA"): _wi_ela, ("NY", "Science"): _ny_science}
