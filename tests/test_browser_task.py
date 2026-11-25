"""The model proposes a bounded teacher workflow, never a provider mutation."""
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src.lms_agents.tools.browser_task import BrowserRequest, plan, validated_steps
from src.lms_agents.tools.roster_privacy import Roster


def test_external_content_requires_explicit_review_and_rejects_extra_fields():
    base = {"message": "Make an exit ticket", "resource": {
        "title": "Comparing fractions", "excerpt": "Use identical wholes.", "host": "course.example"}}
    with pytest.raises(ValidationError):
        BrowserRequest(**base)
    base["resource"]["reviewed"] = True
    assert BrowserRequest(**base).resource.title == "Comparing fractions"
    base["resource"]["rows"] = [["Example Learner", "72"]]
    with pytest.raises(ValidationError):
        BrowserRequest(**base)


def test_browser_plan_preserves_requested_work_and_rejects_arbitrary_actions():
    assert validated_steps(["find_resource", "make_material", "prepare_classroom"]) == [
        "find_resource", "make_material", "prepare_classroom"]
    with pytest.raises(ValueError):
        validated_steps(["find_resource", "publish"])


def test_provider_passages_and_direct_identifiers_are_rejected_before_planning():
    with pytest.raises(ValidationError):
        BrowserRequest(message="Read this", resource={"reviewed": True, "title": "Grid",
                       "excerpt": "Comparing fractions", "host": "au.ixl.com."})
    with pytest.raises(ValidationError):
        BrowserRequest(message="Make an exit ticket", conversation=[{"role": "user", "text": "Student ID: A103"}])


def test_planner_redacts_roster_and_returns_no_execution_privileges(monkeypatch):
    from src.lms_agents.tools import browser_task as task
    roster = Roster([dict(class_id="c", class_number=2, display_name="Example Learner", student_id="s")])
    observed = {}
    def create(**kwargs):
        observed.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="propose_task", input={
            "steps": ["review_export", "make_material"], "topic": "Fractions", "format": "exit_ticket",
            "directions": "Use number lines.", "query": "", "reply": "Choose the report for this class."})])
    monkeypatch.setattr(task.lulia_ask, "_take_call", lambda *args: True)
    result = plan("t", BrowserRequest(message="Make Example Learner a fractions exit ticket"), roster,
                  "2026-11-25", client=SimpleNamespace(messages=SimpleNamespace(create=create)))
    assert "Example Learner" not in str(observed)
    assert "propose_task" == observed["tools"][0]["name"]
    assert result.steps == ["review_export", "make_material"]
