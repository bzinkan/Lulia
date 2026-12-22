"""The gradebook (Phase 89): one class's students against its graded work.

A column is a sheet that has a paper in the class or was printed for it, or a
column the teacher added (a lab, an IXL score). A cell says what is known:

  approved   an approved paper; it counts
  draft      a paper Lulia marked with nothing flagged, waiting for approval
  needs_you  a paper waiting on the teacher
  typed      a score the teacher typed; it counts
  excused    the teacher excused it; it never counts
  missing    no paper came back for a sheet whose stack was scanned, not turned in on Google Classroom, or
             the teacher said so
  turned_in  turned in on Google Classroom, and Lulia has not graded the copy yet (Phase 159)
  slides_ready  answers found in Slides without a Classroom turn-in
  empty      nothing yet

A sheet graded from Classroom is graded a few copies at a time. Mark an ungraded student missing automatically
only when Classroom reports no turn-in and the last check found no completed Slides copy (`classroom_turn_ins`).

A score the teacher types, or a missing mark, sets aside the paper that was in when it was
made (Phase 149: a blank copy turned in, a grade the teacher decides on their own); a paper
that comes in after it, new work, shows instead. An excuse covers every paper.

Only approved papers and typed scores count (decision 40). Missing counts as zero only
when the class says so. Overall is points earned over points possible, or with
weights, each category's percent weighted. Everything here is plain code: no model
sees the gradebook, so no name leaves Lulia.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

CATEGORIES = ("test", "quiz", "classwork", "homework", "exit_ticket")
CATEGORY_LABELS = {"test": "Tests", "quiz": "Quizzes", "classwork": "Classwork", "homework": "Homework",
                   "exit_ticket": "Exit tickets and warm-ups"}
DEFAULT_WEIGHTS = {"test": 40, "quiz": 30, "classwork": 30, "homework": 0, "exit_ticket": 0}
TEMPLATE_CATEGORY = {"quiz_test": "quiz", "quiz": "quiz", "exit_ticket": "exit_ticket", "warm_up": "exit_ticket", "homework_packet": "homework"}
UNGRADED_TEMPLATES = ("slide_deck", "teacher_guide")
GOT_IT, GETTING_THERE = 80.0, 60.0          # a standard's level, from approved questions tagged with it
UNDER = 70.0                                 # the "under 70%" card
COUNTING = ("approved", "typed")


def category_for(template_id: Optional[str], output_format: Optional[str] = None, purpose: str | None = None) -> str:
    if purpose in ("unit_test", "exam"):
        return "test"
    if purpose == "quiz":
        return "quiz"
    if output_format == "google_form":          # a Form the teacher made, set up on Grade from Classroom
        return "quiz"
    return TEMPLATE_CATEGORY.get(template_id or "", "classwork")


def level(percent: Optional[float]) -> Optional[str]:
    if percent is None:
        return None
    return "got" if percent >= GOT_IT else "near" if percent >= GETTING_THERE else "not"


def default_settings() -> dict:
    return {"weighted": False, "weights": dict(DEFAULT_WEIGHTS), "exit_tickets_count": False, "missing_counts_zero": False,
            "suggest_comments": True, "paper_comments": True}


def clean_settings(raw: Optional[dict]) -> dict:
    out = default_settings()
    raw = raw or {}
    for flag in ("weighted", "exit_tickets_count", "missing_counts_zero", "suggest_comments", "paper_comments"):
        if flag in raw and raw[flag] is not None:
            out[flag] = bool(raw[flag])
    weights = raw.get("weights") or {}
    if isinstance(weights, dict) and weights:
        out["weights"] = {c: max(0.0, min(100.0, float(weights.get(c) or 0))) for c in CATEGORIES}
    return out


def counts(column: dict, settings: dict) -> bool:
    """Whether a column's scores go into the overall."""
    if column.get("hidden"):
        return False
    category = column.get("category") or "classwork"
    if settings.get("weighted"):
        return float((settings.get("weights") or {}).get(category) or 0) > 0
    return category != "exit_ticket" or bool(settings.get("exit_tickets_count"))


