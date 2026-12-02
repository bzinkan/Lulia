"""Pictures pasted into a chat (Phase 144): keep one, show it again, take it away.

The work is in tools/chat_pictures.py. A picture belongs to the teacher who pasted it: every route reads it
under that teacher's own id, so another teacher's picture is simply not there. Nothing here reads a picture:
that happens once, when the message it goes with is sent. The routes are plain ``def``, because storage is
another machine.
"""
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from src.lms_agents.tools import chat_pictures
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.rate_limit import limiter

log = logging.getLogger(__name__)
router = APIRouter(prefix="/chat-pictures", tags=["Chat pictures"])


def _problem(exc: Exception, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=status)


@router.post("")
@limiter.limit("30/minute")
def keep_picture(request: Request, file: UploadFile = File(...), teacher_id: str = Depends(require_teacher)):
    """Keep one pasted picture. Returns its id. No model sees it until its message is sent."""
    data = file.file.read(chat_pictures.MAX_BYTES + 1)
    try:
        return chat_pictures.save(teacher_id, data)
    except chat_pictures.PictureProblem as exc:
        return _problem(exc)
    except Exception as exc:  # noqa: BLE001
        log.error(f"[ChatPictures] could not keep a picture: {exc}")
        return _problem(ValueError("Lulia couldn't keep that picture. Try again."), 502)


@router.get("/{picture_id}")
def show_picture(picture_id: UUID, size: str = Query("thumb", pattern="^(thumb|full)$"),
                 teacher_id: str = Depends(require_teacher)):
    """The picture itself, for the chat that shows it. Only its own teacher gets it."""
    data = chat_pictures.load(teacher_id, str(picture_id), thumb=size == "thumb")
    if not data:
        return _problem(ValueError(chat_pictures.GONE), 404)
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/{picture_id}")
def remove_picture(picture_id: UUID, teacher_id: str = Depends(require_teacher)):
    """A picture taken off a message before it was sent."""
    chat_pictures.remove(teacher_id, str(picture_id))
    return {"removed": True}
