"""A folder for each class (Phase 56): its sheets, slides, scans, grades and students.

Everything here is read from what already exists. A sheet belongs in a folder when
it is filed in the class or was printed for it (``sheet_codes``), so one sheet can
sit in two folders. A paper belongs to its own class (``submissions.class_id``).
The gradebook counts approved papers only.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

from src.lms_agents.tools import sheet_codes
from src.lms_agents.tools.assignment_reuse import PRINT_COPY_SQL
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools.db import PoolExhausted
from src.lms_agents.tools.db import get_connection as _pool_get_connection

router = APIRouter(prefix="/class-folders", tags=["Class folders"])

ACTIVITY_TEMPLATES = ("label_diagram",)


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _class_or_404(cur, class_id: str, teacher_id: str) -> dict:
    cur.execute(
        "SELECT class_id::text, teacher_id, name, grade_level, subject, period, archived_at "
        "FROM classes WHERE class_id = %s::uuid",
        (class_id,),
    )
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def kind_of(template: Optional[str]) -> str:
    if template == "slide_deck":
        return "slides"
    if template == "teacher_guide":
        return "guide"
    return "activity" if template in ACTIVITY_TEMPLATES else "sheet"


def set_delivery(rows: list[dict]) -> None:
    """How a sheet is given: student slides stay student slides through every version of them.
    A version made before its work order carried this takes it from the sheet it came from."""
    by_id = {r["assignment_id"]: r for r in rows}
    for row in rows:
        source, seen = row, set()
        while not source.get("delivery") and source.get("source_id") in by_id and source["assignment_id"] not in seen:
            seen.add(source["assignment_id"])
            source = by_id[source["source_id"]]
        if source.get("output_template_id") == row.get("output_template_id"):
            row["delivery"] = source.get("delivery")


def keep_current(rows: list[dict]) -> list[dict]:
    """The newest version of each sheet, plus any older one that was actually printed
    for this class or has papers: those are what the students really had. A deck is
    made from a sheet, so it is kept apart from the sheet's own versions."""
    by_id = {r["assignment_id"]: r for r in rows}

    def root(row: dict) -> str:
        seen = set()
        while row.get("source_id") in by_id and row["assignment_id"] not in seen:
            seen.add(row["assignment_id"])
            row = by_id[row["source_id"]]
        return row["assignment_id"]

    newest: dict[tuple[str, str], dict] = {}
    for row in rows:
        if row.get("print_copy") and not row.get("reused_here"):
            # Still return copies with real prints or student work below.
            continue
        group = row["assignment_id"] if row.get("print_copy") else root(row)
        family = (group, kind_of(row.get("output_template_id")))
        best = newest.get(family)
        if best is None or (row.get("version") or 1, row["created_at"]) > (best.get("version") or 1, best["created_at"]):
            newest[family] = row
    keep = {r["assignment_id"] for r in newest.values()}
    return [r for r in rows if r["assignment_id"] in keep or r.get("printed") or r.get("papers")]


# ---------------------------------------------------------------------------
# What a class card says (Phase 156): where the class is this week and how its
# last graded sheet went. Counts of what is stored told a teacher nothing.
# ---------------------------------------------------------------------------
def school_week(today: date) -> date:
    """The Monday of the school week a card is about: this week, or the coming one once
    it is the weekend (the rule of the dashboard's ``schoolWeek.mjs``)."""
    if today.weekday() >= 5:
        today += timedelta(days=7 - today.weekday())
    return today - timedelta(days=today.weekday())


def lesson_now(lessons: dict[str, dict], off: set[str], today: date, monday: date) -> Optional[dict]:
    """The one lesson a card names, from the week's built lessons by date: today's, else
    the next one this week, else the last one taught. Days off hold no lesson."""
    held = [d for d in ((monday + timedelta(days=i)).isoformat() for i in range(5)) if d in lessons and d not in off]
    if not held:
        return None
    key = today.isoformat()
    ahead = [d for d in held if d > key]
    when, day = ("today", key) if key in held else ("next", ahead[0]) if ahead else ("last", held[-1])
    return {"when": when, "date": day, "title": lessons[day].get("title") or "Lesson"}


