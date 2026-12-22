"""Keep a unit review grounded in actual pages, separately authored slides and public card fields."""
from copy import deepcopy

import pytest

from src.lms_agents.crews.assignment_crew import printed_view
from src.lms_agents.tools import practice_clues, sheet_looks, unit_references, unit_review_view
from src.lms_agents.tools.template_renderer import render_template


RECORD = [["Park", "Length in meters", "Width in meters"], ["Elm", 7, 3], ["Oak", 6, 4]]


def order(kind="worksheet", **kwargs):
    return dict(package_mode="unit", output_template_id=kind, subject="Math", grade_level="4",
                lesson_collection={"record": deepcopy(RECORD), "terms": ["width", "length"],
                                   "source": "SECRET SOURCE", "example": "SECRET EXAMPLE"},
                teacher_id="SECRET ID", activity_directions=["Trace the edges.", "https://SECRET.example"], **kwargs)


def task(i=1, stem="Trace the boundary.", **options):
    name, length, width = RECORD[i]
    return dict(question_number=i, question_text=stem, answer="draft",
                visual=dict(type="rectangle_grid", name=name, columns=length, rows=width, unit="m", **options))


def project(wo, content):
    original = deepcopy((wo, content))
    rubric = {"answer_key": [{"question_number": 1, "correct_answer": "reviewed"}]}
    page = printed_view(content, rubric, wo["output_template_id"])
    view = practice_clues.student_view(page, wo, content)
    note = unit_review_view.evidence(wo, content, view)
    assert (wo, content) == original
    assert "SECRET" not in note + str(view)
    assert "reviewed" not in note
    assert view["questions"][0]["key_answer"] == "reviewed"
    return view, note


@pytest.mark.parametrize("kind", ["warm_up", "exit_ticket", "task_cards"])
def test_ignore_unsupported_scaffolds_and_keep_visible_grid_marks(kind):
    view, note = project(order(kind), {"questions": [task(edge_dots=True)],
                                     "scaffolds": {"worked_example": {"problem": "SECRET HINT"},
                                                   "vocabulary_box": ["SECRET"]}})
    assert "boxes_on_the_page" not in view
    assert "endpoints" in view["questions"][0]["printed_visual_description"]
    assert "Trace the edges." in note and "width" in note


def test_printed_schedule_and_per_night_tables_are_distinct_from_approved_nights():
    wo = order("homework_packet", packet_nights=["mon", "thu"])
    content = {"packet_nights": ["mon", "wed"], "questions": [task(), task(2)],
               "scaffolds": {"worked_example": "SECRET", "cer_frame": {"thu": "SECRET"},
                             "vocabulary_box": {"mon": "SECRET"}, "self_check_prompt": {"wed": "SECRET"}}}
    assert unit_references.ensure_table(wo, content)
    page, note = project(wo, content)
    assert "Monday" in note and "Thursday" in note and "Friday" not in note
    assert "boxes_on_the_page" not in page
    schedule = page["printed_homework_schedule"]
    assert [(d["night"], d["questions"]) for d in schedule] == [("Monday", [1]), ("Wednesday", [2])]
    assert [d["printed_table"] for d in schedule] == [[RECORD[0], r] for r in RECORD[1:]]
    content["scaffolds"]["measurement_record"]["repeat_each_night"] = False
    assert all("printed_table" not in d for d in project(wo, content)[0]["printed_homework_schedule"])


def test_sheet_reports_repeated_records_only_when_requested_and_matching_the_published_geometry():
    wo = order()
    content = {"questions": [task(unmarked=True), task(2, "Use Oak’s row.")]}
    assert "reference_table_on_page" not in project(wo, content)[0]
    assert unit_references.ensure_table(wo, content)
    page, _ = project(wo, content)
    assert "unmarked" in page["questions"][0]["printed_visual_description"]
    assert page["reference_table_on_page"]["repeat_with_questions"] == [1, 2]
    html = render_template("worksheet", content, meta=sheet_looks.meta_from(wo))
    assert html.count('class="measured-pair"') == 2
    content["reference_visual"]["rows"][0][1] = 1
    assert "reference_table_on_page" not in project(wo, content)[0]


