"""Read the grade tables from Montana OPI's 2021 social studies PDF."""
from __future__ import annotations

import re


# Printed band, grade placements, PDF pages, counts for CG/E/G/H.
_TABLES = (
    ("K", ("K",), (3,), (3, 2, 1, 1)),
    ("1", ("1",), (4,), (2, 2, 2, 2)),
    ("2", ("2",), (5,), (2, 3, 2, 3)),
    ("3", ("3",), (6,), (3, 3, 3, 2)),
    ("4", ("4",), (7, 8), (5, 4, 4, 4)),
    ("5", ("5",), (9, 10), (5, 6, 3, 5)),
    ("6-8", ("6", "7", "8"), (11, 12, 13), (7, 6, 7, 9)),
    ("9-12", ("9", "10", "11", "12"), (14, 15, 16, 17), (12, 9, 8, 14)),
)


def _page_rows(label, text):
    # The grade heading repeats on continuation pages. A strand heading
    # generally introduces a numbered list. Kindergarten geography and
    # history instead have a single imperative in the heading's own row.
    parts = re.split(r"(?m)^\s*(SS\.\S+)\s*$", text)
    if len(parts) < 5 or parts[1] != f"SS.{label}":
        raise ValueError(f"Expected Montana grade heading SS.{label}")
    for code, description in zip(parts[3::2], parts[4::2], strict=True):
        statement = " ".join(description.split())
        if not re.fullmatch(rf"SS\.(CG|[EGH])\.{re.escape(label)}(?:\.\d+)?", code):
            raise ValueError(f"Unexpected Montana social studies code {code}")
        if code in {"SS.G.K", "SS.H.K"}:
            if not statement.partition("each student will ")[2]:
                raise ValueError(f"Missing kindergarten objective for {code}")
        elif code.count(".") == 2:
            if not statement.endswith("each student will"):
                raise ValueError(f"Check Montana strand heading {code}")
            continue
        if "\ufffd" in statement or len(statement) < 15:
            raise ValueError(f"Check Montana wording for {code}")
        yield code, statement


def montana_social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as document:
        if len(document) != 18 or "Effective date July 1, 2021" not in document[0].get_text():
            raise ValueError("Expected Montana's 2021 social studies standards")
        for label, grades, pages, counts in _TABLES:
            expected = []
            for strand, count in zip(("CG", "E", "G", "H"), counts, strict=True):
                stem = f"SS.{strand}.{label}"
                if count == 1:
                    expected.append(stem)
                else:
                    expected.extend(f"{stem}.{n}" for n in range(1, count + 1))
            rows = [row for page in pages for row in _page_rows(label, document[page - 1].get_text())]
            if [code for code, _ in rows] != expected:
                raise ValueError(f"Unexpected Montana grade {label} inventory")
            for code, text in rows:
                yield grades, code, text