def sheet_result(papers: list[dict], marks: dict[str, dict], possible: Optional[float],
                 *, possible_override: Optional[float] = None) -> Optional[dict]:
    """How a class did on one sheet, by the gradebook's own rules (``gradebook.cell_for``):
    approved papers and typed scores count, an excuse or a draft does not. ``papers`` are
    every paper the class has for the sheet; ``marks`` is what the teacher typed, by student."""
    from src.lms_agents.tools import gradebook as gb
    from src.lms_agents.tools.grade_review import review_state

    by_student: dict[str, list[dict]] = {}
    for paper in papers:
        by_student.setdefault(paper["student_id"], []).append(
            {**paper, "state": review_state(paper.get("status"), paper.get("approved_at"))})
    column = {"kind": "sheet", "possible": possible, "possible_override": possible_override, "scanned": True}
    shares = []
    for student in set(by_student) | set(marks):
        rows = by_student.get(student) or []
        paper = {**gb.choose_paper(rows), "newest_at": max(r["created_at"] for r in rows)} if rows else None
        cell = gb.cell_for(column, paper, marks.get(student))
        out_of = float(cell.get("possible") or possible or 0)
        if cell["state"] in gb.COUNTING and out_of:
            shares.append(float(cell.get("earned") or 0) / out_of * 100)
    if not shares:
        return None
    # the page shows whole percents, so "under 70%" is what it shows: 69.6 reads as 70
    return {"average": round(sum(shares) / len(shares), 1), "papers": len(shares),
            "under": sum(1 for share in shares if round(share) < gb.UNDER)}


def _lessons_this_week(cur, teacher_id: str, class_ids: list[str], today: date) -> dict[str, dict]:
    """Each class's lesson for its card, read the way the folder's This week tab reads it."""
    from src.lms_agents.routers.teacher_calendar import PLAN_STATUSES, lessons_by_date
    monday = school_week(today)
    friday = monday + timedelta(days=4)
    # A week's plan starts on its Monday; only a unit plan (``weeks``) can start before it.
    cur.execute(
        """SELECT class_id::text, plan_id, status, week_start_date, plan_data
           FROM lesson_plans
           WHERE teacher_id = %s::uuid AND class_id = ANY(%s::uuid[]) AND status = ANY(%s)
             AND week_start_date <= %s
             AND (week_start_date >= %s
                  OR (week_start_date >= %s AND jsonb_typeof(plan_data -> 'weeks') = 'array'))
           ORDER BY COALESCE(approved_at, created_at) ASC, created_at ASC""",
        (teacher_id, class_ids, list(PLAN_STATUSES), friday, monday, monday - timedelta(days=366)),
    )
    plans: dict[str, list[dict]] = {}
    for row in cur.fetchall():
        plans.setdefault(row["class_id"], []).append(dict(row))
    cur.execute("SELECT date, day_type FROM school_calendar WHERE teacher_id = %s::uuid AND date BETWEEN %s AND %s",
                (teacher_id, monday, friday))
    off = {r["date"].isoformat() for r in cur.fetchall() if r["day_type"] not in ("school_day", "half_day")}
    out = {}
    for class_id, rows in plans.items():
        lesson = lesson_now(lessons_by_date(rows, monday, friday), off, today, monday)
        if lesson:
            out[class_id] = lesson
    return out


