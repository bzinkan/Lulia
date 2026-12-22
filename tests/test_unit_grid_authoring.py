"""Measured practice must print what the question points to before it reaches review."""
from copy import deepcopy

import pytest

from src.lms_agents.tools import lesson_tables, rectangle_grid, template_renderer, unit_author


def order(kind="worksheet"):
    order = {"package_mode": "unit", "output_template_id": kind, "subject": "Math", "grade_level": "4",
             "lesson_collection": {"record": [["Site", "Width in meters", "Length in meters"],
                                              ["Gate", 3, 5], ["Park", 7, 9], ["Oak", 3, 7]]}}
    if kind == "student_slides":
        order.update(output_template_id="worksheet", delivery=kind)
    return order


def task(text, **fields):
    return {"title": "Compare beds", "questions": [
        {"question_number": 1, "question_text": text, "answer": "15 square meters", "points": 1, **fields}]}


def prepare(work, content):
    rectangle_grid.bind(work.get("lesson_collection"), content, order=work)
    return lesson_tables.authoring_issue(work, content)


@pytest.mark.parametrize("kind", ["worksheet", "student_slides", "warm_up", "exit_ticket", "task_cards",
                                   "homework_packet", "study_guide", "quiz_test"])
def test_grid_prints_from_matching_row_in_each_question_slot(kind):
    work = order(kind)
    text = "On Gate’s grid, each tile has 1 m sides. What is its area?"
    content = task(text)
    assert not prepare(work, content)
    visual = content["questions"][0]["visual"]
    assert visual == dict(type="rectangle_grid", name="Gate", unit="m", columns=5, rows=3)
    assert content["questions"][0]["question_text"] == text
    assert "rectangle_grid" in unit_author.instructions(work)
    for teacher in (True, False):
        html = template_renderer.render_template(work["output_template_id"], content, teacher)
        assert "5 columns and 3 rows" in html
        assert ("15 square meters" in html) == teacher


def test_pair_keeps_mention_order_and_does_not_spell_out_the_row_count():
    content = task("Compare the grids for Park and Gate. How many columns does Gate have?")
    assert not prepare(order(), content)
    v = content["questions"][0]["visual"]
    assert v["name"] == "Park" and v["compare"] == "Gate"
    assert "3 rows" not in rectangle_grid.describe(v)
    assert v["columns"] == 9 and v["other_columns"] == 5


@pytest.mark.parametrize("stem", ["Compare the grids.", "Use the grid for Gate or Park.",
                                  "Read the grid for Gate and Park.", "On the grid below, mark its center.",
                                  "Compare the grids for Gate, Park and Oak.", "Use the grid for Unknown."])
def test_ambiguous_prompts_are_returned_for_correction_without_guessing(stem):
    content = task(stem)
    assert "Question 1" in prepare(order(), content)
    assert "visual" not in content["questions"][0]


@pytest.mark.parametrize("stem", ["Draw a grid for Gate on paper.", "Sketch Gate’s grid on graph paper.",
                                  "Gate is 5 m by 3 m. Calculate its area.", "Define the word grid."])
def test_independent_sketch_or_verbal_question_keeps_the_original_task(stem):
    content = task(stem)
    assert not prepare(order(), content)
    assert "visual" not in content["questions"][0]


def test_grid_references_cannot_resolve_to_the_wrong_site_or_a_table():
    for visual in ({"type": "rectangle_grid", "name": "Park"},
                   {"type": "data_table", "headers": ["Site", "Width in meters"], "rows": [["Gate", 3]]}):
        content = task("Use the grid for Gate.", visual=visual)
        assert "Question 1" in prepare(order(), content)
        assert content["questions"][0]["visual"]["type"] == visual["type"]


def test_boundary_marks_only_when_the_intervals_are_explicit():
    content = task("On Gate's grid, count the gaps between neighboring marks along one edge.")
    assert not prepare(order(), content)
    assert content["questions"][0]["visual"]["edge_dots"] is True


def test_no_diagram_on_a_vocabulary_strip():
    content = task("On Gate’s grid, read the labels.", visual={"type": "rectangle_grid", "name": "Gate"})
    assert "Question 1" in prepare(order("vocab_cards"), content)
    assert "rectangle_grid" not in unit_author.instructions(order("vocab_cards"))
    example = task("Perimeter", explanation="Trace the grid for Gate.")
    assert "no printable grid slot" in prepare(order("vocab_cards"), example)


def test_preflight_does_not_revoke_old_archive_access_for_spaced_tiles():
    content = task("Gate grid: □ □ □ □ □")
    assert "typed drawing" in lesson_tables.authoring_issue(order(), content)
    assert not lesson_tables.issue(order(), content)


