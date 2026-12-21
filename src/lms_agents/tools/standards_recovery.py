"""Grade evidence for the public catalog's malformed early-elementary imports.

Never infer a range from "1-K". Restore only the grades assigned to this
exact objective by one pinned edition. The database row and ID stay intact.
"""
from src.lms_agents.tools.grade_levels import grade_label
from src.lms_agents.tools.standards_sources import (
    PUBLICATIONS, REFERENCE, canonical_code, source_disagreement, wording_digest,
)


_EDITIONS = {
    ("NJ", "Social Studies"): "nj-social-2020",
    ("WI", "Science"): "wi-science-2017",
    ("WI", "Social Studies"): "wi-social-2018",
    ("WY", "Social Studies"): "wy-social-2018",
}
_EARLY = ("K", "1", "2")


def has_early_import(state, grade, subject):
    return (state, subject) in _EDITIONS and grade_label(grade) in _EARLY


def early_rows(cur, state, grade, subject):
    """Recover IDs before pagination or a SQL limit, without admitting raw malformed rows."""
    if not has_early_import(state, grade, subject):
        return {}
    from src.lms_agents.tools.curriculum_units import _fetch_rows

    rows = _fetch_rows(cur, grade, subject,
                       "f.tier = 'state' AND f.state_code = %s AND s.grade_level = '1-K'", (state,))
    return {str(r["standard_id"]): r["grade_level"] for r in rows}


def public_grade(row):
    """Return the original row on any uncertainty, including a partial grade index."""
    if (row.get("grade_level") != "1-K" or row.get("tier") != "state"
            or row.get("uploaded_by") is not None or row.get("course_id")
            or not row.get("standard_id") or not row.get("framework_id")):
        return row
    state, subject = row.get("state_code"), row.get("subject")
    edition = _EDITIONS.get((state, subject))
    source = PUBLICATIONS.get(edition)
    if not source or not source.wording or source_disagreement(row):
        return row
    code = canonical_code(row.get("code"))
    digest = wording_digest(row.get("description"))
    grades = [g for g, codes in source.codes.items() if code in codes]
    if (not grades or not digest or any(
            g not in _EARLY or REFERENCE.get((state, g, subject)) != edition
            or source.wording.get(g, {}).get(code) != digest for g in grades)):
        return row
    positions = sorted(_EARLY.index(g) for g in grades)
    first, last = positions[0], positions[-1]
    if last - first + 1 != len(positions):
        return row
    label = _EARLY[first] if first == last else f"{_EARLY[first]}-{_EARLY[last]}"
    return {**row, "grade_level": label}
