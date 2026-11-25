"""Regressions for the two teacher-confirmed actions in a browser task."""
from copy import deepcopy
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from src.lms_agents.tools.browser_coaching import BrowserFact, describe_fact, fact_key
from src.lms_agents.tools import classroom_publication as publication
from src.lms_agents.tools.google_integration_sync import SyncError
from src.lms_agents.tools import google_integration_sync as sync


FACT = dict(source="ixl", method="csv", skill="Fraction operations", dateFrom="2026-11-01",
            dateTo="2026-11-15", target=80, numerator=8, denominator=19)
WORK = {
    "id": "work1", "courseId": "course1", "state": "DRAFT", "associatedWithDeveloper": True,
    "title": "Exit ticket", "description": "Compare the fractions", "workType": "ASSIGNMENT",
    "assigneeMode": "ALL_STUDENTS", "dueDate": {"year": 2026, "month": 12, "day": 3},
    "dueTime": {"hours": 19, "minutes": 30},
    "materials": [{"link": {"url": "https://teaching.example/lesson", "title": "Student activity"}}],
    "alternateLink": "https://classroom.google.com/c/course1/a/work1/details",
}


def test_only_reviewed_bounded_class_facts_can_be_saved():
    fact = BrowserFact(**FACT)
    assert "8 of 19" in describe_fact(fact)
    assert "2026-11-15" in describe_fact(fact)
    assert fact_key("class1", fact) != fact_key("class2", fact)
    assert fact_key("class1", fact) != fact_key("class1", BrowserFact(**{**FACT, "target": 75}))
    for invalid in [
        {"skill": "Avery Example"}, {"rows": [{"name": "Avery"}]}, {"dateTo": "2026-10-01"},
        {"source": "untrusted"}, {"target": 110}, {"numerator": 20}, {"denominator": 0},
    ]:
        with pytest.raises(ValidationError):
            BrowserFact(**{**FACT, **invalid})


def test_preview_identifies_material_recipients_due_time_and_destination():
    snapshot = publication.reviewed_work(WORK, "course1", "work1", "Math — Period 2")
    assert snapshot["recipients"] == "All students in Math — Period 2"
    assert snapshot["materials"] == [{"title": "Student activity", "url": "https://teaching.example/lesson"}]
    assert snapshot["due_at"] == "2026-12-03T19:30:00+00:00"
    digest = publication.review_digest(snapshot, "connection1")
    assert publication.review_digest({**snapshot, "due_at": None}, "connection1") != digest
    assert publication.review_digest(snapshot, "connection2") != digest
    assert publication.review_digest({**snapshot, "materials": []}, "connection1") != digest
    assert publication.review_digest({**snapshot, "status": "published"}, "connection1") == digest
    for invalid in [
        {"courseId": "course2"}, {"id": "other"}, {"assigneeMode": "INDIVIDUAL_STUDENTS"},
        {"associatedWithDeveloper": False}, {"state": "DELETED"}, {"materials": []},
    ]:
        with pytest.raises(SyncError):
            publication.reviewed_work({**WORK, **invalid}, "course1", "work1", "Math")


def test_due_time_payload_is_utc_and_explicit():
    item = {}
    publication.set_due_time(item, datetime.fromisoformat("2026-11-26T23:45:00-05:00"))
    assert item == {"dueDate": {"year": 2026, "month": 11, "day": 27}, "dueTime": {"hours": 4, "minutes": 45}}


