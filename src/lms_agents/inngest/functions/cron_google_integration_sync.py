"""Dispatch opted-in Google checks around 6 a.m. in each teacher's timezone."""
import asyncio
import logging
from datetime import date

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import verified_owner
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools.db import set_maintenance_context, teacher_scope
from src.lms_agents.tools.google_integration_sync import SyncError, daily_candidates, refresh_sources

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="cron-google-integration-sync",
    trigger=inngest.TriggerCron(cron="*/15 * * * *"),
)
async def google_integration_sync_cron(ctx: inngest.Context, step: inngest.Step) -> dict:
    from src.lms_agents.tools.google_connections import GoogleConnectionError

    @in_thread
    def list_candidates():
        # This maintenance scope expires with the worker thread's context.
        set_maintenance_context("google_refresh")
        return daily_candidates()

    candidates = await step.run("list-opted-in-connections", list_candidates)
    for index, (teacher_id, provider, local_day) in enumerate(candidates):
        async def check(teacher=teacher_id, source=provider, day=local_day) -> dict:
            owner = await asyncio.to_thread(
                verified_owner, "google", {"teacher_id": teacher, "provider": source})
            if not owner:
                return {"updated": 0, "failed": 0}
            try:
                with teacher_scope(owner):
                    return await refresh_sources(owner, source, daily_day=date.fromisoformat(day))
            except (GoogleConnectionError, SyncError) as exc:
                log.info("Google scheduled refresh skipped: %s", exc.code)
                return {"updated": 0, "failed": 1}

        await step.run(f"refresh-{index}", check)
    return {"connections_checked": len(candidates)}
