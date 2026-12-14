import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.crews import analytics_crew, planning_crew
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.routers import next_week, plans
from src.lms_agents.tools import auth
from src.lms_agents.tools.google_integration_sync import transaction


@pytest.fixture
def lesson(monkeypatch):
    """Use the Week Plan database and both approval routes. Only external model and job calls are simulated."""
    monkeypatch.setenv("LULIA_READER_SOURCES", "public")
    teacher, cid = str(uuid4()), str(uuid4())
    with transaction() as cur:
        cur.execute("INSERT INTO teachers(teacher_id, email, name) VALUES (%s,%s,'Teacher')",
                    (teacher, teacher + "@example.test"))
        cur.execute("INSERT INTO classes(class_id, teacher_id, name, subject, grade_level, school_year) "
                    "VALUES (%s,%s,'Rowan Sparks tutorial','Science','6','2026-27')", (cid, teacher))
        cur.execute("INSERT INTO students(class_id, class_number, display_name) VALUES (%s,1,'Rowan Sparks')", (cid,))
    app = FastAPI()
    app.include_router(next_week.router)
    app.include_router(plans.router)
    app.dependency_overrides[auth.require_teacher] = lambda: teacher
    client = TestClient(app)
    body = {"class_id": cid, "title": "Wetland habitats", "objective": "Explain flood control",
            "day": "2026-12-16", "minutes": 45}
    daily = {"day": "Wednesday", "title": "Habitats", "topic": "Wetlands", "standards": [],
             "procedures": [{"phase": "Warm-up", "duration_minutes": 5},
                            {"phase": "Activity", "duration_minutes": 25},
                            {"phase": "Discuss", "duration_minutes": 15}],
             "work_orders": [{"output_template_id": "worksheet"}]}
    prompts = []

    def model(client, model, system, user, **kwargs):
        prompts.append(user)
        return json.dumps({"daily_plans": [daily]})

    monkeypatch.setattr(planning_crew, "_get_client", lambda: None)
    monkeypatch.setattr(planning_crew, "generate_brief", lambda **kwargs: None)
    monkeypatch.setattr(planning_crew, "_call_claude", model)
    monkeypatch.setattr(analytics_crew, "get_planner_analytics",
                        lambda _: {"struggling_standards": ["PRIVATE_ANALYTICS"]})
    send = AsyncMock(return_value=["queued"])
    monkeypatch.setattr(inngest_client, "send", send)

    def preview():
        return client.post("/next-week/reader/preview", json=body)

    def built():
        data = {"daily_plans": [{"day": "fri", "date": "2026-12-18", "title": "Keep this lesson"}]}
        with transaction() as cur:
            cur.execute("INSERT INTO lesson_plans(plan_id, teacher_id, class_id, duration_type, selected_days, "
                        "week_start_date, status, plan_data) VALUES (%s,%s,%s,'week',%s,'2026-12-14','complete',%s)",
                        (str(uuid4()), teacher, cid, Json(["fri"]), Json(data)))

    def stored():
        with transaction() as cur:
            cur.execute("SELECT status, plan_data FROM lesson_plans WHERE teacher_id=%s ORDER BY created_at", (teacher,))
            return [dict(row) for row in cur.fetchall()]

    def change_grade():
        with transaction() as cur:
            cur.execute("UPDATE classes SET grade_level='7' WHERE class_id=%s", (cid,))

    try:
        yield SimpleNamespace(**locals())
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM lesson_plans WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM teachers WHERE teacher_id=%s", (teacher,))


def test_reader_opens_one_real_period_for_review_without_private_context(lesson, caplog):
    caplog.set_level("INFO", logger=planning_crew.__name__)
    response = lesson.preview()
    assert response.status_code == 200, response.text
    pid = response.json()["plan_id"]
    page = lesson.client.get("/next-week/latest", params={"class_id": lesson.cid, "plan_id": pid}).json()
    plan = page["plan"]
    assert plan["status"] == "suggested" and page["pack"] is None
    assert plan["week_start_date"] == "2026-12-14"
    assert plan["day_shape"]["period"] == 45
    assert [day["date"] for day in plan["daily_plans"]] == ["2026-12-16"]
    assert sum(p["duration_minutes"] for p in plan["daily_plans"][0]["procedures"]) == 45
    assert "Explain flood control" in lesson.prompts[0]
    assert "Rowan Sparks" not in lesson.prompts[0] and "PRIVATE_ANALYTICS" not in lesson.prompts[0]
    assert "Wetland habitats" not in caplog.text
    lesson.send.assert_not_awaited()
    assert lesson.client.put(f"/next-week/{pid}/approve", json={}).status_code == 200
    lesson.send.assert_awaited_once()


