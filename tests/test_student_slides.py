"""A sheet as student slides for Chromebooks, and once a lesson in Next Week (Phase 85)."""
import io
import json
import uuid

from src.lms_agents.tools import day_shape
from src.lms_agents.tools.student_slides import StudentSlidesUnavailable, build_student_slides_bytes

CONTENT = {
    "title": "Graphing in four quadrants",
    "instructions": "Answer each question. Type in the box.",
    "passage": {"title": "Mapping the park", "text": "The park map uses a grid.\n\nThe fountain is at (2, -3).",
                "source": "Lulia"},
    "questions": [
        {"question_number": 1, "question_text": "In which quadrant is the point (-4, 2)?", "answer": "Quadrant II"},
        {"question_number": 2, "question_text": "What is the distance from (2, -3) to (2, 5)?", "answer": "8 units"},
    ],
}


def _row(**extra):
    return {"assignment_id": str(uuid.uuid4()), "title": "Graphing in four quadrants", "output_template_id": "worksheet",
            "version": 1, "status": "complete", "content_json": CONTENT,
            "work_order": {"grade_level": "6", "subject": "Mathematics"},
            "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "Quadrant II"},
                                          {"question_number": 2, "correct_answer": "8 units"}]}, **extra}


def _texts(data: bytes) -> list[str]:
    from pptx import Presentation
    deck = Presentation(io.BytesIO(data))
    return [" | ".join(shape.text_frame.text for shape in slide.shapes if shape.has_text_frame) for slide in deck.slides]


def test_a_sheet_becomes_slides_students_type_into_with_no_answers():
    data, count = build_student_slides_bytes(_row(), pictures=False)
    slides = _texts(data)
    assert count == len(slides) == 5                  # cover, the reading, two questions, done
    assert "Type your name." in slides[0] and "Answer each question." in slides[0]
    assert "Mapping the park" in slides[1] and "1. The park map uses a grid." in slides[1]
    assert "In which quadrant is the point (-4, 2)?" in slides[2] and "Show your work" in slides[2]
    assert "Question 2" in slides[3]
    assert "turn it in" in slides[4]
    everything = " ".join(slides)
    assert "Quadrant II" not in everything and "8 units" not in everything


def test_the_slides_preview_shows_the_same_slides_with_no_answers():
    """Phase 105: Open on a slides card shows the slides, not the sheet."""
    from src.lms_agents.tools.student_slides import student_slides_html
    html, count = student_slides_html(_row())
    assert count == 5 and html.count('class="ss-slide"') == 5          # cover, the reading, two questions, done
    assert "Type your name." in html and "Answer each question." in html
    assert "Mapping the park" in html and "1. The park map uses a grid." in html
    assert "In which quadrant is the point (-4, 2)?" in html and html.count('data-field="math-answer"') == 2
    assert "Question 2" in html and "turn it in" in html and "5 / 5" in html
    assert "Quadrant II" not in html and "8 units" not in html


def test_a_deck_or_a_fixed_copy_has_no_student_slides():
    import pytest
    with pytest.raises(StudentSlidesUnavailable):
        build_student_slides_bytes(_row(content_json={"title": "Fixed", "questions": []}), pictures=False)