def test_text_only_classroom_material_preserves_student_copy_without_drive():
    row = {"output_template_id": "exit_ticket", "content_json": {
        "instructions": "Explain your reasoning.", "questions": [
            {"question_number": 1, "question_text": "Which is larger?", "options": ["1/3", "1/4"],
             "answer": "teacher-only answer", "explanation": "private-key"}]}}
    text = publication.student_question_text(row)
    assert all(piece in text for piece in ("Explain your reasoning.", "Which is larger?", "1/3", "1/4"))
    assert "teacher-only" not in text and "private-key" not in text
    marker = publication.text_receipt(text)
    work = {**WORK, "materials": [], "description": text, "creationTime": "2026-11-25T10:00:00Z"}
    receipt = {"material": marker, "title": WORK["title"], "created_at": datetime(2026, 11, 25, 10, tzinfo=timezone.utc)}
    assert sync.matches_draft_receipt(work, "course1", receipt)
    assert publication.reviewed_work(work, "course1", "work1", "Math", marker)["description"] == text
    edited = {**work, "description": "Read the two questions and show your working."}
    assert publication.reviewed_work(edited, "course1", "work1", "Math", marker)["description"] == edited["description"]
    assert not sync.matches_draft_receipt({**work, "description": "changed"}, "course1", receipt)
    row["content_json"]["questions"][0]["visual"] = {"type": "number_line"}
    assert publication.student_question_text(row) is None


