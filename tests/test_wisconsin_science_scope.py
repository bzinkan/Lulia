"""Wisconsin career standards mixed into the legacy core Science catalog."""

from unittest.mock import Mock

import pytest

from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_scope import excluded_reason


_HEALTH = "HSF/Health Science Foundations"
_HD = "Students will analyze factors that influence human development."
_NW = "Students will demonstrate nutrition and wellness practices that enhance individual and family wellbeing."


def _row(grade, code, domain):
    return dict(standard_id=code, grade_level=grade, code=code, domain=domain, description="Career objective.",
                framework_id="legacy", tier="state", state_code="WI", subject="Science")


@pytest.mark.parametrize("grade,code,domain", [
    ("1-K", "HSF10.c.3.e", _HEALTH),
    ("6-8", "HSF10.c.5.m", _HEALTH),
    ("9-12", "HSF11.c.22.h", _HEALTH),
    ("9-12", "FCS.HD.1", _HD),
    ("9-12", "FCS.HD.1.A.a.3", _HD.replace("human ", "human\n")),
    ("9-12", "FCS.NW.1.A.i.", _NW),
])
def test_only_career_courses_misfiled_as_public_science_are_excluded(grade, code, domain):
    row = _row(grade, code, domain)
    assert excluded_reason(row) == "other_subject_rows"
    for change in (dict(state_code="IA"), dict(subject="Health Science"), dict(tier="custom"),
                   dict(uploaded_by="teacher"), dict(course_id="chosen"), dict(domain="Life Science")):
        assert excluded_reason({**row, **change}) is None


@pytest.mark.parametrize("grade,code,domain", [
    ("K", "HSF1.a.1.e", _HEALTH), ("1-K", "HSF1.a.4.e", _HEALTH),
    ("9-12", "HSF10.c.5.m", _HEALTH), ("9-12", "HSF11.c.23.h", _HEALTH),
    ("9-12", "HSF12", _HEALTH), ("6-8", "HSF6.c", _HEALTH),
    ("9-12", "FCS.HD.1.A.a.4", _HD), ("9-12", "FCS.HD.1.D", _HD),
    ("9-12", "FCS.HD.1.A.i.", _HD), ("9-12", "FCS.NW.1.A.a.1", _HD),
    ("6-8", "FCS.HD.1.A", _HD), ("9-12", "SCI.LS1.A.h", _HD),
])
def test_similar_identifiers_do_not_establish_a_course(grade, code, domain):
    assert excluded_reason(_row(grade, code, domain)) is None


def test_selection_and_typed_lookup_preserve_core_and_private_rows():
    career = _row("9-12", "HSF11.c.22.h", _HEALTH)
    family = _row("9-12", "FCS.HD.1.B.a.3", _HD)
    science = _row("9-12", "SCI.LS1.A.h", "Life Science")
    counts = {}
    selected, conflicts, _ = state_selection("WI", "10", "Science", [career, family, science], counts=counts)
    assert [row["code"] for row in selected] == ["SCI.LS1.A.h"]
    assert counts["other_subject_rows"] == 2 and not conflicts
    cur = Mock()
    args = dict(teacher_id="teacher", state_code="WI", grade="10", subject="Science")
    cur.fetchall.return_value = [career, dict(career, state_code=None, tier="national", framework_id="other")]
    assert not resolve_standard_rows(cur, [career["code"]], **args)
    cur.fetchall.return_value.append(dict(career, tier="custom", standard_id="mine", uploaded_by="teacher"))
    assert resolve_standard_rows(cur, [career["code"]], **args)[career["code"]]["standard_id"] == "mine"