def test_reader_does_not_start_over_from_a_day_in_a_built_week(lesson):
    lesson.built()
    before = lesson.stored()
    assert lesson.preview().status_code == 409
    assert not lesson.prompts and lesson.stored() == before


@pytest.mark.parametrize("route", ["next-week", "plans"])
def test_newly_built_days_survive_even_a_replace_approval(lesson, route):
    pid = lesson.preview().json()["plan_id"]
    lesson.built()
    before = lesson.stored()
    response = lesson.client.put(f"/{route}/{pid}/approve", json={"replace_built": True})
    assert response.status_code == 409 and "Week Plan" in response.text, response.text
    assert lesson.stored() == before
    lesson.send.assert_not_awaited()


def test_changed_grade_during_generation_leaves_no_preview(lesson, monkeypatch):
    def change_during_preview(*args, **kwargs):
        lesson.change_grade()
        return json.dumps({"daily_plans": [lesson.daily]})

    monkeypatch.setattr(planning_crew, "_call_claude", change_during_preview)
    assert lesson.preview().status_code == 409
    assert not lesson.stored()


def test_changed_grade_after_review_prevents_approval(lesson):
    pid = lesson.preview().json()["plan_id"]
    lesson.change_grade()
    assert lesson.client.put(f"/next-week/{pid}/approve", json={}).status_code == 409
    assert lesson.stored()[0]["status"] == "suggested"
    lesson.send.assert_not_awaited()


def test_reader_rejects_an_incorrect_duration(lesson):
    lesson.daily["procedures"][1]["duration_minutes"] = 20
    response = lesson.preview()
    assert response.status_code == 400 and "minutes" in response.text
    assert not lesson.stored()


def test_reader_rejects_weekends_and_private_objectives(lesson):
    lesson.body["day"] = "2026-12-19"
    assert lesson.preview().status_code == 422
    lesson.body.update(day="2026-12-16", objective="Teach Rowan Sparks to model a wetland")
    assert lesson.preview().status_code == 422
    assert not lesson.prompts and not lesson.stored()


def test_invalid_plan_does_not_echo_private_input(lesson):
    lesson.body["scores"] = [{"name": "Rowan Sparks", "score": 9}]
    response = lesson.preview()
    assert response.status_code == 422 and "Rowan Sparks" not in response.text
    assert not lesson.prompts


def test_scheduled_day_closes_before_approval(lesson, monkeypatch):
    from src.lms_agents.tools import school_calendar

    pid = lesson.preview().json()["plan_id"]
    monkeypatch.setattr(school_calendar, "filter_school_days_for_planner",
                        lambda *a, **kw: ([], [{"day": "wed", "label": "Closed"}]))
    response = lesson.client.put(f"/plans/{pid}/approve", json={})
    assert response.status_code == 409 and "teaching day" in response.text
    lesson.send.assert_not_awaited()


def test_reader_cannot_approve_an_unreviewed_date_after_a_legacy_edit(lesson):
    pid = lesson.preview().json()["plan_id"]
    edited = {**lesson.daily, "day": "thu", "date": "2026-12-17"}
    response = lesson.client.put(f"/plans/{pid}/modify", json={"daily_plans": [edited]})
    if response.status_code == 200:
        response = lesson.client.put(f"/next-week/{pid}/approve", json={})
    assert response.status_code == 409
    lesson.send.assert_not_awaited()


def test_reader_can_be_switched_off_after_review(lesson, monkeypatch):
    pid = lesson.preview().json()["plan_id"]
    monkeypatch.setenv("LULIA_READER_SOURCES", "off")
    assert lesson.client.put(f"/next-week/{pid}/approve", json={}).status_code == 403
    assert lesson.preview().status_code == 403
    lesson.send.assert_not_awaited()
