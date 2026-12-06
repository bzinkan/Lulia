"""A class's own days (Phase 169): days the teacher keeps for their own plans, where Lulia plans nothing.

No model call. The routes are plain ``def`` because they write with a lock, like the other planning routes.
"""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from src.lms_agents.tools import own_days
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.rate_limit import limiter

router = APIRouter(prefix="/own-days", tags=["Own days"])


class OwnDaysRequest(BaseModel):
    class_id: UUID
    dates: list[date] = Field(min_length=1, max_length=30)
    own: bool = True                         # False gives the days back to Lulia's plan
    label: str = Field("", max_length=own_days.MAX_LABEL * 2)
    today: date | None = None


def _result(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except own_days.OwnDaysProblem as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


def _today(sent: date | None) -> date | None:
    """The teacher's own today, which may be a day off the server's near midnight, never further."""
    return sent if sent and abs((sent - date.today()).days) <= 1 else None


@router.get("")
def get_own_days(class_id: UUID = Query(...), today: date | None = Query(None),
                 teacher_id: str = Depends(require_teacher)):
    """The class's own days from today on."""
    return _result(own_days.on, str(class_id), teacher_id, _today(today))


@router.put("")
@limiter.limit("20/minute")
def put_own_days(request: Request, req: OwnDaysRequest, teacher_id: str = Depends(require_teacher)):
    """Keep days for the teacher's own plans in a class, or give them back with ``own`` false."""
    if req.own:
        return _result(own_days.keep, str(req.class_id), teacher_id, req.dates, req.label, _today(req.today))
    return _result(own_days.give_back, str(req.class_id), teacher_id, req.dates, _today(req.today))
