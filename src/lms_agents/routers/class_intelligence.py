"""Class Intelligence API — per-class context accumulation endpoints."""
import logging
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.class_intelligence import (
    get_class_context,
    get_ai_context_prompt,
    record_standard_covered,
    rate_activity as _rate_activity,
    note_misconception as _note_misconception,
    add_vocabulary as _add_vocabulary,
    update_class_profile as _update_class_profile,
    update_pacing as _update_pacing,
    rebuild_ai_context,
    get_current_curriculum_context,
    get_standards_coverage,
    override_position,
)
from src.lms_agents.tools.class_standards import set_standard_taught, standard_detail, standards_for_class
from src.lms_agents.tools.curriculum_generator import generate_curriculum_from_standards, units_for_class
from src.lms_agents.tools.custom_units import (
    MAX_NAME_CHARS,
    MAX_STANDARDS_PER_UNIT,
    MAX_SUMMARY_CHARS,
    MAX_TEXT_CHARS,
    MAX_UNITS_PER_CLASS,
    MAX_UNITS_PER_LIST,
    UnitProblem,
    delete_unit,
    draft_units,
    reorder_units,
    save_units,
    unit_catalog,
    update_unit,
)
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.standards_shelf import own_shelf, state_conflict, state_shelf

log = logging.getLogger(__name__)


def _require_class_owner(
    class_id: str,
    teacher_id: str = Depends(require_teacher),
) -> str:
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
    return teacher_id


router = APIRouter(
    prefix="/classes/{class_id}/intelligence",
    tags=["Class Intelligence"],
    dependencies=[Depends(_require_class_owner)],
)


# --- Request models ---

class StandardCoveredRequest(BaseModel):
    code: str


class RateActivityRequest(BaseModel):
    activity_id: str
    type: str
    topic: str
    rating: int
    notes: str = ""


class MisconceptionRequest(BaseModel):
    topic: str
    misconception: str
    correction: str = ""


class VocabularyTerm(BaseModel):
    term: str
    definition: str = ""
    subject_area: str = ""


class VocabularyRequest(BaseModel):
    terms: list[VocabularyTerm]


class ProfileRequest(BaseModel):
    strengths: Optional[list[str]] = None
    challenges: Optional[list[str]] = None


class PacingRequest(BaseModel):
    status: str
    current_unit: str = ""
    notes: str = ""


# --- Endpoints ---

@router.get("/")
async def get_intelligence(class_id: str):
    """Get full class intelligence for a class."""
    try:
        ctx = get_class_context(class_id)
        return ctx
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to get intelligence: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.get("/context")
async def get_context_prompt(class_id: str):
    """Get just the AI context prompt string."""
    try:
        prompt = get_ai_context_prompt(class_id)
        return {"class_id": class_id, "context_prompt": prompt}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to get context: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/standard-covered")
async def standard_covered(class_id: str, req: StandardCoveredRequest):
    """Record a standard as covered."""
    try:
        record_standard_covered(class_id, req.code)
        return {"status": "ok", "standard": req.code}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to record standard: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/rate-activity")
async def rate_activity_endpoint(class_id: str, req: RateActivityRequest):
    """Rate an activity's effectiveness."""
    try:
        _rate_activity(class_id, req.activity_id, req.type, req.topic, req.rating, req.notes)
        return {"status": "ok"}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to rate activity: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/misconception")
async def misconception_endpoint(class_id: str, req: MisconceptionRequest):
    """Note a common misconception."""
    try:
        _note_misconception(class_id, req.topic, req.misconception, req.correction)
        return {"status": "ok"}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to note misconception: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/vocabulary")
async def vocabulary_endpoint(class_id: str, req: VocabularyRequest):
    """Add vocabulary terms."""
    try:
        terms = [t.model_dump() for t in req.terms]
        _add_vocabulary(class_id, terms)
        return {"status": "ok", "count": len(terms)}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to add vocabulary: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.put("/profile")
async def profile_endpoint(class_id: str, req: ProfileRequest):
    """Update class strengths and/or challenges."""
    try:
        _update_class_profile(class_id, strengths=req.strengths, challenges=req.challenges)
        return {"status": "ok"}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to update profile: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.put("/pacing")
async def pacing_endpoint(class_id: str, req: PacingRequest):
    """Update pacing status."""
    try:
        _update_pacing(class_id, req.status, req.current_unit, req.notes)
        return {"status": "ok"}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to update pacing: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/rebuild")
