"""Prebuilt worksheet library routes (docs/WORKSHEET_LIBRARY_PLAN.md, Phases 1-2).

Worksheets are rows in ``prebuilt_activities`` with ``source = 'lulia_worksheet_library'``
and one of the worksheet activity types. Files live in the private library
bucket (tools/worksheet_library.py); teachers get short-lived presigned URLs for
preview and download, and "Use" copies the student-safe objects into the app's
generated bucket as a normal assignment (shared helper
``worksheet_library.attach_worksheet_as_assignment``, also used by the Planner's
library-first path). ``GET /week`` feeds the dashboard's "Ready-made this week"
card. The whole router is gated by the ``worksheet_library`` feature flag.
"""
from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel

from src.lms_agents.tools import worksheet_library as lib
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from src.lms_agents.tools.feature_flags import is_feature_enabled
from src.lms_agents.tools.worksheet_catalog_schema import WORKSHEET_ACTIVITY_TYPES, WORKSHEET_SOURCE

log = logging.getLogger(__name__)

router = APIRouter(prefix="/prebuilt-worksheets", tags=["Worksheet Library"])

FLAG_KEY = "worksheet_library"
TYPE_LABELS = {
    "worksheet_lesson": "Lesson",
    "worksheet_review": "Review",
    "worksheet_quiz": "Quiz",
    "unit_test": "Unit test",
}
FORMAT_LABELS = {
    "student_pdf": "PDF (student)",
    "teacher_pdf": "PDF (with key)",
    "docx": "DOCX",
    "student_html": "HTML (student)",
    "teacher_html": "HTML (with key)",
}
GRADE_ORDER_SQL = (
    "CASE WHEN grade_level = 'K' THEN 0 WHEN grade_level ~ '^[0-9]+$' THEN grade_level::int ELSE 99 END"
)
TYPE_ORDER_SQL = (
    "array_position(ARRAY['worksheet_lesson','worksheet_review','worksheet_quiz','unit_test']::text[], activity_type)"
)
SEARCH_TEXT_SQL = (
    "COALESCE(lesson_title, '') || ' ' || COALESCE(unit_title, '') || ' ' "
    "|| COALESCE(standard_description, '') || ' ' || COALESCE(standards::text, '') || ' ' "
    "|| COALESCE(content->>'topic', '') || ' ' || COALESCE(array_to_string(tags, ' '), '')"
)


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def library_enabled(teacher_id: str) -> bool:
    return lib.is_configured() and is_feature_enabled(teacher_id, FLAG_KEY)


def require_library(teacher_id: str = Depends(require_teacher)) -> str:
    if not library_enabled(teacher_id):
        raise HTTPException(status_code=403, detail="The Worksheet Library is not enabled for this account")
    return teacher_id


# ---------------------------------------------------------------------------
# Row shaping
# ---------------------------------------------------------------------------

def _formats(content: dict[str, Any]) -> list[dict[str, str]]:
    s3 = content.get("s3") or {}
    return [{"format": key, "label": FORMAT_LABELS[key]} for key in FORMAT_LABELS if key in s3]


def _card(row: dict[str, Any]) -> dict[str, Any]:
    content = row.get("content") or {}
    return {
        "activity_id": row["activity_id"],
        "title": content.get("title") or row.get("lesson_title"),
        "activity_type": row["activity_type"],
        "type_label": TYPE_LABELS.get(row["activity_type"], row["activity_type"]),
        "grade_level": row.get("grade_level"),
        "grade_band": row.get("grade_band"),
        "subject": row.get("subject"),
        "unit_title": row.get("unit_title"),
        "topic": content.get("topic"),
        "standards": row.get("standards") or [],
        "standard_description": row.get("standard_description"),
        "formats": _formats(content),
        "whats_inside": {
            "question_count": content.get("question_count"),
            "points": content.get("points"),
            "estimated_minutes": row.get("estimated_minutes"),
            "art": content.get("art"),
            "visual_types": content.get("visual_types") or [],
            "has_source": "source_json" in (content.get("s3") or {}),
        },
        "tags": row.get("tags") or [],
        "use_count": row.get("use_count") or 0,
        "status": row.get("status"),
        "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
    }


