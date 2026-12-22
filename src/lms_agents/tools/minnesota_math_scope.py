"""Expose the numbered benchmarks in Minnesota's public 2007 K–8 math tree."""
from __future__ import annotations

from collections import Counter, defaultdict


def benchmark_parents(rows: list[dict]) -> set[str]:
    """Group only intact printed sibling sets. Wording and conflicts stay with state_selection."""
    from src.lms_agents.tools.curriculum_units import _SUPPORT_HEADING, _one_line
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE

    if not rows:
        return set()
    grade = rows[0].get("grade_level")
    framework = rows[0].get("framework_id")
    if not framework or grade not in ("K", "1", "2", "3", "4", "5", "6", "7", "8"):
        return set()
    if any(r.get("tier") != "state" or r.get("state_code") != "MN" or r.get("subject") != "Math"
           or r.get("framework_id") != framework or r.get("grade_level") != grade or not r.get("standard_id")
           or r.get("uploaded_by") is not None or r.get("teacher_id") is not None
           or r.get("course_id") is not None or r.get("is_active", True) is not True
           for r in rows):
        return set()
    name = REFERENCE.get(("MN", grade, "Math"))
    source = PUBLICATIONS.get(name)
    if (name != "mn-math-2007" or not source or source.state != "MN" or source.subject != "Math"
            or source.edition != "2007" or not source.wording or not source.wording.get(grade)
            or source.codes.get(grade) != source.wording[grade].keys()):
        return set()

    by_id = {str(r["standard_id"]): r for r in rows}
    if len(by_id) != len(rows):
        return set()
    children = defaultdict(list)
    for row in rows:
        if row.get("parent_id"):
            children[str(row["parent_id"])].append(row)
    counts = Counter(_one_line(r.get("code")) for r in rows)
    expected = defaultdict(set)
    for code in source.codes.get(grade, ()):
        expected[code.rsplit(".", 1)[0]].add(code)

    # The other tree in this import uses bare numeric parents and reuses
    # benchmark numbers for different topics. Never infer links by prefix.
    domains = {"1": "Number & Operation", "2": "Algebra", "3": "Geometry & Measurement",
               "4": "Data Analysis" if grade in ("3", "4", "5") else "Data Analysis & Probability"}
    result = set()
    for identity, parent in by_id.items():
        code = parent.get("code")
        if code not in expected or code in source.codes[grade] or counts[code] != 1:
            continue
        domain = domains.get(code.split(".")[1])
        root = by_id.get(str(parent.get("parent_id")))
        if (not root or root.get("parent_id") or root.get("code") != "[0]"
                or root.get("description") != domain or root.get("domain") != domain):
            continue
        members = children[identity]
        if len(members) != len(expected[code]) or {r.get("code") for r in members} != expected[code]:
            continue
        if any(str(r["standard_id"]) in children for r in members):
            continue
        if all(r.get("domain") == domain and (text := _one_line(r.get("description")))
               and not _SUPPORT_HEADING.match(text) for r in [parent, *members]):
            result.add(identity)
    return result
