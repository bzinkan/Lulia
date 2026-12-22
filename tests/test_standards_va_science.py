"""Virginia's legacy Science import contains entire courses from other subjects."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_scope import excluded_reason


def _row(code, grade, domain):
    return dict(standard_id=code + domain, code=code, subject="Science", grade_level=grade, domain=domain,
                state_code="VA", tier="state", framework_id="legacy", description="A published objective.")


@pytest.mark.parametrize("code,grade,domain", [
    ("S.K", "K", "Skills"), ("S.2.a", "2", "Skills"), ("S.USII", "6", "Skills"),
    ("S.WG.j", "8", "Skills"), ("MSCSE.2", "6-8", "6, 9, and 18-Week Module"),
    ("MSCSE.22.c", "6-8", "36-Week Module"), ("10a", "7-8", "Public Policy & Media"),
    ("1", "7-8", "Citizenship"), ("17", "7-8", "Personal Finance"),
    ("WHI.PCC", "9-12", "World History & Geography to 1500"),
    ("GOVT.5.h", "12", "Foundations of American Constitutional Government"),
    ("GOVT.8", "12", "Elections"), ("GOVT.13", "12", "State and Local Government"),
    ("GOVT.14", "12", "The Role of the Government in the Economy"),
])
def test_only_legacy_public_science_course_is_excluded(code, grade, domain):
    row = _row(code, grade, domain)
    assert excluded_reason(row) == "other_subject_rows"
    for change in (dict(state_code="OH"), dict(subject="Social Studies"), dict(tier="custom"),
                   dict(uploaded_by="teacher"), dict(course_id="course"), dict(domain="Scientific Skills")):
        assert excluded_reason({**row, **change}) is None


@pytest.mark.parametrize("code,grade,domain", [
    ("S.K", "1", "Skills"), ("S.3.k", "3", "Skills"), ("S.WG", "9", "Skills"),
    ("MSCSE.22", "6-8", "6, 9, and 18-Week Module"), ("MSCSE.27", "6-8", "36-Week Module"),
    ("1", "7-8", "Personal Finance"), ("1", "7", "Citizenship"),
    ("WHI.Z", "9-12", "World History & Geography to 1500"), ("GOVT.13", "12", "Elections"),
    ("EC.3", "10", "Ecosystems"), ("LS.4", "7-8", "Life Science"),
])
def test_similar_codes_require_the_correct_grade_course_and_identifier(code, grade, domain):
    assert excluded_reason(_row(code, grade, domain)) is None


def test_civics_repeated_number_never_replaces_a_science_standard_or_falls_through():
    misplaced = [_row("1", "7-8", name) for name in ("Citizenship", "Public Policy & Media")]
    real = _row("LS.2", "7-8", "Life Science")
    counts = {}
    selected, conflicts, matches = state_selection("VA", "7", "Science", [real, *misplaced], counts=counts)
    assert [r["code"] for r in selected] == ["LS.2"]
    assert not conflicts and not matches and counts["other_subject_rows"] == 2
    cur = Mock()
    args = dict(teacher_id="owner", state_code="VA", grade="7", subject="Science")
    national = dict(misplaced[0], state_code=None, tier="national", framework_id="other")
    cur.fetchall.return_value = [*misplaced, national]
    assert not resolve_standard_rows(cur, ["1"], **args)
    cur.fetchall.return_value.append(dict(national, standard_id="mine", tier="custom", uploaded_by="owner"))
    assert resolve_standard_rows(cur, ["1"], **args)["1"]["standard_id"] == "mine"
