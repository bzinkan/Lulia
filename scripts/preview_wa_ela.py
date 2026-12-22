"""Opt-in, local OSPI ELA 2026 comparison. No database, registration or approval."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re


_WORKBOOK = "cf713cf960555fb05cb29d55d91092ca574a76985b8244c77ebfb41c7d92c2f4"
_PDF = "b53dcaf143231f552262703c507885eb9ba22315983463b66c9377c7c6a71c55"
_BANDS = (*"K12345678", "9-10", "11-12")
_DOMAINS = {"R": 6, "W": 6, "SLDF": 5, "L": 5, "RML": 5}
_HEADER = ("Original Order", "Full Code", "Grade Level", "Domain", "Number", "2026 English Language Arts Standard")
# These are the only deferred positions in the agency table.
_EXCLUDED = {
    "K": ("R.6", "W.4", "RML.2", "RML.3", "RML.4", "RML.5"),
    **{g: ("R.6",) for g in "123"}, **{g: ("R.2",) for g in "456"},
    **{g: ("R.2", "R.3") for g in "78"},
    **{g: ("R.2", "R.3", "L.5") for g in ("9-10", "11-12")},
}
_SKIP = {f"ELA.{band}.{suffix}" for band, suffixes in _EXCLUDED.items() for suffix in suffixes}


def _rows(values):
    expected = [(band, domain, n) for band in _BANDS for domain, count in _DOMAINS.items()
                for n in range(1, count + 1)]
    if len(values) != len(expected):
        raise ValueError("Washington ELA: incomplete worksheet")
    records = {}
    for i, (row, key) in enumerate(zip(values, expected, strict=True), 1):
        index, printed, band, domain, n, text = row
        code = f"ELA.{band}.{domain}.{n}"
        if (index != i or (str(band), domain, n) != key or not isinstance(printed, str)
                or printed.replace("–", "-") != code or not isinstance(text, str)):
            raise ValueError(f"Washington ELA: check row {i + 3}")
        text = " ".join(text.split())
        if code in _SKIP:
            if not text.startswith("Not in "):
                raise ValueError(f"Washington ELA: changed deferral {code}")
        elif not text.startswith("Students "):
            raise ValueError(f"Washington ELA: missing wording {code}")
        else:
            records[code] = text
    return records


def _read(body):
    if sha256(body).hexdigest() != _WORKBOOK:
        raise ValueError("Washington ELA: workbook changed")
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True, data_only=True, keep_links=False)
    try:
        sheet = book["ELA26 and Connections"]
        for tab in (sheet, book["File Overview"]):
            if " ".join(str(tab["A2"].value).split()) != "November 2026 | v4.0":
                raise ValueError("Washington ELA: changed edition")
        rows = sheet.iter_rows(min_row=3, max_col=6, values_only=True)
        if next(rows) != _HEADER:
            raise ValueError("Washington ELA: changed headers")
        return _rows(list(rows))
    finally:
        book.close()


def _compare(records, pages):
    # A code inside a sentence is a cross-reference. Only collect headings.
    headings = {}
    code = None
    for page in pages:
        for raw in page.splitlines()[2:]:  # Year and page number
            line = " ".join(raw.split())
            m = re.match(r"^(?:PRIORITY: )?(ELA\.[K\d–-]+\. ?[A-Z]+\.\d+)(?=\s|Students\b|$)", line)
            if m:
                code = m[1].replace("–", "-").replace(" ", "")
                if code in headings:
                    raise ValueError(f"Washington ELA: repeated PDF heading {code}")
                headings[code] = []
                line = line[m.end():].strip()
            if code and line:
                headings[code].append(line)
    if set(headings) != records.keys() | _SKIP:
        raise ValueError("Washington ELA: PDF inventory differs")
    if {k for k, parts in headings.items() if " ".join(parts).startswith("Not in ")} != _SKIP:
        raise ValueError("Washington ELA: PDF deferrals differ")
    # What follows a statement can include a new domain heading. These are
    # prefix comparisons for review, never certification of exact agreement.
    return sorted(k for k, text in records.items() if not " ".join(headings[k]).startswith(text))


def preview(workbook, pdf, *, include_statements=False):
    records = _read(workbook)
    if sha256(pdf).hexdigest() != _PDF:
        raise ValueError("Washington ELA: PDF changed")
    import pymupdf

    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        differences = _compare(records, (doc[i].get_text() for i in range(15, 89)))
    grades = {}
    for code, text in records.items():
        for grade in code.split(".")[1].split("-"):
            grades.setdefault(grade, {})[code] = text
    return {
        "state": "WA", "subject": "ELA", "edition": "November 2026 v4.0",
        "status": "transition_preview", "workbook_sha256": _WORKBOOK, "pdf_sha256": _PDF,
        "distinct_codes": len(records), "placements": sum(map(len, grades.values())),
        "grades": {grade: len(values) for grade, values in grades.items()},
        "excluded": sorted(_SKIP), "pdf_prefix_differences": differences,
        **({"statements": grades} if include_statements else {}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Local folder with wa-ela-2026.xlsx and wa-ela-2026.pdf")
    parser.add_argument("--include-statements", action="store_true", help="Print the full local grade lists")
    args = parser.parse_args()
    try:
        result = preview((args.directory / "wa-ela-2026.xlsx").read_bytes(),
                         (args.directory / "wa-ela-2026.pdf").read_bytes(),
                         include_statements=args.include_statements)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
