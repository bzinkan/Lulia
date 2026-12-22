"""Durable approved-unit recovery, using real pending rows and no paid calls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import inngest
import pytest

from src.lms_agents.inngest.functions import unit_recovery
from src.lms_agents.tools import db, llm_usage
from tests import test_durable_package as jobs
from tests.test_unit_brief import _plan


worker = import_module("src.lms_agents.inngest.functions.assignment_generation")


@pytest.fixture
def pending(monkeypatch):
    teacher, group, plan_id = jobs._insert(_plan())
    with db.teacher_scope(teacher["teacher_id"]):
        batch = jobs.planner.prepare_plan_materials(plan_id)
    material = next(m for m in batch["materials"] if m["template"] == "worksheet")
    order, aid = material["work_order"], material["assignment_id"]
    jobs._offline(monkeypatch, {"kind": "worksheet", "order": order}, [])
    # Exercise the real publish transaction, replacing only the wallet boundary.
    debit = Mock()
    monkeypatch.setattr(jobs.credit_manager, "credits_enforced", lambda: True)
    monkeypatch.setattr(jobs.credit_manager, "check_generation_funds", Mock())
    monkeypatch.setattr(jobs.credit_manager, "debit_generated_material", debit)
    monkeypatch.setattr(worker, "refund_generation_charge", Mock())
    calls = []

    def attempt(wo, curriculum, brief, style, prior=None, notes=None, **kwargs):
        calls.append(dict(order=deepcopy(wo), prior=prior, usage=llm_usage.current_context()))
        items = jobs._items("worksheet", wo["question_count"])
        draft = dict(content=dict(title="Fresh practice", questions=items), work_order=wo,
                     rubric=dict(total_points=len(items), answer_key=[
                         dict(question_number=q["question_number"], correct_answer=q["answer"], points=1)
                         for q in items]),
                     qa=dict(score=100, approved=True, defects=[]))
        if not calls[-1]["usage"].get("retry_call") or case.exhaust:
            if case.problem == "blocking":
                draft["qa"].update(approved=False, score=60, revision_notes="Correct question 1.",
                                   defects=[dict(severity="blocking", question=1)])
            elif case.problem == "fixed_check":
                draft["qa"].update(approved=False, checks={"structured_visual": {"pass": False}})
            elif case.problem == "assessment_key":
                draft["rubric"]["answer_key"].pop()
            elif case.problem == "question_count":
                draft["content"]["questions"].pop()
            elif case.problem == "minor":
                draft["qa"]["defects"] = [dict(severity="minor")]
        return draft

    monkeypatch.setattr(jobs.crew, "run_one_attempt", attempt)
    event = SimpleNamespace(data=dict(assignment_id=aid, work_order=order, unit_recovery=1))
    case = SimpleNamespace(order=order, aid=aid, plan=plan_id, teacher=teacher["teacher_id"], group=group,
                           ctx=jobs._ctx(event), calls=calls, debit=debit, initial=batch["total"],
                           problem="blocking", exhaust=False)
    return case


@pytest.mark.parametrize("problem", ["blocking", "fixed_check", "assessment_key", "question_count"])
def test_recover_only_the_approved_draft_before_store(pending, problem):
    p = pending
    p.problem = problem
    original = deepcopy(p.order)
    assert asyncio.run(jobs.assignment_generation._handler(p.ctx))["status"] == "complete"
    assert p.ctx.step.ran.count("unit-recovery-v1") == 1
    assert p.ctx.step.ran.count("store") == p.ctx.step.ran.count("format-student") == 1
    recovery = p.calls[-1]
    assert recovery["order"] == original == p.order
    assert recovery["usage"]["assignment_id"] == p.aid and recovery["usage"]["retry_call"]
    assert bool(recovery["prior"]) == (problem in {"blocking", "fixed_check"})
    [(status, qa, files)] = jobs._sql("SELECT status,qa_report,file_paths FROM assignments WHERE assignment_id=%s", p.aid)
    assert status == "complete" and qa["approved"]
    assert qa["unit_recovery"] == {"attempts": 1, "reason": problem}
    assert files["student_html"] and files["answer_key_html"] and "unit_recovery_claim" not in files
    assert jobs._sql("SELECT count(*) FROM assignments WHERE plan_id=%s", p.plan) == [(p.initial,)]
    assert asyncio.run(jobs.assignment_generation._handler(p.ctx)) == {"status": "skipped"}
    p.debit.assert_called_once()
    assert p.debit.call_args.args[-1] == p.aid


def test_only_one_pending_claim_across_workers(pending):
    p = pending

    def claim(_):
        with db.teacher_scope(p.teacher):
            return unit_recovery.claim(p.order, p.aid)

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert sorted(pool.map(claim, range(3))) == [False, False, True]


@pytest.mark.parametrize("recovered", [False, True])
def test_review_claim_cannot_repeat_or_reopen_a_recovery(pending, recovered):
    p = pending
    with db.teacher_scope(str(uuid4())):
        assert not unit_recovery.claim(p.order, p.aid, review=True)
    with db.teacher_scope(p.teacher):
        if recovered:
            assert unit_recovery.claim(p.order, p.aid)
        assert unit_recovery.claim(p.order, p.aid, review=True)
        assert not unit_recovery.claim(p.order, p.aid, review=True)
        assert not unit_recovery.claim(p.order, p.aid)


def test_bad_approval_order_class_and_teacher_cannot_claim(pending):
    p = pending
    with db.teacher_scope(str(uuid4())):
        assert not unit_recovery.claim(p.order, p.aid)
    with db.teacher_scope(p.teacher):
        assert not unit_recovery.claim(dict(p.order, question_count=88), p.aid)
        assert not unit_recovery.claim(dict(p.order, prepared=True), p.aid)
        jobs._sql("UPDATE classes SET grade_level='9' WHERE class_id=%s", p.group)
        assert not unit_recovery.claim(p.order, p.aid)
        jobs._sql("UPDATE classes SET grade_level='6' WHERE class_id=%s", p.group)
        jobs._sql("UPDATE lesson_plans SET approved_at=NULL WHERE plan_id=%s", p.plan)
        assert not unit_recovery.claim(p.order, p.aid)


@pytest.mark.parametrize("mode", ["legacy", "minor", "manual_retry", "expired_funds"])
def test_no_recovery_for_legacy_minor_manual_or_unfunded_jobs(pending, mode, monkeypatch):
    p = pending
    if mode == "legacy":
        del p.ctx.event.data["unit_recovery"]
    if mode == "minor":
        p.problem = "minor"
    if mode == "manual_retry":
        jobs._sql("""UPDATE lesson_plans SET plan_data=jsonb_set(plan_data,
                     '{generation_progress,materials}', (SELECT jsonb_agg(slot || '{"source":"retry"}'::jsonb)
                     FROM jsonb_array_elements(plan_data->'generation_progress'->'materials') slot))
                     WHERE plan_id=%s""", p.plan)
    if mode == "expired_funds":
        monkeypatch.setattr(worker, "check_funds_for", Mock(side_effect=[{}, {"insufficient": True}]))
    if mode in ("manual_retry", "expired_funds"):
        with pytest.raises(inngest.NonRetriableError):
            asyncio.run(jobs.assignment_generation._handler(p.ctx))
        p.debit.assert_not_called()
    else:
        asyncio.run(jobs.assignment_generation._handler(p.ctx))
        assert "unit-recovery-v1" not in p.ctx.step.ran
    assert not any(c["usage"].get("retry_call") for c in p.calls)


def test_rejected_recovery_and_crash_replay_use_terminal_failure_callback(pending):
    p = pending
    p.exhaust = True
    with pytest.raises(inngest.NonRetriableError, match="still needs review"):
        asyncio.run(jobs.assignment_generation._handler(p.ctx))
    with db.teacher_scope(p.teacher):
        assert not unit_recovery.claim(p.order, p.aid)
    assert len(p.calls) == 3 and "store" not in p.ctx.step.ran
    asyncio.run(worker._on_assignment_failure(p.ctx))
    assert jobs._sql("SELECT status, stage FROM assignments WHERE assignment_id=%s", p.aid) == [("failed", None)]
    worker.refund_generation_charge.assert_called_once()
    p.debit.assert_not_called()


def test_recovery_timeout_replaying_completed_steps_never_writes_twice(pending, monkeypatch):
    p = pending
    history = {}
    run = p.ctx.step.run

    async def resume(step_id, action):
        if step_id not in history:
            value = await run(step_id, action)
            if step_id == "unit-recovery-v1":
                raise TimeoutError("lost the reply before the durable receipt")
            history[step_id] = deepcopy(value)
        return deepcopy(history[step_id])

    monkeypatch.setattr(p.ctx.step, "run", resume)
    with pytest.raises(TimeoutError):
        asyncio.run(jobs.assignment_generation._handler(p.ctx))
    with pytest.raises(inngest.NonRetriableError, match="already claimed"):
        asyncio.run(jobs.assignment_generation._handler(p.ctx))
    assert len(p.calls) == 3 and p.ctx.step.ran.count("unit-recovery-v1") == 2
    assert "store" not in p.ctx.step.ran
    p.debit.assert_not_called()


def test_restarting_after_a_saved_recovery_only_repeats_unfinished_steps(pending, monkeypatch):
    p = pending
    history = {}
    run = p.ctx.step.run
    interrupted = False

    async def resume(step_id, action):
        nonlocal interrupted
        if step_id == "format-student" and not interrupted:
            interrupted = True
            raise TimeoutError("restart before rendering")
        if step_id not in history:
            history[step_id] = await run(step_id, action)
        return deepcopy(history[step_id])

    monkeypatch.setattr(p.ctx.step, "run", resume)
    with pytest.raises(TimeoutError):
        asyncio.run(jobs.assignment_generation._handler(p.ctx))
    assert "unit-recovery-v1" in history and "store" not in history
    assert asyncio.run(jobs.assignment_generation._handler(p.ctx))["status"] == "complete"
    assert len(p.calls) == 3 and p.ctx.step.ran.count("unit-recovery-v1") == 1
    p.debit.assert_called_once()


def test_provider_failure_is_not_a_bad_draft(pending, monkeypatch):
    attempt = Mock(side_effect=RuntimeError("Provider grant unavailable"))
    monkeypatch.setattr(jobs.crew, "run_one_attempt", attempt)
    with pytest.raises(RuntimeError, match="grant unavailable"):
        asyncio.run(jobs.assignment_generation._handler(pending.ctx))
    attempt.assert_called_once()
    assert "unit-recovery-v1" not in pending.ctx.step.ran and "store" not in pending.ctx.step.ran
    pending.debit.assert_not_called()


def test_five_day_approval_sends_36_unique_jobs_and_recovers_only_six_bad_drafts(monkeypatch):
    data = jobs._data()
    data["pedagogy_brief"] = _plan()["pedagogy_brief"]
    days = [dict(deepcopy(data["daily_plans"][0]), day=day, date=f"2026-12-{14+i}",
                 homework="Review the packet" if i < 4 else "No homework")
            for i, day in enumerate(("mon", "tue", "wed", "thu", "fri"))]
    request = jobs.package_request.PackageRequest(mode="unit", illustrated=False)
    data["daily_plans"] = jobs.package_request.prepare(days, data["day_shape"], request)
    teacher, group, plan_id = jobs._insert(data)
    current, events, approvals, recoveries = {}, [], [], []
    jobs._offline(monkeypatch, current, [])
    approved = jobs.planner._build_plan_work_orders(plan_id, data, group, teacher["teacher_id"],
                                                    data["subject"], data["grade_level"])
    slots = {m["work_order"]["work_order_id"]: (m["day"], m["template"]) for m in approved}
    affected = {("mon", "homework_packet"), ("tue", "worksheet"), ("wed", "warm_up"),
                ("wed", "worksheet"), ("wed", "task_cards"), ("fri", "quiz_test")}
    handlers = {jobs.teacher_guide.EVENT: jobs.guide_generation, jobs.key_terms.EVENT: jobs.key_terms_generation,
                jobs.topic_deck.EVENT: jobs.slides_generation, "assignment/generation.requested": jobs.assignment_generation}
    generate = jobs.crew.run_one_attempt

    def inject_block(*args, **kwargs):
        draft = generate(*args, **kwargs)
        slot = slots[args[0]["work_order_id"]]
        if slot in affected and not llm_usage.current_context().get("retry_call"):
            if slot[1] == "warm_up":
                draft["qa"] = dict(approved=False, score=40, defects=[{"severity": "blocking", "question": 1}],
                                   revision_notes="Correct question 1.")
            elif slot[1] in ("worksheet", "task_cards"):
                draft["content"]["questions"].pop()
            else:
                draft["rubric"]["answer_key"].pop()
        return draft

    async def send(event):
        if event.name == "plan/approval.requested":
            approvals.append(event)
            return
        events.append(event)
        order = event.data["work_order"]
        assert "unit_recovery" not in order
        assert ("unit_recovery" in event.data) == (event.name == "assignment/generation.requested")
        current.update(kind=order.get("delivery") or order["output_template_id"], order=deepcopy(order))
        ctx = jobs._ctx(event)
        result = await handlers[event.name]._handler(ctx)
        assert result["status"] == "complete"
        if "unit-recovery-v1" in ctx.step.ran:
            recoveries.append(slots[order["work_order_id"]])

    monkeypatch.setattr(jobs.crew, "run_one_attempt", inject_block)
    monkeypatch.setattr(jobs.inngest_client, "send", send)
    client = jobs.TestClient(jobs.app, headers=jobs._auth(teacher))
    response = client.put(f"/api/v1/next-week/{plan_id}/approve", json={"revision": 1})
    assert response.status_code == 200, response.text
    assert len(approvals) == 1 and not events
    result = asyncio.run(jobs.plan_approval._handler(jobs._ctx(approvals[0])))
    assert result["status"] == "complete" and result["final"]["complete"] == 36
    assert len(events) == len({e.id for e in events}) == len({e.data["assignment_id"] for e in events}) == 36
    assert len(recoveries) == 6 and set(recoveries) == affected
    assert jobs._sql("SELECT count(*) FROM assignments WHERE plan_id=%s", plan_id) == [(36,)]
    assert jobs._sql("SELECT count(*) FROM assignments WHERE plan_id=%s AND qa_report?'unit_recovery'",
                     plan_id) == [(6,)]
