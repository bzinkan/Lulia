"""Nightly: pictures of scanned pages that could not be read are deleted after two weeks (Phase 133)."""
import logging
import inngest
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.threads import in_thread

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="cron-scan-cleanup",
    trigger=inngest.TriggerCron(cron="30 3 * * *"),
)
async def scan_cleanup(ctx: inngest.Context, step: inngest.Step) -> dict:
    @in_thread
    def forget():
        from src.lms_agents.tools.db import set_maintenance_context
        from src.lms_agents.tools.scan_check import forget_unread
        set_maintenance_context("scan_cleanup")
        deleted = forget_unread()
        log.info(f"[Cron] Scan cleanup: deleted {deleted} pictures of unread pages")
        return {"deleted": deleted}

    return await step.run("forget-unread", forget)
