"""Exercise topic writing, narrow automatic edits, independent checking and actual slide visuals."""
from copy import deepcopy
import json

import pytest

from src.lms_agents.crews import assignment_crew
from src.lms_agents.tools import deck_check, deck_measures, deck_patch, slide_html_builder, topic_deck


ORDER = {
    "subject": "Math", "grade_level": "4", "topic": "Label rectangular plots",
    "package_mode": "unit", "deck_from": "topic", "output_template_id": "slide_deck",
    "plan_id": "fixture", "lesson_collection": {"version": "one", "record": [
        ["Plot", "Length in meters", "Width in meters"], ["Ash", 8, 4], ["Elm", 3, 2]],
        "visual": "Show the grid with a bracket over the first edge."},
}
COUNTS = dict(teach=3, questions=1, goal=True, worked=True, closing=False)
TABLE = dict(type="data_table", headers=ORDER["lesson_collection"]["record"][0], rows=[["Ash", 8, 4]])
RAW = {
    "title": "Label a plot", "objective": "I can label a rectangle.",
    "teach": [
        {"title": "Read a row", "bullets": ["Find Ash.", "Read its length and width."],
         "notes": "Read the headings for units.", "visual": TABLE},
        {"title": "Compare", "bullets": ["Find the opposite sides.", "Check their lengths."],
         "notes": "Draw a rectangle on paper."},
        {"title": "Trace the top", "bullets": ["Count the spaces.", "Stop at the next corner."],
         "notes": "The bracket sits above the first meter edge.",
         "grid_list": ["Ash", "┌─┐", "•─•─•"], "visual": TABLE},
    ],
    "worked_example": {"title": "Label the opposite side", "problem": "How wide is Ash?",
                       "steps": ["Count the edges down one side."], "answer": "4 m",
                       "notes": "Use the Ash grid from the tracing slide alongside the row.", "visual": TABLE},
    "questions": [{"question_text": "Elm is 3 m long. How long is the opposite side?", "answer": "3 m"}],
}
GRID = {"type": "rectangle_grid", "name": "Ash", "edge_dots": True}


def _content():
    content, errors = topic_deck.build_content(RAW, ORDER, COUNTS)
    assert not errors
    return content


def test_automatic_repair_changes_only_missing_grid_slides_then_checks_the_bound_drawings(monkeypatch):
    original = _content()
    snapshot = deepcopy(original)
    calls = []
    judgments = []

    def writer(client, model, system, user, **kwargs):
        calls.append(user)
        return json.dumps({
            "title": "Unrelated change",
            "teach": [{"from": 1, "title": "Ignore"},
                      {"from": 3, "title": "Trace the top", "bullets": ["Count the spaces.", "Stop at the corner."],
                       "notes": "Trace the first gap between neighboring dots on the Ash grid.",
                       "visual": {**GRID, "columns": 66, "rows": 1, "unit": "km"}}],
            "worked_example": {**RAW["worked_example"], "visual": GRID,
                               "notes": "Each edge on the Ash grid measures one meter."},
            "questions": [{"from": 1, "question_text": "Another question?", "answer": "Unrelated"}],
        })

    def independent_judge(system, user, *args, **kwargs):
        judgments.append(user)
        return {"problems": []}

    monkeypatch.setattr(assignment_crew, "_call_claude", writer)
    monkeypatch.setattr(deck_check, "_ask", independent_judge)
    rewrite = deck_patch.rewriter(ORDER, {}, own_questions=True, client=object())
    fixed, report = deck_check.checked(ORDER, original, rewrite, client=object())
    assert original == snapshot
    assert len(calls) == 1 and deck_measures.REPAIR in calls[0]
    assert "teach slide 3" in calls[0] and "the worked example" in calls[0]
    assert len(judgments) == 2 and judgments[1].count('"columns": 8') == 2
    assert report["checked"] and not report["check_these"] and report["fixed"] == 2
    assert fixed["questions"] == original["questions"]
    assert fixed["deck"]["title"] == original["deck"]["title"]
    assert fixed["deck"]["teach"][:2] == original["deck"]["teach"][:2]
    assert len(fixed["deck"]["teach"]) == 3 and "grid_list" not in str(fixed)
    for slide in [fixed["deck"]["teach"][2], fixed["deck"]["worked_example"]]:
        assert slide["visual"] == {**GRID, "columns": 8, "rows": 4, "unit": "m"}
    parts = deck_check.slide_parts(fixed, ORDER)
    slides = slide_html_builder.deck_slides(fixed, ORDER, teacher=False)
    for path in [("teach", 3), ("worked_example",)]:
        assert str(slides[parts.index(path)]).count("<circle ") == 24