def column_date(row: dict) -> Optional[date]:
    """The day a column belongs to: the teacher's date, the planned date, the first
    print for the class, the first paper, or the day it was made."""
    for key in ("due_date", "assigned_date", "first_print", "first_paper", "created_at"):
        value = row.get(key)
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
    return None


def in_term(day: Optional[date], term: Optional[dict]) -> bool:
    if not term:
        return True
    if day is None:
        return False
    return term["start_date"] <= day <= term["end_date"]


def choose_paper(rows: list[dict]) -> Optional[dict]:
    """A student's paper for a sheet: the approved one, else the newest."""
    if not rows:
        return None
    approved = [r for r in rows if r.get("approved_at")]
    pool = approved or rows
    return max(pool, key=lambda r: r.get("created_at") or datetime.min)


SETS_ASIDE = ("score", "missing")


def sets_aside(paper: Optional[dict], mark: Optional[dict]) -> bool:
    """Whether the teacher's typed score or missing mark covers this paper: it was made after every paper the
    student has for the sheet came in. A paper that comes in later is new work, and shows instead."""
    if not (paper and mark and mark.get("status") in SETS_ASIDE):
        return False
    marked, newest = _utc(mark.get("updated_at")), _utc(paper.get("newest_at") or paper.get("created_at"))
    return marked is None or newest is None or marked >= newest


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    """A time to compare: a mark's time carries its zone, a paper's does not and was written by the database's
    clock in UTC."""
    if not isinstance(value, datetime):
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def cell_for(column: dict, paper: Optional[dict], mark: Optional[dict], turned_in: bool | str | None = None) -> dict:
    """Classroom can report a turn-in, an unsubmitted copy or an unknown status.
    A verified, complete copy without a turn-in gets its own slides_ready status."""
    if mark and mark.get("status") == "excused":
        return {"state": "excused"}
    if paper:
        # A class can give the sheet a different weight in its gradebook. Scale from the original marks each time.
        earned, possible = _num(paper.get("earned")), _num(paper.get("possible"))
        override = column.get("possible_override")
        if override is not None and earned is not None and paper.get("possible"):
            earned = float(paper["earned"]) / float(paper["possible"]) * override
            possible = override
        score = {"submission_id": paper.get("submission_id"), "earned": earned, "possible": possible}
        if paper.get("file_url"):
            score["file_url"] = paper["file_url"]
        if sets_aside(paper, mark):
            if mark["status"] == "missing":
                return {"state": "missing", "auto": False, "set_aside": score}
            return {"state": "typed", "earned": _num(mark.get("points")),
                    "possible": column.get("possible") or possible, "set_aside": score}
        state = paper.get("state") or ("approved" if paper.get("approved_at") else "draft")
        return {"state": state, **score}
    ixl = mark.get("detail") if mark and isinstance(mark.get("detail"), dict) and mark["detail"].get("source") == "ixl" else None
    # A score imported from a site's report file (Phase 139): what the file said, for the cell's note.
    file = {k: mark["detail"].get(k) for k in ("site", "raw", "out_of", "read")} \
        if mark and isinstance(mark.get("detail"), dict) and mark["detail"].get("source") == "file" else None
    if file and mark["detail"].get("cap"):
        file["cap"] = True                              # counted against a goal (an i-Ready week, Phase 206)
    note = {"ixl": ixl} if ixl else {"file": file} if file else {}
    if mark and mark.get("status") == "score":
        return {"state": "typed", "earned": _num(mark.get("points")), "possible": column.get("possible"), **note}
    if mark and mark.get("status") == "missing":
        return {"state": "missing", "auto": False, **note}
    if column.get("kind") == "sheet" and column.get("classroom"):
        if turned_in == "slides_ready":
            return {"state": "slides_ready"}
        # Graded a few copies at a time: only Classroom knows who has not turned it in (Phase 159).
        if turned_in is True:
            return {"state": "turned_in"}
        return {"state": "missing", "auto": True} if turned_in is False else {"state": "empty"}
    if column.get("kind") == "sheet" and column.get("scanned"):
        return {"state": "missing", "auto": True}
    return {"state": "empty"}


