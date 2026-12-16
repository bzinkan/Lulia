"""Integration contracts for planning, generation, teacher review and export. Model calls are scripted."""
from copy import deepcopy
import json

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.routers import assignments
from src.lms_agents.tools import assessment_flow, assignment_docx, assignment_pdf, create_orchestrator as orch, trust
from src.lms_agents.tools.content_quality_gate import score_assignment_payload
from src.lms_agents.tools.gradebook import category_for
from tests.chat_ci_support import chat_teachers
from tests.test_chat_first_phase2 import CLASS_ID, turn, world
from tests.test_qa_checker import _judge


def example():
    order = dict(output_template_id="quiz_test", grade_level="Grade 5", subject="Science",
                 topic="Comparing rocks", assessment_plan={"purpose": "unit_test", "minutes": 10,
                 "skills": [{"name": "Interpret a scratch test", "question_count": 1, "points": 2}]})
    assessment_flow.settle(order)
    q = dict(question_number=1, question_type="open_response", skill="Interpret a scratch test",
             question_text="Rock A scratches rock B. Explain which rock is harder.", reasoning="reason",
             answer="Rock A is harder.", points=2, explanation="The harder rock leaves a scratch on the softer one.",
             criteria=["Identify rock A", "Use the scratch as evidence"])
    content = dict(title="Rock properties", questions=[q], scaffolds={
        "cer_frame": {"question": "Which rock is harder?", "claim_starter": "My claim is",
                      "exemplar": "Teacher example only"}})
    rubric = {"answer_key": [dict(question_number=1, points=2, correct_answer=q["answer"],
                                  scoring_notes="Credit evidence separately.")], "total_points": 2}
    return order, content, rubric


@pytest.mark.parametrize("message,subject", [
    ("Grade 8 computer science", "Computer Science"), ("Grade 3 music", "Music"),
    ("Grade 9 Spanish", "Spanish"), ("Grade 6 physical education", "Physical Education")])
def test_classless_specialists(message, subject):
    assert orch.parse_grade_subject(message)[1] == subject
    assert orch.template_from_text("Quiz on test tubes") == "quiz_test"
    assert orch.template_from_text("How to use test tubes") is None


def test_explicit_test_beats_classifier_and_survives_clarification(world):
    world["intent"] = [{"action": "find", "topic": "ratios", "template_id": "worksheet"}]
    message = "A 30 minute unit test on ratios, 8 multiple choice and 2 explanations"
    first = turn(message=message)
    turn(thread_id=first["thread_id"], message="Grade 7 math")
    _, order = world["enqueued"][0]
    plan = order["assessment_plan"]
    assert order["output_template_id"] == "quiz_test" and plan["purpose"] == "unit_test"
    assert plan["format_counts"] == {"multiple_choice": 8, "open_response": 2}
    assert order["question_count"] == 10 and plan["minutes"] == 30
    assert order["subject"] == "Mathematics"


def test_planned_exam_preserves_scope_through_revisions(world):
    first = turn(class_id=CLASS_ID, message="exam on fractions",
                 assessment_plan={"purpose": "exam", "minutes": 85, "question_count": 50,
                                  "formats": ["short_answer"], "total_points": 75, "level": "challenge"})
    _, order = world["enqueued"][0]
    assert "50 questions" in first["message"]["text"]
    crew.cap_question_count(order)
    assert order["question_count"] == 50
    assert category_for("quiz_test", "google_form", order["assessment_plan"]["purpose"]) == "test"
    assert category_for("quiz_test", "html", "quiz") == "quiz"
    row = dict(assignment_id="a", teacher_id="t", questions=[{}] * 50, work_order=order,
               output_template_id="quiz_test", standards_ids=order["standards_ids"])
    alternate = assignments.build_revision_work_order(row, "regenerate")
    assert alternate["assessment_plan"] == order["assessment_plan"]
    assert alternate["question_count"] == 50 and alternate["source_assignment_id"] == "a"
    shorter = assignments.build_revision_work_order(row, "make_shorter")
    assert shorter["question_count"] == 30 and order["assessment_plan"]["question_count"] == 50


def test_unplanned_quiz_uses_grade_and_teacher_preferences(world):
    turn(class_id=CLASS_ID, message="Quick quiz on fractions")
    assert world["enqueued"][-1][1]["question_count"] == 6
    world["cls"]["question_counts"] = {"quiz_test": 9}
    turn(class_id=CLASS_ID, message="Quick quiz on fractions")
    assert world["enqueued"][-1][1]["question_count"] == 9


