"""Teacher-directed saving and retrieval of reviewed browser evidence."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from src.lms_agents.config import feature_flags
from src.lms_agents.tools import browser_coaching as coaching
from src.lms_agents.tools.auth import require_teacher


def require_browser_assistant(teacher_id: str = Depends(require_teacher)):
    if not feature_flags.browser_assistant_enabled(teacher_id):
        raise HTTPException(404, "Browser tasks are unavailable.")


def require_fact_provider(source: str):
    if source not in feature_flags.browser_report_providers():
        raise HTTPException(404, "Class results from this provider are unavailable.")


router = APIRouter(prefix="/lulia/browser-coaching", dependencies=[Depends(require_browser_assistant)])
Teacher = Annotated[str, Depends(require_teacher)]


class SaveCoaching(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fact: coaching.BrowserFact
    reviewed: Literal[True]


@router.get("/quill-reports")
def quill_reports(teacher_id: Teacher, class_id: UUID | None = None):
    require_fact_provider("quill")
    try:
        return {"reports": coaching.list_quill_reports(teacher_id, str(class_id) if class_id else None)}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None


@router.post("/{class_id}")
def save(class_id: UUID, request: SaveCoaching, teacher_id: Teacher):
    require_fact_provider(request.fact.source)
    try:
        return coaching.save_fact(teacher_id, str(class_id), request.fact)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None


@router.get("/{class_id}/{item_id}")
def retrieve(class_id: UUID, item_id: UUID, teacher_id: Teacher):
    try:
        item = coaching.get_fact(teacher_id, str(class_id), str(item_id))
        require_fact_provider(item["fact"]["source"])
        return item
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
