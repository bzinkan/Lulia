"""Grading student slides and Google Forms quizzes done on Google Classroom (Phase 126), and feedback on writing in
Google Docs."""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, Field

from src.lms_agents.routers.google_integration_sync import Teacher, service_errors
from src.lms_agents.tools import classroom_watch, classroom_work, classroom_writing

router = APIRouter(prefix="/integrations/google/classroom/work", tags=["Optional Google Integrations"])
GoogleId = Annotated[str, Path(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")]


class ForClass(BaseModel):
    class_id: UUID


class WatchClass(ForClass):
    enabled: bool
    forms_enabled: bool | None = None


class WatchAssignment(ForClass):
    action: Literal["start", "stop", "extend", "dismiss"]
    version: UUID | None = None


class DismissAlerts(ForClass):
    versions: list[UUID] = Field(min_length=1)


class GradeOne(ForClass):
    only_new: bool = False
    # A Form's response the teacher said is this student's, when the name on it did not say.
    response_id: str | None = Field(default=None, min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")


class BoxKey(BaseModel):
    number: int = Field(ge=1, le=1000)
    answer: str = Field(default="", max_length=500)
    alternatives: list[str] = Field(default_factory=list, max_length=6)
    # The choices ticked, for a question of a Google Form that has them.
    answers: list[Annotated[str, Field(max_length=4000)]] = Field(default_factory=list, max_length=200)
    points: float = Field(default=1, ge=0, le=100)
    graded: bool = True
    kind: str = Field(default="exact", pattern=r"^(exact|open)$")


class OwnKey(BaseModel):
    class_id: UUID
    boxes: list[BoxKey] = Field(min_length=1, max_length=120)


FileId = Annotated[str, Field(min_length=5, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")]


class OwnStart(BaseModel):
    class_id: UUID
    again: bool = False
    file_ids: list[FileId] = Field(default_factory=list, max_length=40)      # the Forms the teacher just chose


class FileIds(BaseModel):
    file_ids: list[FileId] = Field(min_length=1, max_length=100)


class LookFor(BaseModel):
    kind: str = Field(max_length=40)
    looks: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=12)
    own: str = Field(default="", max_length=1000)
    rubric: str = Field(default="", max_length=20_000)
    spelling: bool = False


class WritingSetup(ForClass):
    settings: LookFor
    notice: bool = False                    # the teacher pressed OK on what is sent to the AI provider


class DraftWriting(ForClass):
    band: Literal["k1", "2", "35", "68", "912"] | None = None


class WritingComment(BaseModel):
    id: str | None = Field(default=None, max_length=40)
    note: bool = False
    on: bool = True
    text: str = Field(default="", max_length=5000)
    p: int | None = Field(default=None, ge=1, le=100_000)
    at: tuple[Annotated[int, Field(ge=0)], Annotated[int, Field(ge=0)]] | None = None      # in UTF-16 units, as a browser counts


class WritingComments(ForClass):
    items: list[WritingComment] = Field(max_length=100)


class TakeBack(ForClass):
    confirm: bool = False


@router.get("")
async def list_work(teacher_id: Teacher, class_id: UUID = Query()):
    """The class's Classroom assignments with student slides or a Google Form."""
    with service_errors():
        return await classroom_work.list_work(teacher_id, str(class_id))


@router.post("/opened")
async def opened_files(body: FileIds, teacher_id: Teacher):
    """Which of these files Lulia can open already, so Google's chooser is asked only for the rest."""
    with service_errors():
        return await classroom_work.opened_files(teacher_id, body.file_ids)


@router.put("/slides-consent")
def slides_consent(body: ForClass, teacher_id: Teacher):
    """Acknowledge the automatic Slides checks disclosure for the connected Drive account."""
    with service_errors():
        return classroom_watch.consent(teacher_id, str(body.class_id))


@router.put("/dismiss")
def dismiss_alerts(body: DismissAlerts, teacher_id: Teacher):
    """Dismiss only the notices the teacher saw, including collapsed assignments."""
    with service_errors():
        return classroom_watch.dismiss(teacher_id, str(body.class_id), body.versions)


@router.put("/watch")
def watch_class(body: WatchClass, teacher_id: Teacher):
    with service_errors():
        return classroom_watch.set_enabled(teacher_id, str(body.class_id), body.enabled, body.forms_enabled)


@router.put("/{course_id}/{coursework_id}/watch")
def watch_assignment(course_id: GoogleId, coursework_id: GoogleId, body: WatchAssignment, teacher_id: Teacher):
    with service_errors():
        return classroom_watch.change(teacher_id, str(body.class_id), course_id, coursework_id, body.action, body.version)


@router.get("/student-copy")
async def student_copy(teacher_id: Teacher, class_id: UUID = Query(), assignment_id: UUID = Query(),
                       student_id: UUID = Query()):
    """The link to one student's own copy of a sheet graded from Classroom, for a gradebook cell (Phase 149)."""
    with service_errors():
        return await classroom_work.student_copy(teacher_id, str(class_id), str(assignment_id), str(student_id))


@router.get("/writing/feedback/{feedback_id}")
def writing_view(feedback_id: UUID, teacher_id: Teacher, class_id: UUID = Query()):
    """One student's writing and the comments drafted for it."""
    with service_errors():
        return classroom_writing.view(teacher_id, str(class_id), str(feedback_id))


@router.put("/writing/feedback/{feedback_id}")
def writing_save(feedback_id: UUID, body: WritingComments, teacher_id: Teacher):
    """The comments as the teacher changed them."""
    with service_errors():
        return classroom_writing.save(teacher_id, str(body.class_id), str(feedback_id), [item.model_dump() for item in body.items])


@router.post("/writing/feedback/{feedback_id}/send")
async def writing_send(feedback_id: UUID, body: ForClass, teacher_id: Teacher):
    """Put the comments the teacher has read on the student's Doc."""
    with service_errors():
        return await classroom_writing.send(teacher_id, str(body.class_id), str(feedback_id))


@router.post("/writing/feedback/{feedback_id}/take-back")
async def writing_take_back(feedback_id: UUID, body: TakeBack, teacher_id: Teacher):
    """Take the comments Lulia sent off the student's Doc."""
    with service_errors():
        return await classroom_writing.take_back(teacher_id, str(body.class_id), str(feedback_id), body.confirm)


@router.get("/{course_id}/{coursework_id}/writing")
async def writing_detail(course_id: GoogleId, coursework_id: GoogleId, teacher_id: Teacher, class_id: UUID = Query()):
    """An assignment done in Google Docs: what to look for, and each student's Doc and feedback."""
    with service_errors():
        return await classroom_writing.detail(teacher_id, str(class_id), course_id, coursework_id)


@router.put("/{course_id}/{coursework_id}/writing")
async def writing_setup(course_id: GoogleId, coursework_id: GoogleId, body: WritingSetup, teacher_id: Teacher):
    """What Lulia should look for in this writing."""
    with service_errors():
        return await classroom_writing.save_setup(teacher_id, str(body.class_id), course_id, coursework_id,
                                                  body.settings.model_dump(), body.notice)


@router.post("/{course_id}/{coursework_id}/writing/papers/{submission}/draft")
async def writing_draft(course_id: GoogleId, coursework_id: GoogleId, submission: GoogleId, body: DraftWriting, teacher_id: Teacher):
    """Read one student's Doc and draft feedback for the teacher. Nothing reaches the student."""
    with service_errors():
        return await classroom_writing.draft(teacher_id, str(body.class_id), course_id, coursework_id, submission, body.band)


@router.get("/{course_id}/{coursework_id}")
async def work_detail(course_id: GoogleId, coursework_id: GoogleId, teacher_id: Teacher, class_id: UUID = Query()):
    with service_errors():
        return await classroom_work.work_detail(teacher_id, str(class_id), course_id, coursework_id)


@router.get("/{course_id}/{coursework_id}/own")
async def own_setup(course_id: GoogleId, coursework_id: GoogleId, teacher_id: Teacher, class_id: UUID = Query()):
    """The setup of the teacher's own slides or Form: whether Lulia may open it, and the key."""
    with service_errors():
        return await classroom_work.own_setup(teacher_id, str(class_id), course_id, coursework_id)


@router.post("/{course_id}/{coursework_id}/own")
async def own_start(course_id: GoogleId, coursework_id: GoogleId, body: OwnStart, teacher_id: Teacher):
    """Read the teacher's slides or Form once: the boxes students type in or its questions, and a draft key.
    ``again`` reads them once more while the key is not saved yet."""
    with service_errors():
        return await classroom_work.own_start(teacher_id, str(body.class_id), course_id, coursework_id, again=body.again,
                                              file_ids=body.file_ids)


@router.put("/{course_id}/{coursework_id}/own")
async def own_save(course_id: GoogleId, coursework_id: GoogleId, body: OwnKey, teacher_id: Teacher):
    """The teacher's key for their own slides or Form. Grading opens once it is saved."""
    with service_errors():
        return await classroom_work.own_save(teacher_id, str(body.class_id), course_id, coursework_id,
                                             [box.model_dump() for box in body.boxes])


@router.post("/{course_id}/{coursework_id}/papers/{submission}/grade")
async def grade_paper(course_id: GoogleId, coursework_id: GoogleId, submission: GoogleId, body: GradeOne, teacher_id: Teacher):
    """Grade one student's copy or response as a draft. The page asks for them one after another."""
    with service_errors():
        return await classroom_work.grade_paper(teacher_id, str(body.class_id), course_id, coursework_id, submission,
                                                response_id=body.response_id, only_new=body.only_new)


@router.post("/{course_id}/{coursework_id}/scores")
async def send_scores(course_id: GoogleId, coursework_id: GoogleId, body: ForClass, teacher_id: Teacher):
    """Send the approved scores to Classroom as draft grades."""
    with service_errors():
        return await classroom_work.send_scores(teacher_id, str(body.class_id), course_id, coursework_id)
