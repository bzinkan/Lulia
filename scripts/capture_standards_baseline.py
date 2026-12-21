"""Capture the pre-launch grade reader on an ordered, public-only audit export.

Run this file with the original main checkout on PYTHONPATH, in a fresh
process. This calls its real clean_standards, not the new list cleaner.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from functools import lru_cache
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re

from src.lms_agents.tools.curriculum_units import clean_standards
from src.lms_agents.tools.standards_match import STATE_NAMES, STANDARDS_SUBJECTS

GRADES = ("K", *(str(n) for n in range(1, 13)))


@lru_cache(maxsize=2048)
def before_grades(label):
    """Mirror c90bbfeb grade_overlap_sql for a single grade, including its K-band limitation."""
    if not label:
        return ()
    result = {label} & set(GRADES)
    if label.upper().startswith("K-"):
        result.add("K")
    if "-" in label and (low := re.match(r"^[0-9]+", label)):
        high = re.match(r"^[0-9]+-([0-9]+)", label)
        result.update(GRADES[int(low[0]):int(high[1]) + 1 if high else 13])
    return tuple(g for g in GRADES if g in result)


def public_rows(path, digest):
    with gzip.open(path, "rb") as stream:
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            if row.get("uploaded_by") is not None or row.get("tier") not in ("state", "national"):
                raise ValueError("Expected only rows from public catalogs")
            if row.get("is_active", True) and row.get("subject") in STANDARDS_SUBJECTS.values():
                yield row


def baseline(rows):
    observed = {}
    for (tier, state, subject), group in groupby(rows, lambda r: (r["tier"], r.get("state_code"), r["subject"])):
        if tier == "national":
            state = None
        elif state not in STATE_NAMES:
            continue
        by_grade = defaultdict(list)
        for row in group:
            for grade in before_grades(row["grade_level"]):
                by_grade[grade].append(row)
        for grade, entries in by_grade.items():
            key = state, grade, subject
            if key in observed:
                raise ValueError("Expected one ordered group per state and subject")
            observed[key] = sorted({row["code"] for row in clean_standards(entries, subject)})
    cells = {}
    for state in sorted(STATE_NAMES):
        for grade in GRADES:
            for subject in STANDARDS_SUBJECTS.values():
                own = observed.get((state, grade, subject))
                codes = own or observed.get((None, grade, subject)) or []
                cells[f"{state}/{grade}/{subject}"] = {
                    "catalog": "state" if own else "national" if codes else "unavailable", "codes": codes}
    return cells


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    # A baseline must never accidentally compare the new reader against itself.
    from src.lms_agents.tools import grade_levels
    if hasattr(grade_levels, "grade_span"):
        parser.error("Run in the original main checkout with the pre-launch grade reader")
    digest = hashlib.sha256()
    cells = baseline(public_rows(args.catalog, digest))
    args.output.write_text(json.dumps({"reader": "c90bbfeb", "rows": digest.hexdigest(),
                                       "cells": cells}, ensure_ascii=False), encoding="utf8")
    print(f"Saved {len(cells)} baseline lists")


if __name__ == "__main__":
    main()
