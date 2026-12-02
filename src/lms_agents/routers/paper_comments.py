"""Comments for the student on a marked paper (Phase 137): the class's switch, the teacher's own comment, and
Lulia's drafts for a stack on the teacher's tap. ``tools/paper_comments.py`` holds the rules."""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.routers.grading import _assert_grade_owner, _assert_submission_owner, get_db
from src.lms_agents.tools import paper_comments
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher

router = APIRouter(prefix="", tags=["Grading"])

OFF = "Comments for students are off for this class."


class CommentIn(BaseModel):
    comment: Optional[str] = Field(None, max_length=2000)


class SwitchIn(BaseModel):
    on: bool


@router.put("/grades/{grade_id}/comment")
def save_comment(grade_id: UUID, body: CommentIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The teacher's own comment on one answer. An empty one removes it."""
    _assert_grade_owner(grade_id, teacher_id, conn)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT submission_id::text FROM grades WHERE grade_id = %s::uuid", (str(grade_id),))
        submission_id = cur.fetchone()["submission_id"]
        if not paper_comments.comments_on(cur, paper_comments.class_of_paper(cur, submission_id)):
            raise HTTPException(status_code=409, detail=OFF)
        out = paper_comments.set_comment(cur, str(grade_id), body.comment)
        conn.commit()
    except ValueError as exc:
        conn.rollback()
        raise HTTPException(status_code=422, detail=str(exc))
    except LookupError as exc:
        conn.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    finally:
        cur.close()
    return {"grade_id": str(grade_id), **out}


@router.put("/gradebook/classes/{class_id}/paper-comments")
def switch_comments(class_id: UUID, body: SwitchIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Comments for students on marked papers, on or off for a class. Comments already written are kept."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT teacher_id::text FROM classes WHERE class_id = %s::uuid", (str(class_id),))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Class not found")
        assert_owner_or_403(teacher_id, row["teacher_id"])
        on = paper_comments.set_switch(cur, str(class_id), teacher_id, body.on)
        conn.commit()
    finally:
        cur.close()
    return {"class_id": str(class_id), "on": on}


@router.post("/submissions/{submission_id}/comments/draft")
def draft_comments(submission_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Lulia drafts a comment for each answer on this paper's stack (the sheet's papers in this class) that lost
    points and has no comment. Plain ``def``: the model call runs off the event loop."""
    _assert_submission_owner(submission_id, teacher_id, conn)
    try:
        return paper_comments.draft_for_stack(conn, str(submission_id), teacher_id)
    except PermissionError:
        raise HTTPException(status_code=409, detail=OFF)
    except paper_comments.CannotDraft as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