def _last_graded(cur, teacher_id: str, class_ids: list[str]) -> dict[str, dict]:
    """For each class, the sheet whose papers were approved most recently, with the class's
    average on it and how many scored under 70%. A sheet hidden in the gradebook is passed over."""
    from src.lms_agents.tools import gradebook as gb
    cur.execute(
        """SELECT DISTINCT ON (p.class_id) p.class_id::text, p.assignment_id::text, p.approved_at,
                  COALESCE(gc.title, p.title) AS title, gc.points_possible
           FROM (SELECT COALESCE(s.class_id, a.class_id) AS class_id, s.assignment_id, s.approved_at, a.title
                 FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
                 JOIN students st ON st.student_id = s.student_id AND st.class_id = COALESCE(s.class_id, a.class_id)
                 WHERE a.teacher_id = %s::uuid AND s.approved_at IS NOT NULL) p
           LEFT JOIN gradebook_columns gc ON gc.class_id = p.class_id AND gc.assignment_id = p.assignment_id
           WHERE p.class_id = ANY(%s::uuid[]) AND NOT COALESCE(gc.hidden, false)
           ORDER BY p.class_id, p.approved_at DESC""",
        (teacher_id, class_ids),
    )
    sheets = {(r["class_id"], r["assignment_id"]): dict(r) for r in cur.fetchall()}
    if not sheets:
        return {}
    pairs = tuple(sheets)
    # A paper counts in the class its student is in (above too), as in the gradebook.
    cur.execute(
        """SELECT COALESCE(s.class_id, a.class_id)::text AS class_id, s.assignment_id::text, s.submission_id::text,
                  s.student_id::text, s.status, s.approved_at, s.created_at,
                  SUM(g.points_earned) AS earned, SUM(g.points_possible) AS possible
           FROM submissions s
           JOIN assignments a ON a.assignment_id = s.assignment_id
           JOIN students st ON st.student_id = s.student_id AND st.class_id = COALESCE(s.class_id, a.class_id)
           LEFT JOIN grades g ON g.submission_id = s.submission_id
           WHERE a.teacher_id = %s::uuid AND s.assignment_id = ANY(%s::uuid[])
             AND (COALESCE(s.class_id, a.class_id)::text, s.assignment_id::text) IN %s
           GROUP BY s.submission_id, a.class_id""",
        (teacher_id, [aid for _, aid in pairs], pairs),
    )
    papers: dict[tuple, list[dict]] = {}
    for row in cur.fetchall():
        papers.setdefault((row["class_id"], row["assignment_id"]), []).append(dict(row))
    cur.execute(
        """SELECT gc.class_id::text, gc.assignment_id::text, m.student_id::text, m.status, m.points, m.updated_at
           FROM gradebook_columns gc JOIN gradebook_marks m ON m.column_id = gc.column_id
           WHERE gc.teacher_id = %s::uuid AND (gc.class_id::text, gc.assignment_id::text) IN %s""",
        (teacher_id, pairs),
    )
    marks: dict[tuple, dict[str, dict]] = {}
    for row in cur.fetchall():
        marks.setdefault((row["class_id"], row["assignment_id"]), {})[row["student_id"]] = dict(row)
    out = {}
    for key, sheet in sheets.items():
        rows = papers.get(key) or []
        override = float(sheet["points_possible"]) if sheet["points_possible"] is not None else None
        possible = override or max((float(r["possible"]) for r in rows if r.get("possible")), default=None)
        result = sheet_result(rows, marks.get(key) or {}, possible, possible_override=override)
        if result:
            # the column carries no zone and the database's clock is UTC: say so, and the browser shows the teacher's day
            out[key[0]] = {"assignment_id": key[1], "title": sheet["title"] or "Sheet",
                           "approved_at": gb._utc(sheet["approved_at"]).isoformat(), **result}
    return out


