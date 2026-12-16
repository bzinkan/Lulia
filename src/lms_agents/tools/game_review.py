"""Class-only review sources and replacements. No model calls, student responses or grade writes."""
from __future__ import annotations

import json

from src.lms_agents.tools import class_games as cg, gradebook


def _missed(cur, teacher_id: str, class_id: str, sheets: list[dict], rows: dict) -> list[dict]:
    # An approved paper belongs to the class it was printed for, even if its sheet was filed elsewhere.
    ids = [sheet["assignment_id"] for sheet in sheets if not sheet.get("upcoming")]
    if not ids:
        return []
    # Mirror How the class did. Take the newest approved attempt before looking for misses.
    cur.execute(
        """SELECT DISTINCT ON (s.assignment_id, s.student_id) s.submission_id::text AS id
             FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
            WHERE a.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
              AND s.assignment_id = ANY(%s::uuid[]) AND s.approved_at IS NOT NULL AND s.student_id IS NOT NULL
            ORDER BY s.assignment_id, s.student_id, s.created_at DESC NULLS LAST, s.submission_id""",
        (teacher_id, class_id, ids),
    )
    papers = [r["id"] for r in cur.fetchall()]
    if len(papers) < 2:
        return []
    marks = gradebook.marks_on_papers(cur, papers)
    kept = [p for p in papers if not marks.get(p, {}).get("status")]
    cur.execute(
        """SELECT s.assignment_id::text AS sheet, g.question_number
             FROM submissions s JOIN grades g ON g.submission_id = s.submission_id
            WHERE s.submission_id = ANY(%s::uuid[])
              AND g.points_possible > 0 AND g.points_earned < g.points_possible
            GROUP BY s.assignment_id, g.question_number
           HAVING COUNT(DISTINCT s.student_id) >= 2""",
        (kept,),
    )
    missed = {(r["sheet"], str(r["question_number"])) for r in cur.fetchall()}
    return cg.usable([q for aid in ids if aid in rows for q in cg.sheet_questions(rows[aid])
                      if (aid, q["id"].rsplit("-", 1)[-1]) in missed], "board")


def missed_summary(cur, teacher_id: str, class_id: str, sheets: list[dict], rows: dict) -> dict:
    questions = _missed(cur, teacher_id, class_id, sheets, rows)
    return {"count": len(questions), "squares": len(cg.usable(questions, "bingo"))}


def missed_from(cur, teacher_id: str, class_id: str) -> list[dict]:
    sheets, _ = cg.class_sheets(cur, teacher_id, class_id)
    rows = cg._sheet_rows(cur, teacher_id, [s["assignment_id"] for s in sheets if not s["upcoming"]])
    return _missed(cur, teacher_id, class_id, sheets, rows)


def reuse_from(cur, teacher_id: str, class_id: str, game_id: str) -> tuple[list[dict], str]:
    try:
        row = cg.load(cur, teacher_id, game_id) if game_id else None
    except LookupError:
        row = None
    if not row or row["class_id"] != class_id or row["status"] != "ready":
        raise cg.GameProblem("Choose a saved game from this class.")
    # Only reviewed questions travel. Never transfer teams, progress, reserves or a removed question.
    return cg.view(row, full=True)["questions"], row["title"]


def spares(pool: list[dict], questions: list[dict]) -> list[dict]:
    """Keep a bounded set of unused, already eligible questions for one-at-a-time swaps."""
    used = {q["id"] for q in questions}
    return cg.with_points([q for q in pool if q["id"] not in used][:cg.MOST_LAPTOP])


def swap(cur, row: dict, question_id: str) -> dict:
    """The caller holds the game's row lock. Keep the tile's value and all unrelated scores."""
    game = cg.view(row, full=True)
    if game["status"] != "ready":
        raise cg.GameProblem("This game is not ready yet.")
    questions = game["questions"]
    index = next((i for i, q in enumerate(questions) if q["id"] == question_id), None)
    if index is None:
        raise LookupError("Question not found")
    if game["game"] == "clock" and game["started"]:
        raise cg.GameProblem("Start a new round to change these questions.")
    if any(mark.get("q") == question_id for mark in (game.get("state") or {}).get("log", [])):
        raise cg.GameProblem("That question has already been played.")
    source = cg._json(row.get("source"), {})
    available = source.get("spares") or []
    if not available:
        raise cg.GameProblem("There are no more questions to swap in from this selection.")
    questions[index] = {**available.pop(0), "points": questions[index]["points"]}
    cur.execute(
        f"""UPDATE class_games SET questions = %s::jsonb, source = %s::jsonb, updated_at = NOW()
             WHERE game_id = %s::uuid AND teacher_id = %s::uuid AND class_id = %s::uuid
             RETURNING {cg.COLUMNS}""",
        (json.dumps(questions), json.dumps(source), row["game_id"], row["teacher_id"], row["class_id"]),
    )
    return dict(cur.fetchone())
