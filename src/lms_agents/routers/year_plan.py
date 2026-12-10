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
    days: int = Field(ge=1, le=year_plan.MAX_UNIT_DAYS * 4)       # a unit of the teacher's lessons may be shorter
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


class OwnLesson(BaseModel):
    title: str = Field(max_length=300)
    days: int = Field(year_plan.DEFAULT_LESSON_DAYS, ge=1, le=year_plan.MAX_OWN_LESSON_DAYS)


class OwnUnitRequest(BaseModel):
    class_id: UUID
    name: str = Field(min_length=1, max_length=200)
    summary: str = Field("", max_length=600)
    standards: list[str] = Field(default_factory=list, max_length=40)
    lessons: list[OwnLesson] = Field(default_factory=list, max_length=year_plan.MAX_OWN_LESSONS)
    place: str | None = Field(None, max_length=120)
    today: date | None = None


class HmhUnitRequest(BaseModel):
    class_id: UUID
    unit_key: str = Field(min_length=1, max_length=600)
    lesson_days: int = Field(year_plan.DEFAULT_LESSON_DAYS, ge=1, le=year_plan.MAX_OWN_LESSON_DAYS)
    place: str | None = Field(None, max_length=120)
    today: date | None = None


class WriteUnitRequest(BaseModel):
    class_id: UUID
    today: date | None = None


class TeachNowRequest(BaseModel):
    class_id: UUID
    now: bool = True
    ticked: list[int] = Field(default_factory=list, max_length=year_plan.MAX_OWN_LESSONS)
    days: int | None = Field(None, ge=1, le=year_plan.MAX_UNIT_DAYS)
    today: date | None = None


class TaughtRequest(BaseModel):
    class_id: UUID
    taught: bool = True
    review_days: int = Field(0, ge=0, le=year_plan.MAX_REVIEW_UNIT_DAYS)
    review_place: str | None = Field(None, max_length=120)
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


@router.put("/units/{key}/taught")
def put_unit_taught(key: str, req: TaughtRequest, teacher_id: str = Depends(require_teacher)):
    """Already taught (Phase 166): the unit's standards are marked taught and it leaves the units still to come, with a
    review of it later when asked for; ``taught`` False puts it back. No model call."""
    return _run(year_plan.mark_taught, str(req.class_id), teacher_id, key[:80], req.taught, _today(req.today),
                review_days=req.review_days, review_place=req.review_place)


@router.put("/units/{key}/now")
@limiter.limit("10/minute")
def put_unit_now(request: Request, key: str, req: TeachNowRequest, teacher_id: str = Depends(require_teacher)):
    """Teach it now (Phase 168): the unit's lessons go into the class's plan ahead of the written units nobody has
    started. ``now`` False puts it back while nothing has used them. One model call at most."""
    if req.now:
        return _run(year_plan.teach_now, str(req.class_id), teacher_id, key[:80], _today(req.today),
                    ticked=req.ticked, days=req.days)
    return _run(year_plan.teach_later, str(req.class_id), teacher_id, key[:80], _today(req.today))


@router.get("/unit-options")
def get_unit_options(class_id: UUID, today: date | None = Query(None), calendar_id: UUID | None = Query(None),
                     teacher_id: str = Depends(require_teacher)):
    """What adding or changing a unit of the teacher's offers: lessons or not, where in the year, a lesson's usual days."""
    return _run(year_plan.unit_options, str(class_id), teacher_id, _today(today), str(calendar_id) if calendar_id else None)


@router.get("/coming")
def get_coming(class_id: UUID, today: date | None = Query(None), teacher_id: str = Depends(require_teacher)):
    """The year's units still to come, for Lessons and units. No model call."""
    return _run(year_plan.coming, str(class_id), teacher_id, _today(today))


def _own(req: OwnUnitRequest, teacher_id: str, calendar_id: str | None):
    codes = list(dict.fromkeys(c.strip() for c in req.standards if c.strip()))
    lessons = year_plan.clean_lessons([lesson.model_dump() for lesson in req.lessons], codes)
    return _run(year_plan.save_own_unit, str(req.class_id), teacher_id, name=req.name, summary=req.summary, codes=codes,
                lessons=lessons, place=req.place, today=_today(req.today), calendar_id=calendar_id)


@router.post("/own-units")
def post_own_unit(req: OwnUnitRequest, teacher_id: str = Depends(require_teacher)):
    """A unit of the teacher's, with the lessons they typed: on Curriculum and in the year. No model call."""
    return _own(req, teacher_id, None)


@router.put("/own-units/{calendar_id}")
def put_own_unit(calendar_id: UUID, req: OwnUnitRequest, teacher_id: str = Depends(require_teacher)):
    """A unit of the teacher's changed: its name, standards and, while they are not in the plan yet, its lessons and place."""
    return _own(req, teacher_id, str(calendar_id))


@router.post("/hmh-units")
def post_hmh_unit(req: HmhUnitRequest, teacher_id: str = Depends(require_teacher)):
    """An HMH unit the bookmark saved, with its lessons, as a unit of the teacher's. No model call."""
    return _run(year_plan.save_hmh_unit, str(req.class_id), teacher_id, req.unit_key, req.lesson_days, req.place,
                _today(req.today))
