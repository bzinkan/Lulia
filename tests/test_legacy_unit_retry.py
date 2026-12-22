"""Only a failed, unedited unit material can recover an omitted schedule on retry."""
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.crews import planning_crew as planner
from src.lms_agents.crews.assignment_crew import _work_order_for_storage
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.main import app
from src.lms_agents.tools import db, pack_changes, unit_brief
from tests.test_durable_package import _insert, _sql
from tests.test_failed_package_retry import _status
from tests.test_scan_batches import _auth
from tests.test_unit_brief import _plan


def _legacy():
    data = _plan()
    for day in data["daily_plans"]:
        day.pop("package_schedule")
        day["homework"] = "Label two sides." if day["day"] != "wed" else "No homework tonight."
    data["daily_plans"][1]["procedures"] = [
        {"phase": "Guided practice", "duration_minutes": 21, "description": "Count the sides."},
        {"phase": "Independent application: illustrated quiz", "duration_minutes": 19,
         "description": "Compare the two measures."},
    ]
    return data


@pytest.mark.parametrize("template", ["quiz_test", "homework_packet"])
def test_failed_retry_recovers_only_the_approved_schedule_and_can_retry_a_failed_replacement(monkeypatch, template):
    teacher, room, plan = _insert(_legacy())
    teacher_id = teacher["teacher_id"]
    with db.teacher_scope(teacher_id):
        materials = planner.prepare_plan_materials(plan)["materials"]
    slot = next(m for m in materials if m["template"] == template)
    aid, raw = slot["assignment_id"], slot["work_order"]
    fixed = deepcopy(raw)
    if template == "quiz_test":
        assert raw["assessment_plan"]["minutes"] != 19
        fixed["assessment_plan"]["minutes"] = 19
    else:
        assert "packet_nights" not in raw
        fixed["packet_nights"] = ["mon", "tue"]
    monkeypatch.setattr(planner, "_run_quality_safely", lambda *_: None)
    _sql("UPDATE assignments SET status='complete' WHERE teacher_id=%s AND plan_id=%s", teacher_id, plan)
    _sql("UPDATE assignments SET status='failed' WHERE teacher_id=%s AND assignment_id=%s", teacher_id, aid)
    assert planner.finalize_plan(plan)["status"] == "partial"
    _, approved, data = _status(plan)
    client = TestClient(app, headers=_auth(teacher))
    sent = []

    async def send(event):
        sent.append(event.data["work_order"])
        if len(sent) == 1:
            raise RuntimeError("Simulated dispatch interruption")

    def retry(assignment_id):
        return client.post(f"/api/v1/next-week/{plan}/pack/retry/{assignment_id}", params={"class_id": room})

    def replace_order(assignment_id, replacement):
        _sql("UPDATE assignments SET work_order=%s WHERE assignment_id=%s AND teacher_id=%s",
             Json(replacement), assignment_id, teacher_id)

    # Even the correctly inferred schedule cannot be substituted into the archived original.
    monkeypatch.setattr(inngest_client, "send", send)
    stored = _sql("SELECT work_order FROM assignments WHERE assignment_id=%s AND teacher_id=%s", aid, teacher_id)[0][0]
    replace_order(aid, _work_order_for_storage(fixed))
    assert retry(aid).status_code == 409 and not sent
    replace_order(aid, stored)
    interrupted = retry(aid)
    assert interrupted.status_code == 200 and not interrupted.json()["applied"]
    assert sent == [fixed]
    replacement, = interrupted.json()["changed"]
    replace_order(replacement, {**_work_order_for_storage(fixed), "question_count": 97})
    assert retry(replacement).status_code == 409 and len(sent) == 1
    replace_order(replacement, _work_order_for_storage(fixed))
    result = retry(replacement)
    assert result.status_code == 200 and result.json()["applied"]
    assert sent == [fixed, fixed]
    _, approval_after, current = _status(plan)
    assert approval_after == approved
    assert current["generation_progress"]["build_sig"] == data["generation_progress"]["build_sig"]
    assert current["daily_plans"] == data["daily_plans"]
    assert _sql("SELECT work_order FROM assignments WHERE assignment_id=%s AND teacher_id=%s",
                aid, teacher_id) == [(stored,)]
    with db.teacher_scope(teacher_id):
        assert unit_brief.for_order(fixed)["subject"] == "Mathematics"
        assert unit_brief.for_order({**fixed, "topic": "A different topic"}) is None


def test_legacy_timing_never_infers_missing_or_conflicting_teacher_choices():
    data = _legacy()
    materials = planner._build_plan_work_orders("plan", data, "room", "teacher", "Mathematics", "6")
    quiz = next(m for m in materials if m["template"] == "quiz_test")
    packet = next(m for m in materials if m["template"] == "homework_packet")

    def unchanged(item):
        order = item["work_order"]
        assert pack_changes.legacy_retry_schedule(data, item, order) == order

    day = data["daily_plans"][1]
    day["package_schedule"] = 1
    unchanged(quiz)
    unchanged(packet)
    day.pop("package_schedule")
    day["homework"] = ""
    unchanged(packet)
    data["day_shape"]["assessment_plan"] = {"minutes": 13}
    unchanged(quiz)
    data["day_shape"].pop("assessment_plan")
    source = next(w for w in day["work_orders"] if w["output_template_id"] == "quiz_test")
    source["config"]["teacher_changed"] = True
    unchanged(quiz)
    source["config"].pop("teacher_changed")
    day["procedures"].append({"phase": "Quiz", "duration_minutes": 9})
    unchanged(quiz)
    day["procedures"].pop()
    day["procedures"][-1]["duration_minutes"] = 72
    unchanged(quiz)
