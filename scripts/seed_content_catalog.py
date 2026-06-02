"""Catalog loader + (dry-run) seeder for the slide-deck pipeline.

Reads Lulia_Content_Catalog.xlsx ("Master Catalog" sheet) and normalizes each row
into a work_order the generation engine can consume. Each row = one standard at a
specific grade/course. The grade is mapped to a single token (K, 1..12) so the
pedagogy director can band it (k2/g35/g68/g912); the original Grade/Course is kept
as `course` for course-aware generation.

Usage:
  python scripts/seed_content_catalog.py --xlsx <path> --dry-run [--priority P1] [--limit N]
  python scripts/seed_content_catalog.py --xlsx <path> --seed   (writes to content_catalog DB table)
"""
from __future__ import annotations

import argparse
import re
from collections import Counter

from openpyxl import load_workbook

SHEET = "Master Catalog"

# Band range → representative single grade (for within-band scoping).
_RANGE_REP = {"k-2": "1", "3-5": "4", "6-8": "7"}

# HS course → nominal grade (9-12). Band is always g912; the exact grade only
# affects fine within-band scoping. Substring match, first hit wins (order matters).
_COURSE_GRADE = [
    ("ap ", "11"),                       # all AP → junior-ish
    ("pre-calc", "11"), ("calculus", "12"), ("statistics", "11"),
    ("algebra 1", "9"), ("algebra 2", "10"), ("geometry", "9"),
    ("english 9", "9"), ("english 10", "10"), ("english 11", "11"), ("english 12", "12"),
    ("biology", "9"), ("chemistry", "10"), ("physics", "11"),
    ("earth & space", "9"), ("environmental", "11"), ("anatomy", "11"),
    ("world history", "9"), ("us history", "11"), ("us government", "12"),
    ("economics", "12"), ("geography", "9"), ("psychology", "11"), ("sociology", "11"),
    ("level 1", "9"), ("level 2", "10"), ("level 3", "11"), ("level 4", "12"),
    ("visual art 1", "9"), ("visual art 2", "10"), ("visual art 3", "11"),
    ("music theory", "11"), ("choir", "9"), ("band", "9"), ("theatre", "9"),
    ("intro to", "9"), ("accounting", "11"), ("marketing", "11"),
    ("personal finance", "11"), ("career readiness", "11"),
    ("health", "9"), ("physical education", "9"),
]


def map_grade(grade_course: str, stage: str) -> str:
    """Return a single grade token (K, 1..12) for the pedagogy band."""
    g = (grade_course or "").strip()
    low = g.lower()
    # "Grade 3" → "3"
    m = re.match(r"^grade\s+(k|\d{1,2})$", low)
    if m:
        return m.group(1).upper()
    # bare K / 1..12
    if low in {"k"} or re.fullmatch(r"\d{1,2}", low):
        return g.upper()
    # band ranges
    if low in _RANGE_REP:
        return _RANGE_REP[low]
    # HS course names
    if stage and stage.startswith("High School"):
        for needle, grade in _COURSE_GRADE:
            if needle in low:
                return grade
        return "10"  # default mid-HS
    # specials ranges that slipped through, or anything unrecognized
    if "-" in low:
        head = low.split("-")[0].strip()
        if head == "k" or head.isdigit():
            return _RANGE_REP.get(low, "K" if head == "k" else head).upper()
    return ""  # unmapped — flagged in dry-run


def _first_template(lulia_templates: str) -> str:
    t = (lulia_templates or "").split(",")[0].strip()
    return t or "worksheet"


def load_catalog_rows(xlsx: str, priorities=None, statuses=None, limit=None) -> list[dict]:
    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb[SHEET]
    rows = list(ws.iter_rows(values_only=True))
    hdr = {h: i for i, h in enumerate(rows[0])}

    def cell(r, name):
        return r[hdr[name]] if name in hdr else None

    out = []
    for r in rows[1:]:
        rid = cell(r, "ID")
        if rid is None:
            continue
        priority = str(cell(r, "Priority") or "").strip()
        status = str(cell(r, "Status") or "").strip()
        if priorities and priority not in priorities:
            continue
        if statuses is not None and status not in statuses:
            continue
        grade_course = str(cell(r, "Grade / Course") or "").strip()
        stage = str(cell(r, "Stage") or "").strip()
        grade = map_grade(grade_course, stage)
        out.append({
            "catalog_row_id": int(rid),
            "stage": stage,
            "grade_level": grade,                 # K..12 (banded by pedagogy director)
            "course": grade_course,               # original (e.g. "Algebra 1"); for context
            "subject": str(cell(r, "Subject") or "").strip(),
            "domain": str(cell(r, "Domain / Strand") or "").strip(),
            "topic": str(cell(r, "Unit / Topic") or "").strip(),
            "standards_ids": [str(cell(r, "Standard Code") or "").strip()],
            "standard_description": str(cell(r, "Standard Description") or "").strip(),
            "content_types": str(cell(r, "Content Types") or "").strip(),
            "output_template_id": _first_template(str(cell(r, "Lulia Template(s)") or "")),
            "priority": priority,
        })
        if limit and len(out) >= limit:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--priority", action="append", help="filter, e.g. --priority P1")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    rows = load_catalog_rows(args.xlsx, priorities=set(args.priority) if args.priority else None,
                             limit=args.limit)
    print(f"Loaded {len(rows)} rows"
          + (f" (priority {args.priority})" if args.priority else "")
          + (f" (limit {args.limit})" if args.limit else ""))

    # Coverage report
    bands = Counter()
    unmapped = []
    for w in rows:
        g = w["grade_level"]
        if not g:
            unmapped.append(w)
            continue
        band = "k2" if g in {"K", "1", "2"} else "g35" if g in {"3", "4", "5"} \
            else "g68" if g in {"6", "7", "8"} else "g912"
        bands[band] += 1
    print(f"  band coverage: {dict(bands)}")
    print(f"  UNMAPPED grades: {len(unmapped)}")
    for w in unmapped[:20]:
        print(f"    - row {w['catalog_row_id']}: course={w['course']!r} stage={w['stage']!r}")

    if args.dry_run:
        print("\n--- sample work_orders ---")
        for w in rows[:8]:
            print(f"  #{w['catalog_row_id']} [{w['priority']}] grade={w['grade_level']:>2} "
                  f"({w['course']}) {w['subject']}/{w['standards_ids'][0]} "
                  f"tmpl={w['output_template_id']}  topic={w['topic'][:48]}")


if __name__ == "__main__":
    main()