@pytest.mark.parametrize("line,problem", [
    ("The bracket sits above the first meter edge.", True),
    ("Follow the arrow along the edge.", True),
    ("Look at the Ash grid.", True),
    ("Count the gaps between neighboring dots.", True),
    ("Start at the first dot.", True),
    ("Draw a grid on paper.", False),
    ("Draw a bracket above the first edge on your paper.", False),
    ("Read the second row of the table.", False),
])
def test_check_compares_speaker_claims_with_the_actual_slide(line, problem):
    slide = {"notes": line, "visual": TABLE}
    content = {"deck": {"teach": [slide]}}
    assert bool(list(deck_measures.problems(ORDER, content))) is problem


def test_repair_cannot_drop_the_example_or_use_an_unapproved_row(monkeypatch):
    original = _content()
    packet = {"worked_example": None}
    monkeypatch.setattr(assignment_crew, "_call_claude", lambda *a, **kw: json.dumps(packet))
    writer = deck_patch.rewriter(ORDER, {}, own_questions=True, client=object())
    flags = [{"path": ("worked_example",), "what": "Grid missing", "kind": "picture_mismatch"}]
    assert writer(original, flags) is None
    packet["worked_example"] = {**RAW["worked_example"], "visual": {**GRID, "name": "Unknown"}}
    assert writer(original, flags) is None


def test_retry_prompt_and_binding_apply_only_to_eligible_units():
    def prompt(order, notes=None):
        return topic_deck.build_prompt(order, COUNTS, constraints={}, meanings={}, plans=[], revision_notes=notes)[0][1]["text"]

    assert deck_measures.REPAIR not in prompt(ORDER)
    assert deck_measures.REPAIR in prompt(ORDER, ["A teaching grid must use an exact name from the approved table."])
    assert prompt(ORDER, ["teach slide 2 must have 2-4 bullets (got 6)"]) == prompt(ORDER)
    assert prompt(ORDER, ['teach slide 2 bullet is over 12 words: "grid labels..."']) == prompt(ORDER)
    for change in ({"package_mode": "lesson"}, {"subject": "Science"}, {"picture_notes": ["stored image"]},
                   {"lesson_collection": {"record": [["Unit", "Length"], ["Beds", 14]], "version": "v2"}}):
        order = {**ORDER, **change}
        assert deck_measures.REPAIR not in prompt(order, ["teach slide 2: unknown visual type"])
        assert not list(deck_measures.problems(order, _content()))
    content, errors = topic_deck.build_content({**RAW, "worked_example": {**RAW["worked_example"], "visual": GRID}},
                                               ORDER, COUNTS)
    assert not errors
    assert content["deck"]["worked_example"]["visual"] == {**GRID, "columns": 8, "rows": 4, "unit": "m"}

def test_practice_grids_are_bound_before_review_and_after_targeted_patch(monkeypatch):
    from src.lms_agents.tools import lesson_tables

    raw = deepcopy(RAW)
    raw["questions"][0]["visual"] = {**GRID, "name": "Elm"}
    content, errors = topic_deck.build_content(raw, ORDER, COUNTS)
    assert not errors
    expected = {**GRID, "name": "Elm", "columns": 3, "rows": 2, "unit": "m"}
    assert content["questions"][0]["visual"] == expected
    assert not lesson_tables.issue(ORDER, content)
    question = {**raw["questions"][0], "from": 1, "visual": {**expected, "unit": "km", "columns": 500}}
    question["question_text"] = "Elm measures 3 m by 2 m. How long is its top side?"

    def write(client, model, system, user, **kwargs):
        assert deck_measures.REPAIR not in user
        return json.dumps({"questions": [question]})

    monkeypatch.setattr(assignment_crew, "_call_claude", write)
    rewrite = deck_patch.rewriter(ORDER, {}, own_questions=True, client=object())
    flags = [{"path": ("question", 1), "what": "Check the dimensions.", "kind": "picture_mismatch"}]
    result = rewrite(content, flags)
    assert result["questions"][0]["visual"] == expected
    assert result["questions"][0]["question_text"] == question["question_text"]
    assert not lesson_tables.issue(ORDER, result)
