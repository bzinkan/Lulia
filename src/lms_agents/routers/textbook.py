"""A class's textbook lessons, from the teacher's own HMH Ed pages (Phase 106).

The 🟧 Lulia bookmark reads an HMH program's module page or a lesson's page in the teacher's browser and hands the
reading to Lulia's Add from HMH page, which sends it here for the class the teacher chose. No model call, no
request to HMH, no student data: titles, numbers, links, the I Can line and HMH's standards.
"""
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.class_fit import MisfitProblem
from src.lms_agents.tools.class_pacing import PacingProblem
from src.lms_agents.tools import textbook_match, textbook_plan, textbook_shelf, textbook_standards
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.class_textbook import TextbookProblem, list_lessons, save_book, save_reading, teacher_needs

router = APIRouter(prefix="/textbook", tags=["Textbook"])


class ReadingIn(BaseModel):
    reading: dict[str, Any]
    chosen: bool = False        # the teacher said this program is for this class (another grade, or a level)


def _answer(work, *args):
    try:
        return work(*args)
    except PacingProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)
    except (TextbookProblem, MisfitProblem) as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)


@router.get("/needs")
def textbook_needs(teacher_id: str = Depends(require_teacher)):
    """What each class's calendar needs from HMH in the next four weeks (Phase 107): the modules whose lessons
    Lulia has not read, and the lessons whose standards it has not. The bookmark opens exactly those in HMH."""
    return teacher_needs(teacher_id)


@router.get("/classes/{class_id}")
def class_textbook(class_id: UUID, teacher_id: str = Depends(require_teacher)):
    """The class's textbook lessons, and how many of its pacing lessons name one."""
    return _answer(list_lessons, str(class_id), teacher_id)


@router.get("/classes/{class_id}/shelf")
def class_shelf(class_id: UUID, teacher_id: str = Depends(require_teacher)):
    """Everything saved from HMH for the class, in order, for the HMH tab of Curriculum (Phase 124). No model call."""
    return _answer(textbook_shelf.shelf, str(class_id), teacher_id)


@router.post("/classes/{class_id}/standards/match")
@limiter.limit("6/minute")
def match_standards(request: Request, class_id: UUID, teacher_id: str = Depends(require_teacher)):
    """Find the state's standards for every HMH lesson of the class that has none (Phase 132): kept, and asked once."""
    result = _answer(textbook_standards.match, str(class_id), teacher_id)
    if isinstance(result, JSONResponse):
        return result
    return {**result, "shelf": textbook_shelf.shelf(str(class_id), teacher_id)}


@router.get("/classes/{class_id}/standards/options")
def standards_options(class_id: UUID, teacher_id: str = Depends(require_teacher)):
    """The standards a teacher can choose for an HMH lesson: the class's grade first, then the other grades. No model call."""
    return _answer(textbook_standards.options, str(class_id), teacher_id)


@router.get("/classes/{class_id}/lesson")
def textbook_lesson_detail(class_id: UUID, key: str = Query(..., min_length=1, max_length=200),
                           teacher_id: str = Depends(require_teacher)):
    """One HMH lesson: its standards with their wording and the sheets made for it. No model call."""
    found = _answer(textbook_shelf.lesson_detail, str(class_id), teacher_id, key)
    if found is None:
        return JSONResponse({"error": "That HMH lesson is no longer in this class's list."}, status_code=404)
    return found


class LessonStandardsIn(BaseModel):
    key: str = Field(..., min_length=1, max_length=200)
    codes: list[str] | None = Field(default=None, max_length=textbook_standards.MAX_CHOSEN)   # [] is "none of them", None forgets


@router.put("/classes/{class_id}/lesson/standards")
def save_lesson_standards(class_id: UUID, body: LessonStandardsIn, teacher_id: str = Depends(require_teacher)):
    """The teacher's own standards for an HMH lesson. Nothing replaces them."""
    saved = _answer(textbook_standards.save_choice, str(class_id), teacher_id, body.key, body.codes)
    if isinstance(saved, JSONResponse):
        return saved
    return _answer(textbook_shelf.lesson_detail, str(class_id), teacher_id, saved["key"])


class PlanIn(BaseModel):
    keys: list[str] = Field(..., max_length=textbook_plan.MAX_PLANNED)
    periods: int = Field(default=1, ge=1, le=textbook_plan.MAX_PERIODS)      # days for a lesson not in the plan yet


@router.put("/classes/{class_id}/plan")
def plan_from_textbook(class_id: UUID, body: PlanIn, teacher_id: str = Depends(require_teacher)):
    """Make the chosen HMH lessons the class's plan, for a class with no lesson calendar (Phase 124). No model call."""
    return _answer(textbook_plan.use_lessons, str(class_id), teacher_id, body.keys, body.periods)


class ChoiceIn(BaseModel):
    lesson_id: UUID
    keys: list[str] | None = Field(default=None, max_length=textbook_match.MAX_HMH)     # [] is "none of HMH's", None forgets


class ChoicesIn(BaseModel):
    choices: list[ChoiceIn] = Field(..., min_length=1, max_length=120)


@router.get("/classes/{class_id}/matches")
def textbook_matches(class_id: UUID, teacher_id: str = Depends(require_teacher)):
    """The calendar's coming lessons, each with its HMH lessons, and the class's HMH list (Phase 115). No model call."""
    return _answer(textbook_match.listing, str(class_id), teacher_id)


@router.post("/classes/{class_id}/matches/suggest")
@limiter.limit("10/minute")
def suggest_matches(request: Request, class_id: UUID, again: bool = False, teacher_id: str = Depends(require_teacher)):
    """Suggest an HMH lesson for each coming calendar lesson that has none: one call, kept, and put on no day until the
    teacher accepts it."""
    return _answer(lambda c, t: textbook_match.suggest(c, t, again=again), str(class_id), teacher_id)


@router.put("/classes/{class_id}/matches")
def save_matches(class_id: UUID, body: ChoicesIn, teacher_id: str = Depends(require_teacher)):
    """The teacher's own HMH lessons for calendar lessons. Nothing replaces them."""
    return _answer(textbook_match.save_choices, str(class_id), teacher_id, [c.model_dump() for c in body.choices])


class BookIn(BaseModel):
    book: dict[str, Any]
    chosen: bool = False


@router.put("/classes/{class_id}/book")
def save_student_book(class_id: UUID, body: BookIn, teacher_id: str = Depends(require_teacher)):
    """Keep the student book's page numbers, read by the bookmark from the Student eBook's contents (Phase 108)."""
    return _answer(save_book, str(class_id), teacher_id, body.book, body.chosen)


@router.put("/classes/{class_id}/hmh")
def save_hmh(class_id: UUID, body: ReadingIn, teacher_id: str = Depends(require_teacher)):
    """Keep what the bookmark read on an HMH module page (its lessons) or a lesson page (I Can and standards)."""
    return _answer(save_reading, str(class_id), teacher_id, body.reading, body.chosen)
