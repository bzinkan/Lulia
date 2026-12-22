"""Read NH's June 2006 K–12 framework tables of grade-band expectations."""

from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import re
import sys


_SHA = "9ec4653cffc0e28abbc8299f6b26586d9c569c1e5cc481a5cff72377c88d7172"
_BANDS = {"K-2": tuple("K12"), "3-4": ("3", "4"), "5-6": ("5", "6"),
          "7-8": ("7", "8"), "9-12": ("9", "10", "11", "12")}
# Grade-band strand inventory, in order CV, EC, GE, HI, WH.
_COUNTS = {"2": (10, 6, 12, 8, 3), "4": (6, 16, 24, 15, 5), "6": (10, 8, 18, 10, 17),
           "8": (9, 19, 7, 13, 6), "12": (14, 21, 25, 23, 23)}
_EXPECTATION = re.compile(r"(SS:(?:CV|EC|GE|HI|WH):(\d+):\d+\.\d+): ?(.+)")


def _table(number, lines, *, include_themes=False):
    # The two columns interleave on page 19, splitting the second K–2
    # expectation in half. Keep each column intact and use its own heading.
    bands = ("K-2", "3-4") if number <= 43 else ("5-6", "7-8") if number <= 76 else ("9-12",)
    headers = [text for _, _, text in lines if text.startswith("Grades ")]
    columns = {294: bands[0]}
    if len(bands) == 2:
        columns[517] = bands[1]
    if not headers and not any(x in columns for x, _, _ in lines):
        return  # Introduction to a strand, with no table.
    if headers != [f"Grades {band}" for band in bands]:
        raise ValueError(f"NH page {number}: grade headings changed")
    for left, band in columns.items():
        grades = _BANDS[band]
        rows = {}
        code = None
        for _, text in sorted((y, t) for x, y, t in lines if x == left):
            if match := _EXPECTATION.fullmatch(text):
                code = match[1]
                if match[2] != grades[-1] or code in rows:
                    raise ValueError(f"NH page {number}: misplaced or duplicate code {code}")
                rows[code] = [match[3]]
            elif code and "SS:" not in text:
                rows[code].append(text)
            else:
                raise ValueError(f"NH page {number}: unexpected expectation text")
        for code, parts in rows.items():
            # Themes are cross-references, not part of the expectation.
            full = "\n".join(parts).replace("-\n", "-")
            statement, marker, _ = full.partition("(Themes")
            statement = " ".join(statement.split())
            if not marker or len(statement) < 30:
                raise ValueError(f"NH page {number}: incomplete expectation {code}")
            yield grades, code, " ".join(full.split()) if include_themes else statement


def _lines(page):
    import pymupdf

    for block in page.get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
        for line in block["lines"]:
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            if text:
                # The source has a 90° page rotation.
                x, y = (pymupdf.Rect(line["bbox"]) * page.rotation_matrix).tl
                yield round(x), round(y), text


def new_hampshire_social(body, *, include_themes=False):
    if sha256(body).hexdigest() != _SHA:
        raise ValueError("NH social studies: unrecognized publication")
    import pymupdf

    # The archived PDF lacks an optional layer configuration. Preserve
    # the MuPDF diagnostic on stderr so it cannot corrupt offline JSON.
    with redirect_stdout(sys.stderr), pymupdf.open(stream=body, filetype="pdf") as pdf:
        rows = [row for number in range(16, 102)
                for row in _table(number, list(_lines(pdf[number - 1])), include_themes=include_themes)]
    counts = Counter((grades[-1], code.split(":")[1]) for grades, code, _ in rows)
    expected = {(grade, strand): n for grade, group in _COUNTS.items()
                for strand, n in zip(("CV", "EC", "GE", "HI", "WH"), group, strict=True)}
    if counts != expected or len(rows) != len({code for _, code, _ in rows}):
        raise ValueError("NH social studies: incomplete or duplicate expectations")
    yield from rows
