"""A teacher guide, made by the job runner (Phase 119): its words, the checker's reading, Sunburst's pictures, the pages.

Each part is its own step, so a restart goes on from the last one finished. A guide that cannot be written or changed
says why on its own row, and a change that could not be made leaves the pack with the guide it had.
"""
import logging

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import owned_job
from src.lms_agents.inngest.functions.assignment_generation import _on_assignment_failure, _usage, check_funds_for, publish_material
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools import teacher_guide

log = logging.getLogger(__name__)


def _give_up(wo: dict, aid: str, message: str) -> None:
    from src.lms_agents.crews.assignment_crew import mark_assignment_failed
    from src.lms_agents.crews.planning_crew import replace_plan_progress_assignment

    mark_assignment_failed(aid, message)
    if wo.get("guide_change") and wo.get("plan_id") and wo.get("source_assignment_id"):
        replace_plan_progress_assignment(wo["plan_id"], aid, wo["source_assignment_id"], "kept")


@inngest_client.create_function(
    fn_id="teacher-guide",
    trigger=inngest.TriggerEvent(event=teacher_guide.EVENT),
    idempotency="event.data.assignment_id",
    retries=1,
    concurrency=[inngest.Concurrency(limit=3)],     # each one draws up to four pictures at once
    on_failure=_on_assignment_failure,
)
@owned_job("material")
async def guide_generation(ctx: inngest.Context) -> dict:
    wo, aid = ctx.event.data["work_order"], ctx.event.data["assignment_id"]

    @in_thread
    def _charge():
        return check_funds_for(wo, aid)

    charge = await ctx.step.run("charge-credits", _charge)
    if charge.get("terminal_status"):
        return {"assignment_id": aid, "status": charge["terminal_status"]}
    if charge.get("insufficient") or (charge.get("enforced") and not charge.get("charged") and charge.get("cost", 0) > 0):
        @in_thread
        def _mark_broke():
            _give_up(wo, aid, "insufficient credits")

        await ctx.step.run("mark-insufficient-credits", _mark_broke)
        return {"assignment_id": aid, "status": "failed", "error": "insufficient_credits"}

    @in_thread
    def _write():
        from src.lms_agents.crews.assignment_crew import set_stage
        set_stage(aid, "writing")
        with _usage(wo, aid):
            try:
                return {"guide": teacher_guide.write(teacher_guide.with_source(wo))}
            except teacher_guide.GuideProblem as exc:
                _give_up(wo, aid, str(exc))
                return {"error": str(exc)}

    written = await ctx.step.run("write", _write)
    if written.get("error"):
        return {"assignment_id": aid, "status": "failed", "error": written["error"]}

    @in_thread
    def _check():
        from src.lms_agents.crews.assignment_crew import set_stage
        set_stage(aid, "checking")
        with _usage(wo, aid):
            return teacher_guide.check(wo, written["guide"])

    guide = await ctx.step.run("check", _check)

    @in_thread
    def _draw():
        from src.lms_agents.crews.assignment_crew import set_stage
        set_stage(aid, "rendering")
        with _usage(wo, aid):       # a step's picture is checked by a vision call before it is used (Phase 174)
            return teacher_guide.draw(teacher_guide.with_source(wo), guide)

    art = await ctx.step.run("draw", _draw)

    @in_thread
    def _store():
        return publish_material(aid, teacher_guide.store, wo, guide, art, aid)

    published = await ctx.step.run("store", _store)
    # Old memoized store steps returned only the id.
    return published if isinstance(published, dict) else {"assignment_id": aid, "status": "complete"}
