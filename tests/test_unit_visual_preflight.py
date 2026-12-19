"""A deterministic diagram failure is never an approved or model-reviewed assignment."""
from unittest.mock import Mock

from src.lms_agents.crews import assignment_crew as crew


def test_preflight_stops_before_judge_and_limits_the_revision(monkeypatch):
    call = Mock(side_effect=AssertionError("Should not ask the checker to approve a broken picture"))
    monkeypatch.setattr(crew, "_call_claude", call)
    monkeypatch.setattr(crew.lesson_tables, "authoring_issue", lambda *_: "Question 2 uses a typed grid.")
    order = {"package_mode": "unit", "output_template_id": "worksheet"}
    before = {"questions": [{"question_number": i, "question_text": str(i)} for i in range(1, 4)]}
    qa = crew.run_qa_agent(None, order, {}, before, {})
    assert not qa["approved"] and not crew.qa_verdict_passes(qa)
    assert "Question 2" in qa["revision_notes"]
    assert crew.revision_targets(qa) == {2}
    new = {"questions": [{"question_number": i, "question_text": "changed"} for i in range(1, 4)]}
    fixed = crew.carry_through(before, new, crew.revision_targets(qa))
    assert [q["question_text"] for q in fixed["questions"]] == ["1", "changed", "3"]
    assert not call.called
    assert crew._unit_visual_rejection({}, before) is None
    qa["checks"]["question_count"] = {"pass": False}
    assert crew.revision_targets(qa) is None


def test_sheet_wide_error_and_success_never_impersonate_independent_approval(monkeypatch):
    order = {"package_mode": "unit"}
    monkeypatch.setattr(crew.lesson_tables, "authoring_issue", lambda *_: "The common record changed.")
    qa = crew._unit_visual_rejection(order, {"questions": []})
    assert not crew.qa_verdict_passes(qa) and crew.revision_targets(qa) is None
    monkeypatch.setattr(crew.lesson_tables, "authoring_issue", lambda *_: None)
    assert crew._unit_visual_rejection(order, {"questions": []}) is None
