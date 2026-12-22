"""Retry exactly the approved, still-failed job. Never repeat the approval worker."""
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.crews import planning_crew as planner
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.main import app
from src.lms_agents.tools import credit_manager, key_terms, launch_limits, pack_changes, teacher_guide, topic_deck
from tests.test_durable_package import (_ctx, _data, _insert, _offline, assignment_generation,
                                        guide_generation, key_terms_generation, slides_generation)
from tests.test_print_for_class import _sql
from tests.test_scan_batches import _auth, _register


def _failed(monkeypatch, template="worksheet", *, all_failed=False):
    data = _data()
    data["collection_versions"] = {"mon": {"worksheet": ["504_extended_time"]}}
    owner, room, plan = _insert(data)
    items = planner.prepare_plan_materials(plan)["materials"]
    selected = next(m for m in items if m["template"] == template)
    aid = selected["assignment_id"]
    monkeypatch.setattr(planner, "_run_quality_safely", lambda *_: None)
    _sql("UPDATE assignments SET status=%s WHERE plan_id=%s", "failed" if all_failed else "complete", plan)
    _sql("UPDATE assignments SET status='failed' WHERE assignment_id=%s", aid)
    assert planner.finalize_plan(plan)["status"] == ("failed" if all_failed else "partial")
    url = f"/api/v1/next-week/{plan}/pack/retry/{aid}"
    return TestClient(app, headers=_auth(owner)), url, room, plan, selected


def _status(plan):
    return _sql("SELECT status,approved_at,plan_data FROM lesson_plans WHERE plan_id=%s", plan)[0]


@pytest.mark.parametrize("kind,event,handler", [
    ("worksheet", "assignment/generation.requested", assignment_generation),
    ("teacher_guide", teacher_guide.EVENT, guide_generation),
    ("slide_deck", topic_deck.EVENT, slides_generation),
    ("key_terms", key_terms.EVENT, key_terms_generation),
])
def test_one_reviewed_job_reaches_its_real_offline_worker(monkeypatch, kind, event, handler):
    current, prompts, calls = {}, [], []
    _offline(monkeypatch, current, prompts)
    client, url, room, plan, selected = _failed(monkeypatch, kind)
    parent = selected["assignment_id"]
    _, approved, before = _status(plan)
    snapshots = _sql("SELECT assignment_id, xmin::text FROM assignments WHERE plan_id=%s ORDER BY 1", plan)

    async def send(message):
        # Keep the dispatched request before the handler annotates its private copy.
        calls.append(deepcopy(message))
        order = message.data["work_order"]
        current.update(kind=kind, order=deepcopy(order))
        result = await handler._handler(_ctx(message))
        assert result["status"] == "complete"

    monkeypatch.setattr(inngest_client, "send", send)
    result = client.post(url, params={"class_id": room})
    assert result.status_code == 200, result.text
    response = result.json()
    assert response["applied"] and len(calls) == 1, response["reply"]
    changed, = response["changed"]
    assert changed != parent and calls[0].id == f"pack-{plan}-retry-{changed}"
    assert calls[0].name == event
    assert calls[0].data == {"assignment_id": changed, "work_order": selected["work_order"]}
    assert response["pack"]["status"] == "complete"
    assert _status(plan)[1] == approved and _status(plan)[2]["daily_plans"] == before["daily_plans"]
    assert _sql("SELECT status FROM assignments WHERE assignment_id=%s", parent) == [("failed",)]
    assert snapshots == _sql("""SELECT assignment_id,xmin::text FROM assignments WHERE plan_id=%s
                                AND assignment_id=ANY(%s::uuid[]) ORDER BY 1""", plan, [x[0] for x in snapshots])
    after = _status(plan)[2]["generation_progress"]
    assert after["build_sig"] == before["generation_progress"]["build_sig"]
    for key in ("materials", "assignments"):
        ids = [m["assignment_id"] for m in before["generation_progress"][key]]
        assert [m["assignment_id"] for m in after[key]] == [changed if i == parent else i for i in ids]
    if kind == "worksheet":
        assert _sql("SELECT work_order->>'week_version_profile' FROM assignments WHERE source_assignment_id=%s",
                    changed) == [("504_extended_time",)]
    assert client.post(url, params={"class_id": room}).status_code == 409 and len(calls) == 1


