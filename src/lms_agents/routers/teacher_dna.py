"""Teacher Curriculum DNA routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.teacher_dna import (
    analyze_class_dna,
    current_class_dna,
    update_class_dna,
)

router = APIRouter(prefix="/classes/{class_id}/dna", tags=["Teacher DNA"])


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


class UpdateDnaRequest(BaseModel):
    edits: dict = Field(default_factory=dict)


@router.post("/analyze")
def analyze_dna_endpoint(
    class_id: str,
    teacher_id: str = Depends(require_teacher),
):
    """Analyze uploads/curriculum/class intelligence and persist a DNA summary."""
    _ensure_class_owner(class_id, teacher_id)
    try:
        return analyze_class_dna(class_id, teacher_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("")
def get_dna_endpoint(
    class_id: str,
    teacher_id: str = Depends(require_teacher),
):
    """The class DNA summary, built or brought up to date with what the teacher linked
    and uploaded (Phase 80). Database reads only, so it runs on a worker thread."""
    _ensure_class_owner(class_id, teacher_id)
    try:
        dna = current_class_dna(class_id, teacher_id)
    except ValueError:
        dna = None
    if not dna:
        return {"class_id": class_id, "status": "missing", "summary_json": None}
    return dna


@router.put("")
async def update_dna_endpoint(
    class_id: str,
    req: UpdateDnaRequest,
    teacher_id: str = Depends(require_teacher),
):
    """Save teacher edits/confirmation for the class DNA summary."""
    _ensure_class_owner(class_id, teacher_id)
    return update_class_dna(class_id, teacher_id, req.edits)
