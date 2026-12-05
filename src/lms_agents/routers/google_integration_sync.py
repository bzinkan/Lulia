"""Teacher-owned Google sources, recommendations and draft materials."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from src.lms_agents.tools import google_integration_sync as sync
from src.lms_agents.tools import classroom_publication
from src.lms_agents.routers.browser_coaching import require_browser_assistant
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.google_connections import GoogleConnectionError

router = APIRouter(prefix="/integrations/google", tags=["Optional Google Integrations"])
Teacher = Annotated[str, Depends(require_teacher)]
Provider = Literal["drive", "classroom"]


class SourceRequest(BaseModel):
    class_id: UUID
    external_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")


class CourseLink(BaseModel):
    course_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")
    class_ids: list[UUID] = Field(default_factory=list, max_length=20)


class CourseLinksRequest(BaseModel):
    links: list[CourseLink] = Field(min_length=1, max_length=100)


class DraftRequest(BaseModel):
    course_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=1, max_length=300)
    attachment: Literal["link", "pdf", "student_text", "slides"]
    version: int | None = Field(default=None, ge=1)
    due_at: AwareDatetime | None = None


@contextmanager
def service_errors():
    try:
        yield
    except sync.SyncError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code, "message": str(exc)}) from None
    except GoogleConnectionError as exc:
        status, code, message = {
            "disabled": (404, "disabled", "This Google connection is unavailable."),
            "disconnected": (409, "disconnected", "Connect this Google service first."),
            "reconnect": (409, "reconnect", "Reconnect this Google service first."),
            "write_required": (403, "classroom_write_required", "Allow Classroom draft access to continue."),
            "roster_required": (403, "classroom_roster_required", "Allow Lulia to see your Classroom class lists to continue."),
            "stale": (409, "stale", "The Google connection changed. Try again."),
        }.get(exc.code, (502, "google_unavailable", "Google could not finish the request."))
        raise HTTPException(status, detail={"code": code, "message": message}) from None


@router.get("/drive/files")
async def drive_files(teacher_id: Teacher):
    with service_errors():
        return {"files": await sync.list_files(teacher_id)}


@router.get("/classroom/courses")
async def classroom_courses(teacher_id: Teacher):
    with service_errors():
        return {"courses": await sync.list_courses(teacher_id)}


@router.get("/sources")
async def sources(teacher_id: Teacher):
    with service_errors():
        return {"sources": await asyncio.to_thread(sync.list_sources, teacher_id)}


@router.put("/{provider}/sources")
async def add_source(provider: Provider, request: SourceRequest, teacher_id: Teacher):
    with service_errors():
        return {"source": await sync.add_source(teacher_id, provider, str(request.class_id), request.external_id)}


@router.put("/classroom/links")
async def link_courses(request: CourseLinksRequest, teacher_id: Teacher):
    """Every listed course ends with exactly the classes given (none unlinks it)."""
    links = [{"course_id": link.course_id, "class_ids": [str(c) for c in link.class_ids]} for link in request.links]
    with service_errors():
        return {"sources": await sync.link_courses(teacher_id, links)}


class ClassListRequest(BaseModel):
    class_id: UUID | None = None


@router.post("/classroom/class-lists")
async def copy_class_lists(teacher_id: Teacher, request: ClassListRequest | None = None):
    """Add each linked course's students to its Lulia class list (one class, or all)."""
    class_ids = [str(request.class_id)] if request and request.class_id else None
    with service_errors():
        return {"classes": await sync.copy_class_lists(teacher_id, class_ids)}


@router.get("/classroom/class-lists/{class_id}")
async def classroom_class_list(class_id: UUID, teacher_id: Teacher):
    """The linked courses' students for one class, to set beside its list before the teacher saves. Writes nothing."""
    with service_errors():
        return await sync.classroom_class_list(teacher_id, str(class_id))


@router.delete("/sources/{source_id}", status_code=204)
async def remove_source(source_id: UUID, teacher_id: Teacher):
    with service_errors():
        await asyncio.to_thread(sync.remove_source, teacher_id, str(source_id))


@router.post("/{provider}/refresh")
async def refresh(provider: Provider, teacher_id: Teacher):
    with service_errors():
        return await sync.refresh_sources(teacher_id, provider)


@router.post("/sources/{source_id}/refresh")
async def refresh_drive_source(source_id: UUID, teacher_id: Teacher):
    with service_errors():
        return await sync.refresh_sources(teacher_id, "drive", source_id=str(source_id))


