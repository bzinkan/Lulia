"""The teacher's calendar (Phase 50): a week of school days.

Each day carries four things:
  1. the lesson from the approved Next Week plan (read from `lesson_plans.plan_data`),
  2. the materials made for that day (`assignments.assigned_date`),
  3. the school-day type (`school_calendar`, one row per teacher and date),
  4. the teacher's own items: notes, reminders, meetings, events (`calendar_items`).

Lessons and materials belong to a class; day types and the teacher's own items
belong to the teacher and show on every class's calendar. Nothing here calls a
model. Not to be confused with `routers/calendar.py` (the curriculum calendar).
"""
from __future__ import annotations

from datetime import date, time, timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field, field_validator

from src.lms_agents.tools.assignment_reuse import PRINT_CHILD_SQL, PRINT_COPY_SQL
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from src.lms_agents.tools.practice_sites import WEEKDAYS, for_weekday
from src.lms_agents.tools.print_shelf import can_print

router = APIRouter(prefix="/teacher-calendar", tags=["Teacher Calendar"])

ITEM_KINDS = ("note", "reminder", "meeting", "event")
DAY_NAMES = ["mon", "tue", "wed", "thu", "fri"]
MAX_RANGE_DAYS = 62
PLAN_STATUSES = ("approved", "generating", "complete")


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Lessons from plans
# --------------------------------------------------------------------------

def _plan_weeks(plan_data: dict) -> list[list[dict]]:
    """The plan's days, one list per week. A unit plan carries `weeks`; a week
    plan carries `daily_plans` only."""
    weeks = plan_data.get("weeks")
    if isinstance(weeks, list) and weeks:
        out = []
        for wk in weeks:
            days = (wk or {}).get("daily_plans") if isinstance(wk, dict) else None
            out.append([d for d in (days or []) if isinstance(d, dict)])
        return out
    days = plan_data.get("daily_plans")
    return [[d for d in (days or []) if isinstance(d, dict)]]


def _day_date(dp: dict, week_start: date) -> Optional[date]:
    """The date a plan day falls on. Uses the same rule as the materials the plan
    makes (`planning_crew`: week_start + the weekday's index), so a lesson and its
    sheets always land on the same day; the model-written `date` is the fallback."""
    day = str(dp.get("day") or "").strip().lower()[:3]
    if day in DAY_NAMES:
        return week_start + timedelta(days=DAY_NAMES.index(day))
    try:
        return date.fromisoformat(str(dp.get("date") or "")[:10])
    except ValueError:
        return None


def _lesson_from_day(dp: dict, plan_id: str, status: str) -> dict:
    procedures = []
    for p in dp.get("procedures") or []:
        if not isinstance(p, dict):
            continue
        minutes = p.get("duration_minutes")
        procedures.append({
            "phase": str(p.get("phase") or ""),
            "duration_minutes": minutes if isinstance(minutes, (int, float)) else None,
            "description": str(p.get("description") or ""),
        })
    objective = dp.get("objective") or dp.get("learning_objective") or ""
    lesson = {
        "plan_id": plan_id,
        "plan_status": status,
        "title": str(dp.get("title") or "Lesson"),
        # The day's plain topic (decision 47): what its sheets are written from, so a sheet made for the day is too.
        "topic": str(dp.get("topic") or ""),
        "objective": str(objective),
        "standards": [str(s) for s in (dp.get("standards") or []) if s],
        "procedures": procedures,
        # "I can" statements for the board (Phase 84).
        "learning_objectives": [str(s) for s in (dp.get("learning_objectives") or []) if s][:2],
    }
    if dp.get("pacing_lesson"):
        lesson["pacing_lesson"] = dp["pacing_lesson"]
    from src.lms_agents.tools import week_story
    if story := week_story.of_day(dp):
        lesson["story"] = story        # the day's step and question in a science week's story (Phase 176)
    return lesson


