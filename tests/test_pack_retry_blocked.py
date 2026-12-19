"""A blocking QA finding is not a generation failure or permission to overwrite a teacher's work."""
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.crews import planning_crew as planner
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.main import app
from src.lms_agents.tools import credit_manager
from tests.test_durable_package import _ctx, _data, _insert, _offline, assignment_generation
from tests.test_failed_package_retry import _status
from tests.test_print_for_class import _sql
from tests.test_scan_batches import _auth, _register


BLOCK = {"approved": False, "score": 63, "defects": [
    {"severity": "blocking", "kind": "picture_mismatch", "what": "PRIVATE_REVIEW_DETAILS"}]}


@pytest.fixture
def blocked(monkeypatch):
    data = _data()
    warm = next(w for w in data["daily_plans"][0]["work_orders"] if w["output_template_id"] == "warm_up")
    warm["config"].update(question_count=2, count_from="teacher")
    warm["difficulty_distribution"] = {"easy": 2, "medium": 2, "hard": 0}
    owner, room, plan = _insert(data)
    items = planner.prepare_plan_materials(plan)["materials"]
    job = next(m for m in items if m["template"] == "warm_up")
    aid = job["assignment_id"]
    assert job["work_order"]["question_count"] == 2
    assert job["work_order"]["difficulty_distribution"] == warm["difficulty_distribution"]
    monkeypatch.setattr(planner, "_run_quality_safely", lambda *_: None)
    monkeypatch.setattr(inngest_client, "send", lambda *_: pytest.fail("unexpected dispatch"))
    _sql("UPDATE assignments SET status='complete' WHERE plan_id=%s", plan)
    # The worker scales the approved split to the two questions the teacher actually asked for.
    _sql("""UPDATE assignments SET qa_report=%s, work_order=jsonb_set(work_order,'{difficulty_distribution}',%s)
            WHERE assignment_id=%s""", Json(BLOCK), Json({"easy": 1, "medium": 1}), aid)
    assert planner.finalize_plan(plan)["status"] == "complete"
    return TestClient(app, headers=_auth(owner)), room, plan, job


def _view(client, plan, aid):
    response = client.get(f"/api/v1/next-week/{plan}")
    assert response.status_code == 200 and "PRIVATE_REVIEW_DETAILS" not in response.text
    return next(item for item in response.json()["assignments"] if item["assignment_id"] == aid)


def _post(client, plan, room, aid):
    return client.post(f"/api/v1/next-week/{plan}/pack/retry/{aid}", params={"class_id": room})


