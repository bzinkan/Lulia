"""A fixed vocabulary hint can reveal a second, independently reviewed stem issue."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import inngest
import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.inngest import ownership
from src.lms_agents.inngest.functions import unit_recovery
from src.lms_agents.tools import rectangle_grid
from tests.test_durable_package import _ctx
from tests.test_unit_worker_recovery import worker


SCALE = "Each cell edge represents 1 m; each cell represents 1 m²."


def _warm_up():
    shared = dict(record=[["Court", "Length in meters", "Width in meters"], ["Elm", 6, 5], ["Ash", 7, 3]],
                  caption="Two rectangular courts. " + SCALE, version="synthetic")
    order = dict(teacher_id=str(uuid4()), work_order_id="work", grade_level="4", subject="Math",
                 lesson_collection=shared, output_template_id="warm_up", package_mode="unit", question_count=2)
    questions = [
        dict(question_number=n, points=1, question_type="short_answer", answer=answer,
             visual={"type": "rectangle_grid", "name": name},
             question_text=f"{name} is {length} meters long and {width} meters wide. {SCALE} "
                           f"Which unit belongs with {name}’s {measure}? Explain using the grid.")
        for n, (name, length, width, measure, answer) in enumerate([
            ("Elm", 6, 5, "perimeter", "Meters. The boundary follows edges."),
            ("Ash", 7, 3, "area", "Square meters. A row covers a strip.")], 1)]
    content = dict(title="Court units", instructions="Justify each unit.", questions=questions,
                   scaffolds={"vocabulary_box": [{"term": "boundary", "definition": "The outside border."}]})
    rectangle_grid.bind(shared, content, order=order)
    rubric = dict(total_points=2, answer_key=[dict(question_number=q["question_number"],
                                                 correct_answer=q["answer"], points=1) for q in questions])
    defects = [dict(question=n, severity="blocking", kind="answer_given_away",
                    what=f"“{clause}” supplies the unit students must choose.")
               for n, clause in enumerate(SCALE[:-1].split("; "), 1)]
    return order, dict(work_order=order, content=content, rubric=rubric,
                       qa=dict(score=40, approved=False, defects=defects, revision_notes="Keep the grid."))


def test_only_cited_stems_change_without_mutating_the_source_or_approved_grid():
    order, latest = _warm_up()
    latest["qa"]["defects"].pop()
    original = deepcopy(latest)
    chosen, repaired = unit_recovery.warm_up_repair(order, latest)
    assert chosen is latest and latest == original
    assert repaired["questions"][0]["question_text"] == (
        "Elm is 6 meters long and 5 meters wide. Which unit belongs with Elm’s perimeter? Explain using the grid.")
    assert repaired["questions"][1] == latest["content"]["questions"][1]
    assert repaired["questions"][0]["visual"] == latest["content"]["questions"][0]["visual"]
    assert repaired["scaffolds"] == latest["content"]["scaffolds"]


@pytest.mark.parametrize("citation", ["Question 2", "Items 2–2", "Q2"])
def test_shared_slide_givens_change_only_the_leaked_task(citation):
    order, latest = _warm_up()
    order.update(output_template_id="worksheet", delivery="student_slides")
    latest["qa"]["defects"] = [dict(question=1, kind="answer_given_away", severity="blocking",
        what=f"{citation} states the first length.", fix="Remove the measurements from question 2.")]
    original = deepcopy(latest)
    notes = unit_recovery.shared_given_repair(order, latest)
    assert notes.startswith("Question 1: ") and citation in notes
    assert "Remove the measurements" not in notes and "scoring notes" in notes
    assert latest == original and crew.revision_targets(latest["qa"]) == {1}


@pytest.mark.parametrize("reason", ["own", "outside", "no_record", "fixed_check", "modified", "help", "print"])
def test_shared_slide_givens_never_override_unrelated_repairs(reason):
    order, latest = _warm_up()
    order.update(output_template_id="worksheet", delivery="student_slides")
    latest["qa"]["defects"] = [dict(question=1, kind="answer_given_away", severity="blocking",
                                   what="Question 2 states the first length.")]
    if reason == "own":
        latest["qa"]["defects"][0]["what"] = "Question 1 already states the answer."
    elif reason == "outside":
        latest["qa"]["defects"][0]["what"] = "Questions 2–9 repeat the answer."
    elif reason == "no_record":
        order["lesson_collection"].pop("record")
    elif reason == "fixed_check":
        latest["qa"]["checks"] = {"structured_visual": {"pass": False}}
    elif reason == "modified":
        order["prepared"] = True
    elif reason == "help":
        latest["qa"]["defects"][0]["help_field"] = "worked_example"
    elif reason == "print":
        order.pop("delivery")
    assert unit_recovery.shared_given_repair(order, latest) is None


@pytest.mark.parametrize("case", [
    "slides", "worksheet", "wrong_dimension", "different_unit", "no_caption", "missing_scale", "not_cited",
    "changed_key", "also_wrong", "hint_only", "failed_fixed_check", "wrong_visual", "unclear_task",
])
def test_ambiguous_context_never_receives_automatic_text_deletion(case):
    order, current = _warm_up()
    question = current["content"]["questions"][1]
    defect = current["qa"]["defects"][1]
    if case == "slides":
        order["delivery"] = "student_slides"
    elif case == "worksheet":
        order["output_template_id"] = "worksheet"
    elif case == "no_caption":
        order["lesson_collection"].pop("caption")
    elif case == "not_cited":
        defect["what"] = "The unit appears somewhere in the prompt."
    elif case == "changed_key":
        current["rubric"]["answer_key"].pop()
    elif case == "also_wrong":
        defect["kind"] = "wrong_answer"
    elif case == "hint_only":
        defect["repair_fields"] = ["vocabulary_box"]
    elif case == "failed_fixed_check":
        current["qa"]["checks"] = {"structured_visual": {"pass": False}}
    elif case == "wrong_visual":
        question["visual"]["columns"] = 8
    else:
        old, new = {"missing_scale": (SCALE, ""), "wrong_dimension": ("7 meters", "8 meters"),
                    "different_unit": ("3 meters", "3 feet"), "unclear_task": ("Which unit", "What total")}[case]
        question["question_text"] = question["question_text"].replace(old, new)
    before = deepcopy(current)
    result = unit_recovery.warm_up_repair(order, current)
    assert not result or result[1] is None
    assert current == before


@pytest.mark.parametrize("rejected", [False, True])
def test_higher_scoring_first_draft_cannot_repeat_a_completed_hint_repair(monkeypatch, rejected):
    order, latest = _warm_up()
    first = deepcopy(latest)
    first["qa"] = dict(score=60, approved=False, revision_notes="Fix the hint.", defects=[
        dict(question=1, kind="answer_given_away", severity="blocking", repair_fields=["vocabulary_box"])])
    first["content"]["scaffolds"]["vocabulary_box"][0]["definition"] = "Elm's top side is a boundary."
    assert crew.better_attempt(first, latest) is first
    event = SimpleNamespace(data=dict(assignment_id=str(uuid4()), work_order=order, unit_recovery=1))
    ctx = _ctx(event)
    monkeypatch.setattr(ownership, "verified_owner", lambda *_: order["teacher_id"])
    monkeypatch.setattr(worker, "check_funds_for", lambda *_: {})
    monkeypatch.setattr(unit_recovery, "claim", lambda *_: True)
    monkeypatch.setattr(crew, "prepare_generation", lambda _: dict(max_qa_retries=1,
                        curriculum_output={"standards": [], "standards_source": "matched"}))
    monkeypatch.setattr(crew, "_get_client", object)
    monkeypatch.setattr(crew, "set_stage", lambda *_: None)
    writer = Mock(side_effect=[first, latest])
    checker = Mock(return_value=latest["qa"] if rejected else dict(approved=True, defects=[], score=100))
    store = Mock()
    monkeypatch.setattr(crew, "run_one_attempt", writer)
    monkeypatch.setattr(crew, "run_qa_agent", checker)
    monkeypatch.setattr(crew, "finalize_assignment", store)
    if rejected:
        with pytest.raises(inngest.NonRetriableError, match="still needs review"):
            asyncio.run(worker.assignment_generation._handler(ctx))
        store.assert_not_called()
    else:
        assert asyncio.run(worker.assignment_generation._handler(ctx))["status"] == "complete"
        store.assert_called_once()
        assert store.call_args.args[3] == latest["rubric"]
        assert store.call_args.args[2] == checker.call_args.args[3]
    assert writer.call_count == 2 and checker.call_count == 1
    checked = checker.call_args.args[3]
    assert checked["scaffolds"] == latest["content"]["scaffolds"]
    assert all(SCALE not in q["question_text"] for q in checked["questions"])
