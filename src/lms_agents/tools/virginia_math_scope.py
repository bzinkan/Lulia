"""Keep repeated list markers inside the Virginia secondary math course trees.

This is a structural projection of one legacy public import. It does not
identify an edition, change a parent, assign a course or invent a child code.
"""
from collections import defaultdict

from src.lms_agents.tools.grade_levels import grade_label


# Observed complete outline shapes: course, section, number of lettered parts.
_SHAPES = {
    "A.2": ("Algebra I", "Expressions and Operations", 3),
    "A.5": ("Algebra I", "Equations and Inequalities", 4),
    "A.6": ("Algebra I", "Equations and Inequalities", 2),
    "AII.1": ("Algebra II", "Expressions and Operations", 4),
    "AII/T.1": ("Algebra II and Trigonometry", "Expressions and Operations", 4),
    "AII/T.18": ("Algebra II and Trigonometry", "Trigonometry", 4),
    "G.1": ("Geometry", "Reasoning, Lines, and Transformations", 4),
    "G.2": ("Geometry", "Reasoning, Lines, and Transformations", 3),
    "G.3": ("Geometry", "Reasoning, Lines, and Transformations", 4),
    "G.11": ("Geometry", "Polygons and Circles", 3),
    "G.14": ("Geometry", "Three-Dimensional Figures", 4),
    "T.6": ("Trigonometry", "Trigonometry", 4),
}
_COMBINED = {"AII/T.1": "AII.1", "AII/T.18": "T.6"}
_MARKERS = ("a)", "b)", "c)", "d)")


def secondary_rows(grade, rows, counts=None):
    """Mask only repeated markers on copies, with no change to any other visible record."""
    from src.lms_agents.tools.curriculum_units import _one_line, _SUPPORT_HEADING, clean_standards
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import REFERENCE

    grade = grade_label(grade)
    if grade not in {"9", "10", "11", "12"} or ("VA", grade, "Math") in REFERENCE:
        return rows
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if (len(by_id) != len(rows) or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("tier") != "state" or r.get("uploaded_by") is not None
                   or r.get("course_id") or r.get("state_code") != "VA" or r.get("subject") != "Math"
                   or r.get("grade_level") != "9-12" for r in rows)):
        return rows
    labels, children = defaultdict(list), defaultdict(list)
    for row in rows:
        if row.get("parent_id"):
            children[str(row["parent_id"])].append(row)
        key = code_key(row.get("code"))
        if key.lower() in _MARKERS:
            labels[key].append(row)
    if not any(len(group) > 1 for group in labels.values()):
        return rows

    before = clean_standards(rows, "Math")
    visible = {r["code"] for r in before}
    outlines = {}
    for identity, group in children.items():
        parent = by_id.get(identity)
        if not parent or parent.get("code") not in _SHAPES:
            continue
        code = parent["code"]
        course, heading, size = _SHAPES[code]
        section = by_id.get(str(parent.get("parent_id")))
        if (not section or section.get("code") != ("[0]" if code == "T.6" else "[1]")
                or section.get("description") != heading or len(group) != size
                or {r.get("code") for r in group} != set(_MARKERS[:size])
                or any(str(r["standard_id"]) in children for r in group)
                or any(r.get("domain") != course or not _one_line(r.get("description"))
                       or _SUPPORT_HEADING.match(_one_line(r["description"])) for r in [section, parent, *group])):
            continue
        outlines[identity] = code, tuple(_one_line(r["description"]) for r in
                                         [parent, *sorted(group, key=lambda r: r["code"])])

    # The combined course has slash identifiers omitted by the general cleaner.
    # Require a visible parallel outline with the entire same stem and all parts.
    # Keep both original identities. Neither can resolve the other's course code.
    available = {(code, text) for code, text in outlines.values() if code in visible}
    proven = {identity: code for identity, (code, text) in outlines.items()
              if (_COMBINED.get(code, code), text) in available}
    hidden = set()
    for key, group in labels.items():
        parents = {proven.get(str(r.get("parent_id"))) for r in group}
        if None not in parents and len(parents) > 1:
            hidden.add(key)
    if not hidden:
        return rows
    projected = [{**r, "code": ""} if code_key(r.get("code")) in hidden else r for r in rows]
    if clean_standards(projected, "Math") != [r for r in before if code_key(r["code"]) not in hidden]:
        return rows
    if counts is not None:
        counts["uncoded_markers"] = counts.get("uncoded_markers", 0) + sum(len(labels[k]) for k in hidden)
    return projected