def lessons_by_date(plans: list[dict], start: date, end: date) -> dict[str, dict]:
    """Map ISO date -> lesson for the plans given (oldest first, so a newer plan
    for the same day replaces an older one). Pure, so it can be tested without a
    database."""
    out: dict[str, dict] = {}
    for plan in plans:
        week_start = plan.get("week_start_date")
        if not week_start:
            continue
        plan_data = plan.get("plan_data") or {}
        for i, days in enumerate(_plan_weeks(plan_data)):
            ws = week_start + timedelta(days=7 * i)
            for dp in days:
                d = _day_date(dp, ws)
                if d and start <= d <= end:
                    lesson = _lesson_from_day(dp, str(plan["plan_id"]), plan.get("status") or "")
                    # Practice the teacher assigns on their own sites that day (Phase 82).
                    if i == 0 and d.weekday() < 5 and (lines := for_weekday(plan_data, WEEKDAYS[d.weekday()])):
                        lesson["practice"] = lines
                    out[d.isoformat()] = lesson
    return out


# --------------------------------------------------------------------------
# Days
# --------------------------------------------------------------------------

def _item_row(row: dict) -> dict:
    return {
        "item_id": str(row["item_id"]),
        "date": row["item_date"].isoformat(),
        "kind": row["kind"],
        "title": row["title"],
        "details": row["details"],
        "start_time": row["start_time"].strftime("%H:%M") if row["start_time"] else None,
        "end_time": row["end_time"].strftime("%H:%M") if row["end_time"] else None,
    }