def test_exit_record_and_blank_comparison_columns_follow_the_actual_template():
    wo = order("exit_ticket")
    prefix = "\n".join(f"{name}: {x}, {y}" for name, x, y in RECORD) + "\n\n"
    prompt = "Complete the comparison chart."
    content = {"questions": [task(1, prefix + prompt)],
               "scaffolds": {"graphic_organizer": {"columns": ["Park", "Perimeter in meters", "Area in square meters"],
                                                   "rows": [["Elm", "", ""], ["Oak", "", ""]]}}}
    view, _ = project(wo, content)
    assert "ticket-comparison" in render_template("exit_ticket", content, meta=sheet_looks.meta_from(wo))
    assert view["questions"][0]["question_text"] == prompt
    assert view["reference_table_on_page"]["rows"] == [[*r, "", ""] for r in RECORD[1:]]
    content["scaffolds"]["graphic_organizer"]["rows"][0][1] = "SECRET"
    page, _ = project(wo, content)
    assert "reference_table_on_page" not in page and page["questions"][0]["question_text"].startswith(prefix)
    content = {"questions": [task(1, "Use Elm’s row to show the perimeter.")]}
    assert project(wo, content)[0]["reference_table_on_page"]["rows"] == RECORD[1:]


def test_card_definition_and_example_are_printed_independently_of_grading_data():
    card = dict(task(), question_text="length", answer="Distance along a side.", explanation="A strip is 5 meters long.",
                scoring_notes="SECRET", solution_work="SECRET")
    wo = order("vocab_cards")
    content = {"questions": [card], "scaffolds": {"worked_example": "SECRET"}}
    page, _ = project(wo, content)
    q = page["questions"][0]
    assert q["printed_card"] == {"definition": card["answer"], "example": card["explanation"]}
    assert "visual" not in q and "printed_visual_description" not in q
    assert card["explanation"] in render_template("vocab_cards", content)


def test_slide_uses_the_public_intro_only_when_it_is_actually_planned_and_visible(monkeypatch):
    from src.lms_agents.tools import lesson_photos
    monkeypatch.setattr(lesson_photos, "art", lambda *_: pytest.fail("Do not load images to verify slide claims"))
    wo = order(delivery="student_slides")
    content = {"questions": [task()], "scaffolds": {"worked_example": "SECRET"}}
    page, note = project(wo, content)
    assert "introductory_record_slide" not in page and "planned_intro_record" in note
    content["student_slide_lesson"] = {
        "slides": [{"kind": "hook", "title": "SECRET", "pictures": ["SECRET image prompt"]},
                   {"kind": "idea", "title": "Sides", "lines": ["Trace every side."]}],
        "examples": {"1": ["Measure the long side.", "Count the intervals."], "2": ["SECRET other question"]}}
    page, _ = project(wo, content)
    assert page["introductory_record_slide"]["record"] == RECORD
    assert len(page["student_tutorial"]) == 1 and page["student_tutorial"][0]["title"] == "Sides"
    assert page["questions"][0]["worked_example_before_question"][1] == "Count the intervals."
    page, note = project(dict(wo, student_support="questions_only"), content)
    assert "introductory_record_slide" not in page and "planned_intro_record" not in note
    assert "worked_example_before_question" not in page["questions"][0]


def test_student_slide_projection_uses_actual_two_panel_labels_and_shared_scale():
    wo = order(delivery="student_slides")
    wo["lesson_collection"]["caption"] = "Use the same unit on both parks."
    content = {"questions": [task()], "student_slide_lesson": {"slides": [
        {"kind": "compare", "title": "Which two sides match?", "pictures": ["SECRET paint request"],
         "lines": ["Elm is on the right. Oak is on the left. Compare the two grids."]}]}}
    page, note = project(wo, content)
    intro = page["introductory_record_slide"]
    assert intro["record"] == RECORD and intro["title"] == "Read one row"
    assert intro["caption"] == wo["lesson_collection"]["caption"]
    grid, = page["student_tutorial"]
    assert grid["layout"] == "grids" and grid["same_scale"]
    assert grid["panel_text"][1:3] == ["Oak 6 m by 4 m", "Elm 7 m by 3 m"]
    assert "Each square covers 1 m². Each side of a square measures 1 m." in grid["panel_text"]
    assert "slide renderer before export" in note and "typed task depends" in note
    assert "Do not assume those resources exist" in note


