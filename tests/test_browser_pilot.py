"""One synthetic teacher command through planning, generation and cost reconciliation."""
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from test_browser_task_routes import browser

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.functions.assignment_generation import _usage
from src.lms_agents.routers import admin, site_work
from src.lms_agents.tools import browser_task, create_orchestrator, llm_usage
from src.lms_agents.tools.google_integration_sync import transaction


def proposal(steps):
    return browser_task.Proposal(steps=steps, topic="Water cycle", format="worksheet", directions="Use a diagram.",
                                 query="", reply="Preparing the next step.")


def test_task_costs_grade_completed_worker_artifacts_and_match_provider_charges(browser, monkeypatch):
    browser.client.app.include_router(admin.router)
    admin_path = "/admin/browser-pilot"
    assert browser.client.get(admin_path, headers=browser.headers).status_code in (401, 403)
    browser.client.app.dependency_overrides[admin.require_admin] = lambda: {"email": "pilot@test.example"}
    monkeypatch.setattr(admin, "log_admin_action", lambda *a: None)
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")
    tid = str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": tid}
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    plan_url = browser.base + "/plan"
    assert browser.client.post(plan_url, headers={**browser.other, "X-Lulia-Browser-Task": tid},
                               json={"message": "Make a worksheet"}).status_code == 404
    response = SimpleNamespace(id="response-" + tid, usage=SimpleNamespace(input_tokens=1000, output_tokens=200))

    def plan(*args, **kwargs):
        llm_usage.record(response, "gpt-5.5", web_search_calls=1)
        return proposal(["make_material"])

    monkeypatch.setattr(browser_task, "plan", plan)
    for _ in range(2):
        assert browser.client.post(plan_url, headers=headers, json={"message": "Make a worksheet"}).is_success
    events = []
    async def send(event):
        events.append(event)
        return [event.id]
    monkeypatch.setattr(inngest_client, "send", send)
    monkeypatch.setattr(create_orchestrator, "match_codes", lambda *a, **kw: [])
    material = browser.client.post(browser.base + "/material", headers=headers, json={
        "operation_id": str(uuid4()), "topic": "Water cycle", "format": "worksheet", "directions": "Use a diagram."})
    assert material.is_success, material.text
    aid = material.json()["assignment_id"]
    worker_order = events[0].data["work_order"]
    assert worker_order["browser_material"]["pilot_task_id"] == tid
    with _usage(worker_order, aid):
        llm_usage.record_gemini(SimpleNamespace(response_id="video-" + tid, usage_metadata=SimpleNamespace(
            prompt_token_count=210, cached_content_token_count=10, candidates_token_count=10, thoughts_token_count=5)),
            "gemini-3.5-flash-lite")

    def report(detail=False):
        res = browser.client.get(admin_path, params={"month": month, "calls": detail})
        assert res.is_success, res.text
        return [row for row in res.json()["rows"] if row["task_id"] == tid]

    def finish(outcome):
        assert browser.client.post(browser.base + "/outcome", headers=headers, json={"outcome": outcome}).is_success

    finish("completed")
    row, = report()
    assert row["outcome"] == "generating" and row["calls"] == 2 and row["artifacts"] == 1
    assert row["web_search_calls"] == 1 and float(row["tool_fees_usd"]) == 0.01
    assert row["input_tokens"] == 1210 and row["output_tokens"] == 215
    assert 0.021 < float(row["metered_usd"]) < 0.022 and row["actual_usd"] is None

    with transaction() as cur:
        cur.execute("UPDATE assignments SET status='complete' WHERE assignment_id=%s", (aid,))
        charge = str(uuid4())
        cur.execute("""INSERT INTO credit_transactions_v2(transaction_id,teacher_id,type,amount,reference_id)
                       VALUES (%s,%s,'generation_charge',-3,%s),(%s,%s,'refund',1,%s)""",
                    (charge, browser.teacher, aid, str(uuid4()), browser.teacher, charge))
    finish("stopped")
    row, = report()
    assert row["outcome"] == "completed" and row["credits_used"] == 2
    assert row["projected_credits"] == 1
    calls = report(True)
    assert {c["provider_response_id"] for c in calls} == {"response-" + tid, "video-" + tid}
    entries = [{"usage_id": c["usage_id"], "billed_usd": "0.0123", "billing_reference": "fixture"} for c in calls]
    def match(entries):
        return browser.client.post(admin_path + "/reconcile", json={"calls": entries})
    assert match(entries[:1] + [{**entries[1], "usage_id": str(uuid4())}]).status_code == 404
    assert all(row["billed_usd"] is None for row in report(True))
    assert match(entries[:1]).is_success and report()[0]["actual_usd"] is None
    assert match(entries).is_success and match(entries).is_success
    assert float(report()[0]["actual_usd"]) == 0.0246
    with _usage(worker_order, aid):
        llm_usage.record_unreported_attempt("gpt-5.5")
    row, = report()
    assert row["calls"] == 3 and row["actual_usd"] is None and row["metered_usd"] is None
    assert row["credits_used"] == 2 and float(row["known_metered_usd"]) > 0
    # A later, free change of appearance can carry the original work-order metadata.
    from src.lms_agents.crews.assignment_crew import create_pending_assignment
    copy = create_pending_assignment({**worker_order, "work_order_id": "copy-" + tid, "source_assignment_id": aid})
    assert report()[0]["artifacts"] == 1
    with transaction() as cur:
        cur.execute("DELETE FROM assignments WHERE assignment_id=%s", (copy,))
        cur.execute("DELETE FROM assignments WHERE assignment_id=%s", (aid,))
    row, = report()
    assert (row["artifacts"], row["outcome"], row["projected_credits"], row["credits_used"]) == (1, "completed", 1, 2)


