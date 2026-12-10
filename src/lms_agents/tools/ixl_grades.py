"""IXL skills in the gradebook (Phase 104). No model call.

The teacher's own IXL tab is read in their browser (the 🟧 Lulia IXL bookmark on IXL's Score Grid, or the Score
Grid's exported file), and names are matched to the class list there. What reaches the server is Lulia's own
student IDs with each skill's SmartScore, questions answered and seconds, and the class's way of grading IXL:

* a SmartScore goal (80 by default): reaching it earns the column's points;
* an optional questions goal: a student who answered that many questions earns the points too, because some
  students cannot reach the goal however hard they work (Brian, 2026-11-29);
* otherwise the better of the two shares: a SmartScore of 60 against a goal of 80 is 75%, 40 of 100 questions 40%.

A column read from IXL remembers its skill (IXL's permanent skill ID), so the same skill read again fills the same
column. A cell Lulia filled keeps what it was worked out from; a cell the teacher typed has no such note, and a
later reading leaves it alone.

Read again with ``keep_scores`` (Phase 192; Brian, 2026-12-09: students marked missing did the skill late), a reading
fills only the cells with no score: a Missing, whoever marked it, and an empty cell. Every score already in the column,
an excuse, and the column itself (its points, its dates) stay as they are, and a new score is worked out on the
column's own points.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Optional

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools import gradebook as gb

DEFAULT_RULE = {"goal": 80, "questions": None, "points": 10.0, "category": "classwork"}
MAX_POINTS = 1000


def clean_rule(raw: Optional[dict]) -> dict:
    """The class's way of grading IXL, with anything missing or out of range set to the default."""
    raw = raw if isinstance(raw, dict) else {}
    rule = dict(DEFAULT_RULE)
    try:
        goal = int(raw.get("goal") or DEFAULT_RULE["goal"])
        rule["goal"] = goal if 1 <= goal <= 100 else DEFAULT_RULE["goal"]
    except (TypeError, ValueError):
        pass
    try:
        need = raw.get("questions")
        need = int(need) if need not in (None, "", 0) else None
        rule["questions"] = need if need is None or 1 <= need <= 2000 else None
    except (TypeError, ValueError):
        pass
    try:
        points = float(raw.get("points") or DEFAULT_RULE["points"])
        rule["points"] = points if 0 < points <= MAX_POINTS else DEFAULT_RULE["points"]
    except (TypeError, ValueError):
        pass
    if raw.get("category") in gb.CATEGORIES:
        rule["category"] = raw["category"]
    return rule


def _tenths(value: float) -> float:
    """Half up to one decimal place, the way a teacher rounds (7.25 is 7.3, never 7.2)."""
    return math.floor(value * 10 + 0.5 + 1e-9) / 10


def grade(score: int, questions: Optional[int], rule: dict) -> tuple[float, str]:
    """(points earned, why) for one student's SmartScore and questions answered on one skill."""
    goal, need, points = rule["goal"], rule.get("questions"), float(rule["points"])
    by_score = min(max(score, 0) / goal, 1.0)
    by_work = min(max(questions or 0, 0) / need, 1.0) if need else 0.0
    earned = _tenths(points * max(by_score, by_work))
    if by_score >= 1:
        why = f"Reached a SmartScore of {goal}"
    elif need and by_work >= 1:
        why = f"Answered {questions} questions"
    elif need and by_work > by_score:
        why = f"{questions} of {need} questions"
    else:
        why = f"SmartScore {score} of {goal}"
    return earned, why


def rule_for(cur, class_id: str) -> dict:
    cur.execute("SELECT ixl_rule FROM gradebook_settings WHERE class_id = %s::uuid", (class_id,))
    row = cur.fetchone()
    value = (row.get("ixl_rule") if isinstance(row, dict) else row[0]) if row else None
    return clean_rule(value)


