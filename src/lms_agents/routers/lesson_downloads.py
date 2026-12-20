"""Local downloads of the materials already approved and built in Next Week."""
from threading import BoundedSemaphore
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response

from src.lms_agents.tools import lesson_archive, lesson_downloads
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.rate_limit import limiter

router = APIRouter(prefix="/next-week", tags=["Next Week"])
_PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
_RENDERERS = BoundedSemaphore(2)
_CHANGED = "This pack changed. Refresh the file list and try again."


def _error(message, status=409):
    return JSONResponse({"ready": False, "message": message}, status_code=status, headers=_PRIVATE)


@router.get("/{plan_id}/downloads")
@limiter.limit("60/minute")
def download_status(request: Request, plan_id: UUID, class_id: UUID, teacher_id: str = Depends(require_teacher)):
    try:
        kit = lesson_downloads.load(plan_id, teacher_id, class_id)
        return JSONResponse(lesson_archive.summary(kit), headers=_PRIVATE)
    except lesson_downloads.NotFound:
        return _error("Plan not found.", 404)
    except lesson_downloads.Unavailable as exc:
        return _error(str(exc), 200)


@router.get("/{plan_id}/downloads/{audience}.zip")
@limiter.limit("12/minute")
def download_kit(request: Request, plan_id: UUID, class_id: UUID, audience: Literal["class", "practice", "teacher"],
                 revision: str | None = Query(None, pattern=r"^[0-9a-f]{64}$"),
                 teacher_id: str = Depends(require_teacher)):
    if not _RENDERERS.acquire(blocking=False):
        return _error("Other packs are downloading. Please try again shortly.", 429)
    try:
        kit = lesson_downloads.load(plan_id, teacher_id, class_id)
        if (revision or audience == "practice") and revision != kit.revision:
            return _error(_CHANGED)
        data = lesson_archive.archive(kit, teacher=audience == "teacher", practice_only=audience == "practice")
        # No database lease held during rendering. Recheck ownership, approvals and versions
        # before sending a single byte, even if a correction only changed the teacher key.
        if lesson_downloads.load(plan_id, teacher_id, class_id).revision != kit.revision:
            return _error(_CHANGED)
        label = {"teacher": "private-teacher-kit", "class": "class-files", "practice": "practice-only"}[audience]
        name = f"lulia-{kit.plan['week_start_date']}-{label}.zip"
        return Response(data, media_type="application/zip", headers={
            **_PRIVATE, "Content-Disposition": f'attachment; filename="{name}"'})
    except lesson_downloads.NotFound:
        return _error("Plan not found.", 404)
    except lesson_downloads.Unavailable as exc:
        return _error(str(exc))
    finally:
        _RENDERERS.release()
