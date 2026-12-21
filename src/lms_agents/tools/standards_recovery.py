"""Recover grade or subject placement using only exact public edition evidence.

Never infer a range from "1-K". Restore only the grades assigned to this
exact objective by one pinned edition. The database row and ID stay intact.
"""
import re

from src.lms_agents.tools.grade_levels import grade_label, grade_span
from src.lms_agents.tools.standards_sources import (
    PUBLICATIONS, REFERENCE, canonical_code, source_disagreement, wording_digest,
)


_EDITIONS = {
    ("DE", "Social Studies"): "de-social-2018",
    ("NH", "Social Studies"): "nh-social-2006",
    ("NJ", "Social Studies"): "nj-social-2020",
    ("WI", "Science"): "wi-science-2017",
    ("WI", "Social Studies"): "wi-social-2018",
    ("WY", "Social Studies"): "wy-social-2018",
}
_EARLY = ("K", "1", "2")


def _early_grades(edition):
    return (*_EARLY, "3") if edition == "de-social-2018" else _EARLY


def _alaska_import(state, subject):
    return (state == "AK" and subject == "Social Studies"
            and not any((state, g, subject) in REFERENCE for g in _EARLY))


def has_early_import(state, grade, subject):
    if _alaska_import(state, subject):
        return grade_label(grade) in _EARLY
    edition = _EDITIONS.get((state, subject))
    return edition is not None and grade_label(grade) in _early_grades(edition)


_SOCIAL_EDITION = {
    "IL": "il-social-2025", "OR": "or-social-2024", "CA": "ca-history", "MA": "ma-social-2018",
}


def has_misfiled_social(state):
    return state in _SOCIAL_EDITION


def has_social_import(state, grade, subject):
    return (subject == "Social Studies" and has_misfiled_social(state)
            and (state != "MA" or grade_label(grade) == "K")
            and REFERENCE.get((state, grade_label(grade), subject)) == _SOCIAL_EDITION[state])


def _social_code(state, row):
    code = canonical_code(row.get("code"))
    if state == "CA":
        # The old import reused 12.1–12.6 for both economics and government.
        # Do not assign a course meaning to a shared legacy identifier.
        grade = str(row["grade_level"])
        if grade == "12":
            return "HSS-POAD." + code if re.fullmatch(r"12\.(?:[789]|10)", code) else None
        return "HSS-" + code if code.startswith(grade + ".") else None
    if state == "MA":
        match = re.fullmatch(r"K\.T([1-4])\.([1-9])", code)
        if match and row["grade_level"] == "K":
            return f"HSS.K.T{match[1]}.0{match[2]}"
        return None
    return code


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
    code = _social_code(state, row)
    digest = wording_digest(row.get("description"))
    if (not code or not digest or source_disagreement(row) or source_disagreement(candidate)
            or source_disagreement({**candidate, "code": code})):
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
    if _alaska_import(state, subject):
        from src.lms_agents.tools.alaska_import import imported_grade
        grade = imported_grade(row)
        if grade and not source_disagreement(row):
            return {**row, "grade_level": grade}
        return row
    edition = _EDITIONS.get((state, subject))
    source = PUBLICATIONS.get(edition)
    if not source or not source.wording or source_disagreement(row):
        return row
    code = canonical_code(row.get("code"))
    description = row.get("description")
    if edition == "de-social-2018":
        # Only the qualified Delaware benchmarks can identify a strand.
        if match := re.fullmatch(r"([CEGH])\.([1-4])\.K-3\.([AB])", code):
            strand = {"C": "CIVICS", "E": "ECONOMICS", "G": "GEOGRAPHY", "H": "HISTORY"}[match[1]]
            code = f"{strand}.{match[2]}.K-3{match[3]}"
            if source_disagreement({**row, "code": code}):
                return row
    if edition == "nh-social-2006" and "(Themes" in (description or ""):
        # The legacy field included the table's cross-references. Prove the
        # entire field first. Never discard an unchecked parenthetical suffix.
        from src.lms_agents.tools.nh_social_themes import THEMED_WORDING
        if THEMED_WORDING.get(code) != wording_digest(description):
            return row
        description = description.partition("(Themes")[0]
    digest = wording_digest(description)
    allowed = _early_grades(edition)
    grades = [g for g, codes in source.codes.items() if code in codes]
    if (not grades or not digest or any(
            g not in allowed or REFERENCE.get((state, g, subject)) != edition
            or source.wording.get(g, {}).get(code) != digest for g in grades)):
        return row
    positions = sorted(allowed.index(g) for g in grades)
    first, last = positions[0], positions[-1]
    if last - first + 1 != len(positions):
        return row
    label = allowed[first] if first == last else f"{allowed[first]}-{allowed[last]}"
    return {**row, "grade_level": label}