def columns_for(cur, class_id: str, teacher_id: str) -> list[dict]:
    """The class's columns that came from IXL, by skill, with each student's mark in it, so the page can show what a
    reading will change: ``marks`` is {student id: {status, points, typed}}, ``typed`` when the teacher made the mark."""
    cur.execute(
        """SELECT column_id::text, title, source, points_possible FROM gradebook_columns
           WHERE class_id = %s::uuid AND teacher_id = %s::uuid AND source->>'provider' = 'ixl'""",
        (class_id, teacher_id),
    )
    columns = cur.fetchall()
    marks: dict[str, dict] = {}
    if columns:
        cur.execute(
            """SELECT column_id::text, student_id::text, status, points, detail FROM gradebook_marks
               WHERE column_id = ANY(%s::uuid[])""",
            ([c["column_id"] for c in columns],),
        )
        for m in cur.fetchall():
            marks.setdefault(m["column_id"], {})[m["student_id"]] = {
                "status": m["status"], "points": None if m["points"] is None else float(m["points"]),
                "typed": m["detail"] is None}
    return [{"key": f"c:{r['column_id']}", "title": r["title"], "skill": (r["source"] or {}).get("skill"),
             "points": None if r["points_possible"] is None else float(r["points_possible"]),
             "marks": marks.get(r["column_id"], {})}
            for r in columns]


def fills(mark: Optional[dict], keep_scores: bool) -> bool:
    """Whether a reading writes this student's cell. A mark the teacher made (no IXL note) is theirs, except that a
    reading told to keep the scores fills a Missing whoever marked it; such a reading writes nothing over a score or an
    excuse. The page's ``ixlGrid.readingFills`` answers the same: change both or neither."""
    if mark is None:
        return True
    if keep_scores:
        return mark.get("status") == "missing"
    return mark.get("detail") is not None


PLAN_STATUSES = ("approved", "generating", "complete")
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri")


def planned_lines(cur, class_id: str, teacher_id: str, start: date, end: date) -> list[dict]:
    """The class's IXL practice lines from Next Week (Phase 82) on days between ``start`` and ``end``: the teacher's
    own words and skill code, with the day. Plans the Calendar shows count (the same statuses)."""
    from datetime import timedelta

    cur.execute(
        """SELECT week_start_date, plan_data FROM lesson_plans
           WHERE class_id = %s AND teacher_id = %s::uuid AND status = ANY(%s)
             AND week_start_date IS NOT NULL AND week_start_date BETWEEN %s AND %s""",
        (class_id, teacher_id, list(PLAN_STATUSES), start - timedelta(days=6), end),
    )
    out = []
    for row in cur.fetchall():
        week, plan = row["week_start_date"], row["plan_data"] or {}
        for line in plan.get("practice") or []:
            if not isinstance(line, dict) or line.get("site") != "ixl" or line.get("day") not in WEEKDAYS:
                continue
            day = week + timedelta(days=WEEKDAYS.index(line["day"]))
            if start <= day <= end:
                out.append({"what": str(line.get("what") or "")[:120], "ref": (str(line.get("ref") or "")[:40] or None),
                            "date": day.isoformat()})
    return out


def _codes(values) -> list[str]:
    out = []
    for v in values or []:
        code = v if isinstance(v, str) else (v or {}).get("code") if isinstance(v, dict) else None
        if code and isinstance(code, str) and code not in out:
            out.append(code)
    return out