def test_missing_keys_cannot_pass_a_high_scoring_review(monkeypatch):
    order, content, rubric = example()
    rubric["answer_key"] *= 2
    review, _ = _judge(monkeypatch, {"defects": []}, work_order=order, content=content, rubric=rubric)
    assert not review["approved"] and not review["checks"]["assessment_key"]["pass"]
    stats = score_assignment_payload({**order, "questions": content["questions"], "answer_key": rubric,
                                      "content_json": content, "work_order": order})
    assert stats["answer_key_score"] == 0 and stats["status"] == "failed"
    assert trust.assessment_hold({**order, "qa_report": review})
    old = {"output_template_id": "quiz_test", "answer_key": rubric, "content_json": content,
           "work_order": order, "qa_report": {"approved": True, "score": 98}}
    assert trust.assessment_hold(old) and trust.saved_key_issues(old)
    with pytest.raises(ValueError, match="Edit the scoring key"):
        trust.check_assignment_key(old)
    with pytest.raises(ValueError):
        crew._store_assignment(order, content, rubric, review, {}, generated=True)


def test_failed_review_never_marked_as_passed():
    qa = {"score": 75, "approved": False, "defects": [
        {"severity": "blocking", "kind": "wrong_answer", "question": 2, "what": "Wrong key"}]}
    view = trust.trust_summary(qa, has_content=True, source=None, template_id="quiz_test")
    assert view["release_blocked"] and not view["key_checked"]
    assert "Question 2" in view["check_these"][0]["what"]
    assert trust.assessment_hold({"output_template_id": "worksheet", "qa_report": qa}) is None
    assert not trust.assessment_hold({"output_template_id": "quiz_test", "qa_report": {"from_file": {"key_from": "file"}}})


def test_same_copy_and_points_across_print_review_and_word(monkeypatch):
    order, content, rubric = example()
    snapshot = deepcopy(content)
    qa, _ = _judge(monkeypatch, {"defects": []}, content=content, work_order=order, rubric=rubric)
    assert qa["approved"], qa
    assert qa["assessment"]["coverage"][0]["points"] == 2
    row = {"output_template_id": "quiz_test", "content_json": content, "answer_key": rubric, "work_order": order}
    student = crew.render_python_view("quiz_test", content, rubric, None, False, order)
    teacher = crew.render_python_view("quiz_test", content, rubric, None, True, order)
    assert "unit test" in student.lower() and "My claim is" in student
    for text in ["Identify rock A", "Teacher example only", "Credit evidence separately.", "The harder rock leaves"]:
        assert text in teacher and text not in student
    assert assignment_docx.sheet_parts(row)["score_total"] == 2
    assert "Identify rock A" in json.dumps(assignment_docx.sheet_parts(row, "teacher"))
    assert content == snapshot
    row.update(key_corrections={"1": "New model answer"}, file_paths={"answer_key_html": teacher})
    for output in (assignment_pdf.html_for(row, "teacher"), json.dumps(assignment_docx.sheet_parts(row, "teacher"))):
        assert "New model answer" in output
        assert "Identify rock A" not in output and "The harder rock leaves" not in output
        assert "Credit evidence separately." not in output
    assert content == snapshot


@pytest.mark.parametrize("stem,incorrect,correct", [
    ("Write the chemical symbol for cobalt.", "CO", "Co"),
    ("Use the correct end mark.", "Close the door", "Close the door."),
])
def test_judge_cannot_dismiss_a_case_or_punctuation_error(monkeypatch, stem, incorrect, correct):
    order = dict(output_template_id="quiz_test", question_count=1, grade_level="8", subject="Science")
    question = dict(question_number=1, question_text=stem, answer=incorrect, question_type="short_answer")
    rubric = {"answer_key": [dict(question_number=1, points=1, correct_answer=incorrect)]}
    defect = {"kind": "wrong_answer", "question": 1, "severity": "blocking", "what": "Wrong form for this task.",
              "right_answer": correct}
    qa, _ = _judge(monkeypatch, {"defects": [defect]}, work_order=order, content={"questions": [question]}, rubric=rubric)
    assert not qa["approved"] and qa["defects"][0]["severity"] == "blocking"


def test_real_generation_cycle_retains_the_plan(monkeypatch):
    order, content, rubric = example()
    prompts = []
    answers = iter([content, rubric, {"defects": [], "assessment_advisories": ["Check the timing."]}])

    def respond(_client, model, system, user, **kw):
        prompts.append(user)
        return json.dumps(next(answers))

    monkeypatch.setattr(crew, "_get_client", lambda: None)
    monkeypatch.setattr(crew, "_call_claude", respond)
    monkeypatch.setattr(crew, "set_stage", lambda *a: None)
    result = crew.run_one_attempt(order, {"standards_source": "topic_match:none", "standards": []}, None, None)
    assert result["qa"]["approved"], result["qa"]
    assert "ASSESSMENT PLAN" in prompts[0] and "Independently solve" in prompts[1]
    assert "Interpret a scratch test" in prompts[2] and "ASSESSMENT REVIEW" in prompts[2]
    assert "Check the timing." in result["qa"]["assessment"]["advisories"]
    views = crew.render_format(order, result["content"], result["rubric"], None)
    assert "Identify rock A" in views["answer_key_html"] and "Identify rock A" not in views["student_html"]


