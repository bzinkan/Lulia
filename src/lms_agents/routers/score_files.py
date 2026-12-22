"""Scores from a site's report file into the gradebook (Phase 139): read the file, then import what the teacher chose.

Reading stores nothing: it returns the students (paired with the class list where code can tell) and the columns of
scores for the teacher to check. Importing carries only Lulia's student IDs and the scores as the file wrote them;
the server works out the points. No model call, and no student's name is logged.

A file that reads wrong can have its heading row sent to Lulia (``/score-file/headings``): the row is worked out here
from the file, shown to the teacher first, and filed as a support note with no name and no score in it.
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.config.feature_flags import reader_grade_support, reader_score_table_mode
from src.lms_agents.tools import score_file as sf
from src.lms_agents.tools import school_gradebook as sg
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection

router = APIRouter(prefix="/gradebook", tags=["Gradebook"])

Category = Literal["test", "quiz", "classwork", "homework", "exit_ticket"]


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _class(cur, class_id: str, teacher_id: str) -> dict:
    cur.execute("SELECT class_id::text, teacher_id, name, subject FROM classes "
                "WHERE class_id = %s::uuid AND archived_at IS NULL FOR SHARE", (class_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


@router.post("/classes/{class_id}/score-file/read")
async def read_score_file(class_id: UUID, file: UploadFile = File(...), score_column: Optional[int] = Form(None),
                          teacher_id: str = Depends(require_teacher), conn=Depends(get_db),
                          source: Optional[Literal["reader-table"]] = Form(None),
                          assignment_title: Optional[str] = Form(None, max_length=120),
                          support_review: bool = Form(False)):
    """What a site's report holds: its students paired with the class list where code can tell, and its columns of
    scores. For a file with one row a try, ``score_column`` chooses which of its score columns is read."""
    cid = str(class_id)
    if source == "reader-table" and reader_score_table_mode() == "off":
        raise HTTPException(status_code=404, detail="Score table imports are paused. You can still import a file.")
    if support_review and (source != "reader-table" or not reader_grade_support()):
        raise HTTPException(status_code=404, detail="Score support is paused. You can still review an import.")
    content = await file.read(sg.MAX_FILE + 1)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class(cur, cid, teacher_id)
        cur.execute("SELECT student_id::text, class_number, display_name FROM students "
                    "WHERE class_id = %s::uuid AND active ORDER BY class_number", (cid,))
        roster = [dict(r) for r in cur.fetchall()]
        try:
            reading = (sf.read_score_table(content, assignment_title or "", roster) if source == "reader-table"
                       else sf.read_scores(content, file.filename or "", roster, score_column, cls.get("subject")))
        except sf.FileProblem as problem:
            raise HTTPException(status_code=422, detail=str(problem)) from problem
        if support_review:
            # No other grades or column metadata are needed to calculate the cutoff.
            return {**reading, "class": {"class_id": cid, "name": cls["name"]}, "fillable": [],
                    "roster": [{"name": s.get("display_name")} for s in roster]}
        earlier = sf.imported_columns(cur, cid, teacher_id)
        sf.keep_goal(reading, earlier)                  # an i-Ready week starts from the class's last goal
        cur.execute("SELECT column_id::text, title, points_possible, due_date, category FROM gradebook_columns WHERE class_id = %s::uuid "
                    "AND teacher_id = %s::uuid AND assignment_id IS NULL AND source IS NULL ORDER BY created_at DESC LIMIT 40",
                    (cid, teacher_id))
        typed_in = [{"key": f"c:{r['column_id']}", "title": r["title"],
                     "due_date": r["due_date"], "category": r["category"],
                     "points_possible": float(r["points_possible"]) if r["points_possible"] else None} for r in cur.fetchall()]
        optionc = bool(reading.get("optionc_export"))
        if source == "reader-table" or optionc:
            sf.attach_reviews(cur, cid, teacher_id, earlier + typed_in)
    finally:
        cur.close()
    # A title may be reused on different sites or in different terms. Let the teacher choose the destination.
    same = {} if source == "reader-table" else sf.matches(
        earlier, reading["site"], reading["columns"],
        optionc_bookmark=optionc,
    )
    for column in reading["columns"]:
        column["match"] = same.get(column["id"])
    return {
        "class": {"class_id": cid, "name": cls["name"]},
        **reading,
        "roster": [{"student_id": s["student_id"], "class_number": s["class_number"],
                    "name": (s.get("display_name") or "").strip() or f"Student {s['class_number']}"} for s in roster],
        # Columns the file can fill instead of making a new one: an earlier import's, or one the teacher added.
        "fillable": [{**e, "imported": True} for e in earlier] + [{**t, "imported": False} for t in typed_in],
    }


class CellIn(BaseModel):
    student_id: UUID
    raw: str = Field(..., max_length=40)


class ColumnIn(BaseModel):
    heading: str = Field(..., min_length=1, max_length=200)
    title: str = Field(..., min_length=1, max_length=120)
    category: Category = "classwork"
    points_possible: float = Field(..., gt=0, le=sf.MAX_POINTS)
    out_of: float = Field(..., gt=0, le=100000)
    due_date: Optional[date] = None
    column_key: Optional[str] = Field(None, max_length=80)
    cap: bool = False               # what it is out of is a goal: passing it is full marks and no more
    review_token: Optional[str] = Field(None, pattern=r"^[a-f0-9]{64}$")
    cells: list[CellIn] = Field(default_factory=list, max_length=sf.MAX_PEOPLE)


class ImportIn(BaseModel):
    site: Optional[str] = Field(None, max_length=60)
    source: Optional[Literal["reader-table"]] = None
    reader_import_id: Optional[UUID] = None
    mark_missing: bool = False
    columns: list[ColumnIn] = Field(..., min_length=1, max_length=sf.MAX_COLUMNS)


@router.put("/classes/{class_id}/score-file")
def import_scores(class_id: UUID, body: ImportIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """One gradebook column for each chosen column of the file (or the column it fills), with points worked out here
    from the scores as the file wrote them. A score the teacher typed stays."""
    cid = str(class_id)
    is_reader_table = body.source == "reader-table"
    if is_reader_table and reader_score_table_mode() == "off":
        raise HTTPException(status_code=404, detail="Score table imports are paused. You can still import a file.")
    if is_reader_table and len(body.columns) != 1:
        raise HTTPException(status_code=422, detail="Choose one assignment from the score table.")
    if is_reader_table and body.columns[0].column_key and not body.columns[0].review_token:
        raise HTTPException(status_code=409, detail="Reopen the report to review the latest grades.")
    if is_reader_table and not body.columns[0].column_key and not body.reader_import_id:
        raise HTTPException(status_code=422, detail="Open the score table again before importing a new assignment.")
    for column in body.columns:
        if len({c.student_id for c in column.cells}) != len(column.cells):
            raise HTTPException(status_code=422, detail=f"A student has two scores in {column.title}.")
    keys = [c.column_key for c in body.columns if c.column_key]
    if len(keys) != len(set(keys)):
        raise HTTPException(status_code=422, detail="Two columns of the file would fill the same gradebook column.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
    finally:
        cur.close()
    try:
        return sf.apply(conn, teacher_id, cid, sf.READER_TABLE_SITE if is_reader_table else body.site,
                        [{**c.model_dump(), "cells": [{"student_id": str(x.student_id), "raw": x.raw} for x in c.cells]}
                         for c in body.columns],
                        body.mark_missing and not is_reader_table,
                        reader_import_id=str(body.reader_import_id) if is_reader_table and body.reader_import_id else None)
    except sf.ChangedReview as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


Wrong = Literal["column", "left_out", "names", "refused", "other"]


@router.post("/classes/{class_id}/score-file/headings")
async def score_file_headings(class_id: UUID, file: UploadFile = File(...), send: bool = Form(False),
                              wrong: Optional[Wrong] = Form(None), site: Optional[str] = Form(None, max_length=60),
                              teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """A file's heading row as Lulia would be sent it, for a file that read wrong. Without ``send`` nothing is kept:
    the teacher sees exactly what would go. With it the same row, worked out again from the file, is filed as a
    support note. Names on the class list, emails, numbers and dates are replaced before either."""
    cid = str(class_id)
    content = await file.read(sg.MAX_FILE + 1)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class(cur, cid, teacher_id)
        # Everyone ever on the list: the name of a student who left is still a name.
        cur.execute("SELECT student_id::text, display_name, active FROM students WHERE class_id = %s::uuid", (cid,))
        roster = [dict(r) for r in cur.fetchall()]
        try:
            report = sf.heading_report(content, file.filename or "", roster, cls.get("subject"))
        except sf.FileProblem as problem:
            raise HTTPException(status_code=422, detail=str(problem)) from problem
        if not send:
            conn.rollback()
            return {"sent": False, **report}
        cur.execute("SELECT COUNT(*) AS n FROM support_tickets WHERE teacher_id = %s::uuid AND category = 'file_layout' "
                    "AND created_at > NOW() - INTERVAL '1 day'", (teacher_id,))
        if cur.fetchone()["n"] >= sf.HEADINGS_A_DAY:
            raise HTTPException(status_code=429, detail="You have sent the headings of ten files today. "
                                                        "Lulia has them. Try again tomorrow.")
        subject, message = sf.heading_ticket(report, wrong, sf.safe_site(site, roster))
        cur.execute("INSERT INTO support_tickets (teacher_id, subject, message, category, priority) "
                    "VALUES (%s::uuid, %s, %s, 'file_layout', 'low')", (teacher_id, subject, message))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    return {"sent": True, **report}
