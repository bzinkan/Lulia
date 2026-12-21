"""Reused secondary math outline letters never identify a course or an edition."""
from copy import deepcopy

import pytest

from src.lms_agents.tools.curriculum_units import clean_standards
from src.lms_agents.tools.virginia_math_scope import secondary_rows


def _outline(code, course, heading, size):
    row = dict(tier="state", state_code="VA", subject="Math", framework_id="one",
               grade_level="9-12", domain=course)
    # The catalog also has an independently selectable row for each numbered
    # code. A bare parent with only lettered children is a heading.
    return [dict(row, standard_id=code + "-standalone", code=code, description="Graph an equation."),
            dict(row, standard_id=code + "-heading", code="[1]", description=heading),
            dict(row, standard_id=code, code=code, description="Describe the graph.",
                 parent_id=code + "-heading"),
            *(dict(row, standard_id=code + letter, code=letter + ")", parent_id=code,
                   description=f"Explain feature {letter}.") for letter in "abcd"[:size])]


def _rows():
    return (_outline("A.2", "Algebra I", "Expressions and Operations", 3)
            + _outline("A.6", "Algebra I", "Equations and Inequalities", 2))


@pytest.mark.parametrize("grade", ["9", "10", "11", "12"])
def test_only_repeated_letters_are_masked(grade):
    rows = _rows()
    saved = deepcopy(rows)
    counts = {}
    view = secondary_rows(grade, rows, counts)
    assert rows == saved
    assert [r["standard_id"] for r in rows] == [r["standard_id"] for r in view]
    assert {r["code"] for r in clean_standards(view, "Math")} == {"A.2", "A.6", "c)"}
    assert counts == {"uncoded_markers": 4}


@pytest.mark.parametrize("change", [
    {"grade_level": "8-12"}, {"tier": "custom"}, {"uploaded_by": "owner"}, {"state_code": "WV"},
    {"framework_id": "other"}, {"course_id": "selected"}, {"domain": "Geometry"}, {"subject": "Science"},
    {"code": "b)"}, {"parent_id": "missing"}, {"description": ""}, {"standard_id": "A.2a"},
])
def test_incomplete_or_mixed_trees_stay_intact(change):
    rows = _rows()
    rows[-2].update(change)
    assert secondary_rows("10", rows) == rows


def test_combined_course_requires_matching_content_and_preserves_ids():
    rows = (_outline("AII.1", "Algebra II", "Expressions and Operations", 4)
            + _outline("AII/T.1", "Algebra II and Trigonometry", "Expressions and Operations", 4))
    view = secondary_rows("11", rows)
    assert [r["code"] for r in view if r.get("parent_id") in {"AII.1", "AII/T.1"}] == [""] * 8
    assert [r["standard_id"] for r in view] == [r["standard_id"] for r in rows]
    rows[-1]["description"] = "Another part."
    assert secondary_rows("11", rows) == rows


def test_stops_for_published_grade_or_other_scope(monkeypatch):
    from src.lms_agents.tools.standards_sources import REFERENCE

    rows = _rows()
    assert secondary_rows("8", rows) == rows
    assert secondary_rows("9-12", rows) == rows
    monkeypatch.setitem(REFERENCE, ("VA", "10", "Math"), "future")
    assert secondary_rows("10", rows) == rows


def test_picker_keeps_every_other_plannable_row_and_private_identity():
    from src.lms_agents.tools.standards_coverage import state_selection

    rows = _rows()
    snapshot = deepcopy(rows)
    expected = [r for r in clean_standards(rows, "Math") if r["code"] not in ("a)", "b)")]
    selected, disputed, _ = state_selection("VA", "11", "Math", rows)
    assert selected == expected and rows == snapshot
    assert set(disputed) == {"A.2", "A.6"}
    masked = secondary_rows("11", rows)
    for row, original in zip(masked, snapshot):
        assert {**row, "code": original["code"]} == original


def _resolve(code, grade="9", subject="Math", *, private=False):
    from unittest.mock import Mock
    from src.lms_agents.tools.standards_match import resolve_standard_rows

    tree = _rows()
    matching = [r for r in tree if r["code"] == code]
    if private:
        matching.append(dict(matching[0], standard_id="my-id", framework_id="my-list", tier="custom",
                             state_code=None, uploaded_by="owner", description="My own objective."))
    cur = Mock()
    cur.fetchall.side_effect = [matching, tree]
    return resolve_standard_rows(cur, [code], teacher_id="owner", state_code="VA", grade=grade,
                                 subject=subject, allow_other_grade=True)


def test_identifier_lookups_check_ancestry_and_preserve_unique_children_and_private_terms():
    assert not _resolve("a)")  # Repeated letter, even with identical local text.
    assert _resolve("c)")["c)"]["standard_id"] == "A.2c"
    assert _resolve("a)", private=True)["a)"]["standard_id"] == "my-id"


@pytest.mark.parametrize("grade,subject", [(None, "Math"), ("9", None), ("8", "Math")])
def test_marker_lookup_requires_a_matching_public_grade_and_subject(grade, subject):
    assert not _resolve("a)", grade, subject)
