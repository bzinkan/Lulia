"""Access changes must be real, and a changed assignment must earn a new review."""
import json
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import accommodation_engine as engine, assessment_flow


@pytest.mark.parametrize("grade", ["K", "1", "Grade 2", "Spanish II"])
def test_early_support_is_not_negative_or_invented(grade):
    instructions = engine.modification_instructions({"modifications": {"simplify_language": True}}, grade)
    assert "one action" in " ".join(instructions).lower()
    assert "grade -" not in str(instructions) and "grade 2)" not in str(instructions)


@pytest.mark.parametrize("payload", [{}, {"questions": []}, {"questions": [
    {"question_number": 1, "question_text": "Count the trees.", "answer": "4"}]}])
def test_invalid_or_identical_response_is_not_an_adaptation(monkeypatch, payload):
    content = {"questions": [{"question_number": 1, "question_text": "Count the trees.", "answer": "4"}]}
    messages = SimpleNamespace(create=lambda **kw: SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))]))
    monkeypatch.setattr(engine, "get_client", lambda **kw: SimpleNamespace(messages=messages))
    monkeypatch.setattr(engine, "llm_api_key", lambda: "stub")
    with pytest.raises(ValueError):
        engine.apply_modifications(content, {"modifications": {"simplify_language": True, "larger_font": True}})


def test_profile_name_stays_private_during_chat_edits(monkeypatch):
    from src.lms_agents.tools import assignment_refiner as refiner
    intent = refiner.parse_intent("Apply support", "worksheet", 4, profile_id="private-id")
    monkeypatch.setattr(engine, "get_profile", lambda *_: {"name": "Student secret",
                                                          "modifications": {"simplify_language": True}})
    prompt = refiner._accommodation_block(intent, "teacher", "K")
    assert "Student secret" not in prompt and "private-id" not in prompt and "title" in prompt
    monkeypatch.setattr(engine, "get_profile", lambda *_: None)
    with pytest.raises(refiner.RefineUnavailable):
        refiner._accommodation_block(intent, "teacher", "K")


def test_unknown_profile_setting_is_not_reported_as_a_success():
    with pytest.raises(ValueError):
        engine.apply_modifications({"questions": []}, {"modifications": {"unrecognized_support": True}})


def test_nonquiz_change_cannot_inherit_pass():
    order = {"output_template_id": "worksheet"}
    parent = {"approved": True}
    _, report = assessment_flow.adaptation(order, parent, {}, {}, changed=True)
    assert report["approved"] is False
    assert parent["approved"]
    assert assessment_flow.adaptation(order, parent, {}, {}, changed=False)[1] == parent
