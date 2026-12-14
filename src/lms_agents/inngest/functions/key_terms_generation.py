"""Key terms for a unit or a lesson, made by the job runner (Phase 184): the words, the checker's reading, the pages.

Each part is its own step, so a restart goes on from the last one finished. A change by message is the same job: it
writes only what the teacher asked for, and the checker reads only what it wrote. A list that cannot be written or
changed says why on its own row, and the one the teacher had is kept.
"""
import logging

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import owned_job
from src.lms_agents.inngest.functions.assignment_generation import _on_assignment_failure, _usage, check_funds_for, publish_material
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools import key_terms

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="key-terms",
    trigger=inngest.TriggerEvent(event=key_terms.EVENT),
    idempotency="event.data.assignment_id",
    retries=1,
    concurrency=[inngest.Concurrency(limit=5)],
    on_failure=_on_assignment_failure,
)
@owned_job("material")
async def key_terms_generation(ctx: inngest.Context) -> dict:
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
            from src.lms_agents.crews.assignment_crew import mark_assignment_failed
            mark_assignment_failed(aid, "insufficient credits")

        await ctx.step.run("mark-insufficient-credits", _mark_broke)
        return {"assignment_id": aid, "status": "failed", "error": "insufficient_credits"}

    @in_thread
    def _write():
        from src.lms_agents.crews.assignment_crew import mark_assignment_failed, set_stage
        set_stage(aid, "writing")
        with _usage(wo, aid):
            try:
                if wo.get("key_terms_change"):
                    content, written = key_terms.change(wo, key_terms.with_source(wo))
                    return {"content": content, "written": sorted(written), "kept_checked": key_terms.was_checked(wo)}
                return {"content": key_terms.write(wo), "written": None}
            except key_terms.KeyTermsProblem as exc:
                mark_assignment_failed(aid, str(exc))
                return {"error": str(exc)}

    written = await ctx.step.run("write", _write)
    if written.get("error"):
        return {"assignment_id": aid, "status": "failed", "error": written["error"]}

    @in_thread
    def _check():
        from src.lms_agents.crews.assignment_crew import mark_assignment_failed, set_stage
        set_stage(aid, "checking")
        numbers = set(written["written"]) if written.get("written") is not None else None
        with _usage(wo, aid):
            try:
                # The words a change kept are as checked as they were: a list nobody could check stays "not checked".
                kept = written.get("kept_checked", True)
                if numbers == set():        # a change that only took words out: nothing new to read
                    return {"content": written["content"], "report": {"checked": kept, "check_these": [], "taken_out": []}}
                content, report = key_terms.check(wo, written["content"], numbers=numbers)
                return {"content": content, "report": {**report, "checked": bool(report.get("checked")) and kept}}
            except key_terms.KeyTermsProblem as exc:
                mark_assignment_failed(aid, str(exc))
                return {"error": str(exc)}

    read = await ctx.step.run("check", _check)
    if read.get("error"):
        return {"assignment_id": aid, "status": "failed", "error": read["error"]}

    @in_thread
    def _store():
        from src.lms_agents.crews.assignment_crew import set_stage
        set_stage(aid, "rendering")
        return publish_material(aid, key_terms.store, wo, read["content"], read["report"], aid)

    published = await ctx.step.run("store", _store)
    return published if isinstance(published, dict) else {"assignment_id": aid, "status": "complete"}
