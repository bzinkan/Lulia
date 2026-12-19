"""
Durable, fan-out plan approval.

Approving a plan generates a whole week of materials. Running them sequentially
inside one Inngest step (the old `approve_plan` call) blew past the ~240s Azure
Container Apps ingress limit. Instead this function:

  1. prepare-and-dispatch — create one pending assignment per planned material
     and fire one `assignment/generation.requested` event per material. Each
     material then generates as its own durable `assignment-generation` run
     (its own sub-240s steps, resumable across restarts, independently retried).
  2. poll — tick every 20s, refreshing plan progress, until every material's
     assignment row is terminal (complete/failed). Capped so a stuck material
     can't pin the workflow open forever.
  3. finalize — flip the plan to 'complete'.

The fan-out send is made idempotent via a deterministic Event.id, and the
prepare step re-zips existing assignment rows on retry, so an Inngest step retry
never double-creates rows or double-dispatches.
"""
import asyncio
import logging
from contextlib import closing
from datetime import timedelta

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import owned_job, verified_owner
from src.lms_agents.inngest.threads import in_thread

log = logging.getLogger(__name__)


async def _on_plan_failure(ctx: inngest.Context) -> None:
    data = ctx.event.data
    if isinstance(data, dict) and "event" in data:
        trigger = data["event"]
        if not isinstance(trigger, dict) or trigger.get("name") != "plan/approval.requested":
            return
        data = trigger.get("data")
    if not isinstance(data, dict):
        return

    @in_thread
    def mark_failed():
        from src.lms_agents.tools.db import bind_teacher, get_connection
        owner = verified_owner("plan", data)
        if not owner:
            return False
        with closing(get_connection()) as conn, conn, conn.cursor() as cur:
            bind_teacher(cur, owner)
            cur.execute(
                """UPDATE lesson_plans SET status='failed'
                   WHERE plan_id=%s AND teacher_id=%s AND status='generating'
                   AND class_id IS NOT DISTINCT FROM %s::uuid""",
                (data["plan_id"], owner, data.get("class_id")),
            )
            return bool(cur.rowcount)

    if await ctx.step.run("mark-failed", mark_failed):
        log.error("[Inngest] Plan approval permanently failed")


@inngest_client.create_function(
    fn_id="plan-approval",
    trigger=inngest.TriggerEvent(event="plan/approval.requested"),
    retries=2,
    on_failure=_on_plan_failure,
)
@owned_job("plan")
async def plan_approval(ctx: inngest.Context) -> dict:
    plan_id = ctx.event.data["plan_id"]
    sync_to_classroom = ctx.event.data.get("sync_to_classroom", False)

    # Step 0: a science week's figures, chosen and drawn once, before any material is written (Phase 175). Kept on the
    # plan, so a retry of this step or of the next one finds them and draws nothing again; never raises.
    @in_thread
    def _figures():
        from src.lms_agents.tools import week_figures
        return week_figures.ensure_for_plan(plan_id)

    await ctx.step.run("week-figures", _figures)

    # Step 1: create pending rows + fan out one durable generation per material.
    # The row work blocks on psycopg2, so it runs on a worker thread;
    # the event sends stay on the loop because the client's send is async.
    async def _prepare_and_dispatch():
        from src.lms_agents.crews.planning_crew import prepare_plan_materials
        from src.lms_agents.inngest.functions import unit_recovery
        from src.lms_agents.tools.teacher_guide import event_name
        prep = await asyncio.to_thread(prepare_plan_materials, plan_id, sync_to_classroom)
        materials = prep.get("materials", [])
        for m in materials:
            if m.get("dispatch") is False:
                continue
            if any(m["work_order"].get(key) != ctx.event.data.get(key)
                   for key in ("plan_id", "teacher_id", "class_id")):
                raise inngest.NonRetriableError("Material owner or class differs from the plan")
            # Version the event, not the approved work order. Older runs keep their original step histories.
            data = {"assignment_id": m["assignment_id"], "work_order": m["work_order"]}
            if m.get("source") in ("generate", "generate_fallback") and unit_recovery.eligible(m["work_order"]):
                data["unit_recovery"] = 1
            # Deterministic id → Inngest dedupes if this step ever re-runs.
            await inngest_client.send(
                inngest.Event(
                    name=event_name(m["work_order"]),
                    data=data,
                    id=f"plan-{plan_id}-gen-{m['assignment_id']}",
                )
            )
        return {"total": len(materials)}

    prep = await ctx.step.run("prepare-and-dispatch", _prepare_and_dispatch)
    total = prep.get("total", 0)

    # Step 2..N: poll until every material is terminal, refreshing progress.
    if total:
        for attempt in range(80):  # ~40 min ceiling (80 × 30s)
            @in_thread
            def _check():
                from src.lms_agents.crews.planning_crew import count_plan_terminal
                return count_plan_terminal(plan_id)

            prog = await ctx.step.run(f"check-{attempt}", _check)
            if prog.get("done", 0) >= prog.get("total", 0):
                break
            await ctx.step.sleep(f"wait-{attempt}", timedelta(seconds=30))

    # Final: refresh progress + flip the plan to complete.
    @in_thread
    def _finalize():
        from src.lms_agents.crews.planning_crew import finalize_plan
        return finalize_plan(plan_id)

    final = await ctx.step.run("finalize-plan", _finalize)
    return {"plan_id": plan_id, "status": final["status"], "final": final}