def test_repeat_on_an_alternate_version_targets_only_that_prompt(monkeypatch):
    order, content, rubric = example()
    order.update(revision_action="regenerate", source_assignment_content=deepcopy(content))
    qa, _ = _judge(monkeypatch, {"defects": []}, work_order=order, content=content, rubric=rubric)
    assert not qa["approved"]
    assert crew.revision_targets(qa) == {1}
    qa["assessment"]["issues"].append("The plan calls for another skill.")
    assert crew.revision_targets(qa) is None


def test_reduced_version_has_its_own_scores_and_review():
    order, content, rubric = example()
    plan = order["assessment_plan"]
    plan.update(question_count=2, total_points=4)
    plan["skills"][0].update(question_count=2, points=4)
    parent = {"approved": True, "score": 100}
    adjusted, qa = assessment_flow.adaptation(order, parent, content, rubric, changed=True)
    assert order["assessment_plan"]["question_count"] == 2 and parent["approved"]
    assert adjusted["assessment_plan"]["question_count"] == 1
    assert adjusted["assessment_plan"]["total_points"] == 2
    assert not qa["approved"] and not qa["assessment"]["issues"]
    assert trust.assessment_hold({**adjusted, "qa_report": qa})


def test_recommended_lessons_exclude_future_and_private_text(monkeypatch):
    from src.lms_agents.tools import roster_privacy, today_lesson
    from types import SimpleNamespace
    roster = SimpleNamespace(students={}, hide=lambda t: t.replace("Private", "STUDENT"))
    monkeypatch.setattr(roster_privacy, "load_roster", lambda *a: roster)
    monkeypatch.setattr(today_lesson, "_pacing_map", lambda *a: {"units": [{"lessons": [
        {"status": "completed", "title": "First", "objective": "Compare lengths"},
        {"status": "completed", "title": "Private"},
        {"status": "completed", "title": "From Drive", "source": "google_drive"},
        {"status": "completed", "title": "Second", "i_can": "Compare areas"},
        {"status": "scheduled", "title": "Unknown"},
        {"status": "completed", "kind": "assessment", "title": "Quiz"},
    ]}]})
    options = assessment_flow.completed_skills(None, "owner", "group")
    assert options == [{"name": "Compare areas", "lesson": "Second"}, {"name": "Compare lengths", "lesson": "First"}]


def test_create_api_holds_draft_until_owner_rechecks(monkeypatch):
    """Exercise real teacher sessions, stored assessments, print, and recheck with no external services."""
    from src.lms_agents.tools import assignment_refiner
    order, content, rubric = example()
    saved = []
    monkeypatch.setattr(orch, "_get_client", lambda: object())
    monkeypatch.setattr(orch, "intent_llm", lambda *a: dict(action="find", topic="Comparing rocks", template_id="worksheet"))
    monkeypatch.setattr(orch, "match_codes", lambda *a, **kw: [])
    monkeypatch.setattr(orch, "shelf_cards", lambda *a, **kw: [])
    monkeypatch.setattr(crew, "_get_client", lambda: object())
    monkeypatch.setattr(crew, "_call_claude", lambda *a, **kw: '{"defects":[]}')
    monkeypatch.setattr(assignment_refiner, "check_changed_answers",
                        lambda *a, **kw: {"ok": True, "checked": 1, "problems": []})

    async def save(payload):
        flagged = {"approved": False, "score": 40, "checks": {"assessment_plan": {"pass": False, "notes": "Check coverage."}}}
        aid = crew._store_assignment(payload, content, rubric, flagged, {})
        saved.append((aid, payload))
        return aid

    monkeypatch.setattr(assignments, "enqueue_generation", save)
    with chat_teachers(monkeypatch) as (owner, other):
        plan = {k: v for k, v in order["assessment_plan"].items() if k != "notes"}
        response = owner.post("/api/v1/create/turns", json={"message": "Grade 5 science test on rocks", "assessment_plan": plan})
        assert response.status_code == 200 and saved, response.text
        aid, payload = saved[0]
        assert payload["assessment_plan"]["skills"] == plan["skills"]
        url = f"/api/v1/assignments/{aid}"
        assert owner.get(url).json()["trust"]["release_blocked"]
        assert other.post(url + "/check-key").status_code in (403, 404)
        assert owner.get(url + "/pdf").status_code == 409
        assert owner.get(url + "/docx").status_code == 409
        result = owner.post(url + "/check-key")
        assert result.status_code == 200, result.text
        assert not result.json()["trust"]["release_blocked"], result.json()
        assert owner.get(url).json()["qa_report"]["assessment"]["coverage"][0]["questions"] == [1]
