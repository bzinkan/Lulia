"""Recover grade or subject placement using only exact public edition evidence.

Never infer a range from "1-K". Restore only the grades assigned to this
exact objective by one pinned edition. The database row and ID stay intact.
"""
from src.lms_agents.tools.grade_levels import grade_label, grade_span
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


_SOCIAL_EDITION = {"IL": "il-social-2025", "OR": "or-social-2024"}


def has_social_import(state, grade, subject):
    return (subject == "Social Studies" and state in _SOCIAL_EDITION
            and REFERENCE.get((state, grade_label(grade), subject)) == _SOCIAL_EDITION[state])


def social_copy(row):
    """Return a planning view of an otherwise excluded row. Never edit the stored subject."""
    if (row.get("subject") != "Science" or row.get("tier") != "state"
            or row.get("uploaded_by") is not None or row.get("course_id")
            or not row.get("framework_id") or not row.get("standard_id")):
        return None
    from src.lms_agents.tools.standards_scope import excluded_reason

    state = row.get("state_code")
    edition = _SOCIAL_EDITION.get(state)
    source = PUBLICATIONS.get(edition)
    span = grade_span(row.get("grade_level"))
    if not source or not source.wording or not span or excluded_reason(row) != "other_subject_rows":
        return None
    candidate = {**row, "subject": "Social Studies"}
    code = canonical_code(row.get("code"))
    digest = wording_digest(row.get("description"))
    if not code or not digest or source_disagreement(row) or source_disagreement(candidate):
        return None
    # A banded ID must agree in every grade it could be reused in, including
    # when a teacher saves the selection and reopens it in a different grade.
    low, high = span
    for n in range(low, high + 1):
        g = str(n) if n else "K"
        if (REFERENCE.get((state, g, "Social Studies")) != edition
                or source.wording.get(g, {}).get(code) != digest):
            return None
    return candidate


def additional_rows(cur, state, grade, subject):
    """Recover IDs before pagination or a SQL limit. Never widen a custom or national query."""
    if has_social_import(state, grade, subject):
        predicate = "s.subject = 'Science'"
    elif has_early_import(state, grade, subject):
        predicate = "s.grade_level = '1-K'"
    else:
        return {}
    from src.lms_agents.tools.curriculum_units import _fetch_rows

    rows = _fetch_rows(cur, grade, subject, "f.tier = 'state' AND f.state_code = %s AND " + predicate, (state,))
    return {str(r["standard_id"]): (r["grade_level"], r["subject"]) for r in rows}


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