def _num(value) -> Optional[float]:
    return None if value is None else round(float(value), 2)


def sheet_paper_possible(cur, class_id: str, assignment_id: str) -> Optional[float]:
    """The default class-wide total when papers exist, including older copies worth different points."""
    cur.execute(
        """SELECT MAX(t.possible) AS possible FROM (
               SELECT SUM(g.points_possible) AS possible FROM submissions s
               JOIN assignments a ON a.assignment_id = s.assignment_id
               JOIN grades g ON g.submission_id = s.submission_id
               WHERE s.assignment_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
               GROUP BY s.submission_id) t""",
        (assignment_id, class_id),
    )
    row = cur.fetchone()
    return float(row["possible"]) if row and row["possible"] else None


def marks_on_papers(cur, submission_ids: list[str]) -> dict[str, dict]:
    """The gradebook's word on each paper (Phase 149), by submission id: where its cell is, and the excuse, typed
    score or missing mark that covers it (``status`` None when nothing does). ``cur`` returns dict rows."""
    if not submission_ids:
        return {}
    cur.execute(
        """SELECT s.submission_id::text, COALESCE(s.class_id, a.class_id)::text AS class_id, s.assignment_id::text,
                  s.student_id::text, s.created_at, m.status, m.points, m.updated_at, gc.points_possible,
                  (SELECT MAX(o.created_at) FROM submissions o JOIN assignments oa ON oa.assignment_id = o.assignment_id
                    WHERE o.assignment_id = s.assignment_id AND o.student_id = s.student_id
                      AND COALESCE(o.class_id, oa.class_id) = COALESCE(s.class_id, a.class_id)) AS newest_at
             FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
             LEFT JOIN gradebook_columns gc ON gc.class_id = COALESCE(s.class_id, a.class_id) AND gc.assignment_id = s.assignment_id
             LEFT JOIN gradebook_marks m ON m.column_id = gc.column_id AND m.student_id = s.student_id
            WHERE s.submission_id = ANY(%s::uuid[])""",
        (list(submission_ids),),
    )
    out = {}
    for row in cur.fetchall():
        if not (row["class_id"] and row["student_id"]):
            continue
        mark = {"status": row["status"], "updated_at": row["updated_at"]} if row["status"] else None
        covers = bool(mark) and (mark["status"] == "excused" or sets_aside(dict(row), mark))
        out[row["submission_id"]] = {
            "class_id": row["class_id"], "column": f"s:{row['assignment_id']}", "student_id": row["student_id"],
            "status": row["status"] if covers else None,
            "points": _num(row["points"]) if covers and row["status"] == "score" else None,
            "possible": _num(row["points_possible"]),
        }
    return out


def _scored(cell: dict, column: dict, settings: dict) -> Optional[tuple[float, float]]:
    """(earned, possible) a cell adds to the overall, or None."""
    state = cell.get("state")
    possible = cell.get("possible") or column.get("possible")
    if state in COUNTING and possible:
        return float(cell.get("earned") or 0), float(possible)
    if state == "missing" and settings.get("missing_counts_zero") and column.get("possible"):
        return 0.0, float(column["possible"])
    return None


def overall(student_cells: dict, columns: list[dict], settings: dict) -> tuple[Optional[float], dict]:
    """(overall percent or None, {category: percent}) for one student."""
    by_cat: dict[str, list[float]] = {}
    for column in columns:
        if not counts(column, settings):
            continue
        got = _scored(student_cells.get(column["key"]) or {}, column, settings)
        if got is None:
            continue
        tally = by_cat.setdefault(column.get("category") or "classwork", [0.0, 0.0])
        tally[0] += got[0]
        tally[1] += got[1]
    percents = {c: round(e / p * 100, 1) for c, (e, p) in by_cat.items() if p}
    if not percents:
        return None, percents
    if settings.get("weighted"):
        weights = settings.get("weights") or {}
        used = {c: float(weights.get(c) or 0) for c in percents if float(weights.get(c) or 0) > 0}
        if not used:
            return None, percents
        total = sum(used.values())
        return round(sum(percents[c] * w for c, w in used.items()) / total, 1), percents
    earned = sum(by_cat[c][0] for c in percents)
    possible = sum(by_cat[c][1] for c in percents)
    return round(earned / possible * 100, 1), percents


