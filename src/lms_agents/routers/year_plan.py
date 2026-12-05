"""The rest of a class's year (Phase 164): its units on school days to the last day of school.

Every route is plain ``def`` (decision 47): planning the year and writing a unit's lessons call the model and block.
"""
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from src.lms_agents.tools import year_plan
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.class_pacing import PacingProblem
from src.lms_agents.tools.rate_limit import limiter

router = APIRouter(prefix="/year-plan", tags=["Year plan"])


class YearSettingsRequest(BaseModel):
    class_id: UUID
    finish: date
    last_day: date
    review_days: int = Field(year_plan.DEFAULT_REVIEW_DAYS, ge=0, le=year_plan.MAX_REVIEW_DAYS)
    late_ok: bool = False
    today: date | None = None


class PlanYearRequest(BaseModel):
    class_id: UUID
    source: Literal["state", "curriculum"]
    finish: date
    last_day: date
    review_days: int = Field(year_plan.DEFAULT_REVIEW_DAYS, ge=0, le=year_plan.MAX_REVIEW_DAYS)
    today: date | None = None


class YearUnit(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    days: int = Field(ge=year_plan.MIN_UNIT_DAYS, le=year_plan.MAX_UNIT_DAYS)
    after_test: bool = False


class YearUnitsRequest(BaseModel):
    class_id: UUID
    units: list[YearUnit] = Field(max_length=60)
    today: date | None = None


class AddUnitRequest(BaseModel):
    class_id: UUID
    source: Literal["state", "curriculum"]
    name: str = Field(min_length=1, max_length=200)
    after_test: bool = True
    today: date | None = None


class WriteUnitRequest(BaseModel):
    class_id: UUID
    today: date | None = None


def _today(asked: date | None) -> date:
    """The teacher's own date, within a day of the server's: their Friday evening is the server's Saturday."""
    server = date.today()
    return asked if asked and abs((asked - server).days) <= 1 else server


def _run(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except year_plan.YearPlanProblem as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except PacingProblem as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("")
def get_year(class_id: UUID, today: date | None = Query(None), teacher_id: str = Depends(require_teacher)):
    """The class's year from this week to the last day of school, or what planning it starts from. No model call."""
    return _run(year_plan.year, str(class_id), teacher_id, _today(today))


@router.get("/setup")
def get_setup(class_id: UUID, today: date | None = Query(None), teacher_id: str = Depends(require_teacher)):
    """Where units can come from and what each leaves to plan. No model call."""
    from src.lms_agents.tools.class_pacing import _class_info, _cursor
    with _cursor() as cur:
        _run(_class_info, cur, str(class_id), teacher_id)
    return _run(year_plan.setup, str(class_id), teacher_id, _today(today))


@router.put("/settings")
def put_settings(req: YearSettingsRequest, teacher_id: str = Depends(require_teacher)):
    """The finish date, the last day of school, the review's days, and whether the year may run past the finish."""
    return _run(year_plan.save_settings, str(req.class_id), teacher_id, req.finish, req.last_day, req.review_days,
                req.late_ok, _today(req.today))


@router.post("/plan")
@limiter.limit("5/minute")
def post_plan(request: Request, req: PlanYearRequest, teacher_id: str = Depends(require_teacher)):
    """Lulia plans the units still to teach and writes the first one's lessons. Two model calls at most."""
    return _run(year_plan.plan_year, str(req.class_id), teacher_id, req.source, req.finish, req.last_day, req.review_days,
                _today(req.today))


@router.put("/units")
def put_units(req: YearUnitsRequest, teacher_id: str = Depends(require_teacher)):
    """The units not written yet, in the teacher's order with their days. A unit left out is set aside. No model call."""
    return _run(year_plan.change_units, str(req.class_id), teacher_id, [u.model_dump() for u in req.units],
                _today(req.today))


@router.post("/units")
def post_unit(req: AddUnitRequest, teacher_id: str = Depends(require_teacher)):
    """One more unit from the class's own units or the state's topics. No model call."""
    return _run(year_plan.add_unit, str(req.class_id), teacher_id, req.source, req.name, req.after_test, _today(req.today))


@router.post("/units/{key}/lessons")
@limiter.limit("10/minute")
def post_unit_lessons(request: Request, key: str, req: WriteUnitRequest, teacher_id: str = Depends(require_teacher)):
    """Write the next unit's lessons now. One model call."""
    return _run(year_plan.write_unit, str(req.class_id), teacher_id, key[:80], _today(req.today))
