"""Plan routes — suggest, approve, modify, start-over, list."""
import logging
import os
from datetime import date
from typing import Annotated, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, Field
from src.lms_agents.tools import humanities_sources, plan_humanities
from src.lms_agents.tools import private_files

from src.lms_agents.crews.planning_crew import run_planner, approve_plan, check_reader_lesson
from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403
from src.lms_agents.tools.week_materials import preview_without_retired_orders

log = logging.getLogger(__name__)

router = APIRouter(prefix="/plans", tags=["Plans"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


async def start_plan_generation(plan_id: str, sync_to_classroom: bool = False, *, teacher_id: str,
                                illustrated_worksheet_days=None, expected_revision: int | None = None,
                                collection_versions=None, print_look=None, shared_diagrams=None) -> None:
    """Flip a plan to 'generating' and hand it to the durable plan_approval
    workflow. Shared by PUT /plans/{id}/approve and PUT /next-week/{id}/approve
    so the two product surfaces cannot drift. Recheck plan and class ownership
    before enqueueing the worker with the verified owner. Raises
    launch_limits.DailyCapReached when today's packs are used up."""
    import inngest as _inngest
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.tools.launch_limits import check_pack_cap

    conn = _pool_get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""SELECT p.teacher_id::text, p.status, p.approved_at, p.plan_data, c.grade_level,
                              c.subject, p.class_id::text
                       FROM lesson_plans p LEFT JOIN classes c ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id
                       WHERE p.plan_id=%s AND p.teacher_id=%s AND p.status <> 'discarded'
                         AND (p.class_id IS NULL OR c.class_id IS NOT NULL) FOR UPDATE OF p""", (plan_id, teacher_id))
        before = cur.fetchone()
        if not before:
            raise ValueError("No available plan for this account")
        data = before[3] or {}
        shape = data.get("day_shape") or {}
        package = shape.get("package_request")
        retry_empty = (package and before[1] == "failed" and not data.get("generation_progress")
                       and all(x is None for x in (collection_versions, print_look, illustrated_worksheet_days)))
        if expected_revision is not None and (
            (before[1] != "suggested" and not retry_empty) or expected_revision != int(data.get("revision") or 0)
        ):
            raise HTTPException(status_code=409, detail="This preview changed. Reload and review it before approval.")
        if package:
            from src.lms_agents.tools.package_request import check_available
            from src.lms_agents.tools.school_calendar import filter_school_days_for_planner
            from datetime import timedelta

            if expected_revision is None:
                raise HTTPException(status_code=409, detail="Review this package in Week Plan before building it.")
            if sync_to_classroom:
                raise HTTPException(status_code=409, detail="Review the completed materials before publishing.")
            if retry_empty:
                cur.execute("SELECT 1 FROM assignments WHERE plan_id=%s AND teacher_id=%s LIMIT 1", (plan_id, teacher_id))
                if cur.fetchone():
                    raise HTTPException(status_code=409, detail="This package already has materials. Check the failed item.")
            cur.execute("SELECT grade_level, subject FROM classes WHERE class_id=%s AND teacher_id=%s FOR UPDATE",
                        (before[6], teacher_id))
            cls = cur.fetchone()
            if not cls or str(cls[0]) != str(data.get("grade_level")) or cls[1] != data.get("subject"):
                raise HTTPException(status_code=409, detail="The class changed. Preview this package again.")
            days = data.get("daily_plans") or []
            if not days or not days[0].get("date"):
                raise HTTPException(status_code=409, detail="Choose teaching dates and preview this package again.")
            first = date.fromisoformat(days[0]["date"])
            requested = [d["day"] for d in days]
            sheets = {d["day"] for d in days if any(o.get("output_template_id") == "worksheet"
                                                      for o in d.get("work_orders") or [])}
            if set(illustrated_worksheet_days or []) - sheets:
                raise HTTPException(status_code=409, detail="Choose illustrations only for days with a worksheet.")
            scheduled, _ = filter_school_days_for_planner(teacher_id, first - timedelta(days=first.weekday()),
                                                          requested, class_id=before[6])
            if scheduled != requested:
                raise HTTPException(status_code=409, detail="Teaching dates changed. Preview this package again.")
            with conn.cursor(cursor_factory=RealDictCursor) as guard:
                check_available(guard, teacher_id, before[6], first, plan_id)
        if day := data.get("reader_lesson_date"):
            with conn.cursor(cursor_factory=RealDictCursor) as guard:
                check_reader_lesson(guard, teacher_id, before[6], date.fromisoformat(day), str(data["grade_level"]),
                                    approving=True)
        grade = data.get("grade_level") or before[4]
        subject = data.get("subject") or before[5]
        plan_humanities.validate_plan({**data, "grade_level": grade, "subject": subject},
                                      enabled=plan_humanities.permitted(before[0], grade, subject))
        selections = {"illustrated_worksheet_days": illustrated_worksheet_days} if illustrated_worksheet_days is not None else {}
        if shared_diagrams is not None:
            from src.lms_agents.tools import week_diagrams
            if (expected_revision is None or before[1] != "suggested" or before[2] or sync_to_classroom
                    or str(shared_diagrams.class_id) != before[6]):
                raise HTTPException(status_code=409, detail="Choose diagrams in the current class preview.")
            # The plan is locked above. Recheck class ownership and any existing material before saving the choice.
            cur.execute("""SELECT subject, grade_level FROM classes WHERE teacher_id=%s AND class_id=%s
                           AND archived_at IS NULL FOR SHARE""", (teacher_id, before[6]))
            cls = cur.fetchone()
            if not cls or cls[0] != data.get("subject") or str(cls[1]) != str(data.get("grade_level")):
                raise HTTPException(status_code=409, detail="The class changed. Review the preview again.")
            cur.execute("SELECT 1 FROM assignments WHERE plan_id=%s LIMIT 1", (plan_id,))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="This plan already has materials. Its diagrams are locked.")
            try:
                selections["figures"] = week_diagrams.checked(data, shared_diagrams.items)
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        if print_look is not None:
            from src.lms_agents.tools.sheet_looks import PRINT_LOOKS
            if expected_revision is None or not shape.get("by_lesson") or print_look not in ("retro_earth", *PRINT_LOOKS):
                raise HTTPException(status_code=409, detail="Review the appearance in the current Week Plan preview.")
            selections["day_shape"] = {**shape, "print_look": print_look}
        if collection_versions is not None:
            from src.lms_agents.tools import lesson_collection

            if expected_revision is None:
                raise HTTPException(status_code=409, detail="Review the preview before requesting adapted copies.")
            try:
                selections["collection_versions"] = lesson_collection.checked_versions(data, collection_versions)
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        check_pack_cap(before[0], plan_id, conn)
        cur.execute(
            """UPDATE lesson_plans SET status = 'generating', approved_at = NOW(),
               plan_data = plan_data || %s::jsonb WHERE plan_id = %s AND teacher_id=%s""",
            (Json(selections), plan_id, teacher_id),
        )
        conn.commit()
        cur.close()
    finally:
        conn.close()

    # Fire Inngest event — the plan_approval function picks it up with
    # automatic retries and observability via the Inngest dashboard.
    try:
        await inngest_client.send(
            _inngest.Event(
                name="plan/approval.requested",
                data={"plan_id": plan_id, "teacher_id": teacher_id, "class_id": before[6],
                      "sync_to_classroom": sync_to_classroom},
            )
        )
    except Exception:
        # Nothing will build it, so it must not read as a week being built.
        if before:
            conn = _pool_get_connection()
            try:
                cur = conn.cursor()
                cur.execute("UPDATE lesson_plans SET status = %s, approved_at = %s, plan_data = %s "
                            "WHERE plan_id = %s AND teacher_id=%s AND status = 'generating'",
                            (before[1], before[2], Json(data), plan_id, teacher_id))
                conn.commit()
                cur.close()
            finally:
                conn.close()
        raise


def get_db_conn():
    """Direct (non-generator) pooled connection — used from background threads
    and other call sites that can't `yield`. Caller still invokes `.close()`,
    which releases back to the pool.
    """
    return _pool_get_connection()


class PlannedSourceActivity(BaseModel):
    day: Literal["mon", "tue", "wed", "thu", "fri"]
    activity: str = Field(max_length=50)
    source_ids: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(default_factory=list, max_length=7)
    source_set_id: str | None = Field(default=None, max_length=100)
    prompt: str = Field(default="", max_length=1500)


class SuggestPlanRequest(BaseModel):
    humanities_selections: list[PlannedSourceActivity] = Field(default_factory=list, max_length=5)
    class_id: str | None = None
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    duration_type: str = "week"
    selected_days: list[str] | None = None
    week_start_date: str | None = None
    design_theme: str = "modern_clean"
    # Teacher preferences for what to generate
    material_types: list[str] | None = None       # ['worksheet', 'interactive', 'quiz_test', 'slides', 'video', 'forms']
    content_source: str | None = None              # 'curriculum' | 'standards' | 'custom'
    custom_prompt: str | None = None               # teacher's description of what to teach
    standards_input: str | None = None             # comma-separated standard codes
    period_length_minutes: int | None = None       # class length; falls back to the class's saved length


class ModifyPlanRequest(BaseModel):
    daily_plans: list[dict] | None = None
    weeks: list[dict] | None = None       # multi-week (unit) edits — keeps the stored weeks[] in sync


# Plain `def`: FastAPI runs it on a worker thread, because the planner's model calls
# take over a minute and must not stop the server answering anyone else.
@router.post("/suggest")
def suggest_plan(
    req: SuggestPlanRequest,
    teacher_id: str = Depends(require_teacher),
):
    """
    Trigger the Lesson Planner to generate a plan.
    Returns the plan for preview before approval.
    """
    week_start = None
    if req.week_start_date:
        try:
            week_start = date.fromisoformat(req.week_start_date)
        except ValueError:
            return JSONResponse({"error": "Invalid date format"}, status_code=400)

    if not req.class_id:
        return JSONResponse({"error": "Choose a class first."}, status_code=422)
    req.teacher_id = teacher_id
    conn_check = get_db_conn()
    cur_check = conn_check.cursor()
    cur_check.execute(
        "SELECT teacher_id, period_length_minutes FROM classes WHERE class_id = %s::uuid",
        (req.class_id,),
    )
    cls = cur_check.fetchone()
    cur_check.close()
    conn_check.close()
    if not cls:
        return JSONResponse({"error": "Class not found"}, status_code=404)
    assert_owner_or_403(teacher_id, cls[0])

    result = run_planner(
        class_id=req.class_id,
        teacher_id=req.teacher_id,
        duration_type=req.duration_type,
        selected_days=req.selected_days,
        week_start_date=week_start,
        design_theme=req.design_theme,
        material_types=req.material_types,
        humanities_selections=[item.model_dump() for item in req.humanities_selections],
        content_source=req.content_source,
        custom_prompt=req.custom_prompt,
        standards_input=req.standards_input,
        period_length_minutes=req.period_length_minutes or cls[1],
    )
    return result


class ApproveRequest(BaseModel):
    sync_to_classroom: bool = False


@router.put("/{plan_id}/approve")
async def approve(
    plan_id: UUID,
    req: ApproveRequest = ApproveRequest(),
    teacher_id: str = Depends(require_teacher),
):
    """
    Approve the plan — kicks off material generation in the background.

    Returns immediately with status='generating'. The frontend polls
    GET /plans/{id} to check progress. The plan_data.generation_progress
    field updates after each material finishes:
      { completed: 2, total: 5, assignments: [...] }

    When all materials are done, plan status changes to 'complete'.
    """
    plan_id_str = str(plan_id)
    conn_check = get_db_conn()
    cur_check = conn_check.cursor(cursor_factory=RealDictCursor)
    cur_check.execute("SELECT teacher_id FROM lesson_plans WHERE plan_id = %s", (plan_id_str,))
    row = cur_check.fetchone()
    cur_check.close()
    conn_check.close()
    if not row:
        return JSONResponse({"error": "Plan not found"}, status_code=404)
    assert_owner_or_403(teacher_id, row["teacher_id"])

    from src.lms_agents.tools.launch_limits import DailyCapReached
    try:
        await start_plan_generation(plan_id_str, req.sync_to_classroom, teacher_id=teacher_id)
    except humanities_sources.SourceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except DailyCapReached as exc:
        return JSONResponse({"error": str(exc)}, status_code=429)

    return {"plan_id": plan_id_str, "status": "generating"}


@router.put("/{plan_id}/modify")
async def modify_plan(
    plan_id: UUID,
    req: ModifyPlanRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Update specific days/work_orders in a plan. Accepts daily_plans (single
    week) and/or weeks[] (multi-week unit) — both are written so the UI and the
    PDF export (which renders from weeks[]) stay consistent."""
    cur = conn.cursor()
    # Build a nested jsonb_set so a unit edit updates both keys in one write.
    expr = "plan_data"
    params: list = []
    if req.daily_plans is not None:
        expr = f"jsonb_set({expr}, '{{daily_plans}}', %s)"
        params.append(Json(req.daily_plans))
    if req.weeks is not None:
        expr = f"jsonb_set({expr}, '{{weeks}}', %s)"
        params.append(Json(req.weeks))
    if not params:
        cur.close()
        return JSONResponse({"error": "Nothing to modify"}, status_code=400)
    if params:
        params.extend([str(plan_id), teacher_id])
        cur.execute(
            f"""UPDATE lesson_plans
                SET plan_data = {expr}, status = 'suggested'
                WHERE plan_id = %s AND teacher_id = %s::uuid
                  AND plan_data->>'reader_lesson_date' IS NULL
                  AND plan_data #> '{{day_shape,package_request}}' IS NULL
                  AND plan_data #> '{{focus,pacing_days}}' IS NULL""",
            params,
        )
        if cur.rowcount == 0:
            cur.execute(
                "SELECT 1 FROM lesson_plans WHERE plan_id = %s AND teacher_id = %s::uuid",
                (str(plan_id), teacher_id),
            )
            exists = cur.fetchone()
            cur.close()
            if exists:
                return JSONResponse({"error": "Edit this plan in Week Plan."}, status_code=409)
            return JSONResponse({"error": "Plan not found"}, status_code=404)
    conn.commit()
    cur.close()
    return {"plan_id": str(plan_id), "status": "modified"}


@router.put("/{plan_id}/start-over")
async def start_over(
    plan_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Discard plan and re-suggest."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE lesson_plans SET status = 'discarded' WHERE plan_id = %s AND teacher_id = %s::uuid",
        (str(plan_id), teacher_id),
    )
    if cur.rowcount == 0:
        cur.close()
        return JSONResponse({"error": "Plan not found"}, status_code=404)
    conn.commit()
    cur.close()
    return {"plan_id": str(plan_id), "status": "discarded"}


@router.get("/{plan_id}")
async def get_plan(
    plan_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Get plan details with status."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT plan_id, class_id, teacher_id, duration_type, selected_days,
                  week_start_date, status, plan_data, approved_at, created_at
           FROM lesson_plans WHERE plan_id = %s""",
        (str(plan_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Plan not found"}, status_code=404)
    assert_owner_or_403(teacher_id, row["teacher_id"])
    if row["status"] == "suggested":
        return {**row, "plan_data": preview_without_retired_orders(row["plan_data"] or {})}
    return dict(row)


@router.get("")
async def list_plans(
    class_id: Optional[str] = Query(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List plans for a class."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cols = ("plan_id, class_id, duration_type, week_start_date, status, created_at, "
            "plan_data->>'title' AS title, "
            "plan_data->>'subject' AS subject, plan_data->>'grade_level' AS grade_level")
    # Hide soft-discarded plans from the My Plans list.
    if class_id:
        cur.execute(
            f"""SELECT {cols} FROM lesson_plans
                WHERE class_id = %s::uuid AND teacher_id = %s::uuid AND status <> 'discarded'
                ORDER BY created_at DESC LIMIT 50""",
            (class_id, teacher_id),
        )
    else:
        cur.execute(
            f"""SELECT {cols} FROM lesson_plans
                WHERE teacher_id = %s::uuid AND status <> 'discarded'
                ORDER BY created_at DESC LIMIT 50""",
            (teacher_id,),
        )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"plans": rows}


@router.post("/{plan_id}/export-pdf", dependencies=[Depends(private_files.file_session)])
async def export_plan_pdf(
    plan_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Render a private copy and return a temporary link to the plan owner."""
    import asyncio

    from src.lms_agents.tools import storage
    from src.lms_agents.tools.plan_renderer import render_plan_pdf

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT lp.plan_id, lp.teacher_id, lp.duration_type, lp.week_start_date,
                  lp.plan_data, c.name AS class_name
           FROM lesson_plans lp LEFT JOIN classes c ON c.class_id = lp.class_id AND c.teacher_id = lp.teacher_id
           WHERE lp.plan_id = %s AND lp.teacher_id = %s AND lp.status <> 'discarded'""",
        (str(plan_id), teacher_id),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        return JSONResponse({"error": "Plan not found"}, status_code=404)
    assert_owner_or_403(teacher_id, row["teacher_id"])

    pdata = row["plan_data"] or {}
    plan_input = {
        **pdata,
        "class_name": row.get("class_name"),
        "duration_type": row.get("duration_type"),
        "week_start_date": str(row.get("week_start_date") or ""),
    }
    try:
        pdf = await asyncio.to_thread(render_plan_pdf, plan_input)
    except Exception as e:
        cur.close()
        log.warning(f"[Plans] PDF render failed: {e}")
        return JSONResponse({"error": f"PDF render failed: {e}"}, status_code=500)

    key = f"private/{teacher_id}/plans/{plan_id}.pdf"
    storage.put_bytes("lulia-generated", key, pdf, content_type="application/pdf")
    url = storage.presigned_get("lulia-generated", key, expires=300)
    cur.execute("""UPDATE lesson_plans SET pdf_path = %s WHERE plan_id = %s AND teacher_id = %s
                   AND status <> 'discarded'""", (key, str(plan_id), teacher_id))
    if not cur.rowcount:
        cur.close()
        return JSONResponse({"error": "Plan not found"}, status_code=404)
    conn.commit()
    cur.close()
    return {"plan_id": str(plan_id), "pdf_url": url}


@router.delete("/{plan_id}")
async def delete_plan(
    plan_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Soft-delete a plan from the My Plans list (status='discarded'; nothing is hard-deleted)."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE lesson_plans SET status = 'discarded' WHERE plan_id = %s AND teacher_id = %s::uuid",
        (str(plan_id), teacher_id),
    )
    ok = cur.rowcount > 0
    conn.commit()
    cur.close()
    if not ok:
        return JSONResponse({"error": "Plan not found"}, status_code=404)
    return {"plan_id": str(plan_id), "status": "deleted"}
