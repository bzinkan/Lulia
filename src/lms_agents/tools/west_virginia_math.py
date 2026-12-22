"""West Virginia's overlapping high school math imports, scoped to grade nine.

The 2024 filing prints Algebra I, Geometry and Algebra II as distinct
courses. An exact statement can settle a version, never a course choice.
See scripts.standards_mountain for the published course ranges and reader.
"""
import re

from src.lms_agents.tools.standards_sources import SOURCE_HOLDS, wording_digest


_FILE = "964892ee12fa49cb16f8025fe53d3f42b767134e7afcb146cb8be054ca02e649"
# Current and legacy course titles, plus the cluster prefixes in each tree.
_COURSES = {
    "A1HS": ("Algebra I", "Algebra I", r"A1\.(?:EE|F|G|SP)\.[1-8]", r"M\.A1HS\.[A-J]"),
    "GHS": ("Geometry", "High School Geometry", r"G\.(?:BG|C|E3D|SP|ST|TC)\.[1-5]", r"M\.GHS\.[A-E]"),
    "A2HS": ("Algebra II – Mathematics III", "High School Algebra II",
             r"A2\.(?:EE|F|NS|SP)\.(?:[1-9]|10)", r"M\.A2HS\.[A-K]"),
}


def proposed_choice(name, source, candidates):
    """An exact wording proposal only. The full picker must also confirm both trees."""
    if (name != "wv-math-2024" or not source.wording or source.sha256 != _FILE
            or (source.state, source.subject, source.edition) != ("WV", "Math", "2024")
            or len(candidates) != 2 or {r.get("grade_level") for r in candidates} != {"9", "9-11"}
            or len({r.get("framework_id") for r in candidates}) != 1
            or len({str(r.get("standard_id")) for r in candidates}) != 2
            or any(not _public(r) for r in candidates)):
        return None
    current, legacy = sorted(candidates, key=lambda r: r["grade_level"])
    code = current.get("code") or ""
    if (legacy.get("code") != code or not re.fullmatch(r"M\.(?:A1HS|GHS|A2HS)\.[1-9]\d?", code)
            or code not in source.codes.get("9", ()) or code in SOURCE_HOLDS.get(name, ())):
        return None
    digest = source.wording.get("9", {}).get(code)
    if digest == wording_digest(current["description"]) and digest != wording_digest(legacy["description"]):
        return current
    return None


def _public(row):
    return (row.get("standard_id") and row.get("framework_id") and row.get("tier") == "state"
            and row.get("uploaded_by") is None and not row.get("course_id")
            and row.get("state_code") == "WV" and row.get("subject") == "Math"
            and (row.get("description") or "").strip())


def _course_leaf(row, by_id, parents, course):
    grade, domain = row.get("grade_level"), row.get("domain")
    if not _public(row) or str(row["standard_id"]) in parents or not domain or grade not in {"9", "9-11"}:
        return False
    title, archived, cluster, old_cluster = _COURSES[course]
    node = row
    for marker in (cluster if grade == "9" else old_cluster, r"\[1\]", r"\[0\]"):
        node = by_id.get(str(node.get("parent_id")))
        if (not node or node.get("grade_level") != grade or not re.fullmatch(marker, node.get("code") or "")
                or not _public(node) or node.get("framework_id") != row["framework_id"]):
            return False
        if node["code"] == "[0]":
            return not node.get("parent_id") and node.get("domain") == node["description"] == (
                title if grade == "9" else archived)
        if node.get("domain") != domain or (node["code"] == "[1]" and node["description"] != domain):
            return False
    return False


def matching_courses(rows, variants):
    """Confirm both copies are leaves in the same course before using a proposal."""
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if len(by_id) != len(rows):
        return set()
    parents = {str(r["parent_id"]) for r in rows if r.get("parent_id")}
    allowed = set()
    for key, group in variants.items():
        parts = key.split(".")
        if len(group) != 2 or len(parts) != 3 or parts[1] not in _COURSES:
            continue
        if all(_course_leaf(r, by_id, parents, parts[1]) for r in group):
            allowed.add(key)
    return allowed