def student_name(student: dict) -> str:
    name = (student.get("display_name") or "").strip()
    number = student.get("class_number")
    if name:
        return name
    return f"Student {number}" if number is not None and number >= 0 else "Former student"


def build(columns: list[dict], roster: list[dict], papers: dict, marks: dict, settings: dict) -> dict:
    """The gradebook as data. ``columns`` are in the order shown (newest first);
    ``papers`` maps (assignment_id, student_id) to the chosen paper and ``marks``
    (column key, student_id) to what the teacher typed."""
    students = []
    for student in roster:
        sid = student["student_id"]
        cells = {}
        for column in columns:
            paper = papers.get((column.get("assignment_id"), sid)) if column.get("kind") == "sheet" else None
            cells[column["key"]] = cell_for(column, paper, marks.get((column["key"], sid)),
                                            (column.get("turned_in") or {}).get(sid))
        percent, by_category = overall(cells, columns, settings)
        missing = [c["key"] for c in columns if not c.get("hidden") and cells[c["key"]]["state"] == "missing"]
        students.append({"student_id": sid, "class_number": student.get("class_number"), "name": student_name(student),
                         "display_name": student.get("display_name"),
                         "former": bool(student.get("former")), "overall": percent, "by_category": by_category,
                         "missing": missing, "cells": cells})
    out_columns = []
    for column in columns:
        shares = []
        for s in students:
            cell = s["cells"][column["key"]]
            got = (float(cell.get("earned") or 0), float(cell.get("possible") or column.get("possible") or 0)) \
                if cell["state"] in COUNTING else None
            if got and got[1]:
                shares.append(got[0] / got[1] * 100)
        out_columns.append({**{k: v for k, v in column.items() if k != "turned_in"}, "counts": counts(column, settings),
                            "average": round(sum(shares) / len(shares), 1) if shares else None,
                            "waiting": sum(1 for s in students if s["cells"][column["key"]]["state"] in ("draft", "needs_you")),
                            "to_grade": sum(1 for s in students if s["cells"][column["key"]]["state"] in
                                            ("turned_in", "slides_ready"))})
    marked = [s["overall"] for s in students if s["overall"] is not None and not s["former"]]
    missing_cells = [(s, key) for s in students if not s["former"] for key in s["missing"]]
    return {
        "columns": out_columns,
        "students": students,
        "summary": {
            "class_average": round(sum(marked) / len(marked), 1) if marked else None,
            "missing": len(missing_cells),
            "missing_students": [s["name"] for s in students if s["missing"] and not s["former"]],
            # the page shows whole percents, so "under 70%" is what it shows: 69.6 reads as 70
            "under": [s["name"] for s in students if s["overall"] is not None and round(s["overall"]) < UNDER and not s["former"]],
        },
    }


def standards_grid(rows: list[dict], roster: list[dict]) -> dict:
    """By standard: rows are ``{student_id, code, total, correct}`` summed over approved papers."""
    codes = sorted({r["code"] for r in rows if r.get("code")})
    cells: dict[str, dict] = {}
    class_tally: dict[str, list[int]] = {}
    for r in rows:
        if not r.get("code"):
            continue
        total, correct = int(r.get("total") or 0), int(r.get("correct") or 0)
        percent = round(correct / total * 100, 1) if total else None
        cells.setdefault(r["student_id"], {})[r["code"]] = {"total": total, "correct": correct, "percent": percent,
                                                            "level": level(percent)}
        tally = class_tally.setdefault(r["code"], [0, 0])
        tally[0] += total
        tally[1] += correct
    weakest = None
    scored = [(round(c / t * 100, 1), code) for code, (t, c) in class_tally.items() if t >= 3]
    if scored:
        percent, code = min(scored)
        if percent < GOT_IT:
            weakest = {"code": code, "percent": percent}
    return {"codes": codes, "cells": {s["student_id"]: cells.get(s["student_id"], {}) for s in roster},
            "class": {code: round(c / t * 100, 1) for code, (t, c) in class_tally.items() if t}, "weakest": weakest}


