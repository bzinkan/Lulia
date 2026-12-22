"""Pre-publication review is a transaction on a candidate, never a saved teacher edit."""
from copy import deepcopy
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.inngest.functions import unit_review
from src.lms_agents.tools import openai_backend, rectangle_grid, unit_references
from src.lms_agents.tools.model_roles import model_for


def source():
    order = dict(package_mode="unit", grade_level="4", subject="Math", output_template_id="worksheet",
                 delivery="student_slides", question_count=1, teacher_id="private teacher", class_id="private class",
                 lesson_collection=dict(record=[["Room", "Width in meters", "Length in meters"],
                                                ["Hall", 3, 5], ["Stage", 4, 7]]))
    content = dict(questions=[dict(question_number=1, points=1, question_type="short_answer",
                                   question_text="Follow the top of Hall and back. How far?",
                                   answer="10 meters", acceptable_alternatives=["10 m"],
                                   visual=dict(type="rectangle_grid", name="Hall"))])
    rectangle_grid.bind(order["lesson_collection"], content)
    key = dict(total_points=1, answer_key=[dict(question_number=1, points=1, correct_answer="10 meters",
                                                acceptable_alternatives=["10 m"])])
    qa = dict(approved=True, score=98, defects=[dict(question=1, severity="minor",
                                                   what="The return trip is not part of a lap.")])
    return order, dict(content=content, rubric=key, qa=qa)


def fix():
    return dict(n=1, text="Follow the top and right edges of Hall. How far?",
                work="5 m + 3 m = 8 m", score="Credit both edges and the total.", answer="8 m")


def mocks(monkeypatch, edits, defects=()):
    client = Mock()
    client.messages.create.return_value = SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(dict(items=edits)))])
    monkeypatch.setattr(openai_backend, "OpenAIMessagesClient", Mock(return_value=client))
    judge = Mock(return_value=dict(approved=True, score=98, defects=list(defects)))
    monkeypatch.setattr(crew, "run_qa_agent", judge)
    return client, judge


def test_one_correction_replaces_all_scoring_fields_and_requires_a_second_model(monkeypatch):
    client, judge = mocks(monkeypatch, [fix()])
    order, original = source()
    assert unit_review.wanted(order, original)
    result = unit_review.review(order, original, {}, {}, False)
    sent = client.messages.create.call_args.kwargs
    assert sent["model"] == model_for("repair") != model_for("qa")
    assert "private" not in sent["messages"][0]["content"]
    judge.assert_called_once()
    assert judge.call_args.kwargs["unit_findings"] == original["qa"]["defects"]
    assert judge.call_args.args[3:5] == (result["content"], result["rubric"])
    q, key = result["content"]["questions"][0], result["rubric"]["answer_key"][0]
    assert key["correct_answer"] == q["answer"] == "8 m"
    assert key["acceptable_alternatives"] == q["acceptable_alternatives"] == []
    assert key["scoring_notes"] == q["scoring_notes"] == fix()["score"]
    assert q["solution_work"] == fix()["work"]
    assert key["points"] == result["rubric"]["total_points"] == 1
    assert result["qa"]["unit_review"]["original"] == original["qa"]["defects"]
    assert source() == (order, original)


@pytest.mark.parametrize("bad", ["extra", "duplicate", "wrong", "empty", "partial", "outage", "blocked", "same"])
def test_unverified_changes_never_replace_the_existing_draft(monkeypatch, bad):
    order, original = source()
    item = fix()
    edits = {"extra": [dict(item, points=4)], "duplicate": [item, item], "wrong": [dict(item, n=2)],
             "empty": [], "partial": [dict(item, work="")]}
    client, judge = mocks(monkeypatch, edits.get(bad, [item]))
    if bad == "outage":
        client.messages.create.side_effect = TimeoutError()
    if bad == "blocked":
        judge.return_value["defects"] = [dict(severity="blocking")]
    if bad == "same":
        judge.return_value = deepcopy(original["qa"])
    assert unit_review.review(order, original, {}, {}, False) is original
    assert source() == (order, original)
    if bad in edits or bad == "outage":
        judge.assert_not_called()


