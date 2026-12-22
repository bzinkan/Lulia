"""Student-facing examples should model a method while leaving real practice to the learner."""
from copy import deepcopy
import json
from unittest.mock import MagicMock

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import practice_clues


ORDER = {"subject": "Science", "grade_level": "5", "topic": "Compare counts",
         "output_template_id": "worksheet", "question_count": 1}
CURRICULUM = {"standards": [], "standards_source": "topic_match:create"}
TABLE = {"type": "data_table", "headers": ["Day", "Sightings"], "rows": [["Mon", 3], ["Tue", 5], ["Wed", 4]]}


def sheet(stem="Add Tue and Mon.", **boxes):
    return {"title": "Sightings", "instructions": "Check the record.", "scaffolds": boxes,
            "questions": [{"question_number": 1, "question_text": stem, "visual": deepcopy(TABLE),
                           "answer": "writer's draft", "difficulty": "easy", "standard_code": ""}]}


def judge(monkeypatch, content, *, order=ORDER, answer="5 + 3 = 8 sightings", verdict=None):
    prompts = []

    def respond(_client, _model, _system, user, **kwargs):
        prompts.append(user)
        return json.dumps({"defects": []} if verdict is None else verdict)

    monkeypatch.setattr(crew, "_call_claude", respond)
    rubric = {"answer_key": [{"question_number": 1, "correct_answer": answer, "points": 1}]}
    original = deepcopy((content, rubric))
    result = crew.run_qa_agent(None, dict(order), CURRICULUM, content, rubric)
    assert (content, rubric) == original
    assert len(prompts) == 1
    return result, prompts[0]


def test_reversed_equation_uses_printed_key_and_preserves_independent_flags(monkeypatch):
    source = sheet(worked_example={"problem": "Use two rows.", "steps": ["Combine: 3 + 5 = 8 sightings."]})
    qa, prompt = judge(monkeypatch, source, verdict={"defects": [
        {"question": 1, "kind": "polish", "severity": "minor", "what": "Review the wording."}]})
    assert not qa["approved"] and not crew.qa_verdict_passes(qa)
    assert [d["kind"] for d in qa["defects"]] == ["polish", "answer_given_away"]
    assert qa["defects"][1]["repair_fields"] == ["worked_example"]
    assert qa["checks"]["question_soundness"]["pass"] is False
    assert "worked_example" in qa["revision_notes"] and "reverse order" in prompt


def test_only_the_leaking_box_can_change_on_retry(monkeypatch):
    base = sheet(worked_example={"problem": "Add Mon and Tue", "steps": ["3 + 5 = 8"]},
                 self_check_prompt="Did I label my sum?")
    before = deepcopy(base)
    qa, _ = judge(monkeypatch, base, verdict={"defects": [
        {"question": 1, "kind": "answer_given_away", "severity": "blocking", "what": "Example solves the sum."}]})
    assert len(qa["defects"]) == 1 and qa["defects"][0]["what"] == "Example solves the sum."
    replacement = {"problem": "Locate a count.", "steps": ["Trace Wed across the row."], "answer": "4 sightings"}

    def respond(_client, _model, _system, user, **kwargs):
        assert "Keep the approved data unchanged" in user
        changed = sheet("Changed by mistake.", worked_example=replacement)
        changed["instructions"] = "Unrelated change."
        changed["questions"][0]["answer"] = "Changed answer"
        return json.dumps(changed)

    monkeypatch.setattr(crew, "_call_claude", respond)
    out = crew.run_content_agent(None, dict(ORDER), CURRICULUM, None, qa["revision_notes"],
                                 prior_content=base, prior_qa=qa)
    assert base == before
    assert out["scaffolds"] == {**base["scaffolds"], "worked_example": replacement}
    assert out["questions"] == base["questions"] and out["instructions"] == base["instructions"]
    assert judge(monkeypatch, out)[0]["approved"]


