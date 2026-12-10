"""Assignment Manager — class-based views, grading inbox, quick actions."""
import os
from datetime import date, timedelta
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel

from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403

router = APIRouter(prefix="/manager", tags=["Assignment Manager"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


# --- Class-Based Views ---

@router.get("/classes")
async def list_classes(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List teacher's classes with assignment counts."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT c.*,
                  (SELECT COUNT(*) FROM assignment_class_uses WHERE class_id = c.class_id) as assignment_count,
                  (SELECT COUNT(*) FROM submissions s
                   JOIN assignments a ON s.assignment_id = a.assignment_id
                   WHERE COALESCE(s.class_id, a.class_id) = c.class_id AND s.approved_at IS NULL) as pending_review
           FROM classes c WHERE c.teacher_id = %s::uuid ORDER BY c.name""",
        (teacher_id,),
    )
    classes = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"classes": classes}


@router.get("/classes/{class_id}")
async def class_detail(
    class_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Class detail with current week summary."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM classes WHERE class_id = %s", (str(class_id),))
    cls = cur.fetchone()
    if not cls:
        cur.close()
        return JSONResponse({"error": "Class not found"}, status_code=404)
    assert_owner_or_403(teacher_id, cls["teacher_id"])

    # This week's assignments
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    friday = monday + timedelta(days=4)

    cur.execute(
        """SELECT a.*, u.class_id AS period_class_id, u.assigned_date AS period_date
           FROM assignment_class_uses u JOIN assignments a USING (assignment_id)
           WHERE u.class_id = %s AND u.assigned_date BETWEEN %s AND %s
           ORDER BY u.assigned_date, a.created_at""",
        (str(class_id), monday, friday),
    )
    week_assignments = [dict(r) for r in cur.fetchall()]
    for item in week_assignments:
        item["class_id"] = item.pop("period_class_id")
        item["assigned_date"] = item.pop("period_date")
    cur.close()

    result = dict(cls)
    result["this_week"] = week_assignments
    return result


@router.get("/classes/{class_id}/week")
async def class_week_view(
    class_id: UUID,
    date_str: str = Query(None, alias="date"),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Full week view with assignments by day."""
    target = date.fromisoformat(date_str) if date_str else date.today()
    monday = target - timedelta(days=target.weekday())

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s", (str(class_id),))
    cls = cur.fetchone()
    if not cls:
        cur.close()
        return JSONResponse({"error": "Class not found"}, status_code=404)
    assert_owner_or_403(teacher_id, cls["teacher_id"])

    days = {}
    for i in range(5):
        day_date = monday + timedelta(days=i)
        day_name = ["mon", "tue", "wed", "thu", "fri"][i]
        cur.execute(
            """SELECT a.assignment_id, a.title, a.output_template_id, a.status, u.assigned_date,
                      (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id = a.assignment_id
                         AND COALESCE(s.class_id, a.class_id) = u.class_id) AS submissions
               FROM assignment_class_uses u JOIN assignments a USING (assignment_id)
               WHERE u.class_id = %s AND u.assigned_date = %s AND a.status = 'complete'
               ORDER BY a.created_at""",
            (str(class_id), day_date),
        )
        days[day_name] = {"date": day_date.isoformat(), "assignments": [dict(r) for r in cur.fetchall()]}

    cur.close()
    return {"class_id": str(class_id), "week_start": monday.isoformat(), "days": days}


@router.get("/classes/{class_id}/calendar")
async def class_calendar(
    class_id: UUID,
    month: str = Query(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Month calendar: per-day assignments + school_calendar overlay (day_type, label, notes)."""
    if month:
        year, m = month.split("-")
        start = date(int(year), int(m), 1)
    else:
        start = date.today().replace(day=1)

    if start.month == 12:
        end = date(start.year + 1, 1, 1)
    else:
        end = date(start.year, start.month + 1, 1)
    last_day = end - timedelta(days=1)

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s", (str(class_id),))
    cls = cur.fetchone()
    if not cls:
        cur.close()
        return JSONResponse({"error": "Class not found"}, status_code=404)
    assert_owner_or_403(teacher_id, cls["teacher_id"])

    # Assignments per day (full rows, not just counts)
    cur.execute(
        """SELECT a.assignment_id, a.title, a.output_template_id, a.status, u.assigned_date,
                  (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id = a.assignment_id
                     AND COALESCE(s.class_id, a.class_id) = u.class_id) AS submissions
           FROM assignment_class_uses u JOIN assignments a USING (assignment_id)
           WHERE u.class_id = %s AND u.assigned_date >= %s AND u.assigned_date < %s AND a.status = 'complete'
           ORDER BY u.assigned_date, a.created_at""",
        (str(class_id), start, end),
    )
    assignments_by_date: dict[str, list[dict]] = {}
    for row in cur.fetchall():
        d = row["assigned_date"].isoformat()
        assignments_by_date.setdefault(d, []).append({
            "assignment_id": str(row["assignment_id"]),
            "title": row["title"],
            "output_template_id": row["output_template_id"],
            "status": row["status"],
            "submissions": row["submissions"],
        })

    # School calendar overlay for this teacher in the same month
    cur.execute(
        """SELECT date, day_type, label, notes
           FROM school_calendar
           WHERE teacher_id = %s AND date >= %s AND date < %s""",
        (teacher_id, start, end),
    )
    school_by_date: dict[str, dict] = {}
    for row in cur.fetchall():
        d = row["date"].isoformat()
        school_by_date[d] = {
            "day_type": row["day_type"],
            "label": row["label"],
            "notes": row["notes"],
            "is_school_day": row["day_type"] in ("school_day", "half_day"),
        }

    cur.close()

    # Merge into a single day-keyed dict for the entire month
    days: dict[str, dict] = {}
    cur_date = start
    while cur_date < end:
        key = cur_date.isoformat()
        days[key] = {
            "assignments": assignments_by_date.get(key, []),
            "school": school_by_date.get(key),
        }
        cur_date += timedelta(days=1)

    return {
        "class_id": str(class_id),
        "month": start.isoformat()[:7],
        "first_day": start.isoformat(),
        "last_day": last_day.isoformat(),
        "days": days,
    }


class SchoolDayUpsert(BaseModel):
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    day_type: str  # school_day | no_school | holiday | half_day | snow_day | professional_development | break
    notes: Optional[str] = None
    label: Optional[str] = None


@router.put("/school-calendar/{date_iso}")
async def upsert_school_day(
    date_iso: str,
    req: SchoolDayUpsert,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """
    Upsert a single day in the teacher's school calendar.
    Used by the Calendar tab's day-detail modal to toggle school status and save a per-day note.
    """
    try:
        target = date.fromisoformat(date_iso)
    except ValueError:
        return JSONResponse({"error": "Invalid date format, expected YYYY-MM-DD"}, status_code=400)

    valid_types = {"school_day", "no_school", "holiday", "half_day", "snow_day", "professional_development", "break"}
    if req.day_type not in valid_types:
        return JSONResponse({"error": f"day_type must be one of {sorted(valid_types)}"}, status_code=400)

    # Derive school_year from the date (Jul–Dec = year/year+1, Jan–Jun = year-1/year)
    if target.month >= 7:
        school_year = f"{target.year}-{target.year + 1}"
    else:
        school_year = f"{target.year - 1}-{target.year}"

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """INSERT INTO school_calendar (teacher_id, school_year, date, day_type, label, notes)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (teacher_id, date) DO UPDATE SET
             day_type = EXCLUDED.day_type,
             label = EXCLUDED.label,
             notes = EXCLUDED.notes,
             school_year = EXCLUDED.school_year
           RETURNING date, day_type, label, notes""",
        (teacher_id, school_year, target, req.day_type, req.label, req.notes),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    return {
        "date": row["date"].isoformat(),
        "day_type": row["day_type"],
        "label": row["label"],
        "notes": row["notes"],
        "is_school_day": row["day_type"] in ("school_day", "half_day"),
    }


SCHOOL_DAY_TYPES = {"school_day", "no_school", "holiday", "half_day", "snow_day", "professional_development", "break"}
MAX_RANGE_DAYS = 366


class SchoolDaysRange(BaseModel):
    start: date
    end: date
    day_type: str
    label: Optional[str] = None


def _school_year_of(d: date) -> str:
    return f"{d.year}-{d.year + 1}" if d.month >= 7 else f"{d.year - 1}-{d.year}"


@router.post("/school-calendar/range")
def mark_school_days(
    req: SchoolDaysRange,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Mark every weekday from `start` to `end` as one kind of day: a break,
    a week of no school, or back to school days. Weekends are left alone, and a
    day's old note is kept; only its type and label change."""
    if req.day_type not in SCHOOL_DAY_TYPES:
        return JSONResponse({"error": f"day_type must be one of {sorted(SCHOOL_DAY_TYPES)}"}, status_code=400)
    if req.end < req.start:
        return JSONResponse({"error": "The last day comes before the first day."}, status_code=400)
    if (req.end - req.start).days >= MAX_RANGE_DAYS:
        return JSONResponse({"error": "Mark at most a year of days at a time."}, status_code=400)
    label = (req.label or "").strip()[:120] or None
    if req.day_type == "school_day":
        label = None
    days = [req.start + timedelta(days=i) for i in range((req.end - req.start).days + 1)]
    days = [d for d in days if d.weekday() < 5]
    cur = conn.cursor()
    for d in days:
        cur.execute(
            """INSERT INTO school_calendar (teacher_id, school_year, date, day_type, label)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (teacher_id, date) DO UPDATE SET
                 day_type = EXCLUDED.day_type,
                 label = EXCLUDED.label,
                 school_year = EXCLUDED.school_year""",
            (teacher_id, _school_year_of(d), d, req.day_type, label),
        )
    conn.commit()
    cur.close()
    return {"marked": len(days), "dates": [d.isoformat() for d in days], "day_type": req.day_type, "label": label}


# --- Grading Inbox ---

@router.get("/grading-inbox")
async def grading_inbox(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """All items needing grading across all classes."""
    cur = conn.cursor(cursor_factory=RealDictCursor)

    # Worksheet/scan submissions needing review
    cur.execute(
        """SELECT s.submission_id, s.student_name, s.submission_method, s.status, s.created_at,
                  a.title as assignment_title, a.output_template_id,
                  c.name as class_name, c.class_id,
                  'submission' as item_type
           FROM submissions s
           JOIN assignments a ON s.assignment_id = a.assignment_id
           LEFT JOIN classes c ON COALESCE(s.class_id, a.class_id) = c.class_id
           WHERE a.teacher_id = %s::uuid AND s.approved_at IS NULL
           ORDER BY s.created_at ASC""",
        (teacher_id,),
    )
    submissions = [dict(r) for r in cur.fetchall()]

    # Interactive submissions that haven't been reviewed
    cur.execute(
        """SELECT isub.submission_id, isub.student_name, isub.percentage, isub.submitted_at as created_at,
                  ia.interactive_template_id as output_template_id,
                  'interactive' as item_type, 'submitted' as status,
                  ia.content_json->>'title' as assignment_title
           FROM interactive_submissions isub
           JOIN interactive_activities ia ON isub.activity_id = ia.activity_id
           WHERE ia.teacher_id = %s::uuid
           ORDER BY isub.submitted_at DESC LIMIT 50""",
        (teacher_id,),
    )
    interactive = [dict(r) for r in cur.fetchall()]

    cur.close()

    all_items = submissions + interactive
    all_items.sort(key=lambda x: str(x.get("created_at", "")))

    return {"items": all_items, "total": len(all_items)}


@router.get("/grading-inbox/count")
async def inbox_count(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Badge count for sidebar."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT COUNT(*) as count FROM submissions s
           JOIN assignments a ON s.assignment_id = a.assignment_id
           WHERE a.teacher_id = %s::uuid AND s.approved_at IS NULL""",
        (teacher_id,),
    )
    count = cur.fetchone()["count"]
    cur.close()
    return {"count": count}


# --- Quick Actions ---

class RescheduleRequest(BaseModel):
    assigned_date: date
    class_id: Optional[UUID] = None


@router.post("/assignments/{assignment_id}/duplicate")
async def duplicate_assignment(
    assignment_id: UUID,
    target_class_id: str = Query(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Copy an assignment to another class or week."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM assignments WHERE assignment_id = %s", (str(assignment_id),))
    orig = cur.fetchone()
    if not orig:
        cur.close()
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    assert_owner_or_403(teacher_id, orig["teacher_id"])
    if target_class_id:
        cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s::uuid", (target_class_id,))
        target_cls = cur.fetchone()
        if not target_cls:
            cur.close()
            return JSONResponse({"error": "Target class not found"}, status_code=404)
        assert_owner_or_403(teacher_id, target_cls["teacher_id"])

    new_id = str(uuid4())
    target = target_class_id or (str(orig["class_id"]) if orig.get("class_id") else None)
    cur2 = conn.cursor()
    cur2.execute(
        """INSERT INTO assignments
           (assignment_id, class_id, teacher_id, title, output_template_id, output_format,
            design_theme, standards_ids, questions, answer_key, status, content_json, work_order, source_assignment_id, rubric, file_paths, qa_report, key_corrections)
           VALUES (%s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, 'complete', %s, %s, %s::uuid, %s, %s, %s, %s)""",
        (new_id, target, str(orig["teacher_id"]), f"{orig['title']} (Copy)",
         orig["output_template_id"], orig.get("output_format", "html"),
         orig.get("design_theme", "modern_clean"),
         Json(orig.get("standards_ids", [])), Json(orig.get("questions", [])),
         Json(orig.get("answer_key", {})), Json(orig["content_json"]) if orig.get("content_json") is not None else None,
         Json({**(orig.get("work_order") or {}), "class_id": target}), str(assignment_id), Json(orig.get("rubric")),
         Json(orig.get("file_paths") or {}), Json(orig.get("qa_report") or {}), Json(orig.get("key_corrections") or {})),
    )
    conn.commit()
    cur.close(); cur2.close()
    return {"assignment_id": new_id, "status": "duplicated"}


@router.post("/assignments/{assignment_id}/reschedule")
async def reschedule(
    assignment_id: UUID,
    req: RescheduleRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Change one class's date. Existing callers without a class reschedule the source."""
    cur = conn.cursor()
    if req.class_id is None:
        cur.execute("UPDATE assignments SET assigned_date = %s WHERE assignment_id = %s AND teacher_id = %s::uuid",
                    (req.assigned_date, str(assignment_id), teacher_id))
    else:
        args = (req.assigned_date, str(assignment_id), teacher_id, str(req.class_id))
        cur.execute("""UPDATE assignments SET assigned_date = %s WHERE assignment_id = %s
                        AND teacher_id = %s AND class_id = %s""", args)
        if cur.rowcount == 0:
            cur.execute("""UPDATE assignment_reuses r SET assigned_date = %s FROM assignments a, classes c
                            WHERE a.assignment_id = r.assignment_id AND c.class_id = r.class_id
                              AND a.assignment_id = %s AND a.teacher_id = %s AND r.class_id = %s
                              AND c.teacher_id = a.teacher_id""", args)
    if cur.rowcount == 0:
        cur.close()
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    conn.commit()
    cur.close()
    return {"status": "rescheduled"}


@router.post("/assignments/{assignment_id}/archive")
async def archive(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Archive an assignment."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE assignments SET status = 'archived' WHERE assignment_id = %s AND teacher_id = %s::uuid",
        (str(assignment_id), teacher_id),
    )
    if cur.rowcount == 0:
        cur.close()
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    conn.commit()
    cur.close()
    return {"status": "archived"}
