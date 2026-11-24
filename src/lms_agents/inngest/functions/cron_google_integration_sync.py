"""Dispatch opted-in Google checks around 6 a.m. in each teacher's timezone."""
import logging
from datetime import date

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools.google_integration_sync import SyncError, daily_candidates, refresh_sources

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="cron-google-integration-sync",
    trigger=inngest.TriggerCron(cron="*/15 * * * *"),
)
async def google_integration_sync_cron(ctx: inngest.Context, step: inngest.Step) -> dict:
    from src.lms_agents.tools.google_connections import GoogleConnectionError

    candidates = await step.run("list-opted-in-connections", in_thread(daily_candidates))
    for index, (teacher_id, provider, local_day) in enumerate(candidates):
        async def check() -> dict:
            try:
                return await refresh_sources(teacher_id, provider, daily_day=date.fromisoformat(local_day))
            except (GoogleConnectionError, SyncError) as exc:
                log.info("Google scheduled refresh skipped: %s", exc.code)
                return {"updated": 0, "failed": 1}

        await step.run(f"refresh-{index}", check)
    return {"connections_checked": len(candidates)}