def test_assessment_markings_change_neither_score_nor_prompt(monkeypatch):
    client, judge = mocks(monkeypatch, [])
    order, original = source()
    order.pop("delivery")
    order["output_template_id"] = "quiz_test"
    order["lesson_collection"]["visual"] = "Use unmarked grids."
    original["qa"]["defects"][0]["what"] = "Remove the dots for unmarked grids."
    original["content"]["questions"][0]["visual"]["edge_dots"] = True
    result = unit_review.review(order, original, {}, {}, False)
    client.messages.create.assert_not_called()
    judge.assert_called_once()
    q = result["content"]["questions"][0]
    assert q["visual"]["unmarked"] and "edge_dots" not in q["visual"]
    assert q["question_text"] == original["content"]["questions"][0]["question_text"]
    assert result["rubric"] == original["rubric"]


def test_sources_and_scope_are_preserved():
    order, original = source()
    order.pop("delivery")
    assert not unit_review.wanted(dict(order, source_assignment_id="teacher edit"), original)
    assert not unit_review.wanted(dict(order, week_version_profile="reader"), original)
    assert not unit_review.wanted(dict(order, prepared=True), original)
    assert not unit_review.wanted(dict(order, lesson_collection={"day": "thu"}), original)
    q = original["content"]["questions"][0]
    record = order["lesson_collection"]["record"]
    q.update(question_text="Sketch Hall using its row.", visual=dict(type="data_table", headers=record[0], rows=record[1:]))
    revised = unit_review.prepare(order, original["content"], [dict(what="Missing grid", question=1)])
    assert unit_references.public_table(order, revised) == record
    assert revised["questions"][0]["visual"]["columns"] == 5
    assert q["visual"]["type"] == "data_table"
    original["qa"]["defects"][0]["severity"] = "blocking"
    assert not unit_review.wanted(order, original)


def test_cross_item_answer_leak_and_schedule_conflict():
    tasks = [dict(question_number=n) for n in [1, 2]]
    notes = [dict(question=2, what="Question 1 gives the answer to question 2.")]
    assert unit_review._targets("exit_ticket", notes, tasks) == {1}
    assert unit_review._targets("homework_packet", [dict(question=2, what="No Friday task.")], tasks) == set()


def test_only_one_followup_after_new_actionable_concern(monkeypatch):
    client, judge = mocks(monkeypatch, [])
    order, original = source()
    first = dict(approved=True, score=98, defects=[dict(question=1, severity="minor",
                                                      what="Show the addition, too.")])
    judge.side_effect = [first, dict(approved=True, score=100, defects=[])]
    revised = dict(fix(), text="Follow the top and right edges of Hall. Give the total and show the sum.",
                   answer="5 m + 3 m = 8 m")
    client.messages.create.side_effect = [
        SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(dict(items=[item])))])
        for item in (fix(), revised)]
    result = unit_review.review(order, original, {}, {}, False)
    assert result["qa"]["unit_review"]["attempts"] == 2
    assert judge.call_count == client.messages.create.call_count == 2
    assert judge.call_args.kwargs["unit_findings"] == first["defects"]
    assert result["rubric"]["answer_key"][0]["correct_answer"] == revised["answer"]
    assert original["rubric"]["answer_key"][0]["correct_answer"] == "10 meters"


def test_earlier_answer_cue_targets_the_source_even_without_a_reported_defect():
    order, draft = source()
    order.pop("delivery")
    order["output_template_id"] = "exit_ticket"
    content = draft["content"]
    first = content["questions"][0]
    first["question_text"] = "Each grid cell covers one square meter. How many cells are there?"
    second = dict(first, question_number=2, question_text="Why is the area measured in square meters?")
    content["questions"].append(second)
    findings = unit_review._notes(order, content, [])
    assert [n["question"] for n in findings] == [1]
    assert unit_review._targets("exit_ticket", findings, content["questions"]) == {1}
    assert unit_review._targets("exit_ticket", [dict(question=2, what="Question 1 states the area of each cell.")],
                                content["questions"]) == {1}


def test_approved_study_example_receives_exact_route_without_rewriting_steps():
    order, draft = source()
    order.pop("delivery")
    order["output_template_id"] = "study_guide"
    order["lesson_collection"]["visual"] = "Start at Hall. Use arrows along the boundary."
    item = dict(problem="How long is a trip around Hall?", steps=["Count each side once."])
    other = dict(problem="Find a route.", steps=["Start at the door."])
    draft["content"]["scaffolds"] = {"worked_examples": [item, other]}
    revised = unit_review.prepare(order, draft["content"], [])
    first, second = revised["scaffolds"]["worked_examples"]
    assert first["visual"] == dict(type="rectangle_grid", name="Hall", rows=3, columns=5, unit="m",
                                   boundary_arrows=True)
    assert first["steps"] == item["steps"]
    assert second == other
    assert "visual" not in item


