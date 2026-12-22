"""A faithfully saved draft still needs the approved student-facing givens."""
from copy import deepcopy

import pytest

from src.lms_agents.tools import google_exports as forms
from src.lms_agents.tools.assignment_docx import DocxUnavailable


@pytest.fixture
def unit():
    record = [["Court", "Length in meters", "Width in meters"], ["Elm", 7, 3], ["Ash", 5, 4]]
    order = dict(package_mode="unit", output_template_id="quiz_test", subject="Math", grade_level="4",
                 lesson_collection=dict(record=record, visual="Give the original table and unit grids on the quiz."),
                 assessment_plan={"total_points": 1})
    table = dict(type="data_table", headers=record[0][:], rows=deepcopy(record[1:]), repeat_with_questions=[1])
    grid = dict(type="rectangle_grid", name="Elm", columns=7, rows=3, unit="m")
    q = dict(question_number=1, question_type="short_answer", points=1, visual=grid,
             question_text="On Elm’s paper grid, mark one full row.", answer="One row of seven squares.")
    return dict(output_template_id="quiz_test", status="complete", work_order=order,
                content_json=dict(title="Court check", questions=[q], reference_visual=table),
                answer_key=dict(answer_key=[dict(question_number=1, points=1, correct_answer=q["answer"])],
                                total_points=1))


@pytest.mark.parametrize("change", ["missing", "private", "changed", "partial", "unit", "no-grid",
                                    "wrong-grid", "wrong-size"])
def test_review_and_delivery_both_block_incomplete_or_inconsistent_unit_quiz(unit, change):
    content = unit["content_json"]
    ref = content["reference_visual"]
    q = content["questions"][0]
    if change == "missing":
        content.pop("reference_visual")
    elif change == "private":
        ref["teacher_only"] = True
    elif change == "changed":
        ref["rows"][1][2] = 40
    elif change == "partial":
        ref["rows"].pop()
    elif change == "unit":
        ref["headers"][2] = "Width in feet"
    elif change == "no-grid":
        q.pop("visual")
    elif change == "wrong-grid":
        q["visual"].update(name="Ash", columns=5, rows=4)
    else:
        q["visual"]["rows"] = 5
    before = deepcopy(unit)
    with pytest.raises(DocxUnavailable) as exc:
        forms.checked_form_plan(unit)
    assert forms.destination_review(unit)["form"] == {"blocked": str(exc.value)}
    assert unit == before


def test_teacher_edits_and_private_solution_art_do_not_rewrite_the_assessment(unit):
    content = unit["content_json"]
    content["reference_visual"]["rows"][0][1] = "7"
    content["questions"][0]["solution_work"] = "Teacher sketch □ □ □"
    content["questions"][0]["question_text"] = "Mark the bottom row on Elm’s paper grid."
    unit["key_corrections"] = {"1": "A full row of seven cells."}
    before = deepcopy(unit)
    plan = forms.checked_form_plan(unit)
    assert plan["points"] == len(plan["pictures"]) == 1
    assert "Teacher sketch" not in str(plan["items"])
    assert unit == before


def test_table_is_optional_for_self_contained_prompts_and_other_templates(unit):
    content = unit["content_json"]
    content.pop("reference_visual")
    q = content["questions"][0]
    q.pop("visual")
    q["question_text"] = "Draw a grid of seven columns and three rows. Mark a full row."
    order = unit["work_order"]
    order["lesson_collection"]["visual"] = "Let students draw their own grid."
    assert forms.checked_form_plan(unit)["points"] == 1
    order["lesson_collection"]["visual"] = "Show the full table on the quiz."
    unit["output_template_id"] = "worksheet"
    assert forms.checked_form_plan(unit)["points"] == 1
    unit["output_template_id"] = "quiz_test"
    order.pop("package_mode")
    assert forms.checked_form_plan(unit)["points"] == 1


@pytest.mark.parametrize("change", ["wrong-total", "points", "private-check", "quarantine", "waiting"])
def test_form_preview_obeys_export_holds_without_exposing_private_review(unit, change):
    if change == "wrong-total":
        unit["answer_key"]["total_points"] = 42
    elif change == "points":
        unit["content_json"]["questions"][0]["points"] = 2
    elif change == "private-check":
        unit["qa_report"] = {"approved": False, "checks": {
            "assessment_key": {"pass": False, "notes": "Private grading details"}}}
    elif change == "quarantine":
        unit["work_order"]["quarantined"] = True
    else:
        unit["status"] = "generating"
    before = deepcopy(unit)
    review = forms.destination_review(unit, qti_pilot=True)
    assert "blocked" in review["qti"]
    assert forms.destination_review(unit) == {"form": review["qti"]}
    assert review["form"] == review["qti"]
    assert "Private grading details" not in str(review)
    assert unit == before


def test_form_preview_preserves_valid_import_and_legacy_status(unit):
    unit.pop("status")
    unit["qa_report"] = {"from_file": True, "approved": False}
    assert forms.destination_review(unit)["form"] == {"manual": 1, "graded": 0, "pictures": 1, "points": 1}