def unit_for(cur, class_id: str, teacher_id: str, start: Optional[date], end: Optional[date]) -> Optional[dict]:
    """The standards the class was on in these dates, for Add from IXL's This unit: the standards Next Week was set to
    cover in those weeks, else the units the class's pacing dates in them, else the class's current unit. None when
    the class has no curriculum and no planned weeks."""
    from datetime import timedelta

    from src.lms_agents.tools.class_intelligence import _extract_standard_codes, get_current_curriculum_context

    if start and end:
        cur.execute(
            """SELECT plan_data FROM lesson_plans
               WHERE class_id = %s AND teacher_id = %s::uuid AND status = ANY(%s)
                 AND week_start_date IS NOT NULL AND week_start_date BETWEEN %s AND %s
               ORDER BY week_start_date""",
            (class_id, teacher_id, list(PLAN_STATUSES), start - timedelta(days=6), end),
        )
        names, codes = [], []
        for row in cur.fetchall():
            focus = (row["plan_data"] or {}).get("focus") or {}
            codes += [c for c in _codes(focus.get("standards")) if c not in codes]
            if focus.get("unit_name") and focus["unit_name"] not in names:
                names.append(focus["unit_name"])
        if codes:
            return {"source": "next_week", "names": names, "codes": codes}
        cur.execute(
            """SELECT unit_name, standards_scheduled FROM curriculum_calendar
               WHERE class_id = %s AND week_start_date IS NOT NULL AND week_start_date BETWEEN %s AND %s
               ORDER BY week_start_date""",
            (class_id, start - timedelta(days=6), end),
        )
        for row in cur.fetchall():
            codes += [c for c in _extract_standard_codes(row["standards_scheduled"]) if c and c not in codes]
            if row["unit_name"] and row["unit_name"] not in names:
                names.append(row["unit_name"])
        if codes:
            return {"source": "pacing", "names": names, "codes": codes}
    context = get_current_curriculum_context(class_id)
    if context:
        codes = list(dict.fromkeys((context.get("standards_already_covered_in_unit") or []) + (context.get("standards_to_teach") or [])))
        if codes:
            return {"source": "current", "names": [context.get("current_unit") or "Current unit"], "codes": codes}
    return None


def column_title(skill: dict) -> str:
    title = " ".join(f"IXL {skill.get('code') or ''} {skill.get('name') or ''}".split())
    return title[:120]


