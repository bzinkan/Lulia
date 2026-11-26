"""Exercise authenticated student practice and opt-in memory on a real database."""
import json
from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.lms_agents.routers import browser_coaching, class_growth_reports, student_practice as practice
from src.lms_agents.tools import auth, lulia_ask, practice_history
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.roster_privacy import load_roster


@pytest.mark.parametrize("provider,ref,score", [("ixl", "M2C", 66), ("quill", "Practice with Phrases", 66.5)])
def test_followup_matches_saved_learner_goal_and_dates(classroom, provider, ref, score):
    request, teacher, other, cid, second, student, _, plan = classroom
    start = {"item": "Original skill", "score": 58, "target": 85, "date_from": "2026-10-01", "date_to": "2026-10-15"}
    payload = {**plan, "provider": provider, "practice_ref": ref, "baseline": start, "evidence_kind": "export"}
    assert request("POST", "/plans", {**payload, "baseline": {**start, "item": "Practice for Fictional Learner"}}).status_code == 422
    saved = request("POST", "/plans", payload).json()
    assert saved["baseline"] == start
    assert request("POST", "/plans", {**payload, "baseline": {**start, "score": 59}}).status_code == 409
    path = "/plans/" + saved["id"] + "/checks"
    check = {"item": start["item"], "score": score, "date_from": "2026-10-16", "date_to": "2026-10-30"}
    for mismatch in ({"item": "Different skill"}, {"date_from": "2026-10-08"}, {"date_to": "2026-10-15"}, {"score": True}):
        assert request("POST", path, {**check, **mismatch}).status_code == 422
    assert request("POST", path, check, as_teacher=other).status_code == 404
    assert request("POST", path, check, which=second).status_code == 404
    if provider == "ixl":
        assert request("POST", path, {**check, "score": 60.5}).status_code == 422
    response = request("POST", path, check)
    assert response.status_code == 200, response.text
    observation = {k: check[k] for k in ("score", "date_from", "date_to")}
    assert response.json() == observation
    assert request("POST", path, check).json() == observation
    assert request("POST", path, {**check, "score": 0}).status_code == 409
    assert request("GET").json()["plans"][0]["checks"] == [observation]
    with transaction() as cur:
        context = practice_history.planner_context(cur, teacher, cid, load_roster(cur, teacher), [student])
        assert start["item"] not in str(context) and "score" not in str(context)


def test_class_followup_separates_current_starting_skill_and_earlier_goal(classroom):
    request, _, other, _, second, student, elsewhere, _ = classroom
    path = "/growth-reports"
    row = {"student_id": student, "status": "reviewed", "skill": "Division", "score": 60, "goal": "Try division independently."}
    start = {"operation_id": str(uuid4()), "grade": "5", "subject": "Math", "date_from": "2026-09-01",
             "date_to": "2026-09-30", "target": 80, "students": [row], "skills": [{"skill": "Division", "scored": 1, "below": 1}]}
    result = request("POST", path, start)
    assert result.status_code == 200, result.text
    prior = result.json()
    new = {**start, "operation_id": str(uuid4()), "date_from": "2026-10-01", "date_to": "2026-10-31", "target": 95,
           "students": [{**row, "skill": "Addition", "score": 22, "goal": "Model addition."}],
           "skills": [{"skill": s, "scored": 1, "below": 1} for s in ("Addition", "Division")],
           "baseline_report_id": prior["id"], "followup_scores": {student: {"skill": "Division", "score": 83}}}
    for mismatch in ({"date_from": "2026-09-15"}, {"grade": "6"}, {"subject": "ELA"},
                     {"followup_scores": {student: {"skill": "Addition", "score": 22}}}):
        assert request("POST", path, {**new, **mismatch}).status_code == 422
    assert request("POST", path, new, as_teacher=other).status_code == 404
    assert request("POST", path, new, which=second).status_code == 404
    other_roster = {**new, "students": [{**new["students"][0], "student_id": elsewhere}], "followup_scores": {}}
    assert request("POST", path, other_roster, which=second).status_code == 404
    saved = request("POST", path, new).json()
    assert saved["baseline_report"] == prior
    assert saved["target"] == 95 and prior["target"] == 80
    assert saved["students"][0]["skill"] == "Addition" and saved["followup_scores"] == {student: 83}
    assert request("POST", path, new).json() == request("GET", path + "/" + saved["id"]).json() == saved
    assert request("POST", path, {**new, "followup_scores": {}}).status_code == 409


