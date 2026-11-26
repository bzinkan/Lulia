"""The gradebook (Phase 89): one class's students against its graded work.

Read-only over papers and grades: a scanned paper's marks change in Review, never
here. What the teacher keeps here is their own: weights, terms, added columns, and
a typed score, an excuse or a missing mark in a cell. No model call.
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools import gradebook as gb
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection

router = APIRouter(prefix="/gradebook", tags=["Gradebook"])

Category = Literal["test", "quiz", "classwork", "homework", "exit_ticket"]
MAX_TERMS = 8
MAX_POINTS = 1000


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _class(cur, class_id: str, teacher_id: str) -> dict:
    cur.execute("SELECT class_id::text, teacher_id, name FROM classes WHERE class_id = %s::uuid", (class_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def _term(cur, teacher_id: str, term_id: Optional[str]) -> tuple[list[dict], Optional[dict]]:
    terms = gb.terms_for(cur, teacher_id)
    if term_id == "all":
        return terms, None
    if term_id:
        chosen = next((t for t in terms if t["term_id"] == term_id), None)
        if chosen is None:
            raise HTTPException(status_code=404, detail="Term not found")
        return terms, chosen
    return terms, gb.current_term(terms)


def _iso_terms(terms: list[dict]) -> list[dict]:
    return [{**t, "start_date": t["start_date"].isoformat(), "end_date": t["end_date"].isoformat()} for t in terms]


@router.get("/classes/{class_id}")
def class_gradebook(class_id: UUID, term_id: Optional[str] = None, teacher_id: str = Depends(require_teacher),
                    conn=Depends(get_db)):
    """The grid, the cards above it and the standards view, for one term (``all`` for the year)."""
    cid = str(class_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class(cur, cid, teacher_id)
        terms, term = _term(cur, teacher_id, term_id)
    finally:
        cur.close()
    data = gb.load(conn, teacher_id, cid, term)
    return {"class": {"class_id": cid, "name": cls["name"]}, "terms": _iso_terms(terms),
            "term": _iso_terms([term])[0] if term else None, "categories": gb.CATEGORY_LABELS, **data}


class SettingsIn(BaseModel):
    weighted: bool = False
    weights: dict[Category, float] = Field(default_factory=dict)
    exit_tickets_count: bool = False
    missing_counts_zero: bool = False


@router.put("/classes/{class_id}/settings")
def save_settings(class_id: UUID, body: SettingsIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cid = str(class_id)
    if any(w < 0 or w > 100 for w in body.weights.values()):
        raise HTTPException(status_code=422, detail="A weight is between 0 and 100.")
    settings = gb.clean_settings(body.model_dump())
    if settings["weighted"] and not any(settings["weights"].values()):
        raise HTTPException(status_code=422, detail="Give at least one kind of work a weight.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        cur.execute(
            """INSERT INTO gradebook_settings (class_id, teacher_id, weighted, weights, exit_tickets_count, missing_counts_zero)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s)
               ON CONFLICT (class_id) DO UPDATE SET weighted = EXCLUDED.weighted, weights = EXCLUDED.weights,
                 exit_tickets_count = EXCLUDED.exit_tickets_count, missing_counts_zero = EXCLUDED.missing_counts_zero,
                 updated_at = NOW()""",
            (cid, teacher_id, settings["weighted"], Json(settings["weights"]), settings["exit_tickets_count"],
             settings["missing_counts_zero"]),
        )
        conn.commit()
    finally:
        cur.close()
    return settings


class TermIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    start_date: date
    end_date: date


class TermsIn(BaseModel):
    terms: list[TermIn] = Field(default_factory=list, max_length=MAX_TERMS)


@router.get("/terms")
def get_terms(teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        return {"terms": _iso_terms(gb.terms_for(cur, teacher_id))}
    finally:
        cur.close()


@router.put("/terms")
def save_terms(body: TermsIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The teacher's quarters (or semesters), for every class. Replaces the list."""
    terms = sorted(body.terms, key=lambda t: t.start_date)
    for t in terms:
        if t.end_date < t.start_date:
            raise HTTPException(status_code=422, detail=f"{t.name} ends before it starts.")
    for a, b in zip(terms, terms[1:]):
        if b.start_date <= a.end_date:
            raise HTTPException(status_code=422, detail=f"{a.name} and {b.name} overlap.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("DELETE FROM gradebook_terms WHERE teacher_id = %s::uuid", (teacher_id,))
        for t in terms:
            cur.execute("INSERT INTO gradebook_terms (teacher_id, name, start_date, end_date) VALUES (%s::uuid, %s, %s, %s)",
                        (teacher_id, " ".join(t.name.split()), t.start_date, t.end_date))
        conn.commit()
        return {"terms": _iso_terms(gb.terms_for(cur, teacher_id))}
    finally:
        cur.close()


class ColumnIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    category: Category = "classwork"
    points_possible: float = Field(..., gt=0, le=MAX_POINTS)
    due_date: Optional[date] = None


@router.post("/classes/{class_id}/columns")
def add_column(class_id: UUID, body: ColumnIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """A grade Lulia did not scan: a lab, an IXL score, participation."""
    cid = str(class_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        cur.execute(
            """INSERT INTO gradebook_columns (teacher_id, class_id, title, category, points_possible, due_date)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s) RETURNING column_id::text""",
            (teacher_id, cid, " ".join(body.title.split()), body.category, body.points_possible,
             body.due_date or date.today()),
        )
        column_id = cur.fetchone()["column_id"]
        conn.commit()
    finally:
        cur.close()
    return {"key": f"c:{column_id}", "column_id": column_id}


class ColumnChange(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=120)
    category: Optional[Category] = None
    points_possible: Optional[float] = Field(None, gt=0, le=MAX_POINTS)
    due_date: Optional[date] = None
    hidden: Optional[bool] = None


def _column_row(cur, cid: str, teacher_id: str, key: str, create: bool = True) -> dict:
    """The settings row behind a column key, made on first use for a sheet column."""
    kind, _, ident = key.partition(":")
    try:
        UUID(ident)
    except ValueError:
        raise HTTPException(status_code=404, detail="Column not found")
    if kind == "c":
        cur.execute("SELECT column_id::text, assignment_id, points_possible FROM gradebook_columns "
                    "WHERE column_id = %s::uuid AND class_id = %s::uuid AND teacher_id = %s::uuid", (ident, cid, teacher_id))
        row = cur.fetchone()
        if not row or row["assignment_id"]:
            raise HTTPException(status_code=404, detail="Column not found")
        return dict(row)
    if kind != "s":
        raise HTTPException(status_code=404, detail="Column not found")
    cur.execute("SELECT teacher_id FROM assignments WHERE assignment_id = %s::uuid", (ident,))
    owner = cur.fetchone()
    if not owner:
        raise HTTPException(status_code=404, detail="Column not found")
    assert_owner_or_403(teacher_id, owner["teacher_id"])
    cur.execute("SELECT column_id::text, assignment_id, points_possible FROM gradebook_columns "
                "WHERE class_id = %s::uuid AND assignment_id = %s::uuid", (cid, ident))
    row = cur.fetchone()
    if row or not create:
        return dict(row) if row else {}
    cur.execute("INSERT INTO gradebook_columns (teacher_id, class_id, assignment_id) VALUES (%s::uuid, %s::uuid, %s::uuid) "
                "RETURNING column_id::text, assignment_id, points_possible", (teacher_id, cid, ident))
    return dict(cur.fetchone())


@router.patch("/classes/{class_id}/columns/{key}")
def change_column(class_id: UUID, key: str, body: ColumnChange, teacher_id: str = Depends(require_teacher),
                  conn=Depends(get_db)):
    """Rename, re-date or re-weigh a column, or hide a sheet from the gradebook."""
    cid = str(class_id)
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        return {"key": key}
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        row = _column_row(cur, cid, teacher_id, key)
        sets, values = [], []
        for name in ("title", "category", "points_possible", "due_date", "hidden"):
            if name in fields:
                value = fields[name]
                if name == "title" and value is not None:
                    value = " ".join(value.split())
                sets.append(f"{name} = %s")
                values.append(value)
        cur.execute(f"UPDATE gradebook_columns SET {', '.join(sets)} WHERE column_id = %s::uuid",
                    (*values, row["column_id"]))
        conn.commit()
    finally:
        cur.close()
    return {"key": key, **{k: (v.isoformat() if isinstance(v, date) else v) for k, v in fields.items()}}


@router.delete("/classes/{class_id}/columns/{key}")
def delete_column(class_id: UUID, key: str, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Delete a column the teacher added, with its scores. A sheet's column is hidden instead."""
    cid = str(class_id)
    if not key.startswith("c:"):
        raise HTTPException(status_code=409, detail="A sheet's column can be hidden, not deleted.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        row = _column_row(cur, cid, teacher_id, key)
        cur.execute("DELETE FROM gradebook_columns WHERE column_id = %s::uuid", (row["column_id"],))
        conn.commit()
    finally:
        cur.close()
    return {"deleted": key}


class MarkIn(BaseModel):
    column: str
    student_id: UUID
    status: Literal["score", "excused", "missing", "clear"]
    points: Optional[float] = Field(None, ge=0, le=MAX_POINTS)


@router.put("/classes/{class_id}/marks")
def save_mark(class_id: UUID, body: MarkIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Type a score, excuse, mark missing, or clear what was typed. A scanned paper's
    marks are changed in Review, so a typed score is refused where a paper is in."""
    cid, sid = str(class_id), str(body.student_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        cur.execute("SELECT 1 FROM students WHERE student_id = %s::uuid AND class_id = %s::uuid", (sid, cid))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="That student is not in this class.")
        if body.status == "clear":
            row = _column_row(cur, cid, teacher_id, body.column, create=False)
            if row:
                cur.execute("DELETE FROM gradebook_marks WHERE column_id = %s::uuid AND student_id = %s::uuid",
                            (row["column_id"], sid))
            conn.commit()
            return {"column": body.column, "student_id": sid, "status": "clear"}
        row = _column_row(cur, cid, teacher_id, body.column)
        points = None
        if body.status == "score":
            if body.points is None:
                raise HTTPException(status_code=422, detail="Type the points.")
            if body.column.startswith("s:"):
                aid = body.column[2:]
                cur.execute(
                    """SELECT 1 FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
                       WHERE s.assignment_id = %s::uuid AND s.student_id = %s::uuid
                         AND COALESCE(s.class_id, a.class_id) = %s::uuid LIMIT 1""",
                    (aid, sid, cid),
                )
                if cur.fetchone():
                    raise HTTPException(status_code=409, detail="This student's paper is scanned. Change its marks in Review.")
            possible = row.get("points_possible")
            if possible and body.points > float(possible) * 2:
                raise HTTPException(status_code=422, detail="That is more than twice the points the column is worth.")
            points = body.points
        cur.execute(
            """INSERT INTO gradebook_marks (teacher_id, column_id, student_id, status, points)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s)
               ON CONFLICT (column_id, student_id) DO UPDATE SET status = EXCLUDED.status, points = EXCLUDED.points,
                 updated_at = NOW()""",
            (teacher_id, row["column_id"], sid, body.status, points),
        )
        conn.commit()
    finally:
        cur.close()
    return {"column": body.column, "student_id": sid, "status": body.status, "points": points}
