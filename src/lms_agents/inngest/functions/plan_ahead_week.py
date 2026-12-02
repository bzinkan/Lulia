"""A week of a plan made by the job runner (Phase 141): its preview from the class's plan, then its pack.

It runs after the teacher says how the week before went, or when they ask for a week of the plan to be made. Each part is
its own step. What happened is kept on the class (``plan_ahead.record``) for the page to show.
"""
import logging
from datetime import date

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools import plan_ahead

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="plan-ahead-week",
    trigger=inngest.TriggerEvent(event=plan_ahead.EVENT),
    retries=1,
    concurrency=[inngest.Concurrency(limit=2)],
)
async def plan_ahead_week(ctx: inngest.Context, step: inngest.Step) -> dict:
    data = ctx.event.data
    class_id, teacher_id, monday = str(data["class_id"]), str(data["teacher_id"]), date.fromisoformat(data["week_start"])

    @in_thread
    def _preview():
        try:
            return plan_ahead.build_week(class_id, teacher_id, monday)
        except Exception as exc:  # noqa: BLE001 - the page says so; the teacher can make the week by hand
            log.error("[plan-ahead] preview failed for %s %s: %s", class_id, monday, exc)
            return {"error": "Lulia couldn't plan that week. Try again, or plan it on Next Week."}

    made = await step.run("preview", _preview)
    if made.get("error"):
        @in_thread
        def _failed():
            plan_ahead.record(class_id, teacher_id, monday, "failed", made["error"])

        await step.run("record-failed", _failed)
        return {"week": monday.isoformat(), "status": "failed"}

    async def _approve():
        from src.lms_agents.routers.plans import start_plan_generation
        from src.lms_agents.tools.launch_limits import DailyCapReached
        if not plan_ahead.still_ours(teacher_id, class_id, monday, made["plan_id"]):
            return {"error": "The week was planned on the page while Lulia was making it, so Lulia's plan was left as a preview."}
        try:
            await start_plan_generation(made["plan_id"])
        except DailyCapReached as exc:
            return {"error": str(exc)}
        return {"ok": True}

    approved = await step.run("approve", _approve)

    @in_thread
    def _record():
        if approved.get("error"):
            plan_ahead.record(class_id, teacher_id, monday, "failed",
                              f"The week is planned but its sheets weren't made: {approved['error']}", made["plan_id"])
        else:
            plan_ahead.record(class_id, teacher_id, monday, "making", plan_id=made["plan_id"])

    await step.run("record", _record)
    return {"week": monday.isoformat(), "plan_id": made["plan_id"], "status": "failed" if approved.get("error") else "making"}
