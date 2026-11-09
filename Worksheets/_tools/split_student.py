#!/usr/bin/env python3
"""Produce student-safe copies of every worksheet HTML (answer key removed).

wsgen.py renders each worksheet as two sibling blocks in one file:
    <div class="sheet">...student pages...</div>
    <div class="sheet keypage">...teacher page: answer key + notes...</div>
This tool writes a copy with the keypage block removed to
    Worksheets/derived/student/<same relative path>
so the app can hand students a file that never contained the key.
The split is deterministic (no LLM). A file whose keypage marker is missing is
reported and skipped, never copied as-is.

Usage (from anywhere):
    python Worksheets/_tools/split_student.py            # write missing/changed student copies
    python Worksheets/_tools/split_student.py --check    # report only, write nothing
    python Worksheets/_tools/split_student.py --force    # rewrite every student copy
    python Worksheets/_tools/split_student.py --only "Grade 3/Science"
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent  # Worksheets/
SOURCE_DIR = ROOT / "elementary"
DERIVED_DIR = ROOT / "derived" / "student"
KEY_MARK = '<div class="sheet keypage">'
# Real key content, not the CSS rules every sheet carries in its <style> block.
FORBIDDEN = ("Answer Key", 'class="sheet keypage"', 'class="tnotes"', 'class="key"', "Teacher Page")


def split_student_html(html: str) -> str | None:
    """Return the student-only document, or None if the keypage marker is absent."""
    idx = html.find(KEY_MARK)
    if idx < 0:
        return None
    student = html[:idx].rstrip()
    if "</body>" not in student:
        student += "</body></html>"
    student = student.replace("</title>", " (Student)</title>", 1)
    return student


def is_student_safe(html: str) -> bool:
    return not any(token in html for token in FORBIDDEN)


def iter_sources(only: str | None):
    for dirpath, dirnames, filenames in os.walk(SOURCE_DIR):
        for name in sorted(filenames):
            if not name.endswith(".html"):
                continue
            path = Path(dirpath) / name
            rel = path.relative_to(ROOT).as_posix()
            if only and only.replace("\\", "/") not in rel:
                continue
            yield path, rel


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="report only; write nothing")
    ap.add_argument("--force", action="store_true", help="rewrite every student copy")
    ap.add_argument("--only", help="limit to paths containing this substring, e.g. 'Grade 3/Science'")
    args = ap.parse_args(argv)

    written = skipped = unchanged = 0
    missing_marker: list[str] = []
    unsafe: list[str] = []
    for src, rel in iter_sources(args.only):
        html = src.read_text(encoding="utf-8")
        student = split_student_html(html)
        if student is None:
            missing_marker.append(rel)
            continue
        if not is_student_safe(student):
            unsafe.append(rel)
            continue
        dest = DERIVED_DIR / rel
        if args.check:
            skipped += 1
            continue
        if dest.exists() and not args.force and dest.read_text(encoding="utf-8") == student:
            unchanged += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(student, encoding="utf-8")
        written += 1

    total = written + unchanged + skipped + len(missing_marker) + len(unsafe)
    print(f"sources: {total}  written: {written}  unchanged: {unchanged}  check-only: {skipped}")
    if missing_marker:
        print(f"NO KEY MARKER (skipped, not copied): {len(missing_marker)}")
        for rel in missing_marker[:20]:
            print(f"  {rel}")
    if unsafe:
        print(f"STILL CONTAINS KEY TEXT (skipped): {len(unsafe)}")
        for rel in unsafe[:20]:
            print(f"  {rel}")
    return 1 if (missing_marker or unsafe) else 0


if __name__ == "__main__":
    sys.exit(main())