def test_math_tutorial_and_parallel_examples_precede_their_questions_in_both_formats():
    from src.lms_agents.tools.slide_answers import template_questions
    from src.lms_agents.tools.student_slides import drive_variant, slides_key, student_slides_html

    content = {**CONTENT, "student_slide_lesson": {
        "tutorial": ["Use the signs of the coordinates to find the quadrant."],
        "examples": {"1": ["Try (3, 4). Both values are positive, so it is in Quadrant I."],
                     "2": ["From (1, 0) to (1, 5), count 5 spaces up."]},
    }}
    row = _row(content_json=content)
    raw, count = build_student_slides_bytes(row, pictures=False)
    slides = _texts(raw)
    expected = ["Lesson tutorial", "Worked example", "Question 1", "Worked example", "Question 2"]
    assert count == 8
    assert all(label in slide for label, slide in zip(expected, slides[2:7], strict=True))
    html, preview_count = student_slides_html(row)
    assert preview_count == count
    assert html.index("Lesson tutorial") < html.index("Try (3, 4)") < html.index("Question 1")
    assert html.index("Question 1") < html.index("count 5 spaces up") < html.index("Question 2")
    assert "Quadrant II" not in html and "Quadrant II" not in " ".join(slides)
    assert [question.number for question in template_questions(raw, [1, 2])] == [1, 2]
    legacy = {**row, "content_json": CONTENT}
    assert drive_variant(row) != drive_variant(legacy) and len(drive_variant(row)) <= 16
    assert slides_key("sheet", row) != slides_key("sheet", legacy)


def test_non_math_shows_reading_then_tutorial_then_questions_in_both_formats():
    from src.lms_agents.tools.student_slides import student_slides_html

    content = {**CONTENT, "passage": None, "student_slide_lesson": {
        "reading": {"title": "Water moves downhill", "paragraphs": ["Water carries some loose soil as it moves."]},
        "tutorial": ["Look for the cause and its effect."],
        "examples": {"1": ["This example should not appear in science."]},
    }}
    row = _row(content_json=content, work_order={"grade_level": "5", "subject": "Science"})
    raw, count = build_student_slides_bytes(row, pictures=False)
    slides = _texts(raw)
    assert count == 6 and "Water moves downhill" in slides[1] and "Lesson tutorial" in slides[2]
    assert "Question 1" in slides[3] and "Question 2" in slides[4]
    html, preview_count = student_slides_html(row)
    assert preview_count == count and html.index("Water moves downhill") < html.index("Lesson tutorial") < html.index("Question 1")
    assert "This example should not appear" not in html and "This example should not appear" not in " ".join(slides)


def test_the_lesson_writer_retries_a_copied_problem_and_never_sends_the_answer_key(monkeypatch):
    from contextlib import nullcontext

    from src.lms_agents.crews import assignment_crew
    from src.lms_agents.tools import google_integration_sync, roster_privacy, student_slide_lesson

    example = ["Which quadrant contains (3, 4)?", "Both coordinates are positive, so it is in Quadrant I."]
    name = 'Ari "J" Lee'
    questions = [{"question_number": 1, "question_text": f"{name} marks (-4, 2). What quadrant is it in?",
                  "answer": "Quadrant II"}]
    responses = iter([
        {"tutorial": ["Look at the signs."], "examples": {"1": ["Which quadrant contains (-4, 2)?", "Quadrant II."]}},
        {"tutorial": ["Look at the signs."], "examples": {"1": example}},
    ])
    seen = []

    def call(_client, _model, system, user, **kwargs):
        seen.append((system, user))
        return json.dumps(next(responses))

    roster = roster_privacy.Roster([{"class_id": "class", "class_number": 1, "display_name": name}])
    monkeypatch.setattr(google_integration_sync, "transaction", lambda: nullcontext(None))
    monkeypatch.setattr(roster_privacy, "load_roster", lambda *_: roster)
    monkeypatch.setattr(assignment_crew, "_call_claude", call)
    lesson = student_slide_lesson.write({"teacher_id": "teacher", "subject": "Mathematics", "grade_level": 6},
                                      {"questions": questions}, client=object())
    assert lesson == {"tutorial": ["Look at the signs."], "examples": {"1": example}}
    assert len(seen) == 2
    assert all("Quadrant II" not in user and 'a student marks' in user and 'Ari' not in user for _, user in seen)


