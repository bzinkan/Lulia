"""Focused Next Week Pack API.

This is a launch-mode wrapper over the existing planner. It keeps the old plan
engine as the source of truth while giving the dashboard a product-specific
surface for "next week's ready-to-teach pack."
"""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.crews.planning_crew import count_plan_terminal, finalize_plan, run_planner
from src.lms_agents.routers.plans import start_plan_generation
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.content_quality_gate import latest_quality_for_assignment
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.plan_reviser import MAX_MESSAGE_CHARS, PlanProblem, revise_preview, undo_preview
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.week_focus import MAX_NOTE_CHARS, FocusProblem, focus_options, resolve_focus

router = APIRouter(prefix="/next-week", tags=["Next Week"])

DEFAULT_INCLUDE = ["worksheet", "quiz_test"]
DAY_IDS = ["mon", "tue", "wed", "thu", "fri"]


class NextWeekPreviewRequest(BaseModel):
    class_id: str
    week_start: str | None = None
    days: int = Field(5, ge=1, le=5)
    include: list[str] = Field(default_factory=lambda: list(DEFAULT_INCLUDE))
    content_source: str = "curriculum"
    custom_prompt: str | None = None
    standards_input: str | None = None
    period_length_minutes: int | None = None
    # What the week covers, chosen by the teacher. Sending any of these makes it a focused plan.
    unit_id: str | None = Field(default=None, max_length=200)
    standards: list[str] | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS * 2)


class NextWeekApproveRequest(BaseModel):
    sync_to_classroom: bool = False


class NextWeekReviseRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS * 2)


def _class_for_teacher(class_id: str, teacher_id: str) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM classes WHERE class_id = %s::uuid", (class_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def _plan_for_teacher(plan_id: str, teacher_id: str) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM lesson_plans WHERE plan_id = %s::uuid", (plan_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Plan not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def _safe_include(include: list[str]) -> list[str]:
    allowed = {"worksheet", "quiz_test", "interactive", "slides", "forms", "exit_ticket"}
    mapped = []
    for item in include:
        if item == "video":
            continue
        if item == "exit_ticket":
            mapped.append("quiz_test")
        elif item in allowed:
            mapped.append(item)
    return list(dict.fromkeys(mapped)) or list(DEFAULT_INCLUDE)


def _merge_progress_metadata(plan_data: dict) -> list[dict]:
    """Return UI assignment progress with stable metadata from material rows."""
    progress = plan_data.get("generation_progress") or {}
    materials = progress.get("materials") or []
    assignments = progress.get("assignments") or []
    material_by_assignment = {
        str(item.get("assignment_id")): item
        for item in materials
        if item.get("assignment_id")
    }
    merged = []
    for item in assignments:
        entry = dict(item)
        material = material_by_assignment.get(str(entry.get("assignment_id"))) or {}
        for key in ("source_assignment_id", "revision_action", "source"):
            if entry.get(key) is None and material.get(key) is not None:
                entry[key] = material[key]
        merged.append(entry)
    progress["assignments"] = merged
    plan_data["generation_progress"] = progress
    return merged


@router.get("/focus")
def next_week_focus(class_id: UUID = Query(...), teacher_id: str = Depends(require_teacher)):
    """The units and standards this class can cover next week. No model call."""
    _class_for_teacher(str(class_id), teacher_id)
    return focus_options(str(class_id))


# Plain `def` on the routes that call a model: FastAPI runs them on a worker thread. A preview
# takes over a minute, and on the event loop it stopped the server answering health checks.
@router.post("/preview")
def preview_next_week(
    req: NextWeekPreviewRequest,
    teacher_id: str = Depends(require_teacher),
):
    cls = _class_for_teacher(req.class_id, teacher_id)
    week_start = None
    if req.week_start:
        try:
            week_start = date.fromisoformat(req.week_start)
        except ValueError:
            return JSONResponse({"error": "Invalid week_start date"}, status_code=400)

    focus = None
    if req.unit_id or req.standards or (req.note or "").strip():
        try:
            focus = resolve_focus(req.class_id, req.unit_id, req.standards, req.note)
        except FocusProblem as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    result = run_planner(
        class_id=req.class_id,
        teacher_id=teacher_id,
        duration_type="week",
        selected_days=DAY_IDS[: req.days],
        week_start_date=week_start,
        design_theme="modern_clean",
        material_types=_safe_include(req.include),
        content_source=req.content_source,
        custom_prompt=req.custom_prompt,
        standards_input=req.standards_input,
        period_length_minutes=req.period_length_minutes or cls.get("period_length_minutes"),
        focus=focus,
    )
    if result.get("error"):
        return JSONResponse(result, status_code=400)
    result["product_flow"] = "next_week_pack"
    result["launch_defaults"] = {
        "video_excluded": True,
        "material_strategy": "hybrid_library_first",
    }
    return result


@router.get("/{plan_id}")
async def get_next_week(
    plan_id: UUID,
    teacher_id: str = Depends(require_teacher),
):
    plan = _plan_for_teacher(str(plan_id), teacher_id)
    if plan.get("status") == "generating":
        try:
            progress = count_plan_terminal(str(plan_id))
            if progress.get("total", 0) and progress.get("done", 0) >= progress.get("total", 0):
                finalize_plan(str(plan_id))
            plan = _plan_for_teacher(str(plan_id), teacher_id)
        except Exception:
            # Polling should stay read-only from the user's point of view even if
            # a background refresh misses; Inngest will retry the same refresh.
            pass
    pdata = plan.get("plan_data") or {}
    assignments = _merge_progress_metadata(pdata)
    for item in assignments:
        aid = item.get("assignment_id")
        # count_plan_terminal already writes the quality summary into progress;
        # only hit content_quality_scores for entries that don't carry one yet.
        if aid and not item.get("quality"):
            item["quality"] = latest_quality_for_assignment(str(aid), teacher_id)
    return {
        "plan_id": str(plan["plan_id"]),
        "status": plan["status"],
        "duration_type": plan["duration_type"],
        "week_start_date": plan["week_start_date"],
        "plan_data": pdata,
        "assignments": assignments,
    }


@router.post("/{plan_id}/revise")
@limiter.limit("20/minute")
def revise_next_week(
    request: Request,
    plan_id: UUID,
    req: NextWeekReviseRequest,
    teacher_id: str = Depends(require_teacher),
):
    """The teacher says what to change in the preview. Nothing is built until they approve."""
    _plan_for_teacher(str(plan_id), teacher_id)
    try:
        return revise_preview(str(plan_id), teacher_id, req.message)
    except PlanProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.post("/{plan_id}/undo")
def undo_next_week(plan_id: UUID, teacher_id: str = Depends(require_teacher)):
    """Puts the preview back as it was before the last change."""
    _plan_for_teacher(str(plan_id), teacher_id)
    try:
        return undo_preview(str(plan_id), teacher_id)
    except PlanProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.put("/{plan_id}/approve")
async def approve_next_week(
    plan_id: UUID,
    req: NextWeekApproveRequest = NextWeekApproveRequest(),
    teacher_id: str = Depends(require_teacher),
):
    _plan_for_teacher(str(plan_id), teacher_id)
    # Same state change + enqueue as PUT /plans/{id}/approve, one implementation.
    try:
        await start_plan_generation(str(plan_id), req.sync_to_classroom)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not enqueue generation: {e}")

    return {"plan_id": str(plan_id), "status": "generating"}