# ---------------------------------------------------------------------------
# Reading one class from the database
# ---------------------------------------------------------------------------
def _rows(cur) -> list[dict]:
    names = [c.name for c in cur.description]
    return [r if isinstance(r, dict) else dict(zip(names, r)) for r in cur.fetchall()]


def settings_for(cur, class_id: str) -> dict:
    cur.execute("SELECT weighted, weights, exit_tickets_count, missing_counts_zero, suggest_comments, paper_comments "
                "FROM gradebook_settings "
                "WHERE class_id = %s::uuid", (class_id,))
    rows = _rows(cur)
    return clean_settings(rows[0]) if rows else default_settings()


def terms_for(cur, teacher_id: str) -> list[dict]:
    cur.execute("SELECT term_id::text, name, start_date, end_date FROM gradebook_terms "
                "WHERE teacher_id = %s::uuid ORDER BY start_date", (teacher_id,))
    return _rows(cur)


def current_term(terms: list[dict], today: Optional[date] = None) -> Optional[dict]:
    today = today or date.today()
    for term in terms:
        if term["start_date"] <= today <= term["end_date"]:
            return term
    return None


def _possible_from_key(row: dict) -> Optional[float]:
    from src.lms_agents.tools.answer_rules import grading_key
    try:
        total = sum(float(item.get("points") or 0) for item in grading_key(row))
    except Exception:  # noqa: BLE001 - a sheet with no usable key has no total
        return None
    return total or None


