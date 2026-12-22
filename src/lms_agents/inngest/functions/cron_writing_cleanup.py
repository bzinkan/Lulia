"""Nightly: what students wrote is deleted from Lulia two weeks after feedback was sent, or drafted and never sent."""
import logging
import inngest
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.threads import in_thread

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="cron-writing-cleanup",
    trigger=inngest.TriggerCron(cron="45 3 * * *"),
)
async def writing_cleanup(ctx: inngest.Context) -> dict:
    @in_thread
    def forget():
        from src.lms_agents.tools.classroom_writing import forget_writing
        from src.lms_agents.tools.db import set_maintenance_context
        set_maintenance_context("writing_cleanup")
        emptied = forget_writing()
        log.info(f"[Cron] Writing cleanup: emptied {emptied} pieces of student writing")
        return {"emptied": emptied}

    return await ctx.step.run("forget-writing", forget)