def test_selected_support_in_student_preview_export_and_classroom_grading(monkeypatch):
    from src.lms_agents.crews import assignment_crew
    from src.lms_agents.tools import slide_answers, student_slide_lesson, student_slides

    order = {"teacher_id": "teacher", "subject": "Mathematics", "grade_level": "6"}
    reading = {"title": "Coordinates", "paragraphs": ["Maps locate places with pairs of numbers."]}
    tutorial = ["Use the axis labels to locate a point."]
    examples = {"1": ["Look at (1, 2).", "Both coordinates are positive."],
                "2": ["Look at (5, 7).", "Seven is the vertical coordinate."]}
    replies = []
    monkeypatch.setattr(student_slide_lesson, "_hide_source", lambda _, value: value)

    def reply(_client, _model, system, user, **_kwargs):
        assert "Quadrant II" not in user
        replies.append(system)
        return json.dumps({"reading": reading, "tutorial": tutorial, "examples": examples})

    monkeypatch.setattr(assignment_crew, "_call_claude", reply)
    for mode in ("questions_only", "tutorial", "reading"):
        work_order = {**order, "student_support": mode}
        lesson = student_slide_lesson.write(work_order, CONTENT, client=object())
        row = _row(work_order=work_order, content_json={**CONTENT, student_slide_lesson.FIELD: lesson})
        data, count = build_student_slides_bytes(row, pictures=False)
        texts = {}
        html, preview_count = student_slides.student_slides_html(row, texts=texts)
        assert count == preview_count
        assert [q.number for q in slide_answers.template_questions(data, [1, 2])] == [1, 2]
        for output in (html, " ".join(_texts(data))):
            assert "Mapping the park" in output and "Question 1" in output and "Question 2" in output
            assert "Quadrant II" not in output
            assert (tutorial[0] in output) == (mode == "tutorial")
            assert "Worked example" not in output and "Show your work" not in output
            assert output.count(reading["paragraphs"][0]) == int(mode == "reading")
        if mode == "reading":
            assert texts["lesson:reading:title"] == reading["title"]
            assert texts["lesson:reading:0"] == reading["paragraphs"][0]
            assert html.index(reading["paragraphs"][0]) < html.index("Mapping the park") < html.index("Question 1")
    assert len(replies) == 2


def test_a_false_equation_in_a_worked_example_is_rejected():
    from src.lms_agents.tools.student_slide_lesson import _lesson

    raw = {"tutorial": ["Combine the two groups."], "examples": {"1": ["Combine 3 and 4.", "3 + 4 = 9"]}}
    assert _lesson(raw, {"1": "What is 5 + 6?"}, math=True, need_reading=False) == {}
    raw["examples"]["1"] = ["3+4", "3 + 4 = 7"]
    assert _lesson(raw, {"1": "What is the sum of 3 and 4?"}, math=True, need_reading=False) == {}


def test_distinct_linear_systems_can_share_their_first_coefficient():
    from src.lms_agents.tools.student_slide_lesson import _lesson

    prompt = {"1": "Solve 2x + y = 5 and x - y = 1."}
    example = ["Solve 2x + y = 7 and x - y = 2.", "Add the equations, then substitute."]
    raw = {"tutorial": ["Add the equations to eliminate a variable."], "examples": {"1": example}}
    assert _lesson(raw, prompt, math=True, need_reading=False) == raw
    raw["examples"]["1"][0] = "Try this system: x - y = 1 and 2x + y = 5."
    assert _lesson(raw, prompt, math=True, need_reading=False) == {}


def test_decimals_without_a_standard_still_get_math_slides():
    from src.lms_agents.tools.slide_practice import uses_math_work

    assert uses_math_work({"title": "Adding and subtracting decimals"},
                          {"subject": "General", "no_standards": True})