def load(conn, teacher_id: str, class_id: str, term: Optional[dict]) -> dict:
    """Everything one class's gradebook shows, for the term (None: the whole year)."""
    from psycopg2.extras import RealDictCursor

    from src.lms_agents.tools import sheet_codes
    from src.lms_agents.tools.grade_review import review_state

    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        args = {"t": teacher_id, "c": class_id}
        cur.execute(
            """WITH papers AS (
                   SELECT s.assignment_id, MIN(s.created_at) AS first_paper, COUNT(*) AS n
                   FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
                   WHERE a.teacher_id = %(t)s::uuid AND COALESCE(s.class_id, a.class_id) = %(c)s::uuid
                   GROUP BY s.assignment_id
               ), printed AS (
                   SELECT assignment_id, MIN(created_at) AS first_print FROM sheet_codes
                   WHERE teacher_id = %(t)s::uuid AND class_id = %(c)s::uuid GROUP BY assignment_id
               )
               SELECT a.assignment_id::text, a.title, a.output_template_id, a.output_format, u.assigned_date, a.created_at,
                      a.work_order->'assessment_plan'->>'purpose' AS assessment_purpose,
                      p.first_paper, COALESCE(p.n, 0) AS papers, pr.first_print,
                      gc.category AS category_override, COALESCE(gc.hidden, false) AS hidden,
                      gc.title AS title_override, gc.points_possible AS possible_override, gc.due_date,
                      EXISTS (SELECT 1 FROM classroom_papers cp WHERE cp.assignment_id = a.assignment_id
                              AND cp.class_id = %(c)s::uuid) AS from_classroom,
                      a.questions, a.answer_key, a.content_json, a.key_corrections
               FROM assignments a
               LEFT JOIN assignment_class_uses u ON u.assignment_id = a.assignment_id AND u.class_id = %(c)s::uuid
               LEFT JOIN papers p ON p.assignment_id = a.assignment_id
               LEFT JOIN printed pr ON pr.assignment_id = a.assignment_id
               LEFT JOIN gradebook_columns gc ON gc.class_id = %(c)s::uuid AND gc.assignment_id = a.assignment_id
               WHERE a.teacher_id = %(t)s::uuid AND (p.assignment_id IS NOT NULL OR pr.assignment_id IS NOT NULL)
                 AND COALESCE(a.output_template_id, '') NOT IN ('slide_deck')""",
            args,
        )
        sheets = _rows(cur)
        cur.execute(
            """SELECT s.submission_id::text, s.assignment_id::text, s.student_id::text, s.status, s.approved_at,
                      s.created_at, SUM(g.points_earned) AS earned, SUM(g.points_possible) AS possible,
                      BOOL_OR(g.question_number IS NOT NULL AND g.points_possible > 0 AND g.points_earned IS NOT NULL) AS has_item_marks,
                      (SELECT cp.file_url FROM classroom_papers cp WHERE cp.submission_id = s.submission_id LIMIT 1) AS file_url
               FROM submissions s
               JOIN assignments a ON a.assignment_id = s.assignment_id
               LEFT JOIN grades g ON g.submission_id = s.submission_id
               WHERE a.teacher_id = %(t)s::uuid AND COALESCE(s.class_id, a.class_id) = %(c)s::uuid
               GROUP BY s.submission_id""",
            args,
        )
        all_papers = _rows(cur)
        cur.execute(
            """SELECT column_id::text, title, category, points_possible, due_date, created_at, hidden, source
               FROM gradebook_columns WHERE class_id = %(c)s::uuid AND teacher_id = %(t)s::uuid AND assignment_id IS NULL""",
            args,
        )
        added = _rows(cur)
        cur.execute(
            """SELECT m.student_id::text, m.status, m.points, m.detail, m.updated_at, gc.column_id::text, gc.assignment_id::text
               FROM gradebook_marks m JOIN gradebook_columns gc ON gc.column_id = m.column_id
               WHERE gc.class_id = %(c)s::uuid AND gc.teacher_id = %(t)s::uuid""",
            args,
        )
        mark_rows = _rows(cur)
        cur.execute(
            """SELECT t.assignment_id::text, t.student_id::text, t.turned_in, t.slides_ready
               FROM classroom_turn_ins t JOIN assignments a ON a.assignment_id = t.assignment_id
               WHERE t.class_id = %(c)s::uuid AND a.teacher_id = %(t)s::uuid""",
            args,
        )
        turn_ins: dict[str, dict[str, bool | str]] = {}
        for r in _rows(cur):
            turn_ins.setdefault(r["assignment_id"], {})[r["student_id"]] = (
                "slides_ready" if r["slides_ready"] and not r["turned_in"] else bool(r["turned_in"]))
        settings = settings_for(cur, class_id)
    finally:
        cur.close()

    by_sheet_student: dict[tuple, list] = {}
    max_possible: dict[str, float] = {}
    sheets_with_items = {p["assignment_id"] for p in all_papers if p.get("has_item_marks")}
    waiting = {"ready": 0, "needs_you": 0}
    for paper in all_papers:
        paper["state"] = review_state(paper.get("status"), paper.get("approved_at"))
        if paper["state"] == "approved":
            pass
        else:
            waiting["ready" if paper["state"] == "ready" else "needs_you"] += 1
        if paper.get("possible"):
            max_possible[paper["assignment_id"]] = max(max_possible.get(paper["assignment_id"], 0.0), float(paper["possible"]))
        if paper.get("student_id"):
            by_sheet_student.setdefault((paper["assignment_id"], paper["student_id"]), []).append(paper)
    papers = {key: {**choose_paper(rows), "newest_at": max((r.get("created_at") for r in rows if r.get("created_at")), default=None)}
              for key, rows in by_sheet_student.items()}

    columns: list[dict] = []
    for row in sheets:
        override = row["possible_override"]
        possible = override or max_possible.get(row["assignment_id"]) or _possible_from_key(row)
        day = column_date(row)
        if not in_term(day, term):
            continue
        columns.append({"key": f"s:{row['assignment_id']}", "kind": "sheet", "assignment_id": row["assignment_id"],
                        "title": row.get("title_override") or row.get("title") or "Sheet",
                        "template": row.get("output_template_id"),
                        "category": row.get("category_override") or category_for(row.get("output_template_id"), row.get("output_format"), row.get("assessment_purpose")),
                        "date": day.isoformat() if day else None,
                        "possible": float(possible) if possible else None,
                        "possible_override": float(override) if override is not None else None, "hidden": bool(row.get("hidden")),
                        "has_item_marks": row["assignment_id"] in sheets_with_items,
                        "scanned": int(row.get("papers") or 0) > 0, "classroom": bool(row.get("from_classroom")),
                        "turned_in": turn_ins.get(row["assignment_id"], {})})
    for row in added:
        day = column_date(row)
        if not in_term(day, term):
            continue
        columns.append({"key": f"c:{row['column_id']}", "kind": "added", "column_id": row["column_id"],
                        "title": row.get("title") or "Grade", "template": None,
                        "category": row.get("category") or "classwork", "date": day.isoformat() if day else None,
                        "possible": float(row["points_possible"]) if row.get("points_possible") else None,
                        "hidden": bool(row.get("hidden")), "scanned": False,
                        **({"source": _source_shown(row["source"])} if _source_shown(row.get("source")) else {})})
    columns.sort(key=lambda c: (c["date"] or "", c["key"]), reverse=True)

    marks: dict[tuple, dict] = {}
    for m in mark_rows:
        key = f"s:{m['assignment_id']}" if m.get("assignment_id") else f"c:{m['column_id']}"
        marks[(key, m["student_id"])] = {"status": m["status"], "points": m.get("points"), "detail": m.get("detail"),
                                         "updated_at": m.get("updated_at")}

    roster = sheet_codes.roster(conn, class_id)
    listed = {s["student_id"] for s in roster}
    shown_keys = {c["key"] for c in columns}
    former = sorted(({sid for (_, sid), p in papers.items() if p and p.get("approved_at")} |
                     {sid for (key, sid) in marks if key in shown_keys}) - listed)
    if former:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cur.execute("SELECT student_id::text, class_number, display_name FROM students "
                        "WHERE student_id = ANY(%s::uuid[]) AND class_id = %s::uuid", (former, class_id))
            roster += [{**dict(r), "former": True} for r in cur.fetchall()]
        finally:
            cur.close()

    data = build(columns, roster, papers, marks, settings)
    data["settings"] = settings
    data["summary"]["waiting"] = waiting
    data["standards"] = _standards(conn, teacher_id, class_id, [c["assignment_id"] for c in columns if c["kind"] == "sheet"],
                                   roster)
    return data


