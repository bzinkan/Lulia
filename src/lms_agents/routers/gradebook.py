"""The gradebook (Phase 89): one class's students against its graded work.

Read-only over papers and grades: a scanned paper's marks change in Review, never
here. What the teacher keeps here is their own: weights, terms, added columns, and
a typed score, an excuse or a missing mark in a cell. No model call.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools import gradebook as gb
from src.lms_agents.tools import class_fit, ixl_grades
from src.lms_agents.tools import trouble_notes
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
    cur.execute("SELECT class_id::text, teacher_id, name, subject, grade_level FROM classes WHERE class_id = %s::uuid", (class_id,))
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


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def missing_workbook(conn, teacher_id: str, class_id: str, term_id: Optional[str]) -> tuple[bytes, str]:
    """(the Excel file, its name) for the class's missing work in the term the page shows,
    built from the same cells as the Missing card (``gb.missing_rows``). No model."""
    from src.lms_agents.tools.office_sheets import missing_work_xlsx
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class(cur, class_id, teacher_id)
        _, term = _term(cur, teacher_id, term_id)
    finally:
        cur.close()
    rows = gb.missing_rows(gb.load(conn, teacher_id, class_id, term))
    name = cls.get("name") or "Class"
    title = f"{name} missing work" + (f" - {term['name']}" if term else "")
    return missing_work_xlsx(name, rows, term["name"] if term else None), title


@router.get("/classes/{class_id}/missing.xlsx")
def missing_excel(class_id: UUID, term_id: Optional[str] = None, teacher_id: str = Depends(require_teacher),
                  conn=Depends(get_db)):
    """Who is missing what, as an Excel file: one row a missing piece of work, and a tab by student."""
    data, title = missing_workbook(conn, teacher_id, str(class_id), term_id)
    file_name = re.sub(r"[^A-Za-z0-9 _.-]+", " ", title).strip()[:80] or "missing work"
    return Response(data, media_type=XLSX_MIME, headers={"Content-Disposition": f'attachment; filename="{file_name}.xlsx"'})


class SettingsIn(BaseModel):
    weighted: bool = False
    weights: dict[Category, float] = Field(default_factory=dict)
    exit_tickets_count: bool = False
    missing_counts_zero: bool = False
    suggest_comments: bool = True
    paper_comments: bool = True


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
            """INSERT INTO gradebook_settings (class_id, teacher_id, weighted, weights, exit_tickets_count, missing_counts_zero,
                                                 suggest_comments, paper_comments)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (class_id) DO UPDATE SET weighted = EXCLUDED.weighted, weights = EXCLUDED.weights,
                 exit_tickets_count = EXCLUDED.exit_tickets_count, missing_counts_zero = EXCLUDED.missing_counts_zero,
                 suggest_comments = EXCLUDED.suggest_comments,
                 paper_comments = EXCLUDED.paper_comments, updated_at = NOW()""",
            (cid, teacher_id, settings["weighted"], Json(settings["weights"]), settings["exit_tickets_count"],
             settings["missing_counts_zero"], settings["suggest_comments"], settings["paper_comments"]),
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


def _sheet_possible(cur, cid: str, key: str) -> Optional[float]:
    """What a sheet column is out of when the teacher set no points: its largest paper in the class, as the grid shows."""
    if not key.startswith("s:"):
        return None
    cur.execute(
        """SELECT MAX(t.possible) AS possible FROM (
               SELECT SUM(g.points_possible) AS possible FROM submissions s
               JOIN assignments a ON a.assignment_id = s.assignment_id
               JOIN grades g ON g.submission_id = s.submission_id
               WHERE s.assignment_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
               GROUP BY s.submission_id) t""",
        (key[2:], cid),
    )
    row = cur.fetchone()
    return float(row["possible"]) if row and row["possible"] else None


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
    """Type a score, excuse, mark missing, or clear what was typed. Where a paper is in, a typed score or a missing
    mark sets it aside (Phase 149): the paper and its marks stay in Review, and clearing counts it again."""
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
            possible = row.get("points_possible") or _sheet_possible(cur, cid, body.column)
            if possible and body.points > float(possible) * 2:
                raise HTTPException(status_code=422, detail="That is more than twice the points the column is worth.")
            points = body.points
        cur.execute(
            """INSERT INTO gradebook_marks (teacher_id, column_id, student_id, status, points)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s)
               ON CONFLICT (column_id, student_id) DO UPDATE SET status = EXCLUDED.status, points = EXCLUDED.points,
                 detail = NULL, updated_at = NOW()""",
            (teacher_id, row["column_id"], sid, body.status, points),
        )
        conn.commit()
    finally:
        cur.close()
    return {"column": body.column, "student_id": sid, "status": body.status, "points": points}


class ClassMark(BaseModel):
    student_id: UUID
    status: Literal["score", "excused", "missing", "clear"]
    points: Optional[float] = Field(None, ge=0, le=MAX_POINTS)


class ClassMarksIn(BaseModel):
    column: str
    marks: list[ClassMark] = Field(..., min_length=1, max_length=120)


@router.put("/classes/{class_id}/marks/class")
def save_class_marks(class_id: UUID, body: ClassMarksIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """A whole column at once, as the teacher typed it down the class: the same rules as one cell, checked for every
    row before any is saved, then saved together. A typed score sets a scanned paper aside, as it does in one cell."""
    cid = str(class_id)
    marks = {str(m.student_id): m for m in body.marks}            # the last word on each student wins
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        cur.execute("SELECT student_id::text FROM students WHERE class_id = %s::uuid AND student_id = ANY(%s::uuid[])",
                    (cid, list(marks)))
        if len(cur.fetchall()) != len(marks):
            raise HTTPException(status_code=404, detail="A student in that list is not in this class.")
        if any(m.status == "score" and m.points is None for m in marks.values()):
            raise HTTPException(status_code=422, detail="Type the points, or leave the box empty.")
        writing = any(m.status != "clear" for m in marks.values())
        row = _column_row(cur, cid, teacher_id, body.column, create=writing)
        possible = (row.get("points_possible") if row else None) or _sheet_possible(cur, cid, body.column)
        if possible and any(m.status == "score" and m.points > float(possible) * 2 for m in marks.values()):
            raise HTTPException(status_code=422, detail="A score is more than twice the points the column is worth.")
        saved = 0
        for sid, m in marks.items():
            if m.status == "clear":
                if row:
                    cur.execute("DELETE FROM gradebook_marks WHERE column_id = %s::uuid AND student_id = %s::uuid",
                                (row["column_id"], sid))
                    saved += cur.rowcount
                continue
            cur.execute(
                """INSERT INTO gradebook_marks (teacher_id, column_id, student_id, status, points)
                   VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s)
                   ON CONFLICT (column_id, student_id) DO UPDATE SET status = EXCLUDED.status, points = EXCLUDED.points,
                     detail = NULL, updated_at = NOW()""",
                (teacher_id, row["column_id"], sid, m.status, m.points if m.status == "score" else None),
            )
            saved += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    return {"column": body.column, "saved": saved}


# ---------------------------------------------------------------------------
# IXL skills (Phase 104): read in the teacher's own browser, graded here by the class's rule
# ---------------------------------------------------------------------------
class IxlRuleIn(BaseModel):
    goal: int = Field(80, ge=1, le=100)
    questions: Optional[int] = Field(None, ge=1, le=2000)
    points: float = Field(10, gt=0, le=MAX_POINTS)
    category: Category = "classwork"


class IxlSkillIn(BaseModel):
    skill: str = Field(..., pattern=r"^[A-Za-z0-9]{2,10}$")      # IXL's permanent skill ID, as 83P
    code: str = Field("", max_length=16)
    name: str = Field(..., min_length=1, max_length=160)
    grade: Optional[str] = Field(None, max_length=16)
    students: list[UUID] = Field(default_factory=list, max_length=200)   # who it is for: IXL's suggestion, or empty for all


class IxlCellIn(BaseModel):
    student_id: UUID
    skill: str = Field(..., max_length=10)
    score: int = Field(..., ge=0, le=100)
    questions: Optional[int] = Field(None, ge=0, le=100000)
    seconds: Optional[int] = Field(None, ge=0, le=10_000_000)


class IxlIn(BaseModel):
    rule: IxlRuleIn
    start: Optional[date] = None
    end: Optional[date] = None
    skills: list[IxlSkillIn] = Field(..., min_length=1, max_length=40)
    cells: list[IxlCellIn] = Field(default_factory=list, max_length=6000)
    students: list[UUID] = Field(default_factory=list, max_length=200)
    subject: Optional[str] = Field(None, max_length=60)      # IXL's own Subject menu; None from a page that did not say
    grade: Optional[str] = Field(None, max_length=16)
    chosen: bool = False                                     # the teacher said to add another grade's skills here


@router.get("/classes/{class_id}/ixl")
def ixl_setup(class_id: UUID, start: Optional[date] = None, end: Optional[date] = None,
              teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The class's way of grading IXL, the skills it already has columns for, and (given the dates read from IXL) the
    IXL practice the teacher planned in Next Week for those days."""
    cid = str(class_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class(cur, cid, teacher_id)
        dated = bool(start and end and start <= end)
        planned = ixl_grades.planned_lines(cur, cid, teacher_id, start, end) if dated else []
        unit = ixl_grades.unit_for(cur, cid, teacher_id, start if dated else None, end if dated else None)
        return {"class": {"class_id": cid, "name": cls["name"]}, "rule": ixl_grades.rule_for(cur, cid),
                "columns": ixl_grades.columns_for(cur, cid, teacher_id), "planned": planned, "unit": unit}
    finally:
        cur.close()


@router.put("/classes/{class_id}/ixl")
def add_ixl(class_id: UUID, body: IxlIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """One column for each chosen skill, filled from what the teacher's IXL showed. Names were matched in the teacher's
    browser; this gets Lulia's own student IDs. A score the teacher typed in one of these columns is left as it is."""
    cid = str(class_id)
    skills = {s.skill: s for s in body.skills}
    if any(c.skill not in skills for c in body.cells):
        raise HTTPException(status_code=422, detail="A score belongs to a skill that was not chosen.")
    if body.start and body.end and body.end < body.start:
        raise HTTPException(status_code=422, detail="The dates read from IXL end before they start.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class(cur, cid, teacher_id)
    finally:
        cur.close()
    misfit = class_fit.skills_misfit(body.subject, body.grade, cls, chosen=body.chosen)
    if misfit:
        raise HTTPException(status_code=422, detail=misfit.message)
    try:
        return ixl_grades.apply(conn, teacher_id, cid, body.rule.model_dump(),
                                [{**s.model_dump(), "students": [str(x) for x in s.students]} for s in skills.values()],
                                [c.model_dump() for c in body.cells], [str(s) for s in body.students], body.start, body.end)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# One student's report: what they had trouble with, and a comment (Phase 102)
# ---------------------------------------------------------------------------
def _student(cur, class_id: str, student_id: str) -> dict:
    cur.execute("SELECT student_id::text, class_number, display_name FROM students "
                "WHERE student_id = %s::uuid AND class_id = %s::uuid", (student_id, class_id))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="That student is not in this class.")
    return dict(row)


def _comment_term(cur, teacher_id: str, term_id: Optional[str]) -> Optional[str]:
    """The term a comment belongs to: a term of this teacher's, or None for the whole year."""
    if not term_id or term_id == "all":
        return None
    if term_id not in {t["term_id"] for t in gb.terms_for(cur, teacher_id)}:
        raise HTTPException(status_code=404, detail="Term not found")
    return term_id


def _saved_comment(cur, class_id: str, student_id: str, term_id: Optional[str]) -> Optional[dict]:
    cur.execute(
        """SELECT body, suggested, updated_at FROM gradebook_comments
           WHERE class_id = %s::uuid AND student_id = %s::uuid AND term_id IS NOT DISTINCT FROM %s::uuid""",
        (class_id, student_id, term_id),
    )
    row = cur.fetchone()
    return {"body": row["body"], "suggested": row["suggested"], "updated_at": row["updated_at"].isoformat()} if row else None


@router.get("/classes/{class_id}/students/{student_id}/report")
def student_report(class_id: UUID, student_id: UUID, term_id: Optional[str] = None,
                   teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """For the student panel: a teacher-only note on each scanned paper, the comment saved for
    the term and whether Lulia may suggest one. Written by code; no model."""
    cid, sid = str(class_id), str(student_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        _student(cur, cid, sid)
        term = _comment_term(cur, teacher_id, term_id)
        notes = trouble_notes.student_notes(cur, teacher_id, cid, sid)
        comment = _saved_comment(cur, cid, sid, term)
        suggest = gb.settings_for(cur, cid)["suggest_comments"]
    finally:
        cur.close()
    return {"notes": notes, "comment": comment, "suggest_comments": suggest}


class CommentIn(BaseModel):
    term_id: Optional[str] = None
    body: str = Field("", max_length=2000)
    suggested: bool = False


@router.put("/classes/{class_id}/students/{student_id}/comment")
def save_comment(class_id: UUID, student_id: UUID, body: CommentIn, teacher_id: str = Depends(require_teacher),
                 conn=Depends(get_db)):
    """The teacher's comment for a student and term, as they left it. An empty box removes it."""
    cid, sid = str(class_id), str(student_id)
    text = body.body.strip()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class(cur, cid, teacher_id)
        _student(cur, cid, sid)
        term = _comment_term(cur, teacher_id, body.term_id)
        cur.execute("DELETE FROM gradebook_comments WHERE class_id = %s::uuid AND student_id = %s::uuid "
                    "AND term_id IS NOT DISTINCT FROM %s::uuid", (cid, sid, term))
        if text:
            cur.execute(
                """INSERT INTO gradebook_comments (teacher_id, class_id, student_id, term_id, body, suggested)
                   VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid, %s, %s)""",
                (teacher_id, cid, sid, term, text, body.suggested),
            )
        comment = _saved_comment(cur, cid, sid, term)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    return {"comment": comment}


class SuggestIn(BaseModel):
    term_id: Optional[str] = None


@router.post("/classes/{class_id}/students/{student_id}/comment/suggest")
def suggest_comment(class_id: UUID, student_id: UUID, body: SuggestIn, teacher_id: str = Depends(require_teacher),
                    conn=Depends(get_db)):
    """A comment Lulia drafts from the term's gradebook for this student. Nothing is saved: the
    teacher edits it and saves, or leaves it. The student's name never goes to the model."""
    from src.lms_agents.tools.roster_privacy import load_roster
    from src.lms_agents.tools.standards_match import lookup_standard_descriptions

    cid, sid = str(class_id), str(student_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class(cur, cid, teacher_id)
        _student(cur, cid, sid)
        if not gb.settings_for(cur, cid)["suggest_comments"]:
            raise HTTPException(status_code=409, detail="Comment suggestions are turned off for this class.")
        _, term = _term(cur, teacher_id, body.term_id or "all")
        notes = trouble_notes.student_notes(cur, teacher_id, cid, sid)
        roster = load_roster(cur, teacher_id)
    finally:
        cur.close()
    data = gb.load(conn, teacher_id, cid, term)
    data["term"] = term
    student = next((s for s in data["students"] if s["student_id"] == sid), None)
    if student is None:
        raise HTTPException(status_code=404, detail="That student is not in this class.")
    grid = ((data.get("standards") or {}).get("cells") or {}).get(sid) or {}
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        codes = sorted(set(grid) | {n["focus"]["code"] for n in notes.values() if n.get("focus")})
        descriptions = lookup_standard_descriptions(cur, codes) if codes else {}
    except Exception:  # noqa: BLE001 - wording is a help, never a failure
        descriptions = {}
    finally:
        cur.close()
    facts = trouble_notes.comment_facts(data, student, notes, descriptions, cls["name"])
    return trouble_notes.suggest_comment(facts, student, roster, teacher_id)