def test_the_science_lesson_writer_only_adds_a_reading_when_one_is_missing(monkeypatch):
    from src.lms_agents.crews import assignment_crew
    from src.lms_agents.tools import student_slide_lesson

    order = {"teacher_id": "teacher", "subject": "Science", "grade_level": 5}
    content = {"questions": [{"question_number": 1, "question_text": "What happens when rain hits loose soil?"}]}
    reading = {"title": "Moving soil", "paragraphs": ["Rain can carry loose soil downhill."]}
    lesson = {"reading": reading, "tutorial": ["Find what caused the soil to move."]}
    monkeypatch.setattr(student_slide_lesson, "_hide_source", lambda _teacher, source: source)
    monkeypatch.setattr(assignment_crew, "_call_claude", lambda *args, **kwargs: json.dumps(lesson))
    assert student_slide_lesson.write(order, content, client=object()) == lesson
    assert student_slide_lesson.write(order, {**content, "passage": {"title": "My reading", "text": "Keep this."}},
                                      client=object()) == {"tutorial": lesson["tutorial"]}


def test_a_lesson_is_kept_on_an_instruction_edit_and_refreshed_for_different_questions(monkeypatch):
    from src.lms_agents.tools import student_slide_lesson as lesson

    work_order = {"delivery": "student_slides"}
    saved = {"tutorial": ["Look at the signs."]}
    original = {**CONTENT, lesson.FIELD: saved}
    calls = []

    def write(_work_order, content, *, client):
        calls.append(content["questions"])
        return {"tutorial": ["Count the spaces."]}

    monkeypatch.setattr(lesson, "write", write)
    revised = {**CONTENT, "instructions": "Read before you type."}
    lesson.refresh(original, revised, work_order)
    assert revised[lesson.FIELD] == saved and calls == []
    revised["questions"] = [CONTENT["questions"][1]]
    lesson.refresh(original, revised, work_order)
    assert revised[lesson.FIELD] == {"tutorial": ["Count the spaces."]} and calls == [revised["questions"]]


def test_student_slides_come_once_a_lesson_beside_the_worksheet():
    week = [
        {"day": "mon", "standards": ["6.NS.8"], "pacing_lesson": {"lesson_id": "L1", "kind": "lesson"}, "work_orders": []},
        {"day": "tue", "standards": ["6.NS.8"], "pacing_lesson": {"lesson_id": "L1", "kind": "lesson"}, "work_orders": []},
        {"day": "wed", "standards": [], "pacing_lesson": {"lesson_id": "T", "kind": "assessment"}, "work_orders": []},
    ]
    settled = day_shape.settle_materials(week, ["worksheet", "quiz_test", "student_slides"])
    assert [[o["output_template_id"] for o in d["work_orders"]] for d in settled] == [
        ["worksheet", "student_slides", "exit_ticket"], ["exit_ticket"], ["quiz_test"]]
    assert settled[0]["work_orders"][1]["question_count"] == 8


def test_the_week_builds_student_slides_as_a_sheet_of_their_own():
    from src.lms_agents.crews import planning_crew
    day = {"day": "mon", "date": "2026-11-30", "topic": "Coordinate planes", "title": "Coordinate planes",
           "work_orders": [{"output_template_id": "student_slides", "question_count": 8, "standards_ids": []}]}
    built = planning_crew._build_plan_work_orders(str(uuid.uuid4()), {"daily_plans": [day]}, str(uuid.uuid4()),
                                                  str(uuid.uuid4()), "Mathematics", "6")
    order = built[0]["work_order"]
    assert built[0]["template"] == "student_slides" and order["output_template_id"] == "worksheet"
    assert order["delivery"] == "student_slides"
    assert order["topic"].startswith("Coordinate planes (a Chromebook slides activity")


def test_the_teacher_downloads_student_slides_for_their_own_sheet():
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("student-slides"), _register("student-slides-other")
    class_id = _new_class(teacher)
    sheet_id = str(uuid.uuid4())
    _sql("""INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, status,
                                     content_json, work_order)
            VALUES (%s, %s, %s, 'Graphing in four quadrants', 'worksheet', 'html', 'complete', %s, %s)""",
         sheet_id, teacher["teacher_id"], class_id, Json(CONTENT), Json({"grade_level": "6", "subject": "Mathematics"}))
    made = TestClient(app, headers=_auth(teacher)).get(f"/api/v1/assignments/{sheet_id}/student-slides",
                                                       params={"download": 1})
    assert made.status_code == 200, made.text
    assert made.json()["pptx_url"]
    assert TestClient(app, headers=_auth(other)).get(
        f"/api/v1/assignments/{sheet_id}/student-slides").status_code == 403