def _ixl_source(source) -> Optional[dict]:
    """What the page shows about a column read from IXL (Phase 104): the skill and the dates it was read for."""
    if not isinstance(source, dict) or source.get("provider") != "ixl":
        return None
    return {k: source.get(k) for k in ("provider", "skill", "code", "name", "start", "end")}


def _source_shown(source) -> Optional[dict]:
    """Where an added column's scores came from: IXL, or a site's report file (Phase 139: the site, the file's
    heading, what its scores were out of and the day it was imported)."""
    if isinstance(source, dict) and source.get("provider") == "file":
        return {**{k: source.get(k) for k in ("provider", "site", "heading", "out_of", "read")},
                **({"cap": True} if source.get("cap") else {})}
    return _ixl_source(source)


def _standards(conn, teacher_id: str, class_id: str, assignment_ids: list[str], roster: list[dict]) -> dict:
    from psycopg2.extras import RealDictCursor

    from src.lms_agents.tools.standards_match import lookup_standard_descriptions

    if not assignment_ids:
        return {**standards_grid([], roster), "words": {}}
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT s.student_id::text, m.standard_id AS code, SUM(m.total_questions) AS total,
                      SUM(m.correct_questions) AS correct
               FROM student_mastery m
               JOIN submissions s ON s.submission_id = m.submission_id
               JOIN assignments a ON a.assignment_id = s.assignment_id
               WHERE a.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
                 AND s.approved_at IS NOT NULL AND s.assignment_id = ANY(%s::uuid[])
               GROUP BY 1, 2""",
            (teacher_id, class_id, assignment_ids),
        )
        rows = _rows(cur)
        grid = standards_grid(rows, roster)
        try:
            words = lookup_standard_descriptions(cur, grid["codes"], teacher_id=teacher_id, class_id=class_id) if grid["codes"] else {}
        except Exception:  # noqa: BLE001 - wording is a help, never a failure
            words = {}
    finally:
        cur.close()
    return {**grid, "words": {code: short_words(text) for code, text in words.items()}}


def short_words(text: str) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= 70 else text[:67].rsplit(" ", 1)[0] + "…"


# ---------------------------------------------------------------------------
# The download: the same counted scores, in the file's old shape
# ---------------------------------------------------------------------------
def export_rows(data: dict) -> tuple[list[dict], list[dict], dict]:
    """(roster, papers, overall) for ``class_folder.gradebook_table``: approved and typed
    scores only, hidden columns left out, oldest column first."""
    roster = [{"student_id": s["student_id"], "class_number": s["class_number"], "display_name": s.get("display_name")}
              for s in data["students"]]
    papers = []
    columns = [c for c in data["columns"] if not c.get("hidden")]
    for column in columns:
        day = column.get("date")
        when = datetime.fromisoformat(day) if day else datetime(1970, 1, 1)
        for s in data["students"]:
            cell = s["cells"].get(column["key"]) or {}
            if cell.get("state") not in COUNTING:
                continue
            papers.append({"student_id": s["student_id"], "assignment_id": column["key"], "title": column["title"],
                           "created_at": when, "earned": cell.get("earned") or 0,
                           "possible": cell.get("possible") or column.get("possible") or 0})
    papers.sort(key=lambda p: p["created_at"], reverse=True)
    return roster, papers, {s["student_id"]: s["overall"] for s in data["students"]}


# ---------------------------------------------------------------------------
# The missing-work list: who is missing what, from the same cells the page shows
# ---------------------------------------------------------------------------
KIND_WORDS = {"test": "Test", "quiz": "Quiz", "classwork": "Classwork", "homework": "Homework",
              "exit_ticket": "Exit ticket or warm-up"}


def missing_why(cell: dict, column: dict) -> str:
    """Why a cell is missing, in the words the cell's popover uses."""
    if cell.get("auto"):
        return "Not turned in on Classroom" if column.get("classroom") else "Not in the scanned stack"
    if cell.get("set_aside"):
        return "Marked missing (the paper is set aside)"
    return "Marked missing"


def missing_rows(data: dict) -> list[dict]:
    """One row a student and missing piece of work, from ``build``'s own cells: the
    students in class-number order (a student who has left is not chased), their work
    oldest first, hidden columns and excused work left out, as the Missing card counts."""
    columns = {c["key"]: c for c in data["columns"]}
    students = sorted((s for s in data["students"] if s["missing"] and not s.get("former")),
                      key=lambda s: (s.get("class_number") is None or s["class_number"] < 0, s.get("class_number") or 0,
                                     s["name"].lower()))
    rows = []
    for s in students:
        work = sorted((columns[key] for key in s["missing"] if key in columns), key=lambda c: (c.get("date") or "", c["title"]))
        for column in work:
            day = column.get("date")
            number = s.get("class_number")
            rows.append({"student_id": s["student_id"],
                         "class_number": number if number is not None and number >= 0 else None,
                         "name": s["name"], "title": column["title"],
                         "date": date.fromisoformat(day) if day else None,
                         "kind": KIND_WORDS.get(column.get("category"), "Classwork"),
                         "why": missing_why(s["cells"][column["key"]], column)})
    return rows