def test_reconcile_lost_publish_reply_and_repeat_without_second_post(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock

    work = deepcopy(WORK)
    calls = []
    class Google:
        async def json(self, method, url, **kwargs):
            if url.endswith("/courses/course1"):
                return {"id": "course1", "name": "Period 2", "courseState": "ACTIVE"}
            calls.append(method)
            if method == "PATCH":
                assert kwargs["params"]["updateMask"] == "state"
                assert kwargs["json"] == {"state": "PUBLISHED"}
                work["state"] = "PUBLISHED"
                raise SyncError("google_unavailable", "Fixture response lost.", 502)
            return dict(work)

    snapshot = publication.reviewed_work(work, "course1", "work1", "Period 2")
    digest = publication.review_digest(snapshot, "rev1")
    ctx = {"course_name": "Period 2", "google_draft_id": "work1", "revision": "rev1", "google_subject": "subject1",
           "preview_id": "token", "preview_digest": digest, "publishing_at": None, "class_id": "class1"}
    monkeypatch.setattr(publication, "_context", lambda *args: ctx)
    monkeypatch.setattr(publication.sync, "api_for", AsyncMock(return_value=Google()))
    claim = Mock(return_value=True)
    monkeypatch.setattr(publication, "_claim", claim)
    monkeypatch.setattr(publication, "_finish", Mock())
    args = ("teacher", "assignment", "course1", "class1", 1, "token")
    assert asyncio.run(publication.publish(*args))["status"] == "published"
    assert asyncio.run(publication.publish(*args))["id"] == "work1"
    assert calls.count("PATCH") == 1
    claim.assert_called_once()
    work["title"] = "Changed by teacher in Google"
    with pytest.raises(SyncError) as stale:
        asyncio.run(publication.publish(*args))
    assert stale.value.code == "preview_changed"
    assert calls.count("PATCH") == 1


def test_scoped_routes_use_real_receipts_and_honor_teachers_choices(monkeypatch):
    from datetime import date
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from fastapi import FastAPI
    from src.lms_agents.routers import browser_coaching, google_integration_sync as google_routes
    from src.lms_agents.tools import auth, lulia_watchers
    from psycopg2.extras import Json

    app = FastAPI()
    app.include_router(browser_coaching.router)
    app.include_router(google_routes.router)
    client = TestClient(app)
    teacher, other, class_id, assignment = [str(uuid4()) for _ in range(4)]
    email = f"{teacher}@test.example"
    headers = {"Authorization": "Bearer " + auth.make_token(teacher, email)}
    other_headers = {"Authorization": "Bearer " + auth.make_token(other, f"{other}@test.example")}
    path = f"/lulia/browser-coaching/{class_id}"
    base = f"/integrations/google/classroom/drafts/{assignment}"
    body = {"course_id": "course1", "version": 1, "class_id": class_id}
    work = deepcopy(WORK)
    writes = []

    class Google:
        async def json(self, method, url, **kwargs):
            assert await self.check_current()
            if url.endswith("/courses/course1"):
                return {"id": "course1", "name": "Current Mathematics", "section": "Period 2", "courseState": "ACTIVE"}
            if method == "PATCH":
                writes.append(url)
                work["state"] = "PUBLISHED"
            return dict(work)

    async def api_for(*args, **kwargs):
        assert kwargs["require_write"]
        return Google()

    monkeypatch.setattr(sync, "api_for", api_for)
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    with sync.transaction() as cur:
        for identity in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Pilot teacher')",
                        (identity, f"{identity}@test.example"))
        cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                    "VALUES (%s,%s,'Math A','Math','5','2026-27')", (class_id, teacher))
        cur.execute("INSERT INTO assignments(assignment_id,class_id,teacher_id,title,output_template_id,output_format,status) "
                    "VALUES (%s,%s,%s,'Exit ticket','worksheet','html','complete')", (assignment, class_id, teacher))
        cur.execute("INSERT INTO google_integration_connections(teacher_id,provider,google_subject,email,encrypted_tokens,"
                    "granted_scopes,revision) VALUES (%s,'classroom','fixture',%s,'unused','{}',gen_random_uuid())",
                    (teacher, email))
        cur.execute("INSERT INTO google_integration_sources(id,teacher_id,provider,class_id,external_id,name,url) "
                    "VALUES (gen_random_uuid(),%s,'classroom',%s,'course1','Math A','https://classroom.google.com/')",
                    (teacher, class_id))
        cur.execute("INSERT INTO google_classroom_draft_receipts(teacher_id,google_subject,course_id,assignment_id,"
                    "version,status,google_draft_id,material) VALUES (%s,'fixture','course1',%s,1,'created','work1',%s)",
                    (teacher, assignment, Json(WORK["materials"][0])))
    try:
        monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "0")
        assert client.post(path, headers=headers, json={"fact": FACT, "reviewed": True}).status_code == 404
        monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "1")
        monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "ixl")
        monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:lessons")
        request = {"fact": FACT, "reviewed": True}
        assert client.post(path, json=request).status_code == 401
        assert client.post(path, json=request, headers=other_headers).status_code == 404
        saved = client.post(path, json=request, headers=headers)
        assert saved.status_code == 200, saved.text
        item = saved.json()["item_id"]
        assert client.get(f"{path}/{item}", headers=headers).json()["fact"] == FACT
        monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth")
        assert client.get(f"{path}/{item}", headers=headers).status_code == 404
        assert client.post(path, headers=headers, json=request).status_code == 404
        monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:lessons")
        assert client.get(f"{path}/{item}", headers=other_headers).status_code == 404
        with sync.transaction() as cur:
            lulia_watchers.sync_items(cur, teacher, [], date.today())
            cur.execute("SELECT status FROM lulia_items WHERE item_id=%s", (item,))
            assert cur.fetchone()["status"] == "open"
            cur.execute("UPDATE lulia_items SET status='dismissed' WHERE item_id=%s", (item,))
        again = client.post(path, headers=headers, json=request).json()
        assert again["item_id"] == item and again["status"] == "dismissed"
        assert client.post(base + "/preview", headers=headers, json={**body, "class_id": teacher}).status_code == 404
        assert client.post(base + "/preview", headers=other_headers, json=body).status_code in {404,409}
        preview = client.post(base + "/preview", headers=headers, json=body)
        assert preview.status_code == 200, preview.text
        assert preview.json()["course_name"] == "Current Mathematics — Period 2"
        confirmed = {**body, "preview_id": preview.json()["preview_id"], "confirmed": True}
        work["title"] = "New title"
        assert client.post(base + "/publish", headers=headers, json=confirmed).status_code == 409
        confirmed["preview_id"] = client.post(base + "/preview", headers=headers, json=body).json()["preview_id"]
        for _ in range(2):
            published = client.post(base + "/publish", headers=headers, json=confirmed)
            assert published.status_code == 200, published.text
            assert published.json()["url"] == WORK["alternateLink"]
        assert len(writes) == 1
    finally:
        with sync.transaction() as cur:
            cur.execute("DELETE FROM assignments WHERE assignment_id=%s AND teacher_id=%s", (assignment, teacher))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))
