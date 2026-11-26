"""Exercise authenticated student practice and opt-in memory on a real database."""
from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.lms_agents.routers import student_practice as practice
from src.lms_agents.tools import auth, practice_history
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.roster_privacy import load_roster


@pytest.fixture
def classroom(monkeypatch):
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "1")
    monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "ixl,quill")
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth,ixl:lessons,quill:growth,quill:lessons")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    teacher, other, class_id, second, student, elsewhere = (str(uuid4()) for _ in range(6))
    app = FastAPI()
    app.include_router(practice.router, prefix="/api/v1")
    with transaction() as cur:
        for identity in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Fictional teacher')",
                        (identity, identity + "@test.example"))
        for which, person in ((class_id, student), (second, elsewhere)):
            cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                        "VALUES (%s,%s,'Fictional section','Math','5','2026-27')", (which, teacher))
            cur.execute("INSERT INTO students(student_id,class_id,class_number,display_name) "
                        "VALUES (%s,%s,1,'Fictional Learner')", (person, which))
    with TestClient(app) as client:
        def request(method, path="", data=None, *, as_teacher=teacher, which=class_id):
            headers = {"Authorization": "Bearer " + auth.make_token(as_teacher, as_teacher + "@test.example")} if as_teacher else {}
            return client.request(method, f"/api/v1/lulia/practice/{which}" + path, json=data, headers=headers)

        plan = {"operation_id": str(uuid4()), "student_id": student, "provider": "ixl", "skill": "Unit rates",
                "practice_ref": "a7b", "evidence_kind": "diagnostic"}
        try:
            yield request, teacher, other, class_id, second, student, elsewhere, plan
        finally:
            with transaction() as cur:
                cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))


def test_review_save_and_separate_teacher_confirmation(classroom, monkeypatch):
    request, teacher, other, class_id, second, student, elsewhere, plan = classroom
    assert request("GET", as_teacher=None).status_code == 401
    assert request("GET", as_teacher=other).status_code == 404
    assert request("GET").json() == {"remember": False, "plans": [], "insights": []}
    assert request("POST", "/plans", plan, which=second).status_code == 404
    assert request("POST", "/plans", {**plan, "student_id": elsewhere}).status_code == 404
    assert request("POST", "/plans", {**plan, "practice_ref": "too-long"}).status_code == 422
    made = request("POST", "/plans", plan)
    assert made.status_code == 200, made.text
    saved = made.json()
    assert (saved["status"], saved["student_name"], saved["practice_ref"]) == ("prepared", "Fictional Learner", "A7B")
    assert request("POST", "/plans", plan).json() == saved
    assert request("POST", "/plans", {**plan, "evidence_kind": "export"}).status_code == 409
    assert request("GET").json() == {"remember": False, "plans": [saved], "insights": []}
    confirm = "/plans/" + saved["id"] + "/teacher-confirmation"
    for invalid in (False, "true", 1):
        assert request("POST", confirm, {"confirmed": invalid}).status_code == 422
    assert request("POST", confirm, {"confirmed": True}, which=second).status_code == 404
    confirmed = request("POST", confirm, {"confirmed": True}).json()
    assert confirmed == {**saved, "status": "teacher_reported"}
    assert request("POST", confirm, {"confirmed": True}).json() == confirmed
    assert request("POST", "/plans", plan).json() == confirmed
    with transaction() as cur:
        roster = load_roster(cur, teacher)
        expected = {"student": roster.by_student_id[student], "provider": "ixl", "skill": "Unit rates",
                    "evidence_kind": "diagnostic", "status": "teacher_reported"}
        assert practice_history.planner_context(cur, teacher, class_id, roster, [student]) == {"plans": [expected], "insights": []}
        assert practice_history.planner_context(cur, teacher, class_id, roster, [elsewhere])["plans"] == []
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:lessons")
    assert request("GET").json()["plans"] == []
    assert request("POST", "/plans", plan).status_code == 404
    assert request("POST", confirm, {"confirmed": True}).status_code == 404
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "0")
    assert request("GET").status_code == 404


def test_quill_titles_and_roster_validation(classroom):
    request, _, _, class_id, _, student, _, plan = classroom
    plan.update(provider="quill", skill="Sentence combining", evidence_kind="export")
    for title in ("Visit quill.org/activity", "help@test.example", "Practice for Fictional Learner",
                  "Student ID 123", "123456", "Sentence fragments " * 10):
        assert request("POST", "/plans", {**plan, "practice_ref": title}).status_code == 422
    plan["practice_ref"] = "Combining Sentences with Because"
    assert request("POST", "/plans", plan).json()["practice_ref"] == plan["practice_ref"]
    with transaction() as cur:
        cur.execute("UPDATE students SET active=false WHERE student_id=%s", (student,))
    assert request("POST", "/plans", {**plan, "operation_id": str(uuid4())}).status_code == 404
    with transaction() as cur:
        cur.execute("UPDATE classes SET archived_at=now() WHERE class_id=%s", (class_id,))
    assert request("GET").status_code == 404


