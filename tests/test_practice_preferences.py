"""One-off worksheet and pack preferences never mutate the class or bypass an explicit request."""
import pytest

from src.lms_agents.tools.class_supports import PracticePreferences
from tests.test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401


@pytest.mark.parametrize("bad", [
    {"question_count": 3}, {"question_count": 25}, {"question_count": 6.5},
    {"worked_example": "yes"}, {"level": "unknown"}, {"student_name": "unwanted"},
])
def test_invalid_preferences_are_rejected(bad):
    from src.lms_agents.routers.create import TurnRequest
    from src.lms_agents.routers.next_week import NextWeekPreviewRequest

    for model in (TurnRequest, NextWeekPreviewRequest):
        with pytest.raises(ValueError):
            model(class_id=CLASS_ID, practice_preferences=bad)


def test_one_worksheet_then_back_to_defaults(world):  # noqa: F811
    world["cls"].update(level="challenge", question_counts={"worksheet": 12},
                        instructional_supports=["worked_example", "reasoning"])
    once = PracticePreferences(level="easier", question_count=6, worked_example=False)
    out = turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=once)
    assert "6 questions" in out["message"]["text"]
    turn(thread_id=out["thread_id"], action="make", template_id="worksheet")
    (_, first), (_, second) = world["enqueued"]
    assert first["question_count"] == 6 and first["level"] == "easier"
    assert first["instructional_supports"] == ["reasoning"] and "student_support" not in first
    assert second["question_count"] == 12 and second["level"] == "challenge"
    assert second["student_support"] == "tutorial"
    assert world["cls"]["question_counts"] == {"worksheet": 12}


def test_worksheet_choices_yield_to_current_request_and_skip_other_materials(world):  # noqa: F811
    world["cls"].update(level="easier", question_counts={"worksheet": 10, "exit_ticket": 3})
    once = PracticePreferences(level="challenge", question_count=6, worked_example=True)
    turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=once)
    turn(message="8 questions on comparing fractions", class_id=CLASS_ID,
         student_support="reading", practice_preferences=once)
    turn(message="comparing fractions", class_id=CLASS_ID, template_id="exit_ticket", practice_preferences=once)
    (_, first), (_, second), (_, ticket) = world["enqueued"]
    assert first["question_count"] == 6 and first["student_support"] == "tutorial"
    assert second["question_count"] == 8 and second["student_support"] == "reading"
    assert ticket["question_count"] == 3 and ticket["level"] == "easier" and "student_support" not in ticket


def test_preview_overrides_are_grade_capped_and_do_not_change_saved_settings(monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("practice-choices")
    cid = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = '2', subject = 'Math' WHERE class_id = %s::uuid", cid)
    client = TestClient(app, headers=_auth(teacher))
    initial = {"class_id": cid, "level": "easier", "question_counts": {"worksheet": 5, "exit_ticket": 3},
               "instructional_supports": ["clear_steps", "worked_example"]}
    assert client.put("/api/v1/next-week/class-settings", json=initial).status_code == 200
    seen = []
    monkeypatch.setattr(next_week, "run_planner", lambda **kw: seen.append(kw) or {"daily_plans": []})
    body = {"class_id": cid, "week_start": "2026-11-30", "note": "Fractions"}
    once = {"level": "challenge", "question_count": 16, "worked_example": False}
    for data in ({**body, "practice_preferences": once}, body):
        assert client.post("/api/v1/next-week/preview", json=data).status_code == 200
    first, second = seen
    assert first["level"] == "challenge" and first["question_counts"]["worksheet"] == 8
    assert first["question_counts"]["exit_ticket"] == 3 and first["practice_preferences"] == once
    assert second["level"] == "easier" and second["question_counts"]["worksheet"] == 5
    assert "practice_preferences" not in second
    saved = client.get("/api/v1/next-week/focus", params={"class_id": cid}).json()["class_settings"]
    assert saved["instructional_supports"] == initial["instructional_supports"]
