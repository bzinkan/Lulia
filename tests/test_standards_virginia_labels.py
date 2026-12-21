"""Virginia list parts must neither replace nor resolve their numbered parents."""
from copy import deepcopy

import pytest

from src.lms_agents.tools.curriculum_units import standard_details
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_scope import prepare_state_rows
from src.lms_agents.tools.standards_sources import REFERENCE
from tests.test_public_outlines import child, row


SCOPE = "VA", "4", "Math"


def _outline(code, grade="4"):
    first = row(code, "The student will", grade_level=grade, subject="Math", state_code="VA")
    second = row(code, "Another edition.", grade_level=grade, subject="Math", state_code="VA")
    return [first, second, child(first, "a)", "Estimate for " + code), child(first, "b)", "Check " + code)]


def test_repeated_markers_leave_every_numbered_dispute_and_teacher_choice_intact():
    left, right = _outline("4.1"), _outline("4.2")
    unique = _outline("4.3")
    raw = left + right + [unique[0], *unique[2:]]
    original = deepcopy(raw)
    for ordered in (raw, raw[::-1]):
        counts = {}
        result, blocked, chosen = state_selection(*SCOPE, ordered, counts=counts)
        assert blocked == ["4.1", "4.2"] and not chosen
        assert {r["code"] for r in result} == {"4.1", "4.2", "4.3"}
        assert counts == {"uncoded_markers": 4, "outlined_objectives": 1, "attached_parts": 2}
        item = next(r for r in result if r["code"] == "4.3")
        assert item["description"] == "The student will a) Estimate for 4.3 b) Check 4.3"
        scoped = prepare_state_rows(*SCOPE, ordered)
        for part in left[2:] + right[2:]:
            assert dict(part, code="") in scoped
    assert raw == original
    assert standard_details(["a)"], *SCOPE, course={"standards": [left[2]]})["a)"] == left[2]


@pytest.mark.parametrize("index,change", [
    (0, dict(grade_level="3")), (2, dict(tier="custom")), (2, dict(course_id="geometry")),
    (2, dict(state_code="TX")), (2, dict(framework_id="other")), (2, dict(uploaded_by="owner")),
    (2, dict(subject="ELA")), (2, dict(domain="Other")), (2, dict(description="")),
    (2, dict(parent_id=None)), (2, dict(code="A)")), (3, dict(code="c)")),
])
def test_uncertain_structure_keeps_the_original_marker(index, change):
    raw = _outline("4.1") + _outline("4.2")
    raw[index].update(change)
    assert prepare_state_rows(*SCOPE, raw) == raw


def test_an_independent_code_blocks_the_matching_letter_only():
    raw = _outline("4.1") + _outline("4.2")
    standalone = row("a)", "Independent.", state_code="VA", subject="Math")
    conflict = state_selection(*SCOPE, raw + [standalone])[1]
    assert "A)" in conflict and "B)" not in conflict
    assert standalone in prepare_state_rows(*SCOPE, raw + [standalone])


def test_course_restarts_repeated_parent_codes_and_future_editions_stay_open(monkeypatch):
    high = _outline("G.1", "9-12") + _outline("AII/T.1", "9-12")
    assert prepare_state_rows("VA", "9", "Math", high) == high
    same = _outline("4.1") + _outline("4.1")
    assert prepare_state_rows(*SCOPE, same) == same
    raw = _outline("4.1") + _outline("4.2")
    monkeypatch.setitem(REFERENCE, SCOPE, "future-edition")
    assert prepare_state_rows(*SCOPE, raw) == raw
