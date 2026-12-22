"""Recognize complete Iowa science alternate-assessment ladders in core grade lists.

Iowa identifies Dynamic Learning Maps as its alternate assessment:
https://educate.iowa.gov/pk-12/standards/assessment/summative
The legacy DLM publication places Target, Precursor and Initial under one EE
identifier. Those are distinct levels, never three interchangeable wordings.
https://dynamiclearningmaps.org/sites/default/files/documents/Science/Science_EEs_Combined.pdf

Leave individual records, direct lookups, course choices and private lists
alone. No level is a default. A code alone still cannot select among them.
"""
from collections import defaultdict

from src.lms_agents.tools.grade_levels import grade_label


_BANDS = {"5": ("5", "5"), **dict.fromkeys(("6", "7", "8"), ("MS", "6-8")), "11": ("HS", "11")}
_DOMAINS = {"ESS": "Earth and Space", "LS": "Life", "PS": "Physical"}
# Reviewed identifier and topic pairs in the legacy three-level import.
_TOPICS = {
    "5": {"ESS1-2": "B", "ESS2-1": "A", "ESS3-1": "C", "LS1-1": "C", "LS2-1": "A",
          "PS1-2": "A", "PS1-3": "A", "PS2-1": "B", "PS3-1": "D"},
    "MS": {"ESS1-1": "B", "ESS2-1": "A", "ESS2-2": "A", "ESS2-6": "D", "ESS3-1": "A",
           "ESS3-3": "C", "LS1-3": "A", "LS1-5": "B", "LS2-2": "A", "LS3-2": "B",
           "PS1-2": "A", "PS2-2": "A", "PS3-3": "B", "PS4-2": "A"},
    "HS": {"ESS1-4": "B", "ESS2-1": "A", "ESS2-4": "D", "ESS3-1": "A", "ESS3-2": "A",
           "ESS3-3": "C", "LS1-2": "A", "LS1-4": "A", "LS2-2": "A", "LS3-2": "B",
           "LS4-2": "C", "PS1-2": "A", "PS2-3": "A", "PS3-4": "B", "PS4-5": "A"},
}


def _complete(code, group, band, by_id, parents):
    prefix, label = band
    if len(group) != 3 or len({r.get("parent_id") for r in group}) != 1:
        return False
    suffix = code.removeprefix(f"EE.{prefix}-")
    topic = _TOPICS[prefix].get(suffix)
    if not topic or code != f"EE.{prefix}-{suffix}":
        return False
    idea = suffix.split("-")[0]
    domain = _DOMAINS[idea[:-1]]
    node = group[0]
    for marker in (f"{idea}.{topic}", idea, "[0]"):
        node = by_id.get(str(node.get("parent_id")))
        if (not node or node.get("code") != marker or node.get("grade_level") != label
                or node.get("domain") != domain or not (node.get("description") or "").strip()):
            return False
    if node.get("parent_id") or node.get("description") != domain:
        return False
    levels = set()
    for item in group:
        if (item.get("code") != code or item.get("grade_level") != label or item.get("domain") != domain
                or str(item["standard_id"]) in parents):
            return False
        text = " ".join((item.get("description") or "").split())
        level, _, statement = text.partition(": ")
        # In one legacy import the level prefix alone is missing. The DLM
        # table on p. 27 identifies this exact text as the initial level.
        if code == "EE.MS-ESS2-2" and text == "Identify differences in weather conditions from day to day.":
            level, statement = "Initial Level", text
        if not statement:
            return False
        levels.add(level)
    return levels == {"Initial Level", "Precursor Level", "Target Level"}


def core_rows(grade, rows, counts=None):
    """Project only complete ladders already blocked by the planner's conflict check."""
    from src.lms_agents.tools.curriculum_units import clean_standards
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_DISAGREEMENTS, canonical_code

    grade = grade_label(grade)
    band = _BANDS.get(grade)
    name = REFERENCE.get(("IA", grade, "Science"))
    source = PUBLICATIONS.get(name)
    if (not band or name != "ia-science-2025" or not source or not source.wording
            or (source.state, source.subject, source.edition) != ("IA", "Science", "2025")):
        return rows
    expected = source.codes.get(grade)
    if (not expected or expected != source.wording.get(grade, {}).keys()
            or any(code_key(c).startswith("EE.") for c in expected.union(SOURCE_DISAGREEMENTS.get(name, ())))):
        return rows
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if (len(by_id) != len(rows) or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("state_code") != "IA" or r.get("subject") != "Science"
                   or r.get("tier") != "state" or r.get("uploaded_by") is not None or r.get("course_id") for r in rows)):
        return rows
    parents = {str(r["parent_id"]) for r in rows if r.get("parent_id")}
    groups = defaultdict(list)
    for row in rows:
        key = code_key(row.get("code"))
        if key.startswith("EE."):
            groups[key].append(row)
    complete = {key for key, group in groups.items() if _complete(key, group, band, by_id, parents)}
    if not complete:
        return rows
    before = clean_standards(rows, "Science")
    if not expected.issubset({canonical_code(r["code"]) for r in before}):
        return rows
    complete.intersection_update(code_key(r["code"]) for r in before)
    if not complete:
        return rows
    projected = [{**r, "code": ""} if r.get("code") in complete else r for r in rows]
    kept = [r for r in before if code_key(r["code"]) not in complete]
    if clean_standards(projected, "Science") != kept:
        return rows
    if counts is not None:
        counts["alternate_ladders"] = len(complete)
        counts["alternate_ladder_keys"] = sorted(complete)
    return projected
