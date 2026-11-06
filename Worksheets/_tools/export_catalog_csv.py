#!/usr/bin/env python3
"""Export the Master Catalog sheet of Lulia_Content_Catalog.xlsx to CSV.

The app and build_catalog.py never parse xlsx at runtime; they read
    data/prebuilt_worksheets/standards_catalog.csv
which this script produces with the standard library only (no openpyxl).

Usage:
    python Worksheets/_tools/export_catalog_csv.py            # repo-root xlsx -> default csv
    python Worksheets/_tools/export_catalog_csv.py --xlsx path/to/file.xlsx --out out.csv
"""
from __future__ import annotations

import argparse
import csv
import html
import re
import sys
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent.parent
DEFAULT_XLSX = REPO / "Lulia_Content_Catalog.xlsx"
DEFAULT_OUT = REPO / "data" / "prebuilt_worksheets" / "standards_catalog.csv"
SHEET_NAME = "Master Catalog"

CELL_RE = re.compile(
    r'<c r="([A-Z]+)(\d+)"(?: s="\d+")?(?: t="(\w+)")?(?:/>|>(.*?)</c>)', re.S
)


def _col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def load_sheet_rows(xlsx: Path, sheet_name: str) -> list[list[str]]:
    z = zipfile.ZipFile(xlsx)
    workbook = z.read("xl/workbook.xml").decode("utf-8")
    rels = dict(re.findall(r'Id="([^"]+)"[^>]*Target="([^"]+)"', z.read("xl/_rels/workbook.xml.rels").decode("utf-8")))
    sheets = {name: rid for name, rid in re.findall(r'<sheet [^>]*name="([^"]+)"[^>]*r:id="([^"]+)"', workbook)}
    if sheet_name not in sheets:
        raise SystemExit(f"sheet '{sheet_name}' not found; have {list(sheets)}")
    target = rels[sheets[sheet_name]]
    sheet_xml = z.read("xl/" + target.lstrip("/").removeprefix("xl/")).decode("utf-8")
    shared = [_text(m) for m in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8"), re.S)]

    rows: list[list[str]] = []
    for row_xml in re.findall(r"<row [^>]*>(.*?)</row>", sheet_xml, re.S):
        cells: dict[int, str] = {}
        for letters, _rownum, kind, inner in CELL_RE.findall(row_xml):
            inner = inner or ""
            if kind == "s":
                m = re.search(r"<v>(\d+)</v>", inner)
                value = shared[int(m.group(1))] if m else ""
            elif kind == "inlineStr":
                value = _text(inner)
            else:
                m = re.search(r"<v>(.*?)</v>", inner, re.S)
                value = html.unescape(m.group(1)) if m else ""
            cells[_col_index(letters)] = value
        if not cells:
            continue
        width = max(cells) + 1
        rows.append([cells.get(i, "") for i in range(width)])
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--sheet", default=SHEET_NAME)
    args = ap.parse_args(argv)

    rows = load_sheet_rows(args.xlsx, args.sheet)
    if not rows:
        raise SystemExit("no rows read")
    header = rows[0]
    width = len(header)
    body = [r + [""] * (width - len(r)) for r in rows[1:] if any(c.strip() for c in r)]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(r[:width] for r in body)
    print(f"wrote {args.out} : {len(body)} rows, columns = {header}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