async def rebuild_endpoint(class_id: str):
    """Force rebuild of AI context summary."""
    try:
        summary = rebuild_ai_context(class_id)
        return {"status": "ok", "context_prompt": summary}
    except Exception as e:
        log.error(f"[ClassIntel API] Failed to rebuild context: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


# ---------------------------------------------------------------------------
# Curriculum position + generation endpoints
# ---------------------------------------------------------------------------

@router.get("/curriculum/position")
async def curriculum_position_endpoint(class_id: str):
    """Get the teacher's current curriculum position for this class."""
    try:
        ctx = get_current_curriculum_context(class_id)
        if ctx is None:
            return {"has_curriculum": False}
        return {"has_curriculum": True, **ctx}
    except Exception as e:
        log.error(f"[ClassIntel API] Curriculum position failed: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.get("/curriculum/gaps")
async def curriculum_gaps_endpoint(class_id: str):
    """
    Get standards coverage for a class — works WITH or WITHOUT a curriculum.
    Without: flat list of covered standards from activity log.
    With: grouped by unit with per-unit completion percentages.
    """
    try:
        return get_standards_coverage(class_id)
    except Exception as e:
        log.error(f"[ClassIntel API] Curriculum gaps failed: {e}")
        return JSONResponse({"error": "Lulia couldn't load this class's curriculum. Try again."}, status_code=500)


class PositionOverrideRequest(BaseModel):
    target_calendar_id: str


@router.post("/curriculum/jump")
async def curriculum_jump_endpoint(class_id: str, req: PositionOverrideRequest):
    """Teacher manually jumps to a specific unit."""
    try:
        override_position(class_id, req.target_calendar_id)
        ctx = get_current_curriculum_context(class_id)
        return {"status": "ok", "new_position": ctx}
    except Exception as e:
        log.error(f"[ClassIntel API] Position jump failed: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


class StandardTaughtRequest(BaseModel):
    code: str = Field(min_length=1, max_length=120)
    taught: bool


@router.get("/curriculum/standards")
def curriculum_standards_endpoint(class_id: str):
    """Each standard in this class's curriculum: its wording, its sheets, and whether it is taught."""
    try:
        return standards_for_class(class_id)
    except Exception as e:
        log.error(f"[ClassIntel API] Curriculum standards failed: {e}")
        return JSONResponse({"error": "Lulia couldn't load these standards. Try again."}, status_code=500)


@router.get("/curriculum/standard")
def curriculum_standard_endpoint(class_id: str, code: str = Query(..., min_length=1, max_length=120)):
    """One standard this class can use, for the panel any Curriculum tab opens."""
    try:
        detail = standard_detail(class_id, code.strip())
    except Exception as e:
        log.error(f"[ClassIntel API] One standard failed: {e}")
        return JSONResponse({"error": "Lulia couldn't load this standard. Try again."}, status_code=500)
    return detail or JSONResponse({"error": "That standard is not one of this class's."}, status_code=404)


@router.get("/curriculum/state-standards")
def curriculum_state_standards_endpoint(
    class_id: str,
    state_code: Optional[str] = Query(None, pattern="^[A-Za-z]{2}$"),
    compare_code: Optional[str] = Query(None, min_length=1, max_length=120),
    teacher_id: str = Depends(_require_class_owner),
):
    """A state's own standards for this class, with what covers each. No model call."""
    try:
        if compare_code is not None:
            detail = state_conflict(class_id, teacher_id, state_code, compare_code.strip())
            return detail or JSONResponse({"error": "No current conflict for that code in this list."}, status_code=404)
        return state_shelf(class_id, state_code)
    except Exception as e:
        log.error(f"[ClassIntel API] State standards failed: {e}")
        return JSONResponse({"error": "Lulia couldn't load these standards. Try again."}, status_code=500)


@router.get("/curriculum/own-standards")
def curriculum_own_standards_endpoint(class_id: str, everything: bool = False):
    """The standards this class's teacher uploaded, with what covers each. No model call."""
    try:
        return own_shelf(class_id, everything=everything)
    except Exception as e:
        log.error(f"[ClassIntel API] Own standards failed: {e}")
        return JSONResponse({"error": "Lulia couldn't load these standards. Try again."}, status_code=500)


@router.put("/curriculum/standards/taught")
def standard_taught_endpoint(
    class_id: str,
    req: StandardTaughtRequest,
    teacher_id: str = Depends(require_teacher),
):
    """The teacher marks a standard as taught, or takes the mark back."""
    try:
        return set_standard_taught(class_id, teacher_id, req.code, req.taught)
    except LookupError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    except Exception as e:
        log.error(f"[ClassIntel API] Marking a standard failed: {e}")
        return JSONResponse({"error": "Lulia couldn't save that. Try again."}, status_code=500)


class OwnUnitRequest(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME_CHARS * 2)
    summary: str = Field(default="", max_length=MAX_SUMMARY_CHARS * 2)
    standards: list[str] = Field(default_factory=list, max_length=MAX_STANDARDS_PER_UNIT * 2)


class OwnUnitsRequest(BaseModel):
    units: list[OwnUnitRequest] = Field(min_length=1, max_length=MAX_UNITS_PER_LIST)


class DraftUnitsRequest(BaseModel):
    text: str = Field(default="", max_length=MAX_TEXT_CHARS)
    name: Optional[str] = Field(default=None, max_length=MAX_NAME_CHARS * 2)
    single: bool = False


class UnitOrderRequest(BaseModel):
    calendar_ids: list[UUID] = Field(min_length=1, max_length=MAX_UNITS_PER_CLASS * 3)


@router.get("/curriculum/catalog")
def curriculum_catalog_endpoint(class_id: str):
    """The standards a teacher can put in a unit: this grade and the grades beside it. No model call."""
    try:
        return unit_catalog(class_id)
    except Exception as e:
        log.error(f"[ClassIntel API] Unit catalog failed: {e}")
        return JSONResponse({"error": "Lulia couldn't load the standards. Try again."}, status_code=500)


@router.post("/curriculum/own-units/draft")
@limiter.limit("20/minute")
def draft_own_units_endpoint(
    request: Request,
    class_id: str,
    req: DraftUnitsRequest,
    teacher_id: str = Depends(require_teacher),
):
    """Suggests standards for the teacher's units. Nothing is saved."""
    try:
        return draft_units(class_id, teacher_id, req.text, name=req.name, single=req.single)
    except UnitProblem as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@router.post("/curriculum/own-units")
def save_own_units_endpoint(class_id: str, req: OwnUnitsRequest, teacher_id: str = Depends(require_teacher)):
    """Adds the teacher's units to this class."""
    try:
        return {"units": save_units(class_id, teacher_id, [u.model_dump() for u in req.units])}
    except UnitProblem as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@router.put("/curriculum/own-units/order")
def order_own_units_endpoint(class_id: str, req: UnitOrderRequest):
    """Puts this class's units in the teacher's order."""
    try:
        return reorder_units(class_id, [str(c) for c in req.calendar_ids])
    except UnitProblem as e:
        return JSONResponse({"error": str(e)}, status_code=409)


@router.put("/curriculum/own-units/{calendar_id}")
def update_own_unit_endpoint(
    class_id: str,
    calendar_id: UUID,
    req: OwnUnitRequest,
    teacher_id: str = Depends(require_teacher),
):
    """Renames a unit or changes its standards."""
    try:
        return update_unit(class_id, teacher_id, str(calendar_id), req.model_dump())
    except UnitProblem as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except LookupError as e:
        return JSONResponse({"error": str(e)}, status_code=404)


@router.delete("/curriculum/own-units/{calendar_id}")
def delete_own_unit_endpoint(class_id: str, calendar_id: UUID):
    """Removes a unit. Sheets and taught marks stay, and so do its lessons already in the plan."""
    try:
        result = delete_unit(class_id, str(calendar_id))
    except LookupError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    from src.lms_agents.tools.year_plan import forget_unit
    forget_unit(class_id, str(calendar_id))
    return result


class GenerateCurriculumRequest(BaseModel):
    state_code: str = Field(min_length=2, max_length=2)
    scope: Literal["full_year", "one_unit"] = "full_year"
    unit_id: Optional[str] = Field(default=None, max_length=200)


def _class_grade_and_subject(class_id: str) -> tuple[str, str]:
    """A curriculum is for the class's own grade and subject, never a default."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT grade_level, subject FROM classes WHERE class_id = %s::uuid", (class_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    grade, subject = (str(row[0] or "").strip(), str(row[1] or "").strip()) if row else ("", "")
    if not grade or not subject:
        raise HTTPException(status_code=400, detail="Add a grade and subject to this class first.")
    return grade, subject


# These two are plain `def` so FastAPI runs them on a worker thread: the model call
# must not hold up every other teacher's requests.
@router.get("/curriculum/units")
def curriculum_units_endpoint(class_id: str, state_code: str = Query(min_length=2, max_length=2)):
    """The state's own topics for this class's grade and subject. No model call."""
    grade, subject = _class_grade_and_subject(class_id)
    try:
        return units_for_class(class_id, grade, subject, state_code.upper())
    except Exception as e:
        log.error(f"[ClassIntel API] Curriculum units failed: {e}")
        return JSONResponse({"error": "Lulia couldn't load the units. Try again."}, status_code=500)


@router.post("/curriculum/generate")
def generate_curriculum_endpoint(
    class_id: str,
    req: GenerateCurriculumRequest,
    teacher_id: str = Depends(require_teacher),
):
    """Build one unit or a full year from the state's standards for this class."""
    grade, subject = _class_grade_and_subject(class_id)
    try:
        result = generate_curriculum_from_standards(
            grade_level=grade,
            subject=subject,
            state_code=req.state_code.upper(),
            scope=req.scope,
            unit_id=req.unit_id,
            teacher_id=teacher_id,
            class_id=class_id,
        )
        if result.get("error"):
            return JSONResponse({"error": result["error"]}, status_code=400)
        return result
    except Exception as e:
        log.error(f"[ClassIntel API] Curriculum generation failed: {e}")
        return JSONResponse({"error": "Lulia couldn't build that curriculum. Try again."}, status_code=500)