def apply(conn, teacher_id: str, class_id: str, rule: dict, skills: list[dict], cells: list[dict],
          students: list[str], start: Optional[date], end: Optional[date], keep_scores: bool = False) -> dict:
    """Fill one column for each skill, in one transaction. ``students`` are the class's students found on the
    IXL page: one with no cell for a skill did not practise it in those dates and is marked missing. With
    ``keep_scores`` a column already there keeps every score and its own points and dates: only its Missing and empty
    cells are filled. Returns what happened to each column."""
    rule = clean_rule(rule)
    by_cell = {(str(c["student_id"]), c["skill"]): c for c in cells}
    for_skill = {s["skill"]: {str(x) for x in s.get("students") or []} for s in skills}
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT student_id::text FROM students WHERE class_id = %s::uuid", (class_id,))
        in_class = {r["student_id"] for r in cur.fetchall()}
        strangers = ({str(c["student_id"]) for c in cells} | {str(s) for s in students}
                     | {sid for chosen in for_skill.values() for sid in chosen}) - in_class
        if strangers:
            raise ValueError("A student in this reading is not in this class.")
        known = {str(s) for s in students} | {str(c["student_id"]) for c in cells}
        cur.execute(
            """INSERT INTO gradebook_settings (class_id, teacher_id, ixl_rule) VALUES (%s::uuid, %s::uuid, %s)
               ON CONFLICT (class_id) DO UPDATE SET ixl_rule = EXCLUDED.ixl_rule, updated_at = NOW()""",
            (class_id, teacher_id, Json(rule)),
        )
        read_on = (end or date.today()).isoformat()
        out = []
        for skill in skills:
            source = {"provider": "ixl", "skill": skill["skill"], "code": skill.get("code") or "",
                      "name": skill.get("name") or "", "grade": skill.get("grade"),
                      "start": start.isoformat() if start else None, "end": end.isoformat() if end else None}
            cur.execute(
                """SELECT column_id::text, points_possible FROM gradebook_columns
                   WHERE class_id = %s::uuid AND teacher_id = %s::uuid
                     AND source->>'provider' = 'ixl' AND source->>'skill' = %s""",
                (class_id, teacher_id, skill["skill"]),
            )
            row = cur.fetchone()
            here = rule
            keeping = bool(row) and keep_scores
            if keeping:
                # The scores already there are out of the column's points, and so is a new one.
                column_id = row["column_id"]
                if row["points_possible"] is not None and float(row["points_possible"]) > 0:
                    here = {**rule, "points": float(row["points_possible"])}
                cur.execute("UPDATE gradebook_columns SET hidden = false WHERE column_id = %s::uuid", (column_id,))
                made = False
            elif row:
                column_id = row["column_id"]
                cur.execute("UPDATE gradebook_columns SET source = %s, points_possible = %s, hidden = false "
                            "WHERE column_id = %s::uuid", (Json(source), rule["points"], column_id))
                made = False
            else:
                cur.execute(
                    """INSERT INTO gradebook_columns (teacher_id, class_id, title, category, points_possible, due_date, source)
                       VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s) RETURNING column_id::text""",
                    (teacher_id, class_id, column_title(skill), rule["category"], rule["points"], end or date.today(),
                     Json(source)),
                )
                column_id = cur.fetchone()["column_id"]
                made = True
            cur.execute("SELECT student_id::text, status, detail FROM gradebook_marks WHERE column_id = %s::uuid",
                        (column_id,))
            existing = {r["student_id"]: r for r in cur.fetchall()}
            filled = missing = kept = left = 0
            # A skill suggested in IXL is for the students it was suggested to: only they can be missing on it.
            # Anyone who practised it is scored either way.
            pool = (for_skill.get(skill["skill"]) or known) | {sid for (sid, k) in by_cell if k == skill["skill"]}
            for sid in sorted(pool):
                mark = existing.get(sid)
                cell = by_cell.get((sid, skill["skill"]))
                if not fills(mark, keeping):
                    if mark["detail"] is None:
                        kept += 1                  # the teacher made this one: theirs to change
                    else:
                        left += 1                  # a score an earlier reading filled, kept as the teacher asked
                    continue
                if cell is None and mark is not None and mark["status"] == "missing" and keeping:
                    missing += 1                   # still no practice: the Missing stays as it was
                    continue
                if cell is None:
                    status, points = "missing", None
                    detail = {"source": "ixl", "questions": 0, "read": read_on}
                    missing += 1
                else:
                    points, why = grade(int(cell["score"]), cell.get("questions"), here)
                    status = "score"
                    detail = {"source": "ixl", "smart_score": int(cell["score"]), "questions": cell.get("questions"),
                              "seconds": cell.get("seconds"), "why": why, "read": read_on}
                    filled += 1
                cur.execute(
                    """INSERT INTO gradebook_marks (teacher_id, column_id, student_id, status, points, detail)
                       VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s)
                       ON CONFLICT (column_id, student_id) DO UPDATE SET status = EXCLUDED.status, points = EXCLUDED.points,
                         detail = EXCLUDED.detail, updated_at = NOW()""",
                    (teacher_id, column_id, sid, status, points, Json(detail)),
                )
            # A mark this skill's earlier reading made for a student found in IXL that it is not for now (a star that
            # moved to the other section) goes; a score the teacher typed stays, and a reading that keeps the scores
            # takes nothing out.
            stale = [] if keeping else sorted(
                sid for sid in known - pool if sid in existing and existing[sid]["detail"] is not None)
            if stale:
                cur.execute("DELETE FROM gradebook_marks WHERE column_id = %s::uuid AND student_id = ANY(%s::uuid[])",
                            (column_id, stale))
            out.append({"key": f"c:{column_id}", "skill": skill["skill"], "title": column_title(skill), "new": made,
                        "filled": filled, "missing": missing, "kept": kept, "left": left, "kept_scores": keeping})
        conn.commit()
        return {"rule": rule, "columns": out}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
