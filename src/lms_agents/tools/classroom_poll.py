"""Check watched Classroom assignments using submission status alone.

The teacher-facing work detail also opens files and reads quiz responses. Never
use it here. Only the watch store sees the results of a background check.
"""
import asyncio
import logging

from src.lms_agents.tools import classroom_watch, google_connections
from src.lms_agents.tools.classroom_work import _submissions_url
from src.lms_agents.tools.db import bind_google_scheduler
from src.lms_agents.tools.google_integration_sync import SyncError, api_for, transaction

log = logging.getLogger(__name__)

FIELDS = "nextPageToken,studentSubmissions(id,state,late,submissionHistory(stateHistory(state,stateTimestamp)))"
MAX_WATCHES = 10


def candidates() -> list[str]:
    """Discover only teacher IDs. Reload each teacher's eligible watches in their own scope."""
    if not google_connections.provider_enabled("classroom"):
        return []
    with transaction() as cur:
        bind_google_scheduler(cur)
        cur.execute("SELECT teacher_id::text FROM security.classroom_watch_teachers() LIMIT 500")
        return [row["teacher_id"] for row in cur.fetchall()]


async def _statuses(teacher_id: str, watch: dict) -> list[dict]:
    # Classroom treats "-" as every assignment in the course.
    if not watch["coursework_id"] or watch["coursework_id"] == "-":
        raise SyncError("invalid_work", "A single Classroom assignment is required.")
    api = await api_for(teacher_id, "classroom", expected_revision=watch["revision"])

    async def current():
        # Check before each page, including after a token refresh or an unlink.
        due = await asyncio.to_thread(classroom_watch.due, teacher_id)
        return any(row["watch_id"] == watch["watch_id"] and row["version"] == watch["version"]
                   and row["revision"] == watch["revision"] for row in due)

    api.check_current = current
    rows = await api.pages(_submissions_url(watch["course_id"], watch["coursework_id"]),
                           "studentSubmissions", {"pageSize": 100, "fields": FIELDS})
    if any(not isinstance(row, dict) or not row.get("id") or not row.get("state") for row in rows):
        raise SyncError("incomplete", "Classroom returned incomplete submission status.")
    return rows


async def poll_teacher(teacher_id: str) -> dict:
    """One bounded step, oldest due first. A failed page must never count as an empty class."""
    counts = {"checked": 0, "failed": 0}
    if not google_connections.provider_enabled("classroom"):
        return counts
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 35
    watches = await asyncio.to_thread(classroom_watch.due, teacher_id)
    for watch in watches[:MAX_WATCHES]:
        if loop.time() >= deadline:
            break
        try:
            async with asyncio.timeout(15):
                submissions = await _statuses(teacher_id, watch)
        except (SyncError, google_connections.GoogleConnectionError, TimeoutError) as exc:
            if getattr(exc, "code", None) == "stale":
                continue
            submissions = None
            log.info("Classroom status check failed (%s)", getattr(exc, "code", "timeout"))
        if await asyncio.to_thread(classroom_watch.record_poll, teacher_id, watch, submissions):
            counts["failed" if submissions is None else "checked"] += 1
    return counts