@pytest.mark.parametrize("claim,expected", [
    ("Wed had ___ more sightings than Mon.", False),
    ("Tue had ___ more sightings than Mon.", True),
    ("___ had ___ more sightings than ___.", True),
])
def test_direction_is_itself_an_answer_when_a_student_must_choose(monkeypatch, claim, expected):
    source = sheet("Compare Mon and Wed. ___ had ___ fewer sightings than ___.",
                   cer_frame={"claim_starter": claim, "exemplar": "Wed had 1 more sighting than Mon."})
    qa, _ = judge(monkeypatch, source, answer="Mon had 1 fewer sighting than Wed.")
    assert qa["approved"] is expected


@pytest.mark.parametrize("hint,expected", [
    ("Did you check whether Wed had more sightings than Mon?", True),
    ("If Wed had more sightings than Mon, how could you tell?", True),
    ("Wed had more sightings than Mon?", True),
    ("Which days did you compare? Wed had more sightings than Mon.", False),
    ("Wed had ___ more sightings than Mon. How did you check?", False),
])
def test_comparison_checks_distinguish_questions_from_assertions(monkeypatch, hint, expected):
    content = sheet("Which day had more sightings, Wed or Mon?", self_check_prompt=hint)
    qa, _ = judge(monkeypatch, content, answer="Wed")
    assert qa["approved"] is expected


def test_study_guide_checks_each_example_and_ignores_unprinted_frame(monkeypatch):
    example = {"problem": "Compare Mon and Tue.", "answer": "Tue had 2 more sightings than Mon."}
    content = sheet("Which had fewer sightings, Tue or Mon, and by how many?",
                    worked_examples=[{"problem": "Find a heading."}, example],
                    worked_example=example, cer_frame={"claim_starter": "Never on this page"})
    qa, prompt = judge(monkeypatch, content, order=dict(ORDER, output_template_id="study_guide"),
                       answer="Mon had 2 fewer sightings.")
    assert not qa["approved"] and qa["defects"][0]["repair_fields"] == ["worked_example", "worked_examples"]
    assert "Never on this page" not in prompt


def test_no_false_positive_for_hidden_task_card_example_but_visible_directions_checked(monkeypatch):
    source = sheet(worked_example={"problem": "Hidden example", "answer": "3 + 5 = 8"})
    order = dict(ORDER, output_template_id="task_cards")
    qa, prompt = judge(monkeypatch, source, order=order)
    assert qa["approved"] and "Hidden example" not in prompt
    html = crew.render_python_view("task_cards", source, None, "retro_earth", False, order)
    assert "Hidden example" not in html
    source["instructions"] = "Use 3 + 5 = 8 sightings."
    qa, _ = judge(monkeypatch, source, order=order)
    assert not qa["approved"] and qa["defects"][0]["repair_fields"] == ["instructions"]


def test_grade_look_and_teacher_requested_vocabulary_are_honored(monkeypatch):
    monkeypatch.setenv("SHEET_LOOKS", "1")
    source = sheet(worked_example={"problem": "Combine", "steps": ["3 + 5 = 8"]},
                   vocabulary_box=[{"term": "count", "definition": "How many."}])
    source["student_sees"] = ["vocabulary_box"]
    view = crew.printed_view(source, {})
    prepared = practice_clues.student_view(view, dict(ORDER, grade_level="1"), source)
    assert "vocabulary_box" in prepared["boxes_on_the_page"]
    assert "worked_example" in prepared["boxes_on_the_key_only"]
    assert "worked_example" in view["boxes_on_the_page"]
    assert judge(monkeypatch, source, order=dict(ORDER, grade_level="1"))[0]["approved"]


@pytest.mark.parametrize("step", ["1 + 7 = 8", "5 × 3 = 15", "3 + 5 = ___", "Trace Mon to 3 and Tue to 5."])
def test_equal_result_data_or_unsolved_example_is_not_a_solution(monkeypatch, step):
    source = sheet(worked_example={"problem": "Example", "steps": [step]})
    qa, _ = judge(monkeypatch, source)
    assert qa["approved"] and qa["defects"] == []


def test_legacy_verdict_cannot_pass_by_score_alone(monkeypatch):
    source = sheet(self_check_prompt="Did you get 5 + 3 = 8?")
    qa, _ = judge(monkeypatch, source, verdict={"approved": True, "score": 100})
    assert qa["checks"]["practice_clues"]["pass"] is False and not qa["approved"]


