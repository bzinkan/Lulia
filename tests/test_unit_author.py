"""Offline authoring contracts from an illustrated Create preview to independent practice QA."""
import json
from copy import deepcopy
from unittest.mock import Mock
from uuid import uuid4

import pytest

from src.lms_agents.crews import assignment_crew as crew, planning_crew
from src.lms_agents.tools import class_supports, educational_author, lesson_collection, unit_author
from src.lms_agents.tools.model_roles import model_for
from src.lms_agents.tools.llm_usage import current_context
from src.lms_agents.tools.package_request import PackageRequest
from tests.test_reader_lesson import lesson  # noqa: F401 - authenticated route and fictional class


DAYS = ("mon", "tue", "wed", "thu", "fri")
RECORD = [["Route", "Meters"], ["Oak", "320"], ["Pine", "240"]]


@pytest.mark.parametrize("failed", [False, True])
def test_preview_sends_only_masked_lesson_data_to_visual_planner(lesson, monkeypatch, failed, caplog):
    suggestions = [f"Trace row {day}." for day in DAYS]
    contexts = []

    def visual_call(*args, **kwargs):
        contexts.append(current_context())
        if failed:
            raise TimeoutError("private provider detail")
        return json.dumps({"days": suggestions})

    write = Mock(side_effect=visual_call)
    monkeypatch.setattr(educational_author, "write", write)
    days = [dict(day=day, title="Survey paths", topic="Route observations", standards=[],
                 learning_objectives=["I can read a table."],
                 lesson_connections={"evidence": "Identify the path.", "visual": "Show a route table."},
                 procedures=[dict(phase="Practice", duration_minutes=40, description="Read the table.")])
            for day in DAYS]
    planner = Mock(return_value=json.dumps({"daily_plans": days}))
    monkeypatch.setattr(planning_crew, "_call_claude", planner)
    result = lesson.client.post("/next-week/preview", json={
        "class_id": lesson.cid, "week_start": "2026-12-14", "days": 5,
        "expected_dates": [f"2026-12-{i}" for i in range(14, 19)], "period_length_minutes": 40,
        "note": "Help Rowan Sparks compare route lengths.",
        "package_request": {"mode": "unit", "illustrated": True},
    })
    assert result.status_code == 200, result.text
    write.assert_called_once()
    sent, role = write.call_args.args
    assert str(contexts[0]["teacher_id"]) == lesson.teacher and lesson.teacher not in sent
    assert role == "visual_planning" and write.call_args.kwargs["limit"] == 512
    data = json.loads(sent)
    assert set(data) == {"request", "grade", "subject"}
    assert "route lengths" in data["request"] and str(data["grade"]) == "6" and data["subject"] == "Science"
    assert "Rowan" not in sent and "Sparks" not in sent and lesson.cid not in sent
    assert "PRIVATE_ANALYTICS" not in sent and "private provider detail" not in caplog.text
    prompt = planner.call_args.args[3]
    assert "Rowan" not in prompt and "Sparks" not in prompt
    assert all((suggestion in prompt) == (not failed) for suggestion in suggestions)
    lesson.send.assert_not_awaited()


@pytest.mark.parametrize("raw", [
    "Invalid JSON", "[]", '{"days":["missing"]}', '{"days":["a","b","c","d",null]}',
    '{"days":["a","b","c","d","https://example.test/private"]}',
])
def test_unusable_visual_notes_leave_the_main_planner_in_charge(monkeypatch, raw):
    monkeypatch.setattr(educational_author, "write", Mock(return_value=raw))
    request = PackageRequest(mode="unit", illustrated=True)
    assert unit_author.visual_direction(request, DAYS, "6", "Math", "Read the table.") == ""


def test_visual_planning_skips_ineligible_previews(monkeypatch):
    write = Mock()
    monkeypatch.setattr(educational_author, "write", write)
    for mode, illustrated, days, text in [
        ("unit", False, DAYS, "Routes"), ("lesson", True, DAYS[:1], "Routes"),
        ("unit", True, DAYS[:4], "Routes"), ("unit", True, DAYS, ""),
    ]:
        request = PackageRequest(mode=mode, illustrated=illustrated)
        assert not unit_author.visual_direction(request, days, "6", "Math", text)
    write.assert_not_called()


