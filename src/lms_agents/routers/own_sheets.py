"""A teacher's own worksheet, made ready to scan and grade (Phase 103).

Upload a blank copy (and its key, if there is one); Lulia reads the questions and writes or
takes the key; the teacher checks the key and the name box; then it prints with codes through
the ordinary Print dialog. See ``tools/own_sheets.py``. Routes that read a sheet are plain
``def``, so the reading call runs on a worker thread and the API keeps answering.
"""
from __future__ import annotations

from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools import own_sheets
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection

router = APIRouter(prefix="/own-sheets", tags=["Own sheets"])

COLUMNS = ("assignment_id::text AS assignment_id, teacher_id, class_id::text AS class_id, title, output_template_id, "
           "questions, answer_key, file_paths, version")


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _row(conn, cur, assignment_id: str, teacher_id: str) -> dict:
    cur.execute(f"SELECT {COLUMNS} FROM assignments WHERE assignment_id = %s::uuid", (assignment_id,))
    row = cur.fetchone()
    if not row or row["output_template_id"] != own_sheets.TEMPLATE:
        raise HTTPException(status_code=404, detail="Sheet not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    if own_sheets.ensure_looked(conn, assignment_id):
        cur.execute(f"SELECT {COLUMNS} FROM assignments WHERE assignment_id = %s::uuid", (assignment_id,))
        row = cur.fetchone()
    return dict(row)


def _files(uploads: list[UploadFile]) -> list[tuple[str, bytes]]:
    out = []
    for upload in uploads or []:
        if upload is None or not upload.filename:
            continue
        data = upload.file.read(own_sheets.MAX_BYTES + 1)
        out.append((upload.filename, data))
    return out


@router.post("")
def upload_sheet(
    files: list[UploadFile] = File(...),
    key_files: list[UploadFile] = File(default=[]),
    class_id: Optional[str] = Form(None),
    title: Optional[str] = Form(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Read a blank worksheet the teacher uploaded and store it with its key, for review."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    grade = subject = ""
    try:
        if class_id:
            try:
                class_id = str(UUID(class_id))
            except ValueError:
                raise HTTPException(status_code=404, detail="Class not found") from None
            cur.execute("SELECT teacher_id, grade_level, subject FROM classes WHERE class_id = %s::uuid", (class_id,))
            cls = cur.fetchone()
            if not cls:
                raise HTTPException(status_code=404, detail="Class not found")
            assert_owner_or_403(teacher_id, cls["teacher_id"])
            grade, subject = str(cls.get("grade_level") or ""), str(cls.get("subject") or "")
    finally:
        cur.close()
    try:
        aid = own_sheets.create(conn, teacher_id=str(teacher_id), class_id=class_id or None, title=title,
                                sheet_files=_files(files), key_files=_files(key_files), grade=grade, subject=subject)
    except own_sheets.OwnSheetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        return own_sheets.view(_row(conn, cur, aid, str(teacher_id)))
    finally:
        cur.close()


@router.get("/{assignment_id}")
def get_sheet(assignment_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        return own_sheets.view(_row(conn, cur, str(assignment_id), str(teacher_id)))
    finally:
        cur.close()


class QuestionIn(BaseModel):
    number: int = Field(..., ge=1, le=999)
    text: str = Field("", max_length=600)
    kind: str = "short"
    answer: str = Field("", max_length=500)
    alternatives: list[str] = Field(default_factory=list, max_length=8)
    points: float = Field(1, gt=0, le=100)
    uses_picture: bool = False


class NameBox(BaseModel):
    page: int = Field(..., ge=1, le=own_sheets.MAX_PAGES)
    box: list[float] = Field(..., min_length=4, max_length=4)     # [left, top, right, bottom] as fractions of the page


class SheetEdit(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    questions: Optional[list[QuestionIn]] = Field(None, max_length=own_sheets.MAX_QUESTIONS)
    name_boxes: Optional[list[NameBox]] = Field(None, max_length=own_sheets.MAX_BOXES)   # every one, on every page
    name_box: Any = None          # page 1's alone, or "none" (a page still open from before Phase 128)


@router.put("/{assignment_id}")
def save_sheet(assignment_id: UUID, body: SheetEdit, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The teacher's checked key, title and name boxes. A moved name box makes a new version,
    so a class set printed after it blanks the new one."""
    aid = str(assignment_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        row = _row(conn, cur, aid, str(teacher_id))
        try:
            edits = own_sheets.apply_edits(
                row, title=body.title,
                questions=[q.model_dump() for q in body.questions] if body.questions is not None else None,
                name_box=body.name_box,
                names=[n.model_dump() for n in body.name_boxes] if body.name_boxes is not None else None)
        except own_sheets.OwnSheetError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        cur.execute(
            """UPDATE assignments SET title = %s, questions = %s, answer_key = %s, file_paths = %s,
                      version = version + %s
               WHERE assignment_id = %s::uuid""",
            (edits["title"], Json(edits["questions"]), Json(edits["answer_key"]), Json(edits["file_paths"]),
             1 if edits["new_version"] else 0, aid),
        )
        conn.commit()
        return own_sheets.view(_row(conn, cur, aid, str(teacher_id)))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
