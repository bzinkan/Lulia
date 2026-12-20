"""Edit a single course's standards from any of its teacher's periods."""
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

from src.lms_agents.routers.classes import get_db
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.course_standards import course_catalog


router = APIRouter(prefix="/classes", tags=["Courses"])


class CourseSelection(BaseModel):
    standard_ids: list[UUID]
    tier: Literal["state", "national"] = "state"


def _catalog(cur, teacher_id, class_id, state_code, include_available):
    catalog = course_catalog(cur, teacher_id, str(class_id), state_code, include_available=include_available)
    if catalog is None:
        raise HTTPException(404, "Studio course not found.")
    return catalog


@router.get("/{class_id}/course-standards")
def get_course_standards(class_id: UUID, state_code: Optional[str] = Query(None, pattern="^[A-Z]{2}$"),
                         include_available: bool = False, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        return _catalog(cur, teacher_id, class_id, state_code, include_available)


@router.put("/{class_id}/course-standards")
def set_course_standards(class_id: UUID, selection: CourseSelection, state_code: Optional[str] = Query(None, pattern="^[A-Z]{2}$"),
                         teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        catalog = _catalog(cur, teacher_id, class_id, state_code, True)
        selected = {str(key) for key in selection.standard_ids}
        if not catalog["state_code"]:
            raise HTTPException(422, "Choose a state before saving course standards.")
        if selected and selection.tier != catalog["available_tier"]:
            raise HTTPException(422, "Choose the available framework for this course’s standards.")
        allowed = {row["standard_id"] for row in catalog["available_standards"]}
        for saved, change in catalog.get("course_evidence", {}).get("updates", {}).items():
            if saved in selected and change["standard_id"] in selected:
                raise HTTPException(422, "Choose only one version of each standard.")
            allowed.add(change["standard_id"])
        if selected - allowed:
            raise HTTPException(422, "Choose high school standards from the available framework and subject.")
        cur.execute("""
            INSERT INTO course_standard_selections (course_id, state_code, standard_ids)
            VALUES (%s, %s, %s::uuid[])
            ON CONFLICT (course_id, state_code) DO UPDATE SET standard_ids = EXCLUDED.standard_ids
        """, (catalog["course_id"], catalog["state_code"], sorted(selected)))
        conn.commit()
        return _catalog(cur, teacher_id, class_id, state_code, False)