def test_projection_preserves_the_reading_and_response_area_in_preview_and_powerpoint():
    import re
    from pptx import Presentation
    from src.lms_agents.tools import student_slides as ss, subject_themes

    paragraph = "Two shallow puddles sat near the swings. How could we test what makes them dry?"
    content = {**CONTENT, "passage": None, "student_slide_lesson": {
        "reading": {"title": "After the rain", "paragraphs": [paragraph, "Measure at noon."]},
    }}
    order = {"grade_level": "5", "subject": "Science", "student_support": "reading",
             "student_slide_space": "large"}
    row = _row(content_json=content, work_order=order)
    with subject_themes.wearing(subject_themes.THEMES["atlas"]):
        raw, count = ss.build_student_slides_bytes(row, pictures=False)
        html, preview_count = ss.student_slides_html(row)
        assert count == preview_count == 5
        slides = Presentation(io.BytesIO(raw)).slides
        runs = {r.text: r for slide in slides for shape in slide.shapes if shape.has_text_frame
                for p in shape.text_frame.paragraphs for r in p.runs}
        assert runs["After the rain"].font.size.pt == 28
        assert runs["1. " + paragraph].font.size.pt == 24
        for label in ("Read", "Question 1"):
            assert runs[label].font.size.pt == 18
            assert str(runs[label].font.color.rgb) == "122742"
            assert f'color:#122742">{label}</p>' in html
        assert f'font-size:{ss._cqw(24)};' in html
        boxes = [s.height.inches for p in slides for s in p.shapes
                 if s.has_text_frame and s.text == "Type your answer here."]
        assert boxes == [4.4, 4.4]
    variant = ss.drive_variant(row)
    assert variant.startswith("chromebook-b") and len(variant) == 16
    for name in (variant, "chromebook-s611", "chromebook-p1802"):
        assert re.fullmatch(ss.DRIVE_VARIANTS, name)
        assert re.fullmatch(ss.DRIVE_VARIANTS, name.replace("chromebook", "classroom"))
    assert ".read2" in ss.slides_key("assignment", row)
    without = _row(content_json=content, work_order=dict(order, student_support="questions_only"))
    assert ss.drive_variant(without) != variant and ".read2" not in ss.slides_key("assignment", without)


def test_dense_reading_keeps_original_pagination_and_small_headings():
    from src.lms_agents.tools import student_slides as ss

    page = {"heading": "Reading", "credit": "Source", "breaks_before": [5],
            "paragraphs": [(i, "W" * 58) for i in range(1, 9)]}
    lines = ss._reading_text(page)
    assert [size for _, size, _, _ in lines] == [23, 14, 17, 17, 17, 17, 8, 17, 17, 17, 17]
    assert lines[-1][0] == "8. " + "W" * 58
    dense = dict(page, credit="", breaks_before=[])
    assert ss._reading_text(dense)[-1][1] == 17
    credit_only = dict(page, paragraphs=[], breaks_before=[], credit="Archive\\nCredit")
    assert [item[1] for item in ss._reading_text(credit_only)] == [23, 14]
    for theme in ss.subject_themes.THEMES.values():
        with ss.subject_themes.wearing(theme):
            _, _, _, colour = ss._band_text("Read", ss.CORAL)
            rgb = bytes.fromhex(ss.subject_themes.hue(colour))
            def linear(v):
                v = v / 255
                return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
            luminance = sum(linear(c) * w for c, w in zip(rgb, (.2126, .7152, .0722)))
            assert 1.05 / (luminance + .05) >= 4.5
            assert ss._band_text("Look closely", ss.ACCENT_SOFT)[3] == ss.ACCENT_SOFT