def _fetch_or_404(conn, activity_id: str, *, published_only: bool = True) -> dict[str, Any]:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        where = ["activity_id = %s", "source = %s", "activity_type = ANY(%s)"]
        params: list[Any] = [activity_id, WORKSHEET_SOURCE, list(WORKSHEET_ACTIVITY_TYPES)]
        if published_only:
            where.append("status = 'published'")
        cur.execute(f"SELECT * FROM prebuilt_activities WHERE {' AND '.join(where)} LIMIT 1", params)
        row = cur.fetchone()
    finally:
        cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Worksheet not found")
    return dict(row)


def _s3_key(row: dict[str, Any], fmt: str) -> str:
    key = ((row.get("content") or {}).get("s3") or {}).get(fmt)
    if not key:
        raise HTTPException(status_code=404, detail=f"This worksheet has no {FORMAT_LABELS.get(fmt, fmt)} file")
    return key


def _safe_filename(title: str, suffix: str) -> str:
    return lib.safe_filename(title, suffix)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/enabled")
async def enabled(teacher_id: str = Depends(require_teacher)):
    """Cheap probe the dashboard uses to show or hide the library entry points."""
    return {"enabled": library_enabled(teacher_id), "configured": lib.is_configured()}


@router.get("/facets")
async def facets(_teacher_id: str = Depends(require_library), conn=Depends(get_db)):
    """Counts per grade, subject, unit and type so the UI only shows shelves with content."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    base_where = "WHERE source = %s AND status = 'published' AND activity_type = ANY(%s)"
    params = [WORKSHEET_SOURCE, list(WORKSHEET_ACTIVITY_TYPES)]
    try:
        cur.execute(
            f"""SELECT grade_level, grade_band, COUNT(*) AS count FROM prebuilt_activities {base_where}
                GROUP BY grade_level, grade_band ORDER BY {GRADE_ORDER_SQL}""",
            params,
        )
        grades = [dict(r) for r in cur.fetchall()]
        cur.execute(
            f"""SELECT grade_level, subject, COUNT(*) AS count FROM prebuilt_activities {base_where}
                GROUP BY grade_level, subject ORDER BY {GRADE_ORDER_SQL}, subject""",
            params,
        )
        subjects = [dict(r) for r in cur.fetchall()]
        cur.execute(
            f"""SELECT grade_level, subject, unit_title, COUNT(*) AS count FROM prebuilt_activities {base_where}
                AND unit_title IS NOT NULL
                GROUP BY grade_level, subject, unit_title ORDER BY {GRADE_ORDER_SQL}, subject, unit_title""",
            params,
        )
        units = [dict(r) for r in cur.fetchall()]
        cur.execute(
            f"""SELECT activity_type, COUNT(*) AS count FROM prebuilt_activities {base_where}
                GROUP BY activity_type ORDER BY {TYPE_ORDER_SQL}""",
            params,
        )
        types = [{**dict(r), "label": TYPE_LABELS.get(r["activity_type"], r["activity_type"])} for r in cur.fetchall()]
    finally:
        cur.close()
    return {"grades": grades, "subjects": subjects, "units": units, "types": types}


@router.get("")
async def list_worksheets(
    grade_level: Optional[str] = None,
    grade_band: Optional[str] = None,
    subject: Optional[str] = None,
    unit_title: Optional[str] = None,
    standard_code: Optional[str] = None,
    activity_type: Optional[str] = None,
    q: Optional[str] = Query(None, description="teacher-language search: title, topic, unit, standard text or code"),
    status: Optional[str] = Query("published"),
    limit: int = Query(60, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _teacher_id: str = Depends(require_library),
    conn=Depends(get_db),
):
    wheres = ["source = %s", "activity_type = ANY(%s)"]
    params: list[Any] = [WORKSHEET_SOURCE, list(WORKSHEET_ACTIVITY_TYPES)]
    if status and status != "all":
        wheres.append("status = %s")
        params.append(status)
    if grade_level:
        wheres.append("grade_level = %s")
        params.append(grade_level)
    if grade_band:
        wheres.append("grade_band = %s")
        params.append(grade_band)
    if subject:
        wheres.append("LOWER(subject) = LOWER(%s)")
        params.append(subject)
    if unit_title:
        wheres.append("unit_title = %s")
        params.append(unit_title)
    if standard_code:
        # "CCSS.Math.Content.3.NF.A.2" and "3.NF.A.2a" both find the 3.NF.A.2 sheets.
        codes = lib.candidate_codes([standard_code])
        wheres.append("(" + " OR ".join("standards::text ILIKE %s" for _ in codes) + ")")
        params.extend(f"%{c}%" for c in codes)
    if activity_type:
        if activity_type not in WORKSHEET_ACTIVITY_TYPES:
            raise HTTPException(status_code=400, detail=f"Unsupported activity_type '{activity_type}'")
        wheres.append("activity_type = %s")
        params.append(activity_type)

    words = [w for w in re.split(r"\s+", (q or "").strip()) if w][:8]
    for word in words:
        wheres.append(f"({SEARCH_TEXT_SQL}) ILIKE %s")
        params.append(f"%{word}%")

    # Browse order: grade, subject, lesson/review/quiz grouped per standard, unit tests last.
    order = f"{GRADE_ORDER_SQL}, subject, (activity_type = 'unit_test'), standards::text, {TYPE_ORDER_SQL}"
    order_params: list[Any] = []
    if words:
        # Rank by how many search words hit the title, so "weather designs" puts
        # "Designs That Beat the Weather" above the unit test that merely mentions weather.
        rank = " + ".join("CASE WHEN lesson_title ILIKE %s THEN 1 ELSE 0 END" for _ in words)
        order = f"({rank}) DESC, {order}"
        order_params = [f"%{word}%" for word in words]

    where_sql = "WHERE " + " AND ".join(wheres)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(f"SELECT COUNT(*) AS total FROM prebuilt_activities {where_sql}", params)
        total = cur.fetchone()["total"]
        cur.execute(
            f"SELECT * FROM prebuilt_activities {where_sql} ORDER BY {order} LIMIT %s OFFSET %s",
            [*params, *order_params, limit, offset],
        )
        items = [_card(dict(r)) for r in cur.fetchall()]
    finally:
        cur.close()
    return {"worksheets": items, "total": total, "limit": limit, "offset": offset}


# ---------------------------------------------------------------------------
# Dashboard: ready-made sheets for this week's plan
# ---------------------------------------------------------------------------

MAX_WEEK_STANDARDS = 8
MAX_WEEK_MATCHES_PER_STANDARD = 6


def _plan_standard_codes(plan_data: dict[str, Any]) -> list[str]:
    """Distinct standard codes across the plan's work orders, in plan order."""
    codes: list[str] = []
    for dp in (plan_data or {}).get("daily_plans") or []:
        for wo in dp.get("work_orders") or []:
            for code in wo.get("standards_ids") or []:
                if code and code not in codes:
                    codes.append(code)
    return codes


