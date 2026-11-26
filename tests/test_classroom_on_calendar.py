"""Classroom coursework on the Calendar, and a note on Create when it already exists (Phase 75)."""
import asyncio
from datetime import date

from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.tools import google_integration_sync as sync

TODAY = date(2026, 11, 25)
WORK = [
    {"id": "1", "title": "Fractions quiz", "dueDate": {"year": 2026, "month": 12, "day": 3},
     "alternateLink": "https://classroom.google.com/c/x/a/1"},
    {"id": "2", "title": "Ratio tables", "dueDate": {"year": 2026, "month": 12, "day": 1},
     "alternateLink": "https://evil.example/phish"},
    {"id": "3", "title": "Long ago", "dueDate": {"year": 2026, "month": 8, "day": 1}},
    {"id": "4", "title": "No date"},
]


def test_due_coursework_keeps_titles_dates_and_classroom_links_only():
    due = sync.classroom_due(WORK, "https://classroom.google.com/c/x", TODAY)
    assert [(work["id"], work["due"]) for work in due] == [("2", "2026-12-01"), ("1", "2026-12-03")]
    assert due[0]["url"] == "https://classroom.google.com/c/x"  # never a link off Classroom
    assert set(due[0]) == {"id", "title", "url", "due"}


def test_a_classroom_read_stores_what_is_due(monkeypatch):
    class Classroom:
        async def pages(self, url, key, params):
            if key == "courses":
                return [{"id": "c", "name": "6th Math"}]
            if key == "courseWork":
                return WORK
            return []

    source = {"external_id": "c"}
    _, data, _ = asyncio.run(sync._read_classroom(Classroom(), source, TODAY))
    assert [work["title"] for work in data["calendar"]] == ["Ratio tables", "Fractions quiz"]


def test_classroom_titles_on_the_same_topic():
    assert sync.topic_matches("comparing fractions", "Fractions quiz")
    assert sync.topic_matches("adding within 20", "Adding and subtracting practice")
    assert not sync.topic_matches("ratios", "Fractions quiz")
    assert not sync.topic_matches("weekly review", "Review quiz")   # only small words in common


def _class_with_classroom(monkeypatch):
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("classroom-calendar")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'classroom','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    data = {"calendar": sync.classroom_due(WORK, "https://classroom.google.com/c/x", TODAY), "assignments": []}
    _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url, data)
            VALUES (gen_random_uuid(), %s, 'classroom', %s, 'c', '6th Math', 'https://classroom.google.com/c/x', %s)""",
         teacher["teacher_id"], class_id, Json(data))
    return teacher, class_id


def test_the_calendar_shows_what_is_due_in_classroom(monkeypatch):
    from src.lms_agents.main import app
    from tests.test_scan_batches import _auth

    teacher, class_id = _class_with_classroom(monkeypatch)
    client = TestClient(app, headers=_auth(teacher))
    week = client.get("/api/v1/teacher-calendar/days", params={"start": "2026-11-30", "end": "2026-12-04", "class_id": class_id})
    assert week.status_code == 200, week.text
    by_day = {day["date"]: day["classroom"] for day in week.json()["days"]}
    assert by_day["2026-12-03"] == [{"title": "Fractions quiz", "url": "https://classroom.google.com/c/x/a/1", "course": "6th Math"}]
    assert by_day["2026-12-02"] == []
    # Another teacher never sees it.
    from tests.test_scan_batches import _register
    other = _register("classroom-calendar-other")
    assert client.get("/api/v1/teacher-calendar/days", headers=_auth(other),
                      params={"start": "2026-11-30", "end": "2026-12-04", "class_id": class_id}).status_code == 403


def test_create_is_told_what_classroom_already_has(monkeypatch):
    teacher, class_id = _class_with_classroom(monkeypatch)
    seen = sync.classroom_work_like(teacher["teacher_id"], class_id, "comparing fractions")
    assert seen == [{"title": "Fractions quiz", "due": "2026-12-03", "when": "due Dec 3"}]
    assert sync.classroom_work_like(teacher["teacher_id"], class_id, "volcanoes") == []