def _order(**kwargs):
    order = dict(package_mode="unit", plan_id=str(uuid4()), output_template_id="worksheet", question_count=1,
                 subject="Mathematics", grade_level="6", topic="Compare route lengths",
                 illustrate_worksheet=True, instructional_supports=["clear_steps", "reasoning"])
    day = dict(day="tue", date="2026-12-15", package_request={"mode": "unit"},
               learning_objectives=["I can compare distances."],
               lesson_connections={"record": deepcopy(RECORD), "caption": "Walking distance in meters",
                                   "evidence": "Justify the difference."})
    order["lesson_collection"] = lesson_collection.snapshot(day, order)
    return {**order, **kwargs}


@pytest.mark.parametrize("change,compact", [
    ({}, True), ({"picture_notes": ["Teacher example"]}, False),
    ({"package_mode": "lesson"}, False), ({"lesson_collection": {}}, False),
    ({"subject": "Science"}, False), ({"no_standards": True}, False),
])
def test_exact_table_decks_keep_projection_rules_and_avoid_optional_art(change, compact):
    from src.lms_agents.tools import topic_deck

    order = _order(output_template_id="slide_deck", **change)
    system, user = topic_deck.build_prompt(
        order, dict(teach=3, questions=2, worked=True, closing=True), constraints={}, meanings={}, plans=[])
    assert (system[0]["text"] == unit_author.TABLE_SCHEMA) is compact
    if compact:
        assert topic_deck.TEACHING_IMAGE_RULE not in system[1]["text"]
        assert "worked_example" in system[1]["text"]
        assert all(value in user for value in ("Oak", "320", "Pine", "240", "3 teach slides"))


def _task(**kwargs):
    q = dict(question_number=1, question_type="short_answer", points=1,
             question_text="How many more meters is Oak than Pine?", answer="80 meters",
             acceptable_alternatives=["80 m"], scoring_notes="Require a unit.", solution_work="320 - 240 = 80",
             visual={"type": "data_table", "headers": RECORD[0][:], "rows": deepcopy(RECORD[1:])})
    return {"title": "Two trails", "instructions": "Compare the routes.", "questions": [{**q, **kwargs}]}


@pytest.mark.parametrize("change", [
    {"package_mode": "lesson"}, {"plan_id": None}, {"lesson_collection": {}},
    {"lesson_collection": {"record": RECORD}}, {"lesson_collection": {"version": "v", "record": [["X"], [1]]}},
    {"subject": "Science"}, {"output_template_id": "quiz_test"}, {"delivery": "teacher_guide"},
    {"assessment_plan": {"purpose": "quiz"}}, {"source": "teacher_file"}, {"reader_source": {"text": "story"}},
    {"browser_material": {"video": True}}, {"textbook_lesson": {"key": "lesson"}},
    {"interactive_template_id": "lab"}, {"student_support": "reading"}, {"figures": [{"key": "figure"}]},
    {"pasted_pictures": ["image"]}, {"humanities_sources": ["source"]},
])
def test_unrelated_or_specialized_work_keeps_its_normal_writer_and_rubric(change):
    order = _order(**change)
    assert not unit_author.structured(order)
    assert unit_author.practice_key(order, _task()) is None


def test_delivery_directives_and_vocabulary_keep_their_own_contract():
    order = _order(delivery="student_slides")
    assert unit_author.structured(order)
    assert "Each slide is independent" in unit_author.instructions(order)
    assert "Use question numbers" in unit_author.instructions(order)
    assert "data_table" not in unit_author.instructions(order)
    cards = _order(output_template_id="vocab_cards", collection_item="vocab_cards")
    assert unit_author.structured(cards)
    assert unit_author.practice_key(cards, _task()) is None


@pytest.mark.parametrize("change", [
    {"question_number": True}, {"question_number": 2}, {"points": True}, {"points": 1.5}, {"points": 0},
    {"question_type": "multiple_choice"}, {"options": ["one", "two"]}, {"criteria": [{"label": "units"}]},
    {"answer": 80}, {"answer": ""}, {"answer": "(open response)"}, {"acceptable_alternatives": None},
    {"acceptable_alternatives": ["80 m", " "]}, {"scoring_notes": "  "},
    {"acceptable_alternatives": ["90 meters"]}, {"acceptable_alternatives": ["80 cm"]},
    {"acceptable_alternatives": ["x=80 m"]}, {"acceptable_alternatives": ["80"]},
    {"answer": "Oak", "acceptable_alternatives": ["Pine"]},
])
def test_incomplete_or_ambiguous_keys_are_never_reused(change):
    assert unit_author.practice_key(_order(), _task(**change)) is None