def test_individual_targets_beyond_class_report_catalog(classroom):
    request, _, _, _, _, _, _, plan = classroom
    for provider, reference, target in (("ixl", "P7A", "Solve two-step inequalities with rational coefficients"),
                                        ("quill", "Editing misplaced modifiers", "Place a modifying phrase next to its subject")):
        draft = {**plan, "provider": provider, "practice_ref": reference, "operation_id": str(uuid4())}
        for private in ("For Fictional Learner", "Student-ID: 123", "Visit school.example",
                        "Contact foo@test.example", "Call 415-555-5555", "Goal\nfor class", "Target " * 21):
            assert request("POST", "/plans", {**draft, "skill": private}).status_code == 422
        created = request("POST", "/plans", {**draft, "skill": target})
        assert created.status_code == 200, created.text
        assert created.json()["skill"] == target


def test_opt_in_dedup_scope_and_erasure(classroom, monkeypatch):
    request, _, _, _, second, _, _, plan = classroom
    today = date(2026, 11, 1)
    monkeypatch.setattr(practice, "local_today", lambda *_: today)
    monkeypatch.setattr(practice_history, "local_today", lambda *_: today)
    event = {"event_id": str(uuid4()), "provider": "ixl", "kind": "report_reviewed"}
    assert request("POST", "/events", event).json() == {"recorded": False}
    assert request("PUT", "/preferences", {"remember": True}).json() == {"remember": True}
    assert request("POST", "/events", event).json() == {"recorded": True}
    assert request("POST", "/events", event).json() == {"recorded": False}
    assert request("POST", "/events", {**event, "kind": "material_created"}).status_code == 409
    assert request("POST", "/events", {**event, "event_id": str(uuid4())}).json()["recorded"]
    quill = {**event, "provider": "quill", "event_id": str(uuid4())}
    assert request("POST", "/events", quill).json()["recorded"]
    assert request("GET").json()["insights"] == []
    today += timedelta(days=1)
    assert request("POST", "/events", {**event, "event_id": str(uuid4())}).json()["recorded"]
    insights = request("GET").json()["insights"]
    assert len(insights) == 1 and "IXL class reports with Lulia on 2 days" in insights[0]["text"]
    assert request("POST", "/events", {**quill, "kind": "material_created", "event_id": str(uuid4())}).json()["recorded"]
    assert "used Quill evidence with Lulia on 2 days" in request("GET").json()["insights"][1]["text"]
    assert request("GET", which=second).json() == {"remember": False, "plans": [], "insights": []}
    saved = request("POST", "/plans", plan).json()
    reviewed = {**event, "event_id": plan["operation_id"], "kind": "student_plan_reviewed"}
    assert request("POST", "/events", reviewed).json() == {"recorded": False}
    today += timedelta(days=30)
    assert request("GET").json()["insights"] == []
    assert request("PUT", "/preferences", {"remember": False}).json() == {"remember": False}
    assert request("GET").json() == {"remember": False, "plans": [saved], "insights": []}
    today -= timedelta(days=30)
    request("PUT", "/preferences", {"remember": True})
    assert request("GET").json()["insights"] == []
    assert request("POST", "/events", event).json()["recorded"]


def test_verified_site_history_normalizes_and_separates_hosts(classroom, monkeypatch):
    request, teacher, other, class_id, _, _, _, _ = classroom
    monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "")
    today = date(2026, 11, 1)
    monkeypatch.setattr(practice, "local_today", lambda *_: today)
    monkeypatch.setattr(practice_history, "local_today", lambda *_: today)
    event = {"event_id": str(uuid4()), "provider": "site", "kind": "practice_verified", "host": "Class.Example."}
    for host in ("https://class.example", "class.example/person", "user@class.example", "class.example:443",
                 "quill.org", "WWW.IXL.COM.", "sub.ixl.co.uk", "app.lulialessonlab.com", ""):
        assert request("POST", "/events", {**event, "host": host}).status_code == 422
    assert request("POST", "/events", {**event, "kind": "student_plan_reviewed"}).status_code == 422
    assert request("POST", "/events", {**event, "provider": "ixl"}).status_code == 422
    assert request("POST", "/events", {**event, "student_name": "Fictional"}).status_code == 422
    assert request("PUT", "/preferences", {"remember": True}, as_teacher=other).status_code == 404
    assert request("POST", "/events", event).json() == {"recorded": False}
    request("PUT", "/preferences", {"remember": True})
    assert request("POST", "/events", event).json()["recorded"]
    assert request("POST", "/events", {**event, "host": "class.example"}).json() == {"recorded": False}
    assert request("POST", "/events", {**event, "host": "localhost"}).status_code == 409
    today += timedelta(days=1)
    assert request("POST", "/events", {**event, "host": "localhost", "event_id": str(uuid4())}).json()["recorded"]
    assert request("GET").json()["insights"] == []
    assert request("POST", "/events", {**event, "event_id": str(uuid4())}).json()["recorded"]
    insight, = request("GET").json()["insights"]
    assert insight["provider"] == "site" and insight["host"] == "class.example"
    assert "confirmed on class.example on 2 days" in insight["text"]
    with transaction() as cur:
        context = practice_history.planner_context(cur, teacher, class_id, load_roster(cur, teacher))
    assert "class.example" not in str(context)
    assert "one teaching site on 2 days" in context["insights"][0]["text"]
