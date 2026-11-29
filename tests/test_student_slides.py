"""A sheet as student slides for Chromebooks, and once a lesson in Next Week (Phase 85)."""
import io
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
    assert "In which quadrant is the point (-4, 2)?" in slides[2] and "Type your answer here." in slides[2]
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
    assert "In which quadrant is the point (-4, 2)?" in html and html.count("Type your answer here.") == 2
    assert "Question 2" in html and "turn it in" in html and "5 / 5" in html
    assert "Quadrant II" not in html and "8 units" not in html


def test_a_deck_or_a_fixed_copy_has_no_student_slides():
    import pytest
    with pytest.raises(StudentSlidesUnavailable):
        build_student_slides_bytes(_row(content_json={"title": "Fixed", "questions": []}), pictures=False)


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