@pytest.fixture
def classroom(monkeypatch):
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "1")
    monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "ixl,quill")
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth,ixl:lessons,quill:growth,quill:lessons")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    teacher, other, class_id, second, student, elsewhere = (str(uuid4()) for _ in range(6))
    app = FastAPI()
    app.include_router(practice.router, prefix="/api/v1")
    app.include_router(class_growth_reports.router, prefix="/api/v1")
    app.include_router(browser_coaching.router, prefix="/api/v1")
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
            base = "/api/v1/lulia" if path == "/imported-reports" or path.startswith("/browser-coaching/") else f"/api/v1/lulia/practice/{which}"
            return client.request(method, base + path, json=data, headers=headers)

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
    assert request("POST", "/plans/" + saved["id"] + "/checks", {"item": "Unit rates", "score": 65,
                   "date_from": "2026-11-02", "date_to": "2026-11-10"}).status_code == 422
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


def test_reviewed_class_growth_report_ownership_privacy_and_retries(classroom, monkeypatch):
    request, teacher, other, cid, second, student, elsewhere, _ = classroom
    row = {"student_id": student, "status": "reviewed", "skill": "Fraction division", "score": 42,
           "goal": "Practice dividing with fraction strips after a MAP RIT of 218", "rit": 218, "map_date": "2026-09-11"}
    report = {"operation_id": str(uuid4()), "subject": "Mathematics", "grade": "5",
              "date_from": "2026-08-20", "date_to": "2026-11-20", "target": 80,
              "map_term": "Fall 2026", "map_subject": "Mathematics", "students": [row],
              "skills": [{"skill": "Fraction division", "scored": 1, "below": 1}]}
    path = "/growth-reports"
    assert request("GET", path, as_teacher=None).status_code == 401
    assert request("POST", path, report, as_teacher=other).status_code == 404
    assert request("GET", path).json() == {"reports": []}
    assert request("POST", path, {**report, "students": [{**row, "student_id": elsewhere}]}).status_code == 404
    for fields in ({"raw_rows": []}, {"map_subject": None}, {"map_term": None}, {"date_to": "2026-01-01"},
                   {"skills": [{"skill": "Mystery", "scored": 2, "below": 1}]}):
        assert request("POST", path, {**report, **fields}).status_code == 422
    for fields in ({"goal": "Email pupil@test.example"}, {"skill": "For Fictional Learner"},
                   {"score": True}, {"rit": 0}, {"rit": None}):
        assert request("POST", path, {**report, "students": [{**row, **fields}]}).status_code == 422
    response = request("POST", path, report)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["reviewed_count"] == saved["student_count"] == 1
    assert saved["students"] == [{**row, "student_name": "Fictional Learner"}]
    assert request("POST", path, report).json() == saved
    assert request("POST", path, {**report, "grade": "6"}).status_code == 409
    assert request("GET", path).json()["reports"][0]["id"] == saved["id"]
    library = request("GET", "/imported-reports").json()["reports"]
    assert len(library) == 1 and library[0]["id"] == saved["id"] and library[0]["class_id"] == cid
    assert "students" not in library[0] and "Fictional Learner" not in str(library)
    assert request("GET", "/imported-reports", as_teacher=other).json() == {"reports": []}
    assert request("GET", "/imported-reports", as_teacher=None).status_code == 401
    detail = path + "/" + saved["id"]
    assert request("GET", detail).json() == saved
    assert request("GET", detail, which=second).status_code == 404
    with transaction() as cur:
        cur.execute("SELECT count(*) FROM practice_memory_events WHERE teacher_id=%s", (teacher,))
        assert cur.fetchone()["count"] == 0
    with transaction() as cur:
        roster = load_roster(cur, teacher)
        goals = practice_history.planner_context(cur, teacher, cid, roster, [student])["plans"]
        assert goals == [{"student": roster.by_student_id[student], "provider": "ixl", "skill": row["skill"],
                          "status": "prepared", "evidence_kind": "class_growth_report", "period_end": report["date_to"]}]
        assert all(private not in str(goals) for private in (student, "Fictional Learner", "218", row["goal"]))
        assert practice_history.class_growth_context(cur, teacher, cid, saved["id"])["skills"] == []
        assert practice_history.class_growth_context(cur, other, cid, saved["id"]) is None
        assert practice_history.class_growth_context(cur, teacher, second, saved["id"]) is None
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:lessons")
    assert request("GET", "/imported-reports").status_code == 404
    assert request("GET", path).status_code == request("GET", detail).status_code == 404
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth")
    assert request("GET", detail).json() == saved
    with transaction() as cur:
        assert practice_history.class_growth_context(cur, teacher, cid, saved["id"]) is None
        assert practice_history.planner_context(cur, teacher, cid, roster, [student])["plans"] == goals
    recalled = lulia_ask.run_tool(teacher, roster, "practice_context", {"student": roster.by_student_id[student]})
    assert json.loads(recalled) == {"plans": goals, "insights": []}
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "false")
    assert request("GET", path).status_code == 404