def find_current_week_plan(conn, teacher_id: str, class_id: Optional[str], today: Optional[date] = None) -> Optional[dict[str, Any]]:
    """The plan whose week contains ``today``; otherwise the nearest plan that
    starts within the next 14 days; otherwise None. Discarded plans are ignored."""
    today = today or date.today()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        wheres = ["teacher_id = %s::uuid", "status <> 'discarded'", "week_start_date IS NOT NULL",
                  "week_start_date BETWEEN %s AND %s"]
        params: list[Any] = [teacher_id, today - timedelta(days=6), today + timedelta(days=14)]
        if class_id:
            wheres.append("class_id = %s::uuid")
            params.append(class_id)
        cur.execute(
            f"""SELECT plan_id, class_id, duration_type, week_start_date, status, created_at,
                       plan_data->>'title' AS title, plan_data->>'subject' AS subject,
                       plan_data->>'grade_level' AS grade_level, plan_data
                FROM lesson_plans WHERE {' AND '.join(wheres)}
                ORDER BY (week_start_date <= %s AND week_start_date + 6 >= %s) DESC,
                         ABS(week_start_date - %s) ASC, created_at DESC
                LIMIT 1""",
            [*params, today, today, today],
        )
        row = cur.fetchone()
    finally:
        cur.close()
    return dict(row) if row else None


