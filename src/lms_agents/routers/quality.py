"""Artifact quality gate and teacher approval routes."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.content_quality_gate import (
    latest_quality_for_assignment,
    run_quality_for_assignment,
    set_assignment_approval,
)

router = APIRouter(prefix="/assignments", tags=["Quality Gate"])


class ApprovalRequest(BaseModel):
    status: str


@router.post("/{assignment_id}/quality/run")
async def run_quality_endpoint(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher),
):
    try:
        return run_quality_for_assignment(str(assignment_id), teacher_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{assignment_id}/quality")
async def get_quality_endpoint(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher),
):
    result = latest_quality_for_assignment(str(assignment_id), teacher_id)
    if not result:
        return {"assignment_id": str(assignment_id), "status": "missing"}
    return result


@router.put("/{assignment_id}/approval")
async def approve_assignment_endpoint(
    assignment_id: UUID,
    req: ApprovalRequest,
    teacher_id: str = Depends(require_teacher),
):
    try:
        return set_assignment_approval(str(assignment_id), teacher_id, req.status)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
