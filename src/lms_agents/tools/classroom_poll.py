"""Check Classroom turn-ins, authorized Slides answer boxes and optional Forms metadata.

The teacher-facing work detail also opens files and reads quiz responses. Never
use it here. Only the watch store sees the results of a background check.
"""
import asyncio
import logging

from src.lms_agents.tools import classroom_watch, google_connections
from src.lms_agents.tools.classroom_work import _responses, _submissions_url
from src.lms_agents.tools.db import bind_google_scheduler
from src.lms_agents.tools.form_answers import response_time
from src.lms_agents.tools.google_integration_sync import SyncError, api_for, transaction

log = logging.getLogger(__name__)

_STATUS = "id,state,late,submissionHistory(stateHistory(state,stateTimestamp))"
FIELDS = f"nextPageToken,studentSubmissions({_STATUS})"
FORM_FIELDS = ("responseId", "createTime", "lastSubmittedTime")
SLIDE_FIELDS = f"nextPageToken,studentSubmissions({_STATUS},assignmentSubmission(attachments(driveFile(id,alternateLink))))"
MAX_WATCHES = 10


def candidates() -> list[str]:
    """Discover only teacher IDs. Reload each teacher's eligible watches in their own scope."""
    if not google_connections.provider_enabled("classroom"):
        return []
    with transaction() as cur:
        bind_google_scheduler(cur)
        cur.execute("SELECT teacher_id::text FROM security.classroom_watch_teachers() LIMIT 500")
        return [row["teacher_id"] for row in cur.fetchall()]


async def _form_statuses(api, form_id: str) -> list[dict]:
    """A partial result must not erase alerts. Keep Google's original timestamp precision."""
    try:
        rows = await _responses(api, form_id, ",".join(FORM_FIELDS))
    except TypeError:  # Invalid response list, e.g. a null page.
        raise SyncError("incomplete", "Google Forms returned incomplete response status.") from None

    found = {}
    for row in rows:
        key = row.get("responseId") if isinstance(row, dict) else None
        if not isinstance(key, str) or not key.strip():
            raise SyncError("incomplete", "Google Forms returned an incomplete response id.")
        # A teacher opening the quiz can see answers. The watch stores only submission metadata.
        status = {name: row[name] for name in FORM_FIELDS if name in row}
        created = status.get("createTime", status.get("lastSubmittedTime"))
        submitted = status.get("lastSubmittedTime", created)
        start, end = response_time(created), response_time(submitted)
        if not start or not end or end < start:
            raise SyncError("incomplete", "Google Forms returned an invalid submission time.")
        if key in found and found[key] != status:
            raise SyncError("incomplete", "Google Forms returned conflicting response status.")
        found[key] = status
    return list(found.values())


async def _statuses(teacher_id: str, watch: dict) -> list[dict] | tuple[list[dict], int, bool]:
    # Classroom treats "-" as every assignment in the course.
    if not watch["coursework_id"] or watch["coursework_id"] == "-":
        raise SyncError("invalid_work", "A single Classroom assignment is required.")
    form_id = watch.get("form_id")
    if form_id:
        if not watch.get("drive_revision") or not google_connections.provider_enabled("drive"):
            raise SyncError("drive_required", "Reconnect Google Drive to check this Form.")
        api = await api_for(teacher_id, "drive", expected_revision=watch["drive_revision"])
    else:
        api = await api_for(teacher_id, "classroom", expected_revision=watch["revision"])

    async def current():
        # Recheck the watch, file selection and both connection revisions before each page.
        return watch in await asyncio.to_thread(classroom_watch.due, teacher_id)

    api.check_current = current
    if form_id:
        return await _form_statuses(api, form_id)

    direct = watch.get("slides_direct") and google_connections.provider_enabled("drive")
    rows = await api.pages(_submissions_url(watch["course_id"], watch["coursework_id"]),
                           "studentSubmissions", {"pageSize": 100, "fields": SLIDE_FIELDS if direct else FIELDS})
    if any(not isinstance(row, dict) or not row.get("id") or not row.get("state") for row in rows):
        raise SyncError("incomplete", "Classroom returned incomplete submission status.")
    if direct:
        from src.lms_agents.tools import classroom_work, slides_watch
        try:
            drive = await api_for(teacher_id, "drive", expected_revision=watch["drive_revision"])
            drive.check_current = current
            drive.max_bytes = classroom_work.MAX_COPY_BYTES
            cursor, failed = await slides_watch.inspect_copies(teacher_id, watch, api, drive, rows)
        except (SyncError, google_connections.GoogleConnectionError) as exc:
            if exc.code == "stale":
                raise
            cursor, failed = 0, True
        return rows, cursor, failed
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
            async with asyncio.timeout(32 if watch.get("slides_direct") else 15):
                submissions = await _statuses(teacher_id, watch)
        except (SyncError, google_connections.GoogleConnectionError, TimeoutError) as exc:
            if getattr(exc, "code", None) == "stale":
                continue
            submissions = None
            log.info("Classroom status check failed (%s)", getattr(exc, "code", "timeout"))
        if await asyncio.to_thread(classroom_watch.record_poll, teacher_id, watch, submissions):
            failed = submissions is None or (isinstance(submissions, tuple) and submissions[2])
            counts["failed" if failed else "checked"] += 1
    return counts
