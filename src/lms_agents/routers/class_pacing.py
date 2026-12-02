"""Read and edit a class pacing map, separate from the Library document upload."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.class_pacing import (
    FEATURE_KEY,
    MAX_CSV_CHARS,
    MAX_LESSONS,
    MAX_PERIODS,
    MAX_UNITS,
    PacingProblem,
    load_pacing,
    made_from,
    preview_import,
    save_pacing,
    save_progress,
)
from src.lms_agents.tools.feature_flags import is_feature_enabled

router = APIRouter(prefix="/classes/{class_id}/pacing", tags=["Class Pacing"])


class LessonInput(BaseModel):
    id: UUID | None = None
    title: str = Field(max_length=160)
    objective: str = Field(max_length=600)
    periods: int = Field(ge=1, le=MAX_PERIODS)
    target_standards: list[str] = Field(default_factory=list, max_length=20)
    review_standards: list[str] = Field(default_factory=list, max_length=20)
    hmh_url: str | None = Field(default=None, max_length=250)
    kind: Literal["lesson", "assessment"] = "lesson"
    archived: bool = False
    source: Literal["google_drive"] | None = None


class UnitInput(BaseModel):
    id: UUID | None = None
    name: str = Field(max_length=160)
    lessons: list[LessonInput] = Field(max_length=MAX_LESSONS)


class MapInput(BaseModel):
    revision: int = Field(ge=0)
    program: str = Field(max_length=160)
    edition: str = Field(max_length=120)
    units: list[UnitInput] = Field(max_length=MAX_UNITS)


class ImportInput(BaseModel):
    csv_text: str = Field(min_length=1, max_length=MAX_CSV_CHARS)


class ProgressInput(BaseModel):
    revision: int = Field(ge=0)
    periods_taught: int = Field(ge=0, le=365)
    status: Literal["pending", "completed", "skipped"]


def _pilot_teacher(teacher_id: str = Depends(require_teacher)) -> str:
    if not is_feature_enabled(teacher_id, FEATURE_KEY):
        raise HTTPException(404, "Class pacing is unavailable.")
    return teacher_id


def _reader(class_id: UUID, teacher_id: str = Depends(require_teacher)) -> str:
    """A teacher with the switch, or one whose class has a map made from their own Drive file or HMH lessons."""
    if not is_feature_enabled(teacher_id, FEATURE_KEY) and not made_from(str(class_id), teacher_id):
        raise HTTPException(404, "Class pacing is unavailable.")
    return teacher_id


def _editor(class_id: UUID, teacher_id: str = Depends(require_teacher)) -> str:
    """The switch edits any map; a plan made from HMH lessons or Lulia's has no file behind it, so its teacher edits it
    here. A map from Drive is changed in Drive."""
    if not is_feature_enabled(teacher_id, FEATURE_KEY) and made_from(str(class_id), teacher_id) not in ("hmh", "lulia"):
        raise HTTPException(404, "Class pacing is unavailable.")
    return teacher_id


def _shown(pacing_map: dict, teacher_id: str) -> dict:
    return {**pacing_map, "editable": bool(pacing_map.get("textbook_source") or pacing_map.get("lulia_source"))
            or is_feature_enabled(teacher_id, FEATURE_KEY)}


def _result(operation, *args):
    try:
        return operation(*args)
    except PacingProblem as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("")
def get_map(class_id: UUID, teacher_id: str = Depends(_reader)):
    return _shown(_result(load_pacing, str(class_id), teacher_id), teacher_id)


@router.put("")
def put_map(class_id: UUID, draft: MapInput, teacher_id: str = Depends(_editor)):
    return _shown(_result(save_pacing, str(class_id), teacher_id, draft.model_dump(mode="json")), teacher_id)


@router.post("/import-preview")
def get_import_preview(class_id: UUID, draft: ImportInput, teacher_id: str = Depends(_pilot_teacher)):
    return _result(preview_import, str(class_id), teacher_id, draft.csv_text)


@router.put("/progress/{lesson_id}")
def put_progress(class_id: UUID, lesson_id: UUID, update: ProgressInput, teacher_id: str = Depends(_reader)):
    return _shown(_result(save_progress, str(class_id), teacher_id, str(lesson_id), update.model_dump()), teacher_id)
