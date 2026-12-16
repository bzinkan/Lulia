"""Reviewed Reader and Create video lengths survive the assignment worker's fresh work orders."""
import json

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import generation_history


VIDEO = {"browser_material": {
    "video": {"title": "A pond", "create_video": True, "url": "https://www.youtube.com/watch?v=v0000000001"},
    "reference": {"sources": [{"id": "v1", "text": "Algae use sunlight to grow."}]},
}}
PDF = {"reader_source": {"kind": "pdf", "action": "quiz_test", "title": "Algae",
                         "blocks": [{"id": 2, "text": "Algae use sunlight to grow."}]}}
BASE = {"grade_level": "K", "subject": "Math", "topic": "Algae", "no_standards": True,
        "output_template_id": "quiz_test", "difficulty_distribution": {"easy": 3, "medium": 3, "hard": 2}}


@pytest.mark.parametrize("source, template, asked", [
    (VIDEO, "quiz_test", 50), (VIDEO, "worksheet", 20),
    (PDF, "quiz_test", 12), ({"reader_source": {"kind": "article", "action": "worksheet"}}, "worksheet", 11),
])
def test_source_count_survives_the_pack_limit_and_difficulty_split(source, template, asked):
    order = dict(BASE, **source, output_template_id=template, question_count=asked)
    crew.cap_question_count(order)
    assert order["question_count"] == asked
    assert sum(order["difficulty_distribution"].values()) == asked


@pytest.mark.parametrize("source, asked", [
    ({}, 12), ({"browser_material": {"video": {"create_video": False}}}, 12), (VIDEO, 51), (PDF, 13),
])
def test_general_pilot_and_out_of_range_counts_still_follow_the_grade_pack(source, asked):
    order = dict(BASE, **source, question_count=asked)
    assert crew.cap_question_count(order)["question_count"] == 8


def test_settled_assessment_count_only_overrides_the_grade_cap_on_an_ordinary_assessment():
    order = dict(BASE, question_count=12, assessment_plan={"purpose": "unit_test", "question_count": 12})
    assert crew.cap_question_count(dict(order))["question_count"] == 12
    bad_source = dict(order, **PDF, question_count=13, assessment_plan={"question_count": 13})
    assert crew.cap_question_count(bad_source)["question_count"] == 8
    assert crew.cap_question_count(dict(order, question_count=51, assessment_plan={"question_count": 51}))["question_count"] == 8


def test_large_checked_quiz_has_room_for_fifty_answers_and_references(monkeypatch):
    monkeypatch.setattr(generation_history, "query_history", lambda *args, **kwargs: [])
    prompts = []

    def write(client, model, system, user, max_tokens):
        prompts.append((user, max_tokens))
        return json.dumps({"title": "Algae", "questions": [
            {"question_number": i, "question_text": "What helps algae grow?", "answer": "Sunlight",
             "source_ref": "v1", "points": 1, "acceptable_alternatives": [], "scoring_notes": "One point for sunlight."}
            for i in range(1, 52)]})

    monkeypatch.setattr(crew, "_call_claude", write)
    order = dict(BASE, **VIDEO, question_count=50)
    crew.cap_question_count(order)
    result = crew.run_content_agent(None, order, {"standards": []})
    prompt, budget = prompts[0]
    assert "Generate exactly 50 questions" in prompt and budget > 8192
    assert len(result["questions"]) == 50
    key = crew.run_rubric_agent(None, order, result)
    assert len(key["answer_key"]) == 50


def test_reader_must_not_store_a_short_best_attempt(monkeypatch):
    monkeypatch.setattr(crew, "get_connection", lambda: pytest.fail("A short attempt reached storage"))
    order = dict(BASE, **PDF, question_count=12)
    qa = {"checks": {"reader_evidence": {"pass": True}}}
    with pytest.raises(ValueError, match="requested number"):
        crew._store_assignment(order, {"questions": [{}] * 8}, {}, qa, {}, generated=True)

def test_large_quiz_rubric_fallback_can_fit_the_answer_key(monkeypatch):
    def write(client, model, system, user, max_tokens):
        assert max_tokens > 4096
        return json.dumps({"answer_key": [{"question_number": i, "correct_answer": "Sunlight", "points": 1}
                                          for i in range(1, 51)]})

    monkeypatch.setattr(crew, "_call_claude", write)
    content = {"title": "Algae", "questions": [{"question_number": i} for i in range(1, 51)]}
    key = crew.run_rubric_agent(None, dict(BASE, **VIDEO, question_count=50), content)
    assert len(key["answer_key"]) == 50