def test_class_growth_coverage_and_model_aggregates(classroom, monkeypatch):
    request, teacher, _, cid, _, student, _, _ = classroom
    today = date(2026, 11, 20)
    monkeypatch.setattr(practice, "local_today", lambda *_: today)
    monkeypatch.setattr(practice_history, "local_today", lambda *_: today)
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth")
    ids = [student] + [str(uuid4()) for _ in range(5)]
    with transaction() as cur:
        for n, sid in enumerate(ids[1:], 2):
            cur.execute("INSERT INTO students(student_id,class_id,class_number) VALUES (%s,%s,%s)", (sid, cid, n))
    rows = [{"student_id": sid, "status": "reviewed", "skill": "Multiplying decimals", "score": 70} for sid in ids[:-1]]
    report = {"operation_id": str(uuid4()), "grade": "5", "subject": "Math", "date_from": "2026-10-01",
              "date_to": "2026-11-01", "target": 80, "students": rows,
              "skills": [{"skill": "Multiplying decimals", "scored": 5, "below": 5},
                         {"skill": "Fact families", "scored": 3, "below": 1}]}
    path = "/growth-reports"
    assert request("POST", path, report).status_code == 409
    report["students"] = [*rows, {"student_id": ids[-1], "status": "unmatched"}]
    assert request("POST", path, {**report, "students": [*report["students"], rows[0]]}).status_code == 422
    assert request("PUT", "/preferences", {"remember": True}).status_code == 200
    saved = request("POST", path, report).json()
    assert request("POST", path, report).json() == saved
    assert saved["student_count"] == 6 and saved["reviewed_count"] == 5
    assert saved["map_term"] is None
    with transaction() as cur:
        assert practice_history.class_growth_context(cur, teacher, cid, saved["id"]) is None
        monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth,ixl:lessons")
        aggregate = practice_history.class_growth_context(cur, teacher, cid, saved["id"])
        assert aggregate["skills"] == report["skills"][:1]
        assert "students" not in aggregate and "rit" not in aggregate and "Fictional" not in str(aggregate)
        cur.execute("SELECT kind,provider,event_id::text FROM practice_memory_events WHERE teacher_id=%s", (teacher,))
        assert cur.fetchall() == [{"kind": "report_reviewed", "provider": "ixl", "event_id": report["operation_id"]}]
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth")
    assert request("GET").json()["insights"] == []
    today += timedelta(days=1)
    assert request("POST", path, {**report, "operation_id": str(uuid4())}).status_code == 200
    insight, = request("GET").json()["insights"]
    assert "reviewed IXL class reports with Lulia on 2 days" in insight["text"]


def test_quill_reviewed_report_index_uses_existing_class_scoped_facts(classroom, monkeypatch):
    request, teacher, other, cid, second, *_ = classroom
    base = "/browser-coaching"
    fact = {"source": "quill", "method": "csv", "skill": "Sentence combining", "dateFrom": "2026-10-01",
            "dateTo": "2026-10-31", "target": 75, "numerator": 3, "denominator": 9}
    payload = {"reviewed": True, "fact": fact}
    path = base + "/" + cid
    index = base + "/quill-reports"
    first = request("POST", path, payload).json()["item_id"]
    assert request("POST", path, payload).json()["item_id"] == first
    assert request("POST", path, {**payload, "fact": {**fact, "student_rows": []}}).status_code == 422
    assert request("POST", path, {**payload, "reviewed": False}).status_code == 422
    another = request("POST", base + "/" + second, {**payload, "fact": {**fact, "dateTo": "2026-11-01"}}).json()["item_id"]
    assert request("POST", path, {**payload, "fact": {**fact, "source": "ixl"}}).status_code == 200
    result = request("GET", index + "?class_id=" + cid).json()["reports"]
    assert result == [{"id": first, "class_id": cid, "class_name": "Fictional section", "fact": fact}]
    assert {r["id"] for r in request("GET", index).json()["reports"]} == {first, another}
    assert request("GET", path + "/" + first).json()["fact"] == fact
    assert request("GET", base + "/" + second + "/" + first).status_code == 404
    assert request("GET", index, as_teacher=other).json() == {"reports": []}
    assert request("GET", index + "?class_id=" + cid, as_teacher=other).status_code == 404
    assert request("GET", index, as_teacher=None).status_code == 401
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:growth")
    assert request("GET", index).status_code == 404
