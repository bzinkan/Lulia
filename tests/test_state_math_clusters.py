"""Distinguish state math cluster headings from numbered standards and their parts."""
from src.lms_agents.tools.standards_coverage import state_selection


def _row(key, code, parent=None, **changes):
    return {**dict(standard_id=key, framework_id="frame", subject="Math", state_code="MA", tier="state",
                   grade_level="3", code=code, description=f"Description {key}.", parent_id=parent), **changes}


def test_numbered_state_standards_take_the_place_of_a_confirmed_cluster_heading():
    heading = "3.OA.A"
    rows = [_row("heading", heading), _row("standard", heading + ".1", "heading"),
            _row("part", heading + ".1.a", "standard"), _row("two", heading + ".2", "heading")]
    for order in (rows, list(reversed(rows))):
        selected, blocked, _ = state_selection("MA", "3", "Math", order)
        assert [s["standard_id"] for s in selected] == ["standard", "two"]
        assert not blocked


def test_cluster_shape_alone_or_a_teacher_hierarchy_cannot_relabel_a_standard():
    for changes in [dict(tier="custom"), dict(subject="Music"), dict(grade_level="5"),
                    dict(uploaded_by="other"), dict(state_code="VA")]:
        rows = [_row("top", "3.OA.A", **changes), _row("one", "3.OA.A.1", "top", **changes)]
        chosen, _, _ = state_selection("MA", "3", changes.get("subject", "Math"), rows)
        assert [s["code"] for s in chosen] == ["3.OA.A"]
    for changes in [dict(framework_id="other"), dict(grade_level="4"), dict(state_code="CA"),
                    dict(description="Learning Progression"), dict(code="3.OA.A.a"), dict(code="3.OA.A.999")]:
        child = dict(_row("one", "3.OA.A.1", "top"), **changes)
        rows = [_row("top", "3.OA.A"), child]
        chosen, _, _ = state_selection("MA", "3", "Math", rows)
        assert [s["code"] for s in chosen] == ["3.OA.A"]


def test_child_disagreements_stay_blocked_even_if_headings_agree():
    rows = [_row("top", "3.OA.A"), _row("one", "3.OA.A.1", "top"), _row("two", "3.OA.A.1", "top")]
    chosen, blocked, _ = state_selection("MA", "3", "Math", rows)
    assert [s["code"] for s in chosen] == ["3.OA.A.1"]
    assert blocked == ["3.OA.A.1"]