def test_blocked_original_retries_only_one_approved_order_and_gets_a_fresh_review(monkeypatch, blocked):
    client, room, plan, job = blocked
    aid = job["assignment_id"]
    current, calls, prompts = {}, [], []
    _offline(monkeypatch, current, prompts)
    item = _view(client, plan, aid)
    assert item["status"] == "complete" and item["release_blocked"] and item["can_retry_blocked"]
    _, approved, before = _status(plan)
    originals = _sql("SELECT assignment_id,xmin::text FROM assignments WHERE plan_id=%s ORDER BY 1", plan)

    async def send(message):
        calls.append(deepcopy(message.data))
        current.update(kind="warm_up", order=deepcopy(message.data["work_order"]))
        result = await assignment_generation._handler(_ctx(message))
        assert result["status"] == "complete"

    monkeypatch.setattr(inngest_client, "send", send)
    response = _post(client, plan, room, aid)
    assert response.status_code == 200 and response.json()["applied"]
    changed, = response.json()["changed"]
    assert changed != aid and calls == [{"assignment_id": changed, "work_order": job["work_order"]}]
    assert any(role == "qa" for _, role, _ in prompts)
    assert response.json()["pack"]["status"] == "complete"
    assert not _view(client, plan, changed).get("release_blocked")
    assert _status(plan)[1] == approved
    after = _status(plan)[2]
    assert after["daily_plans"] == before["daily_plans"]
    assert after["generation_progress"]["build_sig"] == before["generation_progress"]["build_sig"]
    for key in ("assignments", "materials"):
        old = before["generation_progress"][key]
        new = after["generation_progress"][key]
        assert [entry["assignment_id"] for entry in new] == [
            changed if entry["assignment_id"] == aid else entry["assignment_id"] for entry in old]
    assert originals == _sql("SELECT assignment_id,xmin::text FROM assignments WHERE plan_id=%s AND assignment_id<>%s "
                             "ORDER BY 1", plan, changed)
    assert _sql("SELECT status,qa_report FROM assignments WHERE assignment_id=%s", aid) == [("complete", BLOCK)]
    assert _post(client, plan, room, aid).status_code == 409
    # A replacement with another blocker stays held for review. No second automatic or manual QA retry.
    _sql("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(BLOCK), changed)
    retried = _view(client, plan, changed)
    assert retried["release_blocked"] and not retried.get("can_retry_blocked")
    assert _post(client, plan, room, changed).status_code == 409 and len(calls) == 1


@pytest.mark.parametrize("change", [
    "visibility='public'", "approved_at=NOW()", "approval_status='approved'", "version=2", "use_count=1",
    "key_corrections='{\"1\": \"changed\"}'", "google_classroom_id='sent'",
    "work_order=work_order || '{\"question_count\":3}'::jsonb",
    "work_order=work_order || '{\"difficulty_distribution\":{\"easy\":2}}'::jsonb",
    "work_order=work_order || '{\"difficulty_distribution\":{\"easy\":true,\"medium\":1}}'::jsonb",
    "qa_report=qa_report || '{\"refine\":{}}'::jsonb",
])
def test_edited_used_and_published_materials_stay_held_without_retry(blocked, change):
    client, room, plan, job = blocked
    aid = job["assignment_id"]
    _sql(f"UPDATE assignments SET {change} WHERE assignment_id=%s", aid)
    current = _view(client, plan, aid)
    assert current["release_blocked"] and not current.get("can_retry_blocked")
    before = _status(plan)
    assert _post(client, plan, room, aid).status_code == 409
    assert _status(plan) == before


def test_unowned_stale_used_and_nonblocking_materials_cannot_dispatch(blocked, monkeypatch):
    client, room, plan, job = blocked
    aid = job["assignment_id"]
    before = _status(plan)
    other = TestClient(app, headers=_auth(_register("retry-blocked-other")))
    assert _post(other, plan, room, aid).status_code == 404
    assert _post(client, plan, str(uuid4()), aid).status_code == 404
    with monkeypatch.context() as patch:
        def exhausted(*args):
            raise credit_manager.InsufficientCredits(1, 0)
        patch.setattr(credit_manager, "check_generation_funds", exhausted)
        assert _post(client, plan, room, aid).status_code == 402
    assert _status(plan) == before
    assert _view(client, plan, aid)["can_retry_blocked"]
    for report in ({"approved": False, "score": 0}, {"defects": [{"severity": "minor"}]}, {"approved": True}):
        _sql("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(report), aid)
        assert not _view(client, plan, aid).get("can_retry_blocked")
        assert _post(client, plan, room, aid).status_code == 409
    _sql("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(BLOCK), aid)
    altered = deepcopy(before[2])
    altered["daily_plans"][0]["topic"] = "A different lesson"
    _sql("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(altered), plan)
    assert not _view(client, plan, aid).get("can_retry_blocked")
    assert _post(client, plan, room, aid).status_code == 409
    _sql("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(before[2]), plan)
    assert _view(client, plan, aid)["can_retry_blocked"]
    _sql("INSERT INTO assignment_events (assignment_id,teacher_id,kind) VALUES (%s,%s,'pdf')",
         aid, job["work_order"]["teacher_id"])
    assert _post(client, plan, room, aid).status_code == 409
    assert _status(plan) == before


@pytest.mark.parametrize("linked", ["support", "graded", "reused"])
def test_protect_linked_copies_and_teacher_use_even_after_preflight(blocked, linked):
    client, room, plan, job = blocked
    aid = job["assignment_id"]
    assert _view(client, plan, aid)["can_retry_blocked"]
    if linked == "support":
        _sql("""UPDATE assignments SET source_assignment_id=%s
                WHERE plan_id=%s AND output_template_id='worksheet'""", aid, plan)
    elif linked == "graded":
        _sql("INSERT INTO gradebook_columns (teacher_id,class_id,assignment_id) VALUES (%s,%s,%s)",
             job["work_order"]["teacher_id"], room, aid)
    else:
        _sql("INSERT INTO assignment_reuses (assignment_id,class_id) VALUES (%s,%s)", aid, room)
    before = _status(plan)
    assert _post(client, plan, room, aid).status_code == 409
    assert not _view(client, plan, aid).get("can_retry_blocked")
    assert _status(plan) == before


@pytest.mark.parametrize("grade,subject", [("7", "Math"), ("6", "Science")])
def test_class_change_revokes_retry_before_spending(blocked, monkeypatch, grade, subject):
    client, room, plan, job = blocked
    aid = job["assignment_id"]
    assert _view(client, plan, aid)["can_retry_blocked"]
    before = _status(plan)
    originals = _sql("SELECT assignment_id,xmin::text FROM assignments WHERE plan_id=%s ORDER BY 1", plan)
    monkeypatch.setattr(credit_manager, "check_generation_funds", lambda *_: pytest.fail("unexpected funds check"))
    _sql("UPDATE classes SET grade_level=%s, subject=%s WHERE class_id=%s AND teacher_id=%s",
         grade, subject, room, job["work_order"]["teacher_id"])
    # A stale tab may submit without fetching the updated eligibility first.
    assert _post(client, plan, room, aid).status_code == 409
    current = _view(client, plan, aid)
    assert current["release_blocked"] and not current.get("can_retry_blocked")
    assert _status(plan) == before
    assert _sql("SELECT assignment_id,xmin::text FROM assignments WHERE plan_id=%s ORDER BY 1", plan) == originals
