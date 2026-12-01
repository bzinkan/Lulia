"""Grading student slides that were turned in on Google Classroom (Phase 126)."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel

from src.lms_agents.routers.google_integration_sync import Teacher, service_errors
from src.lms_agents.tools import classroom_work

router = APIRouter(prefix="/integrations/google/classroom/work", tags=["Optional Google Integrations"])
GoogleId = Annotated[str, Path(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")]


class ForClass(BaseModel):
    class_id: UUID


@router.get("")
async def list_work(teacher_id: Teacher, class_id: UUID = Query()):
    """The class's Classroom assignments made from Lulia's student slides."""
    with service_errors():
        return await classroom_work.list_work(teacher_id, str(class_id))


@router.get("/{course_id}/{coursework_id}")
async def work_detail(course_id: GoogleId, coursework_id: GoogleId, teacher_id: Teacher, class_id: UUID = Query()):
    with service_errors():
        return await classroom_work.work_detail(teacher_id, str(class_id), course_id, coursework_id)


@router.post("/{course_id}/{coursework_id}/papers/{submission}/grade")
async def grade_paper(course_id: GoogleId, coursework_id: GoogleId, submission: GoogleId, body: ForClass, teacher_id: Teacher):
    """Grade one turned-in copy as a draft. The page asks for them one after another."""
    with service_errors():
        return await classroom_work.grade_paper(teacher_id, str(body.class_id), course_id, coursework_id, submission)


@router.post("/{course_id}/{coursework_id}/scores")
async def send_scores(course_id: GoogleId, coursework_id: GoogleId, body: ForClass, teacher_id: Teacher):
    """Send the approved scores to Classroom as draft grades."""
    with service_errors():
        return await classroom_work.send_scores(teacher_id, str(body.class_id), course_id, coursework_id)
