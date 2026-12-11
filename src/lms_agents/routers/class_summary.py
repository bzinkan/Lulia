"""Teacher review of one sheet in one class."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import RealDictCursor

from src.lms_agents.routers.grading import get_db
from src.lms_agents.tools import class_summary
from src.lms_agents.tools.auth import require_teacher

router = APIRouter(prefix="/class-summaries", tags=["Grading"])


@router.get("/{assignment_id}")
def summary(assignment_id: UUID, class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            return class_summary.build(cur, teacher_id, str(assignment_id), str(class_id))
    except LookupError:
        raise HTTPException(status_code=404, detail="Sheet or class not found.")
