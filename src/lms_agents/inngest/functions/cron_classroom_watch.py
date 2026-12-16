"""Dispatch due hourly Classroom status checks in small batches."""
import asyncio
import logging

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import verified_owner
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools import classroom_poll
from src.lms_agents.tools.db import set_maintenance_context, teacher_scope


@inngest_client.create_function(
    fn_id="cron-classroom-watch",
    trigger=inngest.TriggerCron(cron="*/5 * * * *"),
    concurrency=[inngest.Concurrency(limit=1)],
    retries=1,
)
async def classroom_watch_cron(ctx: inngest.Context) -> dict:
    @in_thread
    def list_teachers():
        set_maintenance_context("google_refresh")
        return classroom_poll.candidates()

    async def check(teacher_id):
        owner = await asyncio.to_thread(verified_owner, "classroom_watch", {"teacher_id": teacher_id})
        if not owner:
            return {"checked": 0, "failed": 0}
        with teacher_scope(owner):
            return await classroom_poll.poll_teacher(owner)

    teachers = await ctx.step.run("watch-teachers", list_teachers)
    totals = {"checked": 0, "failed": 0}
    for index, teacher in enumerate(teachers):
        # Checkpoints contain counts only, never submission information.
        counts = await ctx.step.run(f"check-{index}", check, teacher)
        for key in totals:
            totals[key] += counts[key]
    logging.getLogger(__name__).info("classroom_watch_completed", extra=totals)
    return totals