@router.get("/days")
async def calendar_days(
    start: str = Query(..., description="First day, YYYY-MM-DD"),
    end: str = Query(..., description="Last day (inclusive), YYYY-MM-DD"),
    class_id: Optional[UUID] = Query(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Every day from `start` to `end`: lesson, materials, day type, own items.
    Without a class the lesson and materials are empty and the rest still shows."""
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise HTTPException(status_code=400, detail="Dates must be YYYY-MM-DD")
    if last < first:
        raise HTTPException(status_code=400, detail="end is before start")
    if (last - first).days >= MAX_RANGE_DAYS:
        raise HTTPException(status_code=400, detail=f"Range is limited to {MAX_RANGE_DAYS} days")

    from src.lms_agents.tools.own_days import shown as own_label
    cur = conn.cursor(cursor_factory=RealDictCursor)
    lessons: dict[str, dict] = {}
    materials: dict[str, list[dict]] = {}
    classroom: dict[str, list[dict]] = {}
    planned: dict[str, dict] = {}
    own: dict[str, str] = {}

    if class_id:
        cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s", (str(class_id),))
        cls = cur.fetchone()
        if not cls:
            cur.close()
            raise HTTPException(status_code=404, detail="Class not found")
        assert_owner_or_403(teacher_id, cls["teacher_id"])

        # A unit plan can start weeks before the range, so look back a year and
        # let lessons_by_date keep only the days inside it.
        cur.execute(
            """SELECT plan_id, status, week_start_date, plan_data
               FROM lesson_plans
               WHERE class_id = %s AND teacher_id = %s::uuid
                 AND status = ANY(%s)
                 AND week_start_date IS NOT NULL
                 AND week_start_date <= %s
                 AND week_start_date >= %s
               ORDER BY COALESCE(approved_at, created_at) ASC, created_at ASC""",
            (str(class_id), teacher_id, list(PLAN_STATUSES), last, first - timedelta(days=366)),
        )
        lessons = lessons_by_date([dict(r) for r in cur.fetchall()], first, last)
        # The days the class keeps for the teacher's own plans (Phase 169): Lulia plans nothing on them.
        from src.lms_agents.tools.own_days import days_for
        own = days_for(cur, str(class_id))
        # The lessons the class's plan puts on the days not built yet, from this week on (Phase 145). No model call.
        from src.lms_agents.tools.plan_ahead import planned_days
        planned = planned_days(str(class_id), teacher_id, first, last, date.today())

        # An explicit reuse keeps the version the teacher chose and its own section date.
        # Source materials dated to a day, plus what was made from them afterwards
        # (a refined version, a slide deck): those rows carry no date of their
        # own. Of each sheet's versions in one format, only the newest shows.
        # Student slides made from a sheet are a material of their own, not a version of it (Phase 154): a row's
        # delivery and job are its own, else its parent's of the same format, so a regenerated set stays slides.
        # A sheet prints from its day (Phase 153): `printed_at` is the first time
        # any version of it was printed for this class, the print shelf's rule,
        # so a sheet printed and then edited still reads as printed.
        cur.execute(
            f"""WITH RECURSIVE fam AS (
                   SELECT a.assignment_id, a.assignment_id AS root_id, u.assigned_date AS day, 0 AS depth,
                          (u.class_id IS DISTINCT FROM a.class_id) AS reused,
                          a.output_template_id AS template,
                          a.work_order->>'delivery' AS delivery, a.work_order->>'sheet_job' AS job
                   FROM assignment_class_uses u JOIN assignments a USING (assignment_id)
                   WHERE u.class_id = %s AND a.teacher_id = %s::uuid
                     AND u.assigned_date BETWEEN %s AND %s
                     AND (u.class_id IS DISTINCT FROM a.class_id OR ({PRINT_COPY_SQL}) IS NULL)
                 UNION ALL
                   SELECT c.assignment_id, fam.root_id, fam.day, fam.depth + 1, fam.reused, c.output_template_id,
                          COALESCE(c.work_order->>'delivery', CASE WHEN c.output_template_id = fam.template THEN fam.delivery END),
                          COALESCE(c.work_order->>'sheet_job', CASE WHEN c.output_template_id = fam.template THEN fam.job END)
                   FROM assignments c
                   JOIN fam ON c.source_assignment_id = fam.assignment_id
                   WHERE c.teacher_id = %s::uuid AND c.assigned_date IS NULL AND fam.depth < 25 AND NOT fam.reused
                     AND ({PRINT_CHILD_SQL}) IS NULL
               )
               SELECT DISTINCT ON (fam.root_id, a.output_template_id, COALESCE(fam.delivery, ''))
                      a.assignment_id, a.title, a.output_template_id, a.version,
                      fam.day, a.created_at, fam.delivery, fam.job,
                      MIN(code.first) OVER (PARTITION BY fam.root_id, a.output_template_id, COALESCE(fam.delivery, '')) AS printed_at
               FROM fam JOIN assignments a ON a.assignment_id = fam.assignment_id
               LEFT JOIN LATERAL (
                   SELECT MIN(sc.created_at) AS first FROM sheet_codes sc
                   WHERE sc.assignment_id = a.assignment_id AND sc.teacher_id = %s::uuid
                     AND (sc.class_id = %s OR (sc.class_id IS NULL AND NOT fam.reused))
               ) code ON TRUE
               WHERE a.status = 'complete'
               ORDER BY fam.root_id, a.output_template_id, COALESCE(fam.delivery, ''), COALESCE(a.version, 1) DESC, a.created_at DESC""",
            (str(class_id), teacher_id, first, last, teacher_id, teacher_id, str(class_id)),
        )
        rows = sorted(cur.fetchall(), key=lambda r: r["created_at"])
        for row in rows:
            materials.setdefault(row["day"].isoformat(), []).append({
                "assignment_id": str(row["assignment_id"]),
                "title": row["title"],
                "output_template_id": row["output_template_id"],
                "version": row["version"],
                "delivery": row["delivery"],
                "job": row["job"],      # a reteach, challenge or fluency sheet is named so (Phase 154)
                "printable": can_print(row["output_template_id"], row["delivery"]),
                "printed_at": row["printed_at"].date().isoformat() if row["printed_at"] else None,
            })

        # What the class's linked Classroom courses have due, as Lulia last read
        # them (Phase 75). No Google call here, and only titles and dates.
        from src.lms_agents.tools.google_connections import provider_enabled
        if provider_enabled("classroom"):
            cur.execute(
                """SELECT name, data -> 'calendar' AS due FROM google_integration_sources
                   WHERE teacher_id = %s::uuid AND class_id = %s AND provider = 'classroom'""",
                (teacher_id, str(class_id)),
            )
            for row in cur.fetchall():
                for work in row["due"] if isinstance(row["due"], list) else []:
                    day = str(work.get("due") or "")
                    if first.isoformat() <= day <= last.isoformat():
                        classroom.setdefault(day, []).append({
                            "title": str(work.get("title") or "Classroom assignment"),
                            "url": work.get("url"), "course": row["name"],
                        })

    cur.execute(
        """SELECT date, day_type, label FROM school_calendar
           WHERE teacher_id = %s::uuid AND date BETWEEN %s AND %s""",
        (teacher_id, first, last),
    )
    school = {
        r["date"].isoformat(): {
            "day_type": r["day_type"],
            "label": r["label"],
            "is_school_day": r["day_type"] in ("school_day", "half_day"),
        }
        for r in cur.fetchall()
    }

    cur.execute(
        """SELECT item_id, item_date, kind, title, details, start_time, end_time
           FROM calendar_items
           WHERE teacher_id = %s::uuid AND item_date BETWEEN %s AND %s
           ORDER BY item_date, start_time NULLS LAST, created_at""",
        (teacher_id, first, last),
    )
    items: dict[str, list[dict]] = {}
    for r in cur.fetchall():
        items.setdefault(r["item_date"].isoformat(), []).append(_item_row(r))
    cur.close()

    days = []
    d = first
    while d <= last:
        key = d.isoformat()
        days.append({
            "date": key,
            "weekday": d.strftime("%a").lower(),
            "school": school.get(key),
            "lesson": lessons.get(key),
            "planned": None if key in lessons else planned.get(key),
            "materials": materials.get(key, []),
            "items": items.get(key, []),
            "classroom": classroom.get(key, []),
            "own_day": ({"label": own_label(own[key])} if key in own else None),
        })
        d += timedelta(days=1)

    return {
        "class_id": str(class_id) if class_id else None,
        "start": first.isoformat(),
        "end": last.isoformat(),
        "days": days,
    }


# --------------------------------------------------------------------------
# The teacher's own items
# --------------------------------------------------------------------------

def _parse_time(value: Optional[str]) -> Optional[time]:
    if value is None or str(value).strip() == "":
        return None
    try:
        return time.fromisoformat(str(value).strip())
    except ValueError:
        raise ValueError("Times must be HH:MM")


class ItemCreate(BaseModel):
    date: str
    kind: str = "note"
    title: str = Field(..., max_length=300)
    details: Optional[str] = Field(None, max_length=2000)
    start_time: Optional[str] = None
    end_time: Optional[str] = None

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        try:
            return date_cls.fromisoformat(v).isoformat()
        except ValueError:
            raise ValueError("date must be YYYY-MM-DD")

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        if v not in ITEM_KINDS:
            raise ValueError(f"kind must be one of {list(ITEM_KINDS)}")
        return v

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title is required")
        return v

    @field_validator("start_time", "end_time")
    @classmethod
    def _time(cls, v: Optional[str]) -> Optional[str]:
        t = _parse_time(v)
        return t.strftime("%H:%M") if t else None


class ItemUpdate(ItemCreate):
    pass


date_cls = date


def _owned_item(cur, item_id: UUID, teacher_id: str) -> dict:
    cur.execute("SELECT * FROM calendar_items WHERE item_id = %s", (str(item_id),))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return row


@router.post("/items", status_code=201)
async def create_item(
    req: ItemCreate,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """INSERT INTO calendar_items (teacher_id, item_date, kind, title, details, start_time, end_time)
           VALUES (%s::uuid, %s, %s, %s, %s, %s, %s)
           RETURNING item_id, item_date, kind, title, details, start_time, end_time""",
        (teacher_id, req.date, req.kind, req.title, (req.details or "").strip() or None,
         req.start_time, req.end_time),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    return _item_row(row)


@router.put("/items/{item_id}")
async def update_item(
    item_id: UUID,
    req: ItemUpdate,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _owned_item(cur, item_id, teacher_id)
        cur.execute(
            """UPDATE calendar_items
               SET item_date = %s, kind = %s, title = %s, details = %s,
                   start_time = %s, end_time = %s, updated_at = NOW()
               WHERE item_id = %s AND teacher_id = %s::uuid
               RETURNING item_id, item_date, kind, title, details, start_time, end_time""",
            (req.date, req.kind, req.title, (req.details or "").strip() or None,
             req.start_time, req.end_time, str(item_id), teacher_id),
        )
        row = cur.fetchone()
        conn.commit()
    finally:
        cur.close()
    return _item_row(row)


@router.delete("/items/{item_id}")
async def delete_item(
    item_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _owned_item(cur, item_id, teacher_id)
        cur.execute(
            "DELETE FROM calendar_items WHERE item_id = %s AND teacher_id = %s::uuid",
            (str(item_id), teacher_id),
        )
        conn.commit()
    finally:
        cur.close()
    return {"status": "deleted", "item_id": str(item_id)}
