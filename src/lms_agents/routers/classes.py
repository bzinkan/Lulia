"""Classes CRUD routes — per-class context isolation for multi-grade teachers."""
import os
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.grade_levels import grade_label
from src.lms_agents.tools.studio_courses import distinct_period, same_subject

router = APIRouter(prefix="/classes", tags=["Classes"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


# --- Request models ---

class CreateClassRequest(BaseModel):
    teacher_id: str
    name: str
    grade_level: str
    subject: str
    period: Optional[str] = None
    school_year: Optional[str] = None


class UpdateClassRequest(BaseModel):
    name: Optional[str] = None
    grade_level: Optional[str] = None
    subject: Optional[str] = None
    period: Optional[str] = None
    template_prefs: Optional[dict] = None
    # Class-level accommodation defaults — pre-selected in the planner refiner
    # so a teacher whose roster needs ELL-Beginner every day doesn't have to
    # tick that box on every work order. An empty list disables the default.
    default_accommodations: Optional[list[str]] = None


# --- Endpoints ---

@router.post("/")
async def create_class(
    req: CreateClassRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Create a new class for a teacher."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    # Tier class-limit gate (Free = 1 class; Pro = unlimited via -1). Additive guard —
    # the limit was defined in pricing.TIERS but never enforced.
    cur.execute("SELECT COALESCE(tier, 'free') AS tier FROM teachers WHERE teacher_id = %s::uuid FOR UPDATE", (teacher_id,))
    trow = cur.fetchone()
    tier = (trow or {}).get("tier") or "free"
    from src.lms_agents.config.pricing import TIERS
    from src.lms_agents.config.feature_flags import billing_enabled
    max_classes = (TIERS.get(tier) or TIERS["free"]).get("max_classes", 1)
    if billing_enabled() and isinstance(max_classes, int) and max_classes >= 0:
        cur.execute(
            "SELECT COUNT(*) AS n FROM classes WHERE teacher_id = %s::uuid AND archived_at IS NULL",
            (teacher_id,),
        )
        if ((cur.fetchone() or {}).get("n") or 0) >= max_classes:
            cur.close()
            return JSONResponse(
                {"error": f"Your plan allows {max_classes} class(es). Upgrade to Pro for unlimited classes.",
                 "current_tier": tier, "max_classes": max_classes, "upgrade_to": "pro"},
                status_code=402,
            )
    class_id = str(uuid4())
    cur.execute(
        """INSERT INTO classes
           (class_id, teacher_id, name, grade_level, subject, period, school_year)
           VALUES (%s, %s::uuid, %s, %s, %s, %s, %s)
           RETURNING *""",
        (class_id, teacher_id, req.name, req.grade_level,
         req.subject, req.period, req.school_year),
    )
    row = dict(cur.fetchone())
    conn.commit()
    cur.close()
    return row


@router.get("/")
async def list_classes(
    include_archived: bool = Query(False),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List teacher's classes with content counts."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    archive_filter = "" if include_archived else "AND c.archived_at IS NULL"
    cur.execute(
        f"""SELECT c.*, t.state_code, course.name AS course_name, course.subject AS course_subject,
                (SELECT count(*) FROM assignments WHERE class_id = c.class_id) AS assignment_count,
                (SELECT count(*) FROM knowledge_sources WHERE class_id = c.class_id) AS upload_count,
                (SELECT count(*) FROM videos WHERE class_id = c.class_id) AS video_count
            FROM classes c
            LEFT JOIN teachers t ON c.teacher_id = t.teacher_id
            LEFT JOIN teacher_courses course ON course.course_id = c.course_id AND course.teacher_id = c.teacher_id
            WHERE c.teacher_id = %s::uuid {archive_filter}
            ORDER BY c.created_at""",
        (teacher_id,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"classes": rows, "count": len(rows)}


@router.get("/{class_id}")
async def get_class(
    class_id: str,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Get a single class with content counts."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT c.*, t.state_code, course.name AS course_name, course.subject AS course_subject,
                (SELECT count(*) FROM assignments WHERE class_id = c.class_id) AS assignment_count,
                (SELECT count(*) FROM knowledge_sources WHERE class_id = c.class_id) AS upload_count,
                (SELECT count(*) FROM videos WHERE class_id = c.class_id) AS video_count
            FROM classes c
            LEFT JOIN teachers t ON c.teacher_id = t.teacher_id
            LEFT JOIN teacher_courses course ON course.course_id = c.course_id AND course.teacher_id = c.teacher_id
            WHERE c.class_id = %s::uuid AND c.teacher_id = %s::uuid""",
        (class_id, teacher_id),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Class not found"}, status_code=404)
    return dict(row)


@router.put("/{class_id}")
async def update_class(
    class_id: str,
    req: UpdateClassRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Update class details or template preferences."""
    sets = []
    params = []
    if req.name is not None:
        sets.append("name = %s")
        params.append(req.name)
    if req.grade_level is not None:
        sets.append("grade_level = %s")
        params.append(req.grade_level)
    if req.subject is not None:
        sets.append("subject = %s")
        params.append(req.subject)
    if req.period is not None:
        sets.append("period = %s")
        params.append(req.period)
    if req.template_prefs is not None:
        sets.append("template_prefs = %s")
        params.append(Json(req.template_prefs))
    if req.default_accommodations is not None:
        # Accept an empty list to mean "clear the defaults" — distinguishable
        # from `None` (field not supplied), which is why the check is `is not None`.
        sets.append("default_accommodations = %s")
        params.append(Json(req.default_accommodations))

    if not sets:
        return JSONResponse({"error": "No fields to update"}, status_code=400)

    sets.append("updated_at = NOW()")
    params.append(class_id)

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""SELECT c.course_id, tc.subject FROM classes c
                   LEFT JOIN teacher_courses tc ON tc.teacher_id = c.teacher_id AND tc.course_id = c.course_id
                   WHERE c.class_id = %s AND c.teacher_id = %s FOR UPDATE OF c""", (class_id, teacher_id))
    linked = cur.fetchone()
    if linked and linked["course_id"]:
        if req.subject is not None and not same_subject(req.subject, linked["subject"]):
            raise HTTPException(400, "This period uses its course's subject.")
        if req.grade_level is not None and grade_label(req.grade_level) not in {"9", "10", "11", "12"}:
            raise HTTPException(400, "Choose a grade from 9 to 12 for a Studio period.")
        if req.period is not None and (not req.period.strip() or len(req.period.strip()) > 60):
            raise HTTPException(400, "Enter a period name of up to 60 characters.")
    with distinct_period():
        cur.execute(
            f"""UPDATE classes SET {', '.join(sets)}
                WHERE class_id = %s::uuid AND teacher_id = %s::uuid
                RETURNING *""",
            params + [teacher_id],
        )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    if not row:
        return JSONResponse({"error": "Class not found"}, status_code=404)
    return dict(row)


@router.post("/{class_id}/archive")
async def archive_class(
    class_id: str,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Soft-archive a class (set archived_at)."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """UPDATE classes SET archived_at = NOW(), updated_at = NOW()
           WHERE class_id = %s::uuid AND teacher_id = %s::uuid
           RETURNING class_id, archived_at""",
        (class_id, teacher_id),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    if not row:
        return JSONResponse({"error": "Class not found"}, status_code=404)
    return dict(row)


@router.post("/{class_id}/unarchive")
async def unarchive_class(
    class_id: str,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Restore an archived class."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    with distinct_period():
        cur.execute(
            """UPDATE classes SET archived_at = NULL, updated_at = NOW()
               WHERE class_id = %s::uuid AND teacher_id = %s::uuid
               RETURNING class_id, archived_at""",
            (class_id, teacher_id),
        )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    if not row:
        return JSONResponse({"error": "Class not found"}, status_code=404)
    return dict(row)
