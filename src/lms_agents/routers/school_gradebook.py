"""Grades into the school's own gradebook (Phase 101): the school's student list, paired once with Lulia's,
then each column as a file the school's gradebook imports or as a column to paste, in the school's order.

No model call, and no student's name or number is logged. Only approved and typed scores leave.
"""
from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.config.feature_flags import reader_grade_fill
from src.lms_agents.tools import gradebook as gb
from src.lms_agents.tools import school_gradebook as sg
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection

router = APIRouter(prefix="/gradebook", tags=["Gradebook"])


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _class(cur, class_id: str, teacher_id: str) -> dict:
    cur.execute("SELECT class_id::text, teacher_id, name FROM classes "
                "WHERE class_id = %s::uuid AND archived_at IS NULL", (class_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def _roster(cur, class_id: str) -> list[dict]:
    cur.execute("SELECT student_id::text, class_number, display_name FROM students "
                "WHERE class_id = %s::uuid AND active ORDER BY class_number", (class_id,))
    return [dict(r) for r in cur.fetchall()]


def _saved(cur, class_id: str) -> tuple[str, list[dict]]:
    cur.execute("SELECT system FROM school_gradebook_classes WHERE class_id = %s::uuid", (class_id,))
    row = cur.fetchone()
    cur.execute("SELECT position, school_name AS name, school_id, student_id::text FROM school_gradebook_rows "
                "WHERE class_id = %s::uuid ORDER BY position", (class_id,))
    return (row["system"] if row else ""), [dict(r) for r in cur.fetchall()]


def _setup(cur, class_id: str) -> dict:
    system, rows = _saved(cur, class_id)
    roster = _roster(cur, class_id)
    paired = {r["student_id"] for r in rows if r.get("student_id")}
    return {"system": system, "systems": sg.systems(), "rows": rows,
            "roster": [{"student_id": s["student_id"], "class_number": s["class_number"],
                        "name": gb.student_name(s)} for s in roster],
            "unpaired": [gb.student_name(s) for s in roster if s["student_id"] not in paired]}


@router.get("/classes/{class_id}/school")
def school_setup(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Which gradebook the school uses, and its student list paired with Lulia's."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, str(class_id), teacher_id)
        return _setup(cur, str(class_id))
    finally:
        cur.close()


class ListIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=40_000)


@router.post("/classes/{class_id}/school/read")
def read_school_list(class_id: UUID, body: ListIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The pasted list, read and paired by code. Nothing is saved until the teacher confirms."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, str(class_id), teacher_id)
        roster = _roster(cur, str(class_id))
    finally:
        cur.close()
    rows = sg.parse_school_list(body.text)
    if not rows:
        raise HTTPException(status_code=422, detail="Lulia found no student names in what you pasted.")
    return {"rows": sg.pair(rows, roster)}


class RowIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    school_id: Optional[str] = Field(None, max_length=32)
    student_id: Optional[UUID] = None


class SetupIn(BaseModel):
    system: str = Field(..., max_length=32)
    rows: Optional[list[RowIn]] = Field(None, max_length=sg.MAX_ROWS)


@router.put("/classes/{class_id}/school")
def save_setup(class_id: UUID, body: SetupIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Keep the school's gradebook and, when given, its student list (replacing the old one)."""
    cid = str(class_id)
    if body.system not in sg.SYSTEMS:
        raise HTTPException(status_code=422, detail="Choose your school's gradebook from the list.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        cur.execute(
            """INSERT INTO school_gradebook_classes (class_id, teacher_id, system) VALUES (%s::uuid, %s::uuid, %s)
               ON CONFLICT (class_id) DO UPDATE SET system = EXCLUDED.system, updated_at = NOW()""",
            (cid, teacher_id, body.system))
        if body.rows is not None:
            roster_ids = {s["student_id"] for s in _roster(cur, cid)}
            rows = sg.clean_pairs([{"name": r.name, "school_id": r.school_id,
                                    "student_id": str(r.student_id) if r.student_id else None} for r in body.rows], roster_ids)
            cur.execute("DELETE FROM school_gradebook_rows WHERE class_id = %s::uuid", (cid,))
            for r in rows:
                cur.execute("INSERT INTO school_gradebook_rows (class_id, position, school_name, school_id, student_id) "
                            "VALUES (%s::uuid, %s, %s, %s, %s::uuid)",
                            (cid, r["position"], r["name"], r["school_id"], r["student_id"]))
        conn.commit()
        return _setup(cur, cid)
    finally:
        cur.close()


def _column(conn, teacher_id: str, cid: str, key: str) -> tuple[dict, dict]:
    data = gb.load(conn, teacher_id, cid, None)          # the whole year: a column of any term can be sent
    column = next((c for c in data["columns"] if c["key"] == key), None)
    if column is None:
        raise HTTPException(status_code=404, detail="Column not found")
    return data, column


def _last_send(cur, cid: str, key: str) -> Optional[dict]:
    cur.execute("SELECT system, route, scores, sent_at FROM school_gradebook_sends "
                "WHERE class_id = %s::uuid AND column_key = %s ORDER BY sent_at DESC LIMIT 1", (cid, key))
    row = cur.fetchone()
    return dict(row) if row else None


def _preview(conn, teacher_id: str, cid: str, key: str) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        classroom = _class(cur, cid, teacher_id)
        system, links = _saved(cur, cid)
        last = _last_send(cur, cid, key)
        roster = _roster(cur, cid)
    finally:
        cur.close()
    # With no school list, Lulia's own class list in last-name order: the bookmark and a gradebook's own file match
    # by name, and typing needs only the order. Only a file Lulia makes from scratch needs the school's numbers.
    source = "school" if links else "lulia"
    if not links:
        links = sg.lulia_links([{**s, "name": gb.student_name(s)} for s in roster if (s.get("display_name") or "").strip()])
    data, column = _column(conn, teacher_id, cid, key)
    rows = sg.column_rows(data, key, links)
    route = sg.SYSTEMS.get(system or "other", sg.SYSTEMS["other"])
    changed = sg.changed_since(rows, last)
    return {"class": {"class_id": cid, "name": classroom["name"]},
            "column": {"key": key, "title": column["title"], "possible": column.get("possible"), "date": column.get("date")},
            "system": system or "other", "label": route["label"], "short": route["short"], "file": route.get("file") is not None,
            "bookmark": bool(route.get("bookmark")),
            "rows": rows, "copy": sg.copy_text(rows),
            "sending": sum(1 for r in rows if r["value"]), "without": sum(1 for r in rows if not r["value"]),
            "no_number": sum(1 for r in rows if r["value"] and not r.get("school_id")), "roster": roster,
            "own_file": route.get("own_file"), "list": source, "numbers": any(r.get("school_id") for r in rows),
            "needs_numbers": route.get("file") is not None and not route.get("own_file"),
            "last_sent": {"at": last["sent_at"].isoformat(), "route": last["route"], "changed": len(changed)} if last else None,
            "tips": route.get("tips", [])}


@router.get("/classes/{class_id}/school/columns/{key}")
def column_for_school(class_id: UUID, key: str, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """One column in the school's order: what each line gets, why a line gets nothing, and the text to copy."""
    preview = _preview(conn, teacher_id, str(class_id), key)
    preview.pop("roster", None)
    preview["reader_grade_fill"] = preview["system"] == "optionc" and reader_grade_fill()
    return preview


def _record(conn, teacher_id: str, cid: str, key: str, system: str, route: str, rows: list[dict]) -> None:
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO school_gradebook_sends (teacher_id, class_id, column_key, system, route, scores) "
                    "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s)",
                    (teacher_id, cid, key, system, route,
                     Json({r["student_id"]: r["value"] for r in rows if r.get("student_id") and r["value"]})))
        conn.commit()
    finally:
        cur.close()


@router.get("/classes/{class_id}/school/columns/{key}/file")
def column_file(class_id: UUID, key: str, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The column as the file the school's gradebook imports. Recorded as sent."""
    cid = str(class_id)
    preview = _preview(conn, teacher_id, cid, key)
    route = sg.SYSTEMS[preview["system"]]
    if route.get("file") is None:
        raise HTTPException(status_code=409, detail=f"{route['label']} does not take a file. Copy the column instead.")
    if not preview["sending"]:
        raise HTTPException(status_code=409, detail="No approved or typed scores to send in this column yet.")
    if not sg.file_rows(preview["rows"]):
        raise HTTPException(status_code=409, detail="This file matches students by the school's student number, and Lulia "
                                                    "has none for this class yet. Add them once, or fill a file your gradebook exported.")
    body, media, extension = sg.file_for(preview["system"], preview["column"], preview["rows"])
    _record(conn, teacher_id, cid, key, preview["system"], "file", preview["rows"])
    name = sg.file_name(preview["column"]["title"], extension)
    return Response(content=body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class SentIn(BaseModel):
    route: Literal["copy"] = "copy"


@router.post("/classes/{class_id}/school/columns/{key}/sent")
def column_copied(class_id: UUID, key: str, body: SentIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The teacher copied the column for their school's gradebook: remember what it carried."""
    cid = str(class_id)
    preview = _preview(conn, teacher_id, cid, key)
    _record(conn, teacher_id, cid, key, preview["system"], body.route, preview["rows"])
    return {"recorded": True, "sending": preview["sending"]}


@router.post("/classes/{class_id}/school/columns/{key}/fill")
async def fill_own_file(class_id: UUID, key: str, file: UploadFile = File(...), mode: Literal["preview", "file"] = Form("preview"),
                        teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The file the teacher exported from their school's gradebook, with this column's scores written in.
    ``preview`` says what would be filled; ``file`` returns the filled file and records the send."""
    cid = str(class_id)
    content = await file.read(sg.MAX_FILE + 1)
    preview = _preview(conn, teacher_id, cid, key)
    if not preview["sending"]:
        raise HTTPException(status_code=409, detail="No approved or typed scores to send in this column yet.")
    try:
        body, extension, report = sg.fill_file(content, file.filename or "", preview["column"]["title"], preview["rows"],
                                               preview["roster"])
    except sg.FileProblem as problem:
        raise HTTPException(status_code=422, detail=str(problem)) from problem
    if mode == "preview":
        return {"column": preview["column"], **report}
    if not report["filled"]:
        raise HTTPException(status_code=409, detail="Lulia matched no student in that file to a score.")
    _record(conn, teacher_id, cid, key, preview["system"], "file", preview["rows"])
    media = "text/csv" if extension == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    stem = (file.filename or "scores").rsplit(".", 1)[0][:60] or "scores"
    name = sg.file_name(stem + " filled", extension).replace(" scores.", ".")
    return Response(content=body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})