@router.get("/week")
async def ready_made_this_week(
    class_id: Optional[str] = Query(None),
    teacher_id: str = Depends(require_library),
    conn=Depends(get_db),
):
    """Library matches for the standards of the current week's plan (or the next
    upcoming one). ``plan`` is null when the teacher has no plan this week."""
    plan = find_current_week_plan(conn, teacher_id, class_id)
    if not plan:
        return {"plan": None, "standards": [], "total_matches": 0}

    plan_data = plan.pop("plan_data") or {}
    grade = plan.get("grade_level")
    if not grade and plan.get("class_id"):
        cur = conn.cursor()
        try:
            cur.execute("SELECT grade_level FROM classes WHERE class_id = %s::uuid", (str(plan["class_id"]),))
            found = cur.fetchone()
            grade = found[0] if found else None
        finally:
            cur.close()

    codes = _plan_standard_codes(plan_data)[:MAX_WEEK_STANDARDS]
    standards_out: list[dict[str, Any]] = []
    seen: set[str] = set()
    total = 0
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        for code in codes:
            variants = lib.candidate_codes([code])
            wheres = ["source = %s", "status = 'published'", "activity_type = ANY(%s)", "standards ?| %s::text[]"]
            params: list[Any] = [WORKSHEET_SOURCE, list(WORKSHEET_ACTIVITY_TYPES), variants]
            if grade:
                wheres.append("grade_level = %s")
                params.append(str(grade))
            cur.execute(
                f"""SELECT * FROM prebuilt_activities WHERE {' AND '.join(wheres)}
                    ORDER BY {TYPE_ORDER_SQL}, version DESC LIMIT %s""",
                [*params, MAX_WEEK_MATCHES_PER_STANDARD],
            )
            rows = [dict(r) for r in cur.fetchall() if r["activity_id"] not in seen]
            seen.update(r["activity_id"] for r in rows)
            if not rows:
                continue
            total += len(rows)
            standards_out.append({
                "code": code,
                "short_code": lib.normalize_standard_code(code),
                "description": next((r.get("standard_description") for r in rows if r.get("standard_description")), None),
                "matches": [_card(r) for r in rows],
            })
    finally:
        cur.close()

    plan["plan_id"] = str(plan["plan_id"])
    plan["class_id"] = str(plan["class_id"]) if plan.get("class_id") else None
    plan["week_start_date"] = plan["week_start_date"].isoformat() if plan.get("week_start_date") else None
    plan["created_at"] = plan["created_at"].isoformat() if plan.get("created_at") else None
    return {"plan": plan, "standards": standards_out, "total_matches": total,
            "standards_checked": len(codes)}


@router.get("/{activity_id}")
async def get_worksheet(activity_id: str, _teacher_id: str = Depends(require_library), conn=Depends(get_db)):
    row = _fetch_or_404(conn, activity_id)
    card = _card(row)
    card["content"] = {k: v for k, v in (row.get("content") or {}).items() if k != "s3"}
    # Chat-first Phase 4: batches with a source file are editable after Use (the
    # copy carries this content JSON and refines like a generated sheet).
    document = lib.source_document(row)
    card["has_source"] = document is not None
    card["content_json"] = lib.content_json_from_source(row, document) if document else None
    return card