def test_site_receipt_recovers_command_outcome_without_browser_callback(browser, monkeypatch):
    browser.client.app.include_router(site_work.router)
    monkeypatch.setattr(browser_task, "plan", lambda *a, **kw: proposal(["work_on_site"]))
    tid, run = str(uuid4()), str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": tid}
    assert browser.client.post(browser.base + "/plan", headers=headers, json={"message": "Read the lesson."}).is_success
    receipt = {"host": "lessons.example", "status": "complete", "detail": "Reviewed the lesson."}
    packet = {"run_id": run, "host": receipt["host"], "status": receipt["status"], "receipt": receipt}
    for _ in range(2):
        res = browser.client.post(browser.base + "/site-work/results", headers=headers, json=packet)
        assert res.is_success, res.text
    with transaction() as cur:
        cur.execute("SELECT outcome FROM browser_pilot_tasks WHERE task_id=%s", (tid,))
        assert cur.fetchone()["outcome"] == "completed"


def test_clarification_and_delivered_answer_have_different_completion_counts(browser, monkeypatch):
    from src.lms_agents.tools.browser_pilot_costs import tasks

    for response, expected in [("clarification", "needs_input"), ("answer", "completed")]:
        tid = str(uuid4())
        headers = {**browser.headers, "X-Lulia-Browser-Task": tid}
        plan = proposal([])
        plan.reply_kind = response
        monkeypatch.setattr(browser_task, "plan", lambda *a, **kw: plan)
        assert browser.client.post(browser.base + "/plan", headers=headers, json={"message": "Help."}).is_success
        # A stale client cannot turn a clarification into a fulfilled command.
        assert browser.client.post(browser.base + "/outcome", headers=headers, json={"outcome": "completed"}).is_success
        row = next(r for r in tasks(datetime.now(timezone.utc).strftime("%Y-%m")) if r["task_id"] == tid)
        assert row["outcome"] == expected


def test_preflight_quota_rejection_has_no_provider_cost(browser, monkeypatch):
    from src.lms_agents.tools.browser_pilot_costs import tasks
    tid = str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": tid}
    monkeypatch.setattr(browser_task, "llm_api_key", lambda *_: True)
    monkeypatch.setattr(browser_task.lulia_ask, "_take_call", lambda *_: False)
    res = browser.client.post(browser.base + "/plan", headers=headers, json={"message": "Make a worksheet."})
    assert res.status_code == 429
    row = next(r for r in tasks(datetime.now(timezone.utc).strftime("%Y-%m")) if r["task_id"] == tid)
    assert (row["outcome"], row["calls"], row["metered_usd"], row["actual_usd"]) == ("failed", 0, 0, 0)


def test_late_completion_cannot_overwrite_stop(browser, monkeypatch):
    from src.lms_agents.tools.browser_pilot_costs import tasks
    tid = str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": tid}
    monkeypatch.setattr(browser_task, "plan", lambda *a, **kw: proposal(["work_on_site"]))
    assert browser.client.post(browser.base + "/plan", headers=headers, json={"message": "Read the lesson."}).is_success
    for state in ("stopped", "completed"):
        assert browser.client.post(browser.base + "/outcome", headers=headers, json={"outcome": state}).is_success
    row = next(r for r in tasks(datetime.now(timezone.utc).strftime("%Y-%m")) if r["task_id"] == tid)
    assert row["outcome"] == "stopped"


def test_teacher_cost_report_is_scoped_to_session_and_includes_credit_mode(browser, monkeypatch):
    from src.lms_agents.routers import billing

    browser.client.app.include_router(billing.router)
    monkeypatch.setattr(browser_task, "plan", lambda *a, **kw: proposal(["work_on_site"]))
    monkeypatch.setenv("CREDITS_ENFORCED", "0")
    tid = str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": tid}
    assert browser.client.post(browser.base + "/plan", headers=headers, json={"message": "Review this lesson."}).is_success
    path = "/billing/browser-tasks"
    assert browser.client.get(path).status_code == 401
    response = browser.client.get(path, headers=browser.headers)
    assert response.is_success and response.headers["cache-control"] == "private, no-store"
    own = response.json()
    assert own["credits_enforced"] is False
    row, = own["tasks"]
    assert row["task_id"] == tid and row["projected_credits"] == row["credits_used"] == 0
    assert "teacher_id" not in row and "billing_reference" not in row
    other = browser.client.get(path, headers=browser.other, params={"teacher_id": browser.teacher})
    assert other.is_success and other.json()["tasks"] == []
    assert browser.client.get(path, headers=browser.headers, params={"month": "0000-01"}).status_code == 422
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "0")
    assert browser.client.get(path, headers=browser.headers).status_code == 404