def test_one_retry_can_repair_every_broken_grid_and_global_scaffold():
    content = task("On Gate's grid, count the columns.")
    content["questions"].extend([
        {"question_number": 2, "question_text": "Read the grid. □ □ □"},
        {"question_number": 3, "question_text": "Use the grid for Unlisted."},
    ])
    issue = prepare(order(), content)
    assert issue.startswith("The ") and "Question 1" not in issue
    assert "Question 2" in issue and "Question 3" in issue
    content["questions"].pop()
    assert prepare(order(), content).startswith("Question 2")
    content["scaffolds"] = {"worked_example": "□ □ □"}
    assert prepare(order(), content).startswith("The ")


@pytest.mark.parametrize("drawing", ["□ □ □", "□\n□\n□", "▢ □ ▢", "■□■", "⬜ ⬜", "┌──┐", "+---+"])
def test_preflight_rejects_brittle_character_grids_including_spaced_cells(drawing):
    for name in ("question_text", "answer", "solution_work"):
        content = task("Calculate the area.")
        content["questions"][0][name] = drawing
        assert "typed drawing" in prepare(order(), content)
    content = task("Calculate the area.")
    content["scaffolds"] = {"worked_examples": [{"problem": drawing}]}
    assert "typed drawing" in prepare(order("study_guide"), content)
    assert not lesson_tables.issue(order("study_guide"), content)  # legacy notes still open


def test_single_box_and_unrelated_subjects_are_left_alone():
    assert not prepare(order(), task("Write the missing number. 3 × □ = 15."))
    for work in ({"package_mode": "unit"}, {"lesson_collection": order()["lesson_collection"]},
                 {"package_mode": "unit", "lesson_collection": {"record": [["Name", "Count"], ["Oak", 4]]}}):
        content = task("Explain the grid. □ □ □")
        saved = deepcopy(content)
        assert not prepare(work, content)
        assert saved == content


def test_study_guide_example_binds_only_where_printed():
    content = task("Find the area.")
    content["scaffolds"] = {"worked_examples": [
        {"problem": "Trace Gate's grid.", "visual": {"type": "rectangle_grid", "name": "Gate", "rows": 99},
         "steps": ["Follow the boundary."]}]}
    assert not prepare(order("study_guide"), content)
    grid = content["scaffolds"]["worked_examples"][0]["visual"]
    assert grid["columns"] == 5 and grid["rows"] == 3
    assert "5 columns and 3 rows" in template_renderer.render_template("study_guide", content)
    grid["rows"] += 1
    assert lesson_tables.authoring_issue(order("study_guide"), content)


def test_office_exports_show_the_bound_comparison_and_no_answer():
    import io
    from docx import Document
    from src.lms_agents.tools import assignment_docx, assignment_pptx, student_slides
    from tests.test_classroom_slide_layout import lesson
    from tests.test_office_descriptions import descriptions

    document, teaching = lesson(), lesson(True)
    content = task("Compare the grids for Gate and Park. Which has less area?", answer="PRIVATE KEY")
    for row, kind in [(document, "worksheet"), (teaching, "slide_deck")]:
        row["content_json"]["questions"] = deepcopy(content["questions"])
        assert not prepare(order(kind), row["content_json"])
    word = Document(io.BytesIO(assignment_docx.build_docx_bytes(document)))
    student_pics = descriptions(student_slides.build_student_slides_bytes(document)[0])
    teaching_pics = descriptions(assignment_pptx.build_editable_pptx_bytes(teaching, "student")[0])
    for group in ([pic._inline.docPr.get("descr", "") for pic in word.inline_shapes], student_pics, teaching_pics):
        text = " ".join(group)
        assert "5 columns and 3 rows" in text and "9 columns and 7 rows" in text
        assert "same scale" in text and "PRIVATE" not in text


def test_both_grids_must_be_present_on_a_comparison():
    content = task("Compare the grids for Gate and Park.", visual={"type": "rectangle_grid", "name": "Gate"})
    assert "Question 1" in prepare(order(), content)


@pytest.mark.parametrize("stem", ["Read the Gate grid.", "Gate grid: count the rows.",
                                  "Draw an arrow on Gate's grid."])
def test_named_grid_requires_the_actual_picture(stem):
    content = task(stem)
    assert not prepare(order(), content)
    assert content["questions"][0]["visual"]["name"] == "Gate"


def test_dangling_reference_is_not_bound_to_an_unrelated_name():
    content = task("Use the grid for Unknown. Compare to Gate.")
    assert "Question 1" in prepare(order(), content)
    assert "visual" not in content["questions"][0]
