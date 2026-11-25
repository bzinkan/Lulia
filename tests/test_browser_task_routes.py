"""Exercise the authenticated planner and material executor up to their provider boundaries."""
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.lms_agents.crews import assignment_crew
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.routers import browser_task as routes
from src.lms_agents.tools import auth, browser_task as planner, create_orchestrator as create
from src.lms_agents.tools import launch_limits
from src.lms_agents.tools.google_integration_sync import transaction


@pytest.fixture
def browser(monkeypatch):
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "1")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    app = FastAPI()
    app.include_router(routes.router)
    teacher, other, classroom = (str(uuid4()) for _ in range(3))
    with transaction() as cur:
        for identity in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Pilot teacher')",
                        (identity, identity + "@test.example"))
        cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                    "VALUES (%s,%s,'Math','Math','5','2026-27')", (classroom, teacher))
    def headers(identity):
        return {"Authorization": "Bearer " + auth.make_token(identity, identity + "@test.example")}
    try:
        yield SimpleNamespace(client=TestClient(app), base=f"/lulia/browser-tasks/{classroom}", classroom=classroom,
                              teacher=teacher, headers=headers(teacher), other=headers(other))
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM assignments WHERE class_id=%s AND teacher_id=%s", (classroom, teacher))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))


def test_planning_checks_class_provider_and_quota_before_model(browser, monkeypatch):
    called = Mock(side_effect=AssertionError("Unexpected model call"))
    monkeypatch.setattr(planner, "get_client", called)
    monkeypatch.setattr(planner, "llm_api_key", lambda *_: True)
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: False)
    fact = dict(source="ixl", method="teacher", skill="Comparing fractions", numerator=3, denominator=8,
                target=80, dateFrom="2026-11-01", dateTo="2026-11-12")
    packet = {"message": "Make a warm-up", "fact": fact}
    def post(headers):
        return browser.client.post(browser.base + "/plan", json=packet, headers=headers)
    assert post({}).status_code == 401
    assert post(browser.other).status_code == 404
    monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "ixl")
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:grades")
    assert post(browser.headers).status_code == 404
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:lessons")
    assert post(browser.headers).status_code == 429
    called.assert_not_called()


def test_material_retries_the_same_task_and_passes_reviewed_reference_to_writer(browser, monkeypatch):
    monkeypatch.setattr(create, "match_codes", lambda *a, **kw: [])
    events = []
    async def send(event):
        events.append(event)
        if len(events) == 1:
            raise RuntimeError("Temporary queue failure")
        return [event.id]
    monkeypatch.setattr(inngest_client, "send", send)
    packet = {"operation_id": str(uuid4()), "topic": "Comparing fractions", "format": "exit_ticket",
              "directions": "Use two equal-sized cakes in a ten-minute activity.", "minutes": 10,
              "resource": {"title": "Sharing cakes", "excerpt": "Cut each cake into four equal wedges.",
                           "host": "lessons.example", "reviewed": True}}
    def post(headers, data):
        return browser.client.post(browser.base + "/material", headers=headers, json=data)
    assert post(browser.other, packet).status_code == 404
    with monkeypatch.context() as limited:
        limited.setattr(launch_limits, "check_fresh_cap", Mock(side_effect=launch_limits.DailyCapReached(1, 1)))
        assert post(browser.headers, packet).status_code == 429
        assert not events
    assert post(browser.headers, packet).status_code == 503
    with transaction() as concurrent:
        concurrent.execute("SELECT * FROM create_threads WHERE thread_id=%s FOR UPDATE", (packet["operation_id"],))
        assert post(browser.headers, packet).status_code == 409
    made = post(browser.headers, packet)
    assert made.status_code == 200, made.text
    assert post(browser.headers, packet).json()["assignment_id"] == made.json()["assignment_id"]
    assert len(events) == 2
    assert events[0].id == events[1].id == "browser-material-" + made.json()["assignment_id"]
    assert events[0].data == events[1].data
    captured = Mock(return_value='{"title":"Cake fractions","questions":[]}')
    monkeypatch.setattr(assignment_crew, "_call_claude", captured)
    assignment_crew.run_content_agent(None, events[0].data["work_order"], {})
    writer_prompt = captured.call_args.args[3]
    assert packet["directions"] in writer_prompt
    assert packet["resource"]["excerpt"] in writer_prompt
    assert post(browser.headers, {**packet, "topic": "A different assignment"}).status_code == 409
    # Recover from the assignment committing before its Create thread was updated.
    with transaction() as cur:
        cur.execute("UPDATE create_threads SET context=context-'browser_assignment_id',artifact_ids='{}' "
                    "WHERE thread_id=%s", (packet["operation_id"],))
        cur.execute("UPDATE assignments SET stage='brief' WHERE assignment_id=%s", (made.json()["assignment_id"],))
    assert post(browser.headers, packet).json()["assignment_id"] == made.json()["assignment_id"]
    assert len(events) == 2
    with transaction() as cur:
        cur.execute("UPDATE classes SET archived_at=now() WHERE class_id=%s", (browser.classroom,))
    assert post(browser.headers, packet).status_code == 404


def test_new_review_can_replace_existing_source_and_refunds_invalid_plan(monkeypatch):
    from src.lms_agents.tools.roster_privacy import Roster
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: True)
    give = Mock()
    monkeypatch.setattr(planner.lulia_ask, "_give_call", give)
    resource = dict(title="Original passage", host="site.example", excerpt="Compare the two fractions.", reviewed=True)
    request = dict(resource=resource, message="Find another passage")
    raw = dict(steps=["find_resource"], topic="Fractions", directions="", format="worksheet",
               query="another passage", reply="Choose the new passage.")
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name="propose_task", input=raw)])))
    def plan(**fields):
        return planner.plan("teacher", planner.BrowserRequest(**request, **fields), Roster([]), "2026-11-25", client=client)
    assert plan().steps == ["find_resource"]
    assert plan(reviewed_for_request="find_resource").steps == []
    raw["steps"] = ["unknown"]
    with pytest.raises(planner.PlanningUnavailable) as exc:
        plan()
    assert exc.value.status == 502
    give.assert_called_once()