def test_untimed_quiz_distinguishes_the_schedule_from_a_printed_limit_and_removes_private_fields():
    wo = order("quiz_test", assessment_plan={"minutes": 19, "notes": "SECRET"})
    content = {"questions": [task()], "timed": False, "scheduled_work_minutes": 19,
               "scaffolds": {"worked_example": {"problem": "Read one header.", "teacher_only": True},
                             "vocabulary_box": [{"term": "row", "example": "SECRET"}],
                             "cer_frame": {"claim_starter": "I see", "exemplar": "SECRET"}}}
    page, note = project(wo, content)
    assert "19" in note and "untimed" in note and "duration_on_page" not in page
    assert page["boxes_on_the_page"] == {"vocabulary_box": [{"term": "row"}], "cer_frame": {"claim_starter": "I see"}}
    content["minutes"] = 8
    assert project(wo, content)[0]["duration_on_page"] == "8 minutes"


def test_study_example_and_self_check_survive_without_revealing_unsupported_properties():
    content = {"questions": [task()], "scaffolds": {
        "worked_examples": [{"problem": "Find the width.", "visual": task(2)["visual"], "notes": "SECRET"}],
        "graphic_organizer": {"steps": ["Find the row."], "rows": [["SECRET"]]}, "self_check_prompt": "Check units."}}
    page, _ = project(order("study_guide"), content)
    boxes = page["boxes_on_the_page"]
    assert "Oak" in boxes["worked_examples"][0]["printed_visual_description"]
    assert boxes["graphic_organizer"] == {"steps": ["Find the row."]}
    assert boxes["self_check_prompt"] == "Check units."


def test_packet_printed_topics_final_support_and_title_limit_match_the_cover():
    wo = order("homework_packet", packet_nights=["mon", "thu"])
    wo["lesson_collection"]["caption"] = "Every edge interval represents one meter."
    content = {"title": "Measure the parks", "packet_nights": ["mon", "thu"],
               "questions": [dict(task(), section="Monday - Length & width"), task(2)],
               "scaffolds": {"self_check_prompt": "Did I write the units?"}}
    assert unit_references.ensure_table(wo, content)
    page, note = project(wo, content)
    assert "maximum of six words" in note and "Friday" not in note
    assert "Every edge interval" in note and "Every edge interval" not in str(page)
    mon, thu = page["printed_homework_schedule"]
    assert mon["printed_topic"] == "Length & width" and "closing_boxes" not in mon
    assert thu["night"] == "Thursday" and thu["closing_boxes"] == ["self_check_prompt"]
    html = render_template("homework_packet", content, meta=sheet_looks.meta_from(wo))
    assert "Length &amp; width" in html and html.count("Did I write the units?") == 1
    assert html.index("Thursday") < html.index("Did I write the units?")
    assert "Every edge interval" not in html


def test_oral_warm_up_prompt_is_unscored_teacher_evidence_only():
    wo = order("warm_up")
    cue = "Ask what would measure the surface. Compare A & B <carefully>."
    content = {"questions": [task()], "scaffolds": {"teacher_prompt": cue}}
    original = deepcopy(content)
    page, note = project(wo, content)
    assert cue in note and "unscored oral" in note and cue not in str(page)
    teacher = render_template("warm_up", content, answer_key=True, meta=sheet_looks.meta_from(wo))
    assert teacher.count("Ask aloud · unscored") == 1 and "A &amp; B &lt;carefully&gt;" in teacher
    assert "Ask what" not in render_template("warm_up", content, meta=sheet_looks.meta_from(wo))
    assert "Ask what" not in render_template("exit_ticket", content, answer_key=True)
    assert content == original


@pytest.mark.parametrize("cue", [None, {"question": "SECRET"}, "https://SECRET.example", "SECRET " * 40])
def test_unsafe_or_partial_oral_prompt_is_neither_shown_nor_sent(cue):
    content = {"questions": [task()], "scaffolds": {"teacher_prompt": cue}}
    _, note = project(order("warm_up"), content)
    assert "teacher_prompt" not in note
    assert "Ask aloud" not in render_template("warm_up", content, answer_key=True)


def test_quiz_only_reports_an_actual_visible_self_check():
    wo = order("quiz_test")
    content = {"questions": [task()], "scaffolds": {"self_check_prompt": "Check your calculations."}}
    page, _ = project(wo, content)
    assert page["boxes_on_the_page"]["self_check_prompt"] in render_template("quiz_test", content)
    content["scaffolds"].pop("self_check_prompt")
    page, note = project(wo, content)
    assert "self_check_prompt" not in str(page) + note
    assert "Check your calculations." not in render_template("quiz_test", content)