def test_refuse_unowned_stale_shared_and_modified_jobs_without_dispatch(monkeypatch):
    client, url, room, plan, selected = _failed(monkeypatch)
    aid = selected["assignment_id"]
    other = TestClient(app, headers=_auth(_register("retry-other")))
    monkeypatch.setattr(inngest_client, "send", lambda *a: pytest.fail("must not enqueue"))
    group = {"class_id": room}
    _, _, data = _status(plan)
    before = _sql("SELECT count(*) FROM assignments WHERE plan_id=%s", plan)
    complete = next(m["assignment_id"] for m in data["generation_progress"]["materials"] if m["assignment_id"] != aid)
    assert other.post(url, params=group).status_code == 404
    assert client.post(url, params={"class_id": str(uuid4())}).status_code == 404
    assert client.post(url).status_code == 422
    assert client.post(url.replace(aid, complete), params=group).status_code == 409
    _sql("UPDATE assignments SET visibility='class' WHERE assignment_id=%s", aid)
    assert client.post(url, params=group).status_code == 409
    _sql("UPDATE assignments SET visibility='private', status='complete' WHERE assignment_id=%s", aid)
    assert client.post(url, params=group).status_code == 409
    _sql("UPDATE assignments SET status='failed' WHERE assignment_id=%s", aid)
    _sql("INSERT INTO gradebook_columns (teacher_id,class_id,assignment_id) VALUES (%s,%s,%s)",
         selected["work_order"]["teacher_id"], room, aid)
    assert client.post(url, params=group).status_code == 409
    _sql("DELETE FROM gradebook_columns WHERE assignment_id=%s", aid)
    altered = deepcopy(data)
    altered["daily_plans"][0]["topic"] = "A different topic"
    _sql("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(altered), plan)
    assert client.post(url, params=group).status_code == 409
    _sql("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(data), plan)
    _sql("UPDATE assignments SET work_order=work_order || %s::jsonb WHERE assignment_id=%s",
         Json({"question_count": 700}), aid)
    assert client.post(url, params=group).status_code == 409
    assert _sql("SELECT count(*) FROM assignments WHERE plan_id=%s", plan) == before


def test_failed_queue_can_retry_new_id_only_and_respects_budgets(monkeypatch):
    client, url, room, plan, selected = _failed(monkeypatch, "task_cards", all_failed=True)
    sent = []
    async def send(message):
        sent.append(message)
        if len(sent) == 1:
            raise RuntimeError("INTERNAL_FAILURE")
    monkeypatch.setattr(inngest_client, "send", send)
    params = {"class_id": room}
    with monkeypatch.context() as patch:
        def exhausted(*args):
            raise launch_limits.DailyCapReached(1, 1)
        patch.setattr(launch_limits, "check_pack_cap", exhausted)
        assert client.post(url, params=params).status_code == 429
    with monkeypatch.context() as patch:
        def insufficient(*args):
            raise credit_manager.InsufficientCredits(2, 0)
        patch.setattr(credit_manager, "check_generation_funds", insufficient)
        assert client.post(url, params=params).status_code == 402
    assert not sent
    result = client.post(url, params=params)
    assert result.status_code == 200 and not result.json()["applied"]
    assert result.json()["pack"]["status"] == "failed" and "INTERNAL_FAILURE" not in result.text
    new_id = result.json()["changed"][0]
    assert client.post(url, params=params).status_code == 409
    new_url = url.replace(selected["assignment_id"], new_id)
    second = client.post(new_url, params=params)
    assert second.status_code == 200 and second.json()["applied"] and second.json()["pack"]["status"] == "generating"
    assert len(sent) == 2 and sent[1].data["work_order"] == selected["work_order"] == sent[0].data["work_order"]
    assert client.post(new_url, params=params).status_code == 409


def test_swap_failure_rolls_back_pending_row(monkeypatch):
    client, url, room, plan, _ = _failed(monkeypatch)
    before = _status(plan)
    count = _sql("SELECT count(*) FROM assignments WHERE plan_id=%s", plan)
    def reject(*args):
        raise pack_changes.PackProblem("Swap failed.")
    monkeypatch.setattr(pack_changes, "_swap", reject)
    assert client.post(url, params={"class_id": room}).status_code == 409
    assert _status(plan) == before and _sql("SELECT count(*) FROM assignments WHERE plan_id=%s", plan) == count
