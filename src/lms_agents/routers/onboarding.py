"""Onboarding wizard routes."""
import os
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.class_pacing import school_year_start
from src.lms_agents.tools.studio_courses import distinct_period, save_courses

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def has_classes_before_studio(cur, teacher_id: str) -> bool:
    """A returning teacher can cancel first-course setup while their original classes are still active."""
    cur.execute("""SELECT EXISTS (SELECT 1 FROM classes
                                  WHERE teacher_id = %s AND archived_at IS NULL AND course_id IS NULL)
                      AND NOT EXISTS (SELECT 1 FROM teacher_courses WHERE teacher_id = %s)""",
                (teacher_id, teacher_id))
    return cur.fetchone()[0]


@router.get("/status")
async def onboarding_status(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Check if teacher needs onboarding."""
    with conn.cursor() as cur:
        cur.execute("SELECT onboarding_complete, workspace_environment FROM teachers WHERE teacher_id = %s", (teacher_id,))
        row = cur.fetchone()
        complete = bool(row and row[0])
        return {"needs_onboarding": not complete, "can_return_to_k8":
                complete and row[1] == "high_school" and has_classes_before_studio(cur, teacher_id)}


class OnboardingStepRequest(BaseModel):
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    step: str  # about_you, classes, first_class, preferences
    data: dict


# The welcome steps add every class a teacher has on one screen (Phase 167; Brian, 2026-12-05: "adding the teachers
# classes first is the way to go"). All of them are saved or none, and a class the teacher already has by that name is
# kept as it is, so pressing the button twice or coming back to the step never makes a second copy.
GRADES = {"K", *(str(n) for n in range(1, 13))}
SCHOOL_YEAR = "2026-2027"


def clean_classes(rows) -> list[dict]:
    """The classes a teacher listed, checked: each with a grade, a subject and its own name."""
    if not isinstance(rows, list) or not rows:
        raise HTTPException(status_code=400, detail="Add at least one class, or skip this step.")
    out, seen = [], set()
    for row in rows:
        row = row if isinstance(row, dict) else {}
        grade = str(row.get("grade_level") or "").strip().upper()
        subject = " ".join(str(row.get("subject") or "").split())[:60]
        name = " ".join(str(row.get("name") or "").split())[:80]
        if grade not in GRADES or not subject:
            raise HTTPException(status_code=400, detail="Each class needs a grade and a subject.")
        if not name:
            raise HTTPException(status_code=400, detail="Each class needs a name.")
        if name.lower() in seen:
            raise HTTPException(status_code=400, detail=f"Two classes are named {name}. Give one of them another name.")
        seen.add(name.lower())
        out.append({"name": name, "subject": subject, "grade_level": grade})
    return out


def add_classes(cur, teacher_id: str, classes: list[dict]) -> dict:
    """Add the classes in the caller's transaction. Returns the ids made and the names already there."""
    cur.execute("SELECT lower(name) FROM classes WHERE teacher_id = %s::uuid AND archived_at IS NULL", (teacher_id,))
    have = {row[0] for row in cur.fetchall()}
    created, kept = [], []
    for cls in classes:
        if cls["name"].lower() in have:
            kept.append(cls["name"])
            continue
        class_id = str(uuid4())
        cur.execute(
            """INSERT INTO classes (class_id, teacher_id, name, subject, grade_level, school_year)
               VALUES (%s, %s::uuid, %s, %s, %s, %s)""",
            (class_id, teacher_id, cls["name"], cls["subject"], cls["grade_level"], SCHOOL_YEAR),
        )
        created.append(class_id)
    return {"created": created, "kept": kept}


@router.post("/step")
async def save_step(
    req: OnboardingStepRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Save progress for an onboarding step."""
    req.teacher_id = teacher_id
    if req.step == "environment":
        environment = req.data.get("workspace_environment")
        if environment not in ("k8", "high_school"):
            raise HTTPException(400, "Choose K–8 or High School Studio.")
        with conn.cursor() as cur:
            cur.execute("UPDATE teachers SET workspace_environment = %s WHERE teacher_id = %s", (environment, teacher_id))
        conn.commit()
        return {"status": "saved", "step": req.step, "workspace_environment": environment}
    if req.step in ("classes", "studio_courses", "return_to_k8"):
        cur = conn.cursor()
        try:
            # A concurrent retry must see the classes and periods saved by the first request.
            cur.execute("SELECT workspace_environment, onboarding_complete FROM teachers WHERE teacher_id = %s FOR UPDATE", (teacher_id,))
            teacher = cur.fetchone()
            if not teacher:
                raise HTTPException(404, "Teacher not found.")
            if req.step == "return_to_k8":
                if not teacher[1] or (teacher[0] != "k8" and
                        (teacher[0] != "high_school" or not has_classes_before_studio(cur, teacher_id))):
                    raise HTTPException(409, "Only an unfinished first-course setup can return to the previous workspace.")
                cur.execute("UPDATE teachers SET workspace_environment = 'k8' WHERE teacher_id = %s", (teacher_id,))
                added = {"workspace_environment": "k8"}
            elif req.step == "studio_courses":
                if teacher[0] != "high_school":
                    raise HTTPException(409, "Choose High School Studio first.")
                start = school_year_start()
                with distinct_period():
                    save_courses(cur, teacher_id, req.data.get("courses"), f"{start}-{start + 1}")
                added = {}
            else:
                added = add_classes(cur, teacher_id, clean_classes(req.data.get("classes")))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
        return {"status": "saved", "step": req.step, **added}
    cur = conn.cursor()
    if req.step == "about_you":
        cur.execute(
            "UPDATE teachers SET name = %s, state_code = %s, school_name = %s WHERE teacher_id = %s",
            (req.data.get("name"), req.data.get("state_code"), req.data.get("school_name"), req.teacher_id),
        )
    elif req.step == "first_class":
        class_id = str(uuid4())
        cur.execute(
            """INSERT INTO classes (class_id, teacher_id, name, subject, grade_level, school_year)
               VALUES (%s, %s::uuid, %s, %s, %s, '2026-2027')""",
            (class_id, req.teacher_id, req.data.get("name", "My Class"),
             req.data.get("subject", "Mathematics"), req.data.get("grade_level", "4")),
        )
    elif req.step == "preferences":
        cur.execute(
            "UPDATE teachers SET design_theme = %s WHERE teacher_id = %s",
            (req.data.get("theme", "modern_clean"), req.teacher_id),
        )
    conn.commit(); cur.close()
    return {"status": "saved", "step": req.step}


@router.post("/complete")
async def complete_onboarding(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Finalize onboarding and unlock dashboard."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE teachers SET onboarding_complete = true WHERE teacher_id = %s",
        (teacher_id,),
    )
    conn.commit(); cur.close()
    return {"status": "complete"}