def test_quiz_copies_exact_scale_only_for_an_independent_unmarked_test():
    order, original = source()
    order.pop("delivery")
    order["output_template_id"] = "quiz_test"
    scale = "Each cell edge represents 1 m; each cell represents 1 m²."
    order["lesson_collection"].update(caption="Floor plan. " + scale, visual="Give unmarked grids.")
    content = original["content"]
    content.update(instructions="Show all work.", scaffolds=dict(self_check_prompt="Check units."))
    notes = [dict(what="The scale is missing on unmarked grids. The self-check is an extra hint.")]
    revised = unit_review.prepare(order, content, notes)
    assert revised["instructions"] == "Show all work. " + scale
    assert revised["scaffolds"] == {}
    assert unit_review.prepare(order, revised, notes) == revised
    assert content["scaffolds"]["self_check_prompt"]


def test_independent_quiz_omits_optional_coaching_when_not_selected():
    order, draft = source()
    order.pop("delivery")
    order["output_template_id"] = "quiz_test"
    order["lesson_collection"]["visual"] = "Offer unmarked grids."
    content = draft["content"]
    content["instructions"] = "Work on your own."
    content["scaffolds"] = dict(self_check_prompt="Are you sure?", worked_example={"steps": ["Count"]},
                                vocabulary_box=["table"], graphic_organizer={"steps": ["Step"]})
    notes = [dict(what="The self-check is a hint; the grids should be unmarked.")]
    assert unit_review.prepare(order, content, notes)["scaffolds"] == {}
    selected = dict(order, refinement_config={"worked_examples": True})
    assert unit_review.prepare(selected, content, notes)["scaffolds"].get("worked_example")
    assert content["scaffolds"]["self_check_prompt"]


def test_card_definition_is_public_but_the_application_answer_is_private(monkeypatch):
    order, draft = source()
    order.pop("delivery")
    order.update(output_template_id="vocab_cards", collection_item="vocab_cards")
    order["lesson_collection"]["terms"] = ["width"]
    question = draft["content"]["questions"][0]
    question.update(question_text="width", answer="A distance.", explanation="Give an example.")
    question.pop("visual")
    edit = dict(n=1, definition="The shorter distance across this floor.",
                example="The floor is 3 m by 5 m. Which number gives its width?",
                work="3 meters is shorter.", score="Credit the smaller measurement.")
    client, judge = mocks(monkeypatch, [edit])
    result = unit_review.review(order, draft, {}, {}, True)
    judge.assert_called_once()
    q = result["content"]["questions"][0]
    assert q["question_text"] == "width"
    assert q["answer"] == result["rubric"]["answer_key"][0]["correct_answer"] == edit["definition"]
    assert q["explanation"] == edit["example"]
    assert q["solution_work"] == edit["work"]
    assert "printed side" in client.messages.create.call_args.kwargs["system"]


def test_reviewer_receives_the_same_key_as_guided_practice_teachers(monkeypatch):
    client, judge = mocks(monkeypatch, [])
    order, original = source()
    order.pop("delivery")
    order["output_template_id"] = "study_guide"
    steps = ["The distance around is the ____."]
    original["content"]["scaffolds"] = {"graphic_organizer": {"steps": steps}}
    client.messages.create.return_value.content[0].text = json.dumps({"items": [fix()], "guided_answers": ["perimeter"]})
    result = unit_review.review(order, original, {}, {}, True)
    assert result["content"]["scaffolds"]["guided_key"] == {
        "teacher_only": True, "prompts": steps, "answers": ["perimeter"]}
    assert result["content"] == judge.call_args.args[3]
    assert "guided_key" not in original["content"]["scaffolds"]


def test_scale_rewording_requires_a_new_check_without_changing_points(monkeypatch):
    order, original = source()
    order.pop("delivery")
    original["content"]["scaffolds"] = {"self_check_prompt": "Did you count every outside edge?"}
    client, judge = mocks(monkeypatch, [fix()])
    judge.side_effect = [
        dict(approved=True, score=98, defects=[dict(question=None, severity="minor",
                                                   what="Every outside edge is ambiguous on the self-check.")]),
        dict(approved=True, score=100, defects=[]),
    ]
    result = unit_review.review(order, original, {}, {}, True)
    assert client.messages.create.call_count == 1
    assert judge.call_count == 2
    assert "1 m boundary segment" in result["content"]["scaffolds"]["self_check_prompt"]
    assert result["rubric"]["total_points"] == original["rubric"]["total_points"]