@router.get("")
def list_folders(today: Optional[date] = Query(None, description="The teacher's own date, YYYY-MM-DD"),
                 teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Every class as a folder, and the sheets that are not in a class yet. Each class says
    what it is teaching this week and how its last graded sheet went."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT c.class_id::text, c.name, c.grade_level, c.subject, c.period,
                  (SELECT COUNT(*) FROM students st WHERE st.class_id = c.class_id AND st.active) AS students,
                  (SELECT COUNT(*) FROM assignments a WHERE a.status IN ('complete', 'ready') AND a.teacher_id = c.teacher_id
                     AND (EXISTS (SELECT 1 FROM assignment_class_uses u WHERE u.assignment_id = a.assignment_id AND u.class_id = c.class_id)
                          OR EXISTS (SELECT 1 FROM sheet_codes sc
                          WHERE sc.assignment_id = a.assignment_id AND sc.class_id = c.class_id))) AS materials,
                  (SELECT COUNT(*) FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
                     WHERE COALESCE(s.class_id, a.class_id) = c.class_id AND s.approved_at IS NULL) AS waiting
           FROM classes c
           WHERE c.teacher_id = %s::uuid AND c.archived_at IS NULL
           ORDER BY c.name""",
        (teacher_id,),
    )
    classes = [dict(r) for r in cur.fetchall()]
    ids = [c["class_id"] for c in classes]
    lessons = _lessons_this_week(cur, teacher_id, ids, today or date.today()) if ids else {}
    graded = _last_graded(cur, teacher_id, ids) if ids else {}
    for c in classes:
        c["lesson"] = lessons.get(c["class_id"])
        c["last_graded"] = graded.get(c["class_id"])
    cur.execute(
        """SELECT a.assignment_id::text, a.title, a.output_template_id, a.version, a.created_at,
                  a.source_assignment_id::text AS source_id, a.work_order->>'delivery' AS delivery,
                  a.work_order->>'sheet_job' AS job
           FROM assignments a
           WHERE a.teacher_id = %s::uuid AND a.class_id IS NULL AND a.status IN ('complete', 'ready')
             AND NOT EXISTS (SELECT 1 FROM sheet_codes sc WHERE sc.assignment_id = a.assignment_id AND sc.class_id IS NOT NULL)
           ORDER BY a.created_at DESC LIMIT 120""",
        (teacher_id,),
    )
    unfiled = keep_current([dict(r) for r in cur.fetchall()])[:40]
    cur.close()
    for row in unfiled:
        row["kind"] = kind_of(row.get("output_template_id"))
    return {"classes": classes, "unfiled": unfiled}


class FileIn(BaseModel):
    assignment_id: UUID


@router.post("/{class_id}/file")
async def file_sheet(class_id: UUID, body: FileIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Put a sheet that is in no class into this one."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class_or_404(cur, str(class_id), teacher_id)
        cur.execute("SELECT teacher_id, class_id FROM assignments WHERE assignment_id = %s::uuid",
                    (str(body.assignment_id),))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Assignment not found")
        assert_owner_or_403(teacher_id, row["teacher_id"])
        if row["class_id"] and str(row["class_id"]) != str(class_id):
            raise HTTPException(status_code=409, detail="This sheet is already filed in another class.")
        cur.execute("UPDATE assignments SET class_id = %s::uuid WHERE assignment_id = %s::uuid",
                    (str(class_id), str(body.assignment_id)))
        conn.commit()
    finally:
        cur.close()
    return {"assignment_id": str(body.assignment_id), "class_id": str(class_id), "class_name": cls["name"]}


@router.get("/{class_id}")
async def folder(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class_or_404(cur, str(class_id), teacher_id)
        cur.execute("SELECT COUNT(*) AS n FROM students WHERE class_id = %s::uuid AND active", (str(class_id),))
        students = cur.fetchone()["n"]
        cur.execute(
            """SELECT COUNT(*) FILTER (WHERE s.approved_at IS NULL) AS waiting,
                      COUNT(*) FILTER (WHERE s.approved_at IS NOT NULL) AS approved
               FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
               WHERE COALESCE(s.class_id, a.class_id) = %s::uuid""",
            (str(class_id),),
        )
        papers = cur.fetchone()
    finally:
        cur.close()
    return {"class_id": cls["class_id"], "name": cls["name"], "grade_level": cls["grade_level"],
            "subject": cls["subject"], "period": cls["period"], "students": students,
            "waiting": papers["waiting"], "approved": papers["approved"]}


@router.get("/{class_id}/materials")
async def materials(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Sheets, slides and activities filed in this class or printed for it."""
    cid = str(class_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class_or_404(cur, cid, teacher_id)
        cur.execute(
            f"""SELECT a.assignment_id::text, a.title, a.output_template_id, a.version, a.created_at,
                      {PRINT_COPY_SQL} AS print_copy, r.class_id IS NOT NULL AS reused_here,
                      CASE WHEN r.class_id IS NULL THEN a.assigned_date ELSE r.assigned_date END AS assigned_date,
                      a.source_assignment_id::text AS source_id, COALESCE(r.class_id, a.class_id)::text AS filed_class,
                      a.work_order->>'delivery' AS delivery,
                      EXISTS (SELECT 1 FROM sheet_codes sc WHERE sc.assignment_id = a.assignment_id
                              AND sc.class_id = %s::uuid) AS printed,
                      (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id = a.assignment_id
                         AND COALESCE(s.class_id, a.class_id) = %s::uuid) AS papers,
                      (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id = a.assignment_id
                         AND COALESCE(s.class_id, a.class_id) = %s::uuid AND s.approved_at IS NULL) AS waiting
               FROM assignments a
               LEFT JOIN assignment_reuses r ON r.assignment_id = a.assignment_id AND r.class_id = %s::uuid
               WHERE a.teacher_id = %s::uuid AND a.status IN ('complete', 'ready')
                 AND (a.class_id = %s::uuid OR r.class_id IS NOT NULL OR EXISTS (SELECT 1 FROM sheet_codes sc
                      WHERE sc.assignment_id = a.assignment_id AND sc.class_id = %s::uuid))
               ORDER BY a.created_at DESC LIMIT 400""",
            (cid, cid, cid, cid, teacher_id, cid, cid),
        )
        rows = [dict(r) for r in cur.fetchall()]
        set_delivery(rows)
        rows = keep_current(rows)
    finally:
        cur.close()
    for row in rows:
        row.pop("reused_here")
        if label := row.pop("print_copy"):
            row["title"] = f"{row['title']} · {label}"
        row["kind"] = "slides" if row.get("delivery") == "student_slides" else kind_of(row.get("output_template_id"))
    return {"class_id": cid, "items": rows}


@router.get("/{class_id}/printable")
async def printable(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The sheets that can be printed for this class, as lessons: each sheet once, at its newest version, with the day
    it is for and what has happened to it here (Phase 135)."""
    from src.lms_agents.tools import print_shelf
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class_or_404(cur, str(class_id), teacher_id)
        return {"class_id": str(class_id), **print_shelf.for_class(cur, str(teacher_id), str(class_id))}
    finally:
        cur.close()


@router.get("/{class_id}/lessons")
async def lessons(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Everything made for this class as lessons: a card a teaching day (a lesson on days in a row is one card), then
    what has no day, by topic. Each material once, at its newest version, named in words (Phase 154)."""
    from src.lms_agents.tools import class_materials
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class_or_404(cur, str(class_id), teacher_id)
        return {"class_id": str(class_id), **class_materials.for_class(cur, str(teacher_id), str(class_id))}
    finally:
        cur.close()


@router.get("/{class_id}/scans")
async def scans(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Stacks that put papers in this class."""
    cid = str(class_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class_or_404(cur, cid, teacher_id)
        cur.execute(
            """SELECT b.batch_id::text, b.created_at, b.status,
                      COUNT(DISTINCT s.submission_id) AS papers,
                      COUNT(DISTINCT s.submission_id) FILTER (WHERE s.approved_at IS NULL) AS waiting,
                      ARRAY_AGG(DISTINCT a.title) AS titles
               FROM scan_batches b
               JOIN scan_pages p ON p.batch_id = b.batch_id
               JOIN submissions s ON s.submission_id = p.submission_id
               JOIN assignments a ON a.assignment_id = s.assignment_id
               WHERE b.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
               GROUP BY b.batch_id ORDER BY b.created_at DESC LIMIT 60""",
            (teacher_id, cid),
        )
        items = [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
    return {"class_id": cid, "items": items}


@router.get("/{class_id}/grades")
async def grades_by_sheet(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """One line per sheet: papers in, papers waiting, and the average of the approved ones."""
    cid = str(class_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        _class_or_404(cur, cid, teacher_id)
        cur.execute(
            """WITH paper AS (
                   SELECT s.submission_id, s.assignment_id, s.approved_at, s.created_at,
                          SUM(g.points_earned) AS earned, SUM(g.points_possible) AS possible
                   FROM submissions s
                   JOIN assignments a ON a.assignment_id = s.assignment_id
                   LEFT JOIN grades g ON g.submission_id = s.submission_id
                   WHERE a.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
                   GROUP BY s.submission_id
               )
               SELECT p.assignment_id::text, a.title, COUNT(*) AS papers,
                      COUNT(*) FILTER (WHERE p.approved_at IS NULL) AS waiting,
                      COUNT(*) FILTER (WHERE p.approved_at IS NOT NULL) AS approved,
                      ROUND(100.0 * SUM(p.earned) FILTER (WHERE p.approved_at IS NOT NULL)
                            / NULLIF(SUM(p.possible) FILTER (WHERE p.approved_at IS NOT NULL), 0), 1) AS average,
                      MAX(p.created_at) AS last_paper
               FROM paper p JOIN assignments a ON a.assignment_id = p.assignment_id
               GROUP BY p.assignment_id, a.title ORDER BY MAX(p.created_at) DESC""",
            (teacher_id, cid),
        )
        items = [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
    return {"class_id": cid, "items": items}


# ---------------------------------------------------------------------------
# The gradebook: so a teacher with no Classroom can still move grades anywhere
# ---------------------------------------------------------------------------
def safe_cell(value) -> str:
    """A spreadsheet runs a cell that starts with one of these as a formula."""
    text = "" if value is None else str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _points(value: float) -> str:
    return f"{value:g}"


def gradebook_table(roster: list[dict], papers: list[dict], overall: Optional[dict] = None) -> tuple[list[str], list[list]]:
    """The gradebook as values: one row per student, one column per sheet, approved
    papers only. ``papers`` is newest first, so a student with two approved papers on
    a sheet shows the newest. Numbers stay numbers (None for an empty cell), so the
    CSV and the Excel file are written from the same rows. ``overall`` (student id to
    percent, Phase 89) is the gradebook's own figure, weights and all; without it the
    percent is points earned over points possible."""
    sheets: dict[str, dict] = {}
    for paper in sorted(papers, key=lambda p: p["created_at"]):
        sheet = sheets.setdefault(paper["assignment_id"], {"title": paper["title"], "date": paper["created_at"],
                                                           "possible": 0.0})
        sheet["possible"] = max(sheet["possible"], float(paper["possible"] or 0))
    columns = list(sheets)
    best: dict[tuple[str, str], dict] = {}
    for paper in papers:
        best.setdefault((paper["student_id"], paper["assignment_id"]), paper)

    head = ["Class number", "Student"]
    for key in columns:
        sheet = sheets[key]
        head.append(f"{sheet['title']} ({sheet['date']:%b} {sheet['date'].day}, {_points(sheet['possible'])} pts)")
    head += ["Total earned", "Total possible", "Percent"]
    rows: list[list] = []
    for student in roster:
        earned, possible, cells = 0.0, 0.0, []
        for key in columns:
            paper = best.get((student["student_id"], key))
            if paper is None:
                cells.append(None)
                continue
            earned += float(paper["earned"] or 0)
            possible += float(paper["possible"] or 0)
            cells.append(float(paper["earned"] or 0))
        number = student.get("class_number")
        percent = round(earned / possible * 100, 1) if possible else None
        if overall is not None:
            percent = overall.get(student["student_id"])
        rows.append([number if number is not None and number >= 0 else None,
                     (student.get("display_name") or "").strip() or f"Student {number}"]
                    + cells + [earned if possible else None, possible if possible else None, percent])
    return head, rows


def gradebook_csv(roster: list[dict], papers: list[dict], overall: Optional[dict] = None) -> str:
    head, rows = gradebook_table(roster, papers, overall)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow([head[0], head[1]] + [safe_cell(h) for h in head[2:]])
    for row in rows:
        number, name, *cells = row
        *marks, earned, possible, percent = cells
        writer.writerow(["" if number is None else number, safe_cell(name)]
                        + ["" if m is None else _points(m) for m in marks]
                        + ["" if earned is None else _points(earned), "" if possible is None else _points(possible),
                           "" if percent is None else f"{percent:.1f}"])
    return "﻿" + out.getvalue()


def _file_name(cls: dict) -> str:
    return re.sub(r"[^A-Za-z0-9 _.-]+", " ", cls.get("name") or "class").strip()[:60] or "class"


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/{class_id}/gradebook.xlsx")
def gradebook_excel(class_id: UUID, teacher_id: str = Depends(require_teacher)):
    """The gradebook as an Excel file (approved papers only), the same rows as the CSV."""
    from src.lms_agents.tools.office_sheets import gradebook_xlsx
    try:
        conn = _pool_get_connection()
    except PoolExhausted as exc:
        raise HTTPException(status_code=503, detail="database_busy") from exc
    try:
        cls, roster, papers, overall = _gradebook_data(conn, str(class_id), teacher_id)
    finally:
        conn.close()
    head, rows = gradebook_table(roster, papers, overall)
    name = _file_name(cls)
    return Response(gradebook_xlsx(cls.get("name") or "Class", head, rows), media_type=XLSX_MIME,
                    headers={"Content-Disposition": f'attachment; filename="{name} gradebook.xlsx"'})


@router.get("/{class_id}/class-list.xlsx")
async def class_list_excel(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The class list (numbers and names) as an Excel file."""
    from src.lms_agents.tools.office_sheets import class_list_xlsx
    cid = str(class_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class_or_404(cur, cid, teacher_id)
    finally:
        cur.close()
    roster = sheet_codes.roster(conn, cid)
    name = _file_name(cls)
    return Response(class_list_xlsx(cls.get("name") or "Class", roster), media_type=XLSX_MIME,
                    headers={"Content-Disposition": f'attachment; filename="{name} class list.xlsx"'})


def _gradebook_data(conn, cid: str, teacher_id: str) -> tuple[dict, list[dict], list[dict], dict]:
    """(class, roster, counted scores, overall) for one teacher's class, the whole year:
    the gradebook's approved papers and typed scores (Phase 89). A student who has left
    keeps their marks in the file."""
    from src.lms_agents.tools import gradebook as gb
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class_or_404(cur, cid, teacher_id)
    finally:
        cur.close()
    roster, papers, overall = gb.export_rows(gb.load(conn, teacher_id, cid, None))
    return cls, roster, papers, overall


@router.get("/{class_id}/gradebook.csv")
async def gradebook(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cls, roster, papers, overall = _gradebook_data(conn, str(class_id), teacher_id)
    name = _file_name(cls)
    return Response(gradebook_csv(roster, papers, overall), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name} gradebook.csv"'})
