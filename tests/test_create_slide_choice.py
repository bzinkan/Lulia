"""Create must honor one-time slide preferences without changing the class or task."""
import pytest

from src.lms_agents.tools.class_supports import PracticePreferences
from tests.test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401


def test_one_deck_overrides_both_defaults_then_returns_to_same_class(world):
    world["cls"].update(student_slide_intro="questions_only", student_slide_space="large")
    original = dict(world["cls"])
    once = PracticePreferences(student_slide_intro="reading", student_slide_space="normal",
                               question_count=24, worksheet_columns="single", answer_space="lines")
    result = turn(message="fractions", class_id=CLASS_ID, template_id="student_slides",
                  practice_preferences=once)
    thread = result["thread_id"]
    assert "practice_preferences" not in world["threads"][thread]["context"]
    turn(thread_id=thread, action="make", template_id="student_slides")
    (_, first), (_, second) = world["enqueued"]
    assert first["student_support"] == "reading" and first["retain_slide_record"] is True
    assert "student_slide_space" not in first
    assert "worksheet_columns" not in first and "answer_space" not in first
    assert first["question_count"] == second["question_count"] != 24
    assert second["student_support"] == "questions_only" and second["student_slide_space"] == "large"
    assert world["cls"] == original and not world["classes_saved"]


@pytest.mark.parametrize("message,override,explicit,expected", [
    ("fractions", "normal", None, None),
    ("fractions", "questions_only", None, "questions_only"),
    ("fractions", "reading", "questions_only", "questions_only"),
    ("fractions, reading before the questions", "questions_only", None, "reading"),
    ("fractions, no introduction", "reading", None, "questions_only"),
    ("fractions, automatic slide intro", "reading", None, None),
])
def test_one_time_intro_is_below_explicit_instructions(world, message, override, explicit, expected):
    world["cls"].update(student_slide_intro="tutorial")
    turn(message=message, class_id=CLASS_ID, template_id="student_slides", student_support=explicit,
         practice_preferences=PracticePreferences(student_slide_intro=override))
    (_, order), = world["enqueued"]
    assert order["delivery"] == "student_slides"
    assert order.get("student_support") == expected
    assert "student_slide_intro" not in order
    assert bool(order.get("retain_slide_record")) == (expected in {"questions_only", "reading"})


@pytest.mark.parametrize("reply,expected", [
    ({"action": "make", "template_id": "student_slides"}, "reading"),
    ({"message": "the ones students fill in"}, "reading"),
    ({"message": "students, questions only"}, "questions_only"),
])
def test_slide_kind_clarification_preserves_latest_intro_instruction(world, reply, expected):
    world["cls"].update(student_slide_intro="questions_only")
    world["intent"] = [{"action": "find", "topic": "fractions", "template_id": None}]
    out = turn(message="make google slides on fractions, start slides with a short reading",
               class_id=CLASS_ID, practice_preferences=PracticePreferences(student_slide_intro="tutorial"))
    assert out["message"]["kind"] == "clarify"
    turn(thread_id=out["thread_id"], **reply)
    (_, order), = world["enqueued"]
    assert order["student_support"] == expected


def test_quiz_in_slides_remains_an_assessment_without_slide_preferences(world):
    turn(message="quiz in google slides on fractions", class_id=CLASS_ID,
         practice_preferences=PracticePreferences(student_slide_intro="reading", student_slide_space="large"))
    (_, order), = world["enqueued"]
    assert order["output_template_id"] == "quiz_test" and order["delivery"] == "student_slides"
    assert not {"student_support", "student_slide_space", "retain_slide_record"} & order.keys()


@pytest.mark.parametrize("template,plain", [
    ("worksheet", False), ("slide_deck", False), ("student_slides", True),
])
def test_one_time_intro_is_scoped_to_class_student_decks(world, template, plain):
    turn(message="fractions", class_id=CLASS_ID, template_id=template, no_standards=plain,
         practice_preferences=PracticePreferences(student_slide_intro="reading", student_slide_space="large"))
    (_, order), = world["enqueued"]
    assert not {"student_support", "student_slide_space", "retain_slide_record"} & order.keys()