def test_fallback_rubric_cannot_reintroduce_unverified_credit(monkeypatch):
    content = _task(acceptable_alternatives=["90 meters"])
    write = Mock(return_value=json.dumps({"answer_key": [
        {"question_number": 1, "correct_answer": "80 meters", "points": 1,
         "acceptable_alternatives": ["80 m", "90 meters", "80 cm", "800"]}]}))
    monkeypatch.setattr(crew, "_call_claude", write)
    rubric = crew.run_rubric_agent(object(), _order(), content)
    assert "90 meters" not in write.call_args.args[3]
    assert content["questions"][0]["acceptable_alternatives"] == ["90 meters"]
    assert rubric["answer_key"][0]["acceptable_alternatives"] == ["80 m"]


def test_missing_key_details_still_call_the_rubric_writer(monkeypatch):
    order = _order()
    assert unit_author.practice_key({**order, "question_count": 2}, _task()) is None
    assert unit_author.practice_key(order, {"questions": [None]}) is None
    write = Mock(return_value=json.dumps({"answer_key": [
        {"question_number": 1, "correct_answer": "80 meters", "points": 1}]}))
    monkeypatch.setattr(crew, "_call_claude", write)
    rubric = crew.run_rubric_agent(object(), order, _task(scoring_notes=None))
    write.assert_called_once()
    assert write.call_args.args[1] == model_for("rubric")
    assert rubric["answer_key"][0]["correct_answer"] == "80 meters"


def test_complete_author_key_saves_a_rubric_call_but_does_not_override_independent_qa(monkeypatch):
    order = _order()
    content = _task(answer="90 meters", acceptable_alternatives=["90 m"], solution_work="320 - 240 = 90")
    judge = {"defects": [{"kind": "wrong_answer", "severity": "blocking", "question": 1,
                          "what": "The difference is 80 meters.", "right_answer": "80 meters"}]}
    write = Mock(side_effect=[json.dumps(content), json.dumps(judge)])
    monkeypatch.setattr(crew, "_call_claude", write)
    monkeypatch.setattr(crew, "_get_client", object)
    monkeypatch.setattr(crew, "search_teacher_plans", lambda *a, **kw: [])
    curriculum = {"standards_source": "matched", "standards": [{"code": "6.M", "description": "Compare lengths."}]}
    brief = {"hard_bans_inherited": ["Do not round distances."]}
    result = crew.run_one_attempt(order, curriculum, brief, None)
    writer, checker = write.call_args_list
    assert writer.args[1] == model_for("writer") != checker.args[1] == model_for("qa")
    assert writer.args[2] == [{"type": "text", "text": unit_author.instructions(order)}]
    assert "data_table" in writer.args[2][0]["text"] and "Oak" not in writer.args[2][0]["text"]
    user = writer.args[3]
    assert class_supports.guidance(order).strip() in user
    assert "Do not round distances." in user and "6.M" in user and "Compare route lengths" in user
    assert "Walking distance in meters" in user and json.dumps(RECORD) in user
    assert "Oak" in checker.args[3] and "90 meters" in checker.args[3]
    private, sheet = checker.args[3].split("THE SHEET AS IT PRINTS")
    assert '"accepted": ["90 m"]' in private and "blocking wrong_answer" in private
    assert '"primary": "90 meters"' in private and "ADDITIONAL forms only" in private
    assert '"accepted":' not in sheet and "Require a unit." not in checker.args[3]
    assert result["rubric"] == {"answer_key": [{
        "question_number": 1, "correct_answer": "90 meters", "acceptable_alternatives": ["90 m"],
        "scoring_notes": "Require a unit.", "points": 1,
    }], "total_points": 1}
    assert not result["qa"]["approved"]
    assert any(d["kind"] == "wrong_answer" and d["severity"] == "blocking" for d in result["qa"]["defects"])