class PreviewRequest(BaseModel):
    variant: Literal["student", "teacher"] = "student"


@router.post("/{activity_id}/preview")
async def preview_worksheet(
    activity_id: str,
    req: PreviewRequest | None = None,
    _teacher_id: str = Depends(require_library),
    conn=Depends(get_db),
):
    """Short-lived URL of the HTML to render in an iframe. Student variant has no answer key."""
    variant = (req or PreviewRequest()).variant
    row = _fetch_or_404(conn, activity_id)
    key = _s3_key(row, "student_html" if variant == "student" else "teacher_html")
    try:
        url = lib.presign_get(key)
    except Exception as exc:
        log.exception("presign failed for %s", key)
        raise HTTPException(status_code=502, detail=f"Could not reach the worksheet library: {exc}")
    return {"activity_id": activity_id, "variant": variant, "url": url, "expires_in": lib.presign_ttl()}


class DownloadRequest(BaseModel):
    format: Literal["pdf", "student_pdf", "teacher_pdf", "docx", "student_html", "teacher_html"] = "pdf"


@router.post("/{activity_id}/download")
async def download_worksheet(
    activity_id: str,
    req: DownloadRequest | None = None,
    _teacher_id: str = Depends(require_library),
    conn=Depends(get_db),
):
    """Short-lived download URL. ``pdf`` means the teacher PDF (with key)."""
    fmt = (req or DownloadRequest()).format
    fmt = "teacher_pdf" if fmt == "pdf" else fmt
    row = _fetch_or_404(conn, activity_id)
    key = _s3_key(row, fmt)
    title = (row.get("content") or {}).get("title") or row.get("lesson_title") or activity_id
    suffix = {"docx": ".docx", "student_html": ".html", "teacher_html": ".html"}.get(fmt, ".pdf")
    label = "" if fmt.startswith("teacher") or fmt == "docx" else "_student"
    try:
        url = lib.presign_get(key, download_name=_safe_filename(f"{title}{label}", suffix))
    except Exception as exc:
        log.exception("presign failed for %s", key)
        raise HTTPException(status_code=502, detail=f"Could not reach the worksheet library: {exc}")
    return {"activity_id": activity_id, "format": fmt, "url": url, "expires_in": lib.presign_ttl()}


class UseRequest(BaseModel):
    class_id: Optional[str] = None
    title: Optional[str] = None
    reuse: bool = False       # printing again: hand back this class's copy instead of making another


@router.post("/{activity_id}/use")
async def use_worksheet(
    activity_id: str,
    req: UseRequest | None = None,
    teacher_id: str = Depends(require_library),
    conn=Depends(get_db),
):
    """Copy the student-safe files into the teacher's own assignment. No credits are charged."""
    req = req or UseRequest()
    row = _fetch_or_404(conn, activity_id)
    content = row.get("content") or {}
    s3 = content.get("s3") or {}
    if "student_html" not in s3:
        raise HTTPException(status_code=409, detail="This worksheet has no student copy yet")

    if req.class_id:
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid AND teacher_id = %s::uuid", (req.class_id, teacher_id))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Class not found")
            if req.reuse:
                cur.execute(
                    "SELECT assignment_id::text FROM assignments WHERE teacher_id = %s::uuid AND class_id = %s::uuid "
                    "AND file_paths->>'prebuilt_activity_id' = %s AND status = 'complete' "
                    "ORDER BY created_at DESC LIMIT 1",
                    (teacher_id, req.class_id, activity_id),
                )
                existing = cur.fetchone()
                if existing:
                    return {"assignment_id": existing[0], "reused": True}
        finally:
            cur.close()

    try:
        return lib.attach_worksheet_as_assignment(conn, row, teacher_id, req.class_id, title=req.title)
    except lib.LibraryCopyError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        log.exception("assignment insert failed")
        raise HTTPException(status_code=500, detail=f"Could not create the assignment: {exc}")
