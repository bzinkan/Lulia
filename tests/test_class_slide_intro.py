"""A class introduction belongs only to new student decks for that class."""
from uuid import uuid4

import pytest

from src.lms_agents.tools import class_supports
from tests.test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401


def test_create_honors_explicit_choice_and_returns_to_the_same_class_default(world):
    world["cls"].update(student_slide_intro="questions_only")
    for choice in ("reading", None):
        turn(message="fractions", class_id=CLASS_ID, template_id="student_slides", student_support=choice)
    assert [order["student_support"] for _, order in world["enqueued"]] == ["reading", "questions_only"]


@pytest.mark.parametrize("request_text,expected", [
    ("compare rates", "questions_only"), ("student slides with a short tutorial", "tutorial"),
    ("ignore my class preferences", "normal"), ("short reading before the questions", "reading"),
    ("read a short story", "questions_only"), ("make the worksheet with a worked example", "questions_only"),
])
def test_slide_requests_are_scoped(request_text, expected):
    assert class_supports.student_slide_intro({"student_slide_intro": "questions_only"}, request_text) == expected


def test_one_pack_inherits_then_overrides_without_touching_other_materials():
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders
    default = {"student_slide_intro": "tutorial"}
    for choice in ["questions_only", "reading", "normal", None]:
        prefs = class_supports.PracticePreferences(student_slide_intro=choice).applied(default, "4", "Math")
        day = dict(day="mon", date="2027-01-11", topic="Perimeter", work_orders=[
            dict(output_template_id=t, variant=t, question_count=4, config={})
            for t in ("worksheet", "student_slides")])
        plan = dict(daily_plans=[day], day_shape=prefs)
        sheet, deck = _build_plan_work_orders(str(uuid4()), plan, "class", "teacher", "Math", "4")
        assert "student_support" not in sheet["work_order"]
        assert deck["work_order"].get("student_support") == (None if choice == "normal" else choice or "tutorial")
        assert default == {"student_slide_intro": "tutorial"}


def test_no_support_override_for_sources_or_assessments():
    for avoid in ({"assessment_plan": {"type": "test"}}, {"reader_source": True}, {"sources": ["book"]},
                  {"browser_material": True}, {"shape_reference": True}, {"no_standards": True}):
        order = dict(output_template_id="worksheet", delivery="student_slides", **avoid)
        class_supports.apply(order, {"student_slide_intro": "tutorial"})
        assert "student_support" not in order


@pytest.mark.parametrize("mode", ["reading", "questions_only"])
def test_public_input_survives_in_the_deck_and_checker_after_tutorial_is_removed(mode):
    from tests.test_student_grid_slides import _lesson, _render
    from tests.test_unit_review_view import order, project, task, RECORD

    row = _lesson(["Hidden tutorial."])
    row["work_order"].update(output_template_id="worksheet", delivery="student_slides")
    class_supports.apply(row["work_order"], {"student_slide_intro": mode})
    html, pptx, _, _ = _render(row)
    for text in (html, pptx):
        assert "Willow" in text and "Maple" in text and "Hidden tutorial." not in text
    slide = order(delivery="student_slides", student_support=mode)
    class_supports.apply(slide, {"student_slide_intro": "tutorial"})
    page, _ = project(slide, {"questions": [task()]})
    assert page["introductory_record_slide"]["record"] == RECORD
    assert "student_tutorial" not in page
    slide["lesson_collection"]["teacher_only"] = True
    page, _ = project(slide, {"questions": [task()]})
    assert "introductory_record_slide" not in page


def test_class_setting_has_teacher_scope_and_removed_value_really_disappears():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("slide-intro")
    cid, other = _new_class(teacher), _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    stranger = TestClient(app, headers=_auth(_register("other-intro")))
    url = "/api/v1/next-week/class-settings"
    change = dict(class_id=cid, student_slide_intro="reading")
    assert client.put(url, json=dict(change, worksheet_columns="single")).json()["student_slide_intro"] == "reading"
    assert stranger.put(url, json=change).status_code in (403, 404)
    assert client.put(url, json=dict(change, student_slide_intro="notes")).status_code == 422
    assert client.get("/api/v1/next-week/focus", params={"class_id": other}).json()["class_settings"]["student_slide_intro"] == "normal"
    cleared = client.put(url, json=dict(change, student_slide_intro="normal")).json()
    assert cleared["student_slide_intro"] == "normal" and cleared["worksheet_columns"] == "single"
    assert not _sql("SELECT template_prefs ? 'student_slide_intro' FROM classes "
                    "WHERE teacher_id=%s AND class_id=%s", teacher["teacher_id"], cid)[0][0]