@pytest.mark.parametrize("problem,key,example,example_key,leaks", [
    ("What is 8 + 4?", "12", "4 + 8 =", "12", True),
    ("Calculate 8 × 4.", "32", "4 * 8", "32", True),
    ("9 − 6 = ___", "3", "9 - 6", "3", True),
    ("9 − 6 = ___", "3", "6 - 9", "3", False),
    ("8 + 4 = ___", "12", "5 + 7", "12", False),
    ("8 + 4 = ___", "12", "8 + 4", None, False),
    ("Explain why 8 + 4 = 12.", "8 + 4 = 12 because ...", "8 + 4", "12", False),
])
def test_numeric_key_requires_same_solved_expression(problem, key, example, example_key, leaks):
    page = {"questions": [{"question_number": 2, "question_text": problem, "key_answer": key}],
            "boxes_on_the_page": {"worked_example": {"problem": example, "answer": example_key}}}
    assert bool(practice_clues.defects(page, "worksheet")) == leaks


@pytest.mark.parametrize("changed", [True, False])
def test_support_copy_is_checked_even_when_only_scaffolding_changed(monkeypatch, changed):
    from src.lms_agents.tools import accommodation_engine

    source = sheet(worked_example={"problem": "Locate a count.", "answer": "4 sightings"})
    key = {"answer_key": [{"question_number": 1, "correct_answer": "5 + 3 = 8 sightings", "points": 1}]}
    adapted = deepcopy(source)
    adapted["scaffolds"]["worked_example"] = {"problem": "Add both.", "answer": "3 + 5 = 8 sightings"}
    if changed:
        adapted["questions"][0].update(question_text="Add both counts.", answer="5 + 3 = 8 sightings")
    original_review = {"approved": True, "checks": {"answer_key_correctness": {"pass": True}}}
    store = MagicMock(side_effect=["base-id", "copy-id"])
    monkeypatch.setattr(crew, "get_connection", MagicMock())
    monkeypatch.setattr(crew, "_store_assignment", store)
    monkeypatch.setattr(accommodation_engine, "apply_modifications", lambda *_: adapted)
    order = dict(ORDER, prepared=True, teacher_id="owner", accommodation_versions=["504_extended_time"],
                 week_versions=True, plan_id="unit", work_order_id="work")
    crew.finalize_assignment(order, {}, source, key, original_review, {})
    adapted_order, _, _, report, views = store.call_args.args
    assert adapted_order["week_version_profile"] == "504_extended_time"
    assert "3 + 5 = 8 sightings" in views["student_html"]
    assert report["defects"][0]["kind"] == "answer_given_away"
    assert report["checks"]["practice_clues"]["pass"] is False and not report["approved"]
    if changed:
        assert report["checks"]["assessment_revision"]["pass"] is False
    else:
        assert report["checks"]["answer_key_correctness"]["pass"] is True
    assert original_review == {"approved": True, "checks": {"answer_key_correctness": {"pass": True}}}


def test_exact_repeated_nonnumeric_practice_and_key_are_detected():
    prompt = "Which part of a leaf allows gas exchange?"
    view = {"questions": [{"question_number": 6, "question_text": prompt, "key_answer": "Stomata"}],
            "boxes_on_the_page": {"worked_example": {"problem": prompt, "answer": "Stomata."}}}
    assert practice_clues.defects(view, "worksheet")[0]["question"] == 6
    view["boxes_on_the_page"]["worked_example"]["problem"] = "Where can water vapor escape?"
    assert practice_clues.defects(view, "worksheet") == []


@pytest.mark.parametrize("field,accepted", [("cer_frame", True), ("exemplar", False), ("questions", False)])
def test_model_can_route_semantic_repairs_only_to_printed_fields(monkeypatch, field, accepted):
    source = sheet(cer_frame={"claim_starter": "My sum is eight because ___."})
    qa, _ = judge(monkeypatch, source, verdict={"defects": [
        {"question": 1, "kind": "answer_given_away", "severity": "blocking",
         "help_field": field, "what": "The starter explicitly states the result."}]})
    assert not qa["approved"]
    assert qa["defects"][0].get("repair_fields") == (["cer_frame"] if accepted else None)