def test_extension_card_uses_an_approved_caption_without_replacing_an_assigned_term():
    shared = {"terms": ["Length", "width"], "caption": "Each cell edge represents 1 m."}
    cards = [dict(question_text=s) for s in ("length", "width", "interval")]
    original = deepcopy(cards)
    unit_review._align_review_term(dict(shared, terms=[*shared["terms"], "Interval"]), cards)
    unit_review._align_review_term(dict(shared, caption=""), cards)
    assert cards == original
    unit_review._align_review_term(shared, cards)
    assert [c["question_text"] for c in cards] == ["length", "width", "cell edge"]


def test_print_weight_describes_real_outer_and_inner_rules():
    from src.lms_agents.tools import unit_review_view
    order, draft = source()
    order.pop("delivery")
    order["lesson_collection"]["visual"] = "Show bold boundaries."
    markup = rectangle_grid.svg(draft["content"]["questions"][0]["visual"])
    prompt = unit_review_view.evidence(order, draft["content"], {})
    for width in ("2.5", "1.3"):
        assert width in prompt and f'stroke-width="{width}"' in markup


def test_lesson_review_never_changes_an_unrelated_grid_convention():
    order, draft = source()
    content = draft["content"]
    original = deepcopy(content)
    unit_review._clarify_scale(order, content, [dict(what="Check how dots mark an edge.")])
    assert content == original
    q = content["questions"][0]
    q["visual"]["edge_dots"] = True
    q["question_text"] = "Each edge measures 1 m. Type a boundary calculation."
    for _ in range(2):
        unit_review._clarify_scale(order, content, [dict(what="Check how dots mark an edge.")])
    assert q["question_text"].count("grid cell edge") == q["question_text"].count("between dots") == 1
    assert original["questions"][0]["answer"] == q["answer"]


def test_card_can_list_marks_but_cannot_point_to_a_missing_grid(monkeypatch):
    order, draft = source()
    order.pop("delivery")
    order.update(output_template_id="vocab_cards", collection_item="vocab_cards")
    order["lesson_collection"]["terms"] = ["cell edge"]
    q = draft["content"]["questions"][0]
    q.update(question_text="cell edge", explanation="Name an edge.")
    q.pop("visual")
    card = dict(n=1, definition="One side of a grid square.",
                example="Along Hall's width the grid marks are A, B, C, D, in order. How many intervals?",
                work="AB, BC and CD make three intervals.", score="Credit three intervals.")
    _, judge = mocks(monkeypatch, [card])
    result = unit_review.review(order, draft, {}, {}, False)
    assert "the marks are A, B, C, D" in result["content"]["questions"][0]["explanation"]
    judge.assert_called_once()
    _, judge = mocks(monkeypatch, [dict(card, example="Trace Hall's grid and label a side.")])
    assert unit_review.review(order, draft, {}, {}, False) is draft
    judge.assert_not_called()


def test_render_budget_grows_with_the_number_of_materials_but_stays_bounded():
    from src.lms_agents.tools.lesson_archive import render_budget
    assert render_budget(1) == render_budget(14) == 42
    assert render_budget(32) == 96
    assert render_budget(74) == render_budget(1000) == 120


def test_measurement_card_applications_follow_row_order_units_and_available_evidence():
    from src.lms_agents.tools import measurement_cards
    order, _ = source()
    shared = dict(order["lesson_collection"], caption="Each cell edge represents 1 m.")
    terms = ["rectangle", "length", "width", "opposite sides", "meter", "cell edge"]
    cards = {i: dict(question_text=term, explanation="Use Hall.") for i, term in enumerate(terms, 1)}
    edits = measurement_cards.applications(shared, cards, set(cards))["items"]
    assert [e["n"] for e in edits] == list(range(1, 7))
    assert all("Hall" in e["example"] and e["work"] in e["score"] for e in edits)
    assert "5 m" in edits[1]["work"] and "3 m" in edits[2]["work"]
    assert "neighboring" in edits[5]["definition"] and "5 across and 3 down" in edits[5]["work"]
    assert not measurement_cards.applications(dict(shared, caption=""), cards, {6})
    cards[6]["explanation"] = "Compare Hall and Stage."
    assert not measurement_cards.applications(shared, cards, {6})
    cards[6]["explanation"] = "Stage"
    assert "7 across and 4 down" in measurement_cards.applications(shared, cards, {6})["items"][0]["work"]
    shared["record"][2] = ["Stage", 7, 9]
    assert "9 across and 7 down" in measurement_cards.applications(shared, cards, {6})["items"][0]["work"]
