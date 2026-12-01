"""Evidence Loop and Reteach routes."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.misconception_analyzer import (
    analyze_assignment_misconceptions,
    latest_reteach_recommendations,
    serialize_recommendation,
)

router = APIRouter(prefix="/evidence-loop", tags=["Evidence Loop"])


def _ensure_class_owner(class_id: str, teacher_id: str) -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s::uuid", (class_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row[0])


@router.post("/assignments/{assignment_id}/analyze")
async def analyze_assignment_endpoint(
    assignment_id: UUID,
    class_id: Optional[UUID] = None,
    teacher_id: str = Depends(require_teacher),
):
    if class_id:
        _ensure_class_owner(str(class_id), teacher_id)
    try:
        return serialize_recommendation(
            analyze_assignment_misconceptions(str(assignment_id), teacher_id, str(class_id) if class_id else None))
    except ValueError as e:
        status = 404 if "not found" in str(e).lower() else 400
        raise HTTPException(status_code=status, detail=str(e))


@router.get("/classes/{class_id}/recommendations")
async def list_recommendations_endpoint(
    class_id: str,
    teacher_id: str = Depends(require_teacher),
):
    _ensure_class_owner(class_id, teacher_id)
    return {
        "class_id": class_id,
        "recommendations": [
            serialize_recommendation(row)
            for row in latest_reteach_recommendations(class_id, teacher_id)
        ],
    }