@router.get("/sources/{source_id}/pacing")
async def pacing(source_id: UUID, teacher_id: Teacher):
    with service_errors():
        return await asyncio.to_thread(sync.pacing_preview, teacher_id, str(source_id))


@router.get("/sources/{source_id}/calendar")
async def calendar(source_id: UUID, teacher_id: Teacher):
    """Days off read from a Drive school calendar, for review before they are saved."""
    with service_errors():
        return await asyncio.to_thread(sync.drive_calendar, teacher_id, str(source_id))


@router.post("/sources/{source_id}/pacing/use")
async def use_pacing(source_id: UUID, teacher_id: Teacher):
    """Make this Drive pacing sheet the class's pacing map, keeping lesson progress."""
    with service_errors():
        saved = await asyncio.to_thread(sync.use_drive_pacing, teacher_id, str(source_id))
    lessons = sum(len(unit["lessons"]) for unit in saved["units"])
    return {"revision": saved["revision"], "units": len(saved["units"]), "lessons": lessons}


@router.get("/recommendations")
async def recommendations(teacher_id: Teacher, class_id: UUID | None = None):
    with service_errors():
        return {"recommendations": await asyncio.to_thread(sync.recommendations, teacher_id, str(class_id) if class_id else None)}


@router.post("/recommendations/{recommendation_id}/reteach")
async def reteach(recommendation_id: UUID, teacher_id: Teacher):
    """Make a reteach for the Lulia sheet behind a Classroom results card (on the teacher's tap)."""
    with service_errors():
        return await sync.reteach_from_results(teacher_id, str(recommendation_id))


@router.delete("/recommendations/{recommendation_id}", status_code=204)
async def dismiss_recommendation(recommendation_id: UUID, teacher_id: Teacher):
    with service_errors():
        await asyncio.to_thread(sync.dismiss_recommendation, teacher_id, str(recommendation_id))


@router.get("/classroom/drafts")
async def draft_choices(teacher_id: Teacher,
                        assignment_id: Annotated[list[UUID], Query(min_length=1, max_length=60)]):
    """What several materials can send to Classroom, and which are already there. Sends nothing."""
    with service_errors():
        return await asyncio.to_thread(sync.draft_choices, teacher_id, [str(item) for item in assignment_id])


@router.get("/classroom/drafts/{assignment_id}")
async def draft_attachments(assignment_id: UUID, teacher_id: Teacher):
    with service_errors():
        return await asyncio.to_thread(sync.draft_attachments, teacher_id, str(assignment_id))


@router.post("/classroom/drafts/{assignment_id}")
async def draft(assignment_id: UUID, request: DraftRequest, teacher_id: Teacher):
    with service_errors():
        return await sync.create_draft(
            teacher_id, str(assignment_id), request.course_id, request.title, request.attachment, request.version,
            due_at=request.due_at,
        )


class PublicationPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")
    class_id: UUID
    version: int = Field(ge=1)


class PublishReviewed(PublicationPreview):
    preview_id: UUID
    confirmed: Literal[True]


@router.post("/classroom/drafts/{assignment_id}/preview", dependencies=[Depends(require_browser_assistant)])
async def preview_publication(assignment_id: UUID, request: PublicationPreview, teacher_id: Teacher):
    with service_errors():
        return await classroom_publication.preview(
            teacher_id, str(assignment_id), request.course_id, str(request.class_id), request.version)


@router.post("/classroom/drafts/{assignment_id}/publish", dependencies=[Depends(require_browser_assistant)])
async def publish_reviewed(assignment_id: UUID, request: PublishReviewed, teacher_id: Teacher):
    with service_errors():
        return await classroom_publication.publish(
            teacher_id, str(assignment_id), request.course_id, str(request.class_id), request.version,
            str(request.preview_id))


class DraftReconcileRequest(BaseModel):
    course_id: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")
    version: int = Field(ge=1)
    resolution: Literal["found", "not_found"]
    coursework_id: str | None = Field(default=None, min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")
    checked_classroom: Literal[True]


@router.post("/classroom/drafts/{assignment_id}/reconcile")
async def reconcile_draft(assignment_id: UUID, request: DraftReconcileRequest, teacher_id: Teacher):
    with service_errors():
        if (request.resolution == "found") != bool(request.coursework_id):
            raise sync.SyncError("draft_id_required", "Enter an assignment ID only when you found an existing Classroom item.")
        return await sync.reconcile_draft(
            teacher_id, str(assignment_id), request.course_id, request.version,
            request.resolution, request.coursework_id,
        )
