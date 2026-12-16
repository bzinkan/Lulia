"""Reuse a teacher's point mark across the same written answer in one class."""

from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import re

from psycopg2.extras import Json

from src.lms_agents.tools import answer_rules, grade_review, slide_answers
from src.lms_agents.tools.answer_matcher import _same
from src.lms_agents.tools.quiz_key import scoring_rules, teacher_scored

SCAN, TYPED = grade_review.PAPER_METHODS
WAITING = ("graded", "needs_review")
REASON = "You gave this answer the same mark on a group of papers."
STALE = "These papers changed while you were reviewing. Check the updated answers and try again."
MARK_FIELDS = ("points_earned", "decided_by", "needs_review", "teacher_override", "reason", "feedback")
NOTATION = re.compile(r"[=\\^_{}|<>±×÷∑√+*/]|[\w)]!(?:\s|$)|\b(?:[A-Z][a-z]?\d*){2,}\b")
UNCERTAIN_SLIDES = (
    slide_answers.PICTURE_ONLY, slide_answers.OUTSIDE, slide_answers.MORE_TYPING, slide_answers.NO_SLIDE,
    slide_answers.TWO_SLIDES, slide_answers.PROMPT_LEFT, slide_answers.FRACTION_PARTIAL,
    slide_answers.TWO_FINAL_ANSWERS,
)


class Changed(ValueError):
    """The teacher's preview no longer describes the waiting answers."""


def needs_mark(row):
    return not row["teacher_override"] and (row["needs_review"] or row["decided_by"] == "none")


def _written(text, symbolic=False):
    if symbolic or NOTATION.search(text):
        return ("notation", answer_rules._math_spelling(text))
    return ("words", _same(text))


def _work(row):
    work = (row["ocr_responses"] or {}).get("work") or {}
    return (work.get(str(row["question_number"])) or []) if row["submission_method"] == TYPED else []


def _reading(row, item):
    """Return the matching key, or the reason to visit the paper."""
    if item is None or item.get("analytic_rubric") or teacher_scored(item.get("question") or {}):
        return None, "Score this question on the paper."
    if row["submission_method"] not in (SCAN, TYPED) or not row["points_possible"] or row["points_possible"] < 0:
        return None, "Check this answer on the paper."
    text = (row["student_response"] or "").strip()
    confidence = row["read_confidence"]
    if confidence is not None and float(confidence) < answer_rules.READ_SURE:
        return None, "Check what Lulia read on the paper."
    work = _work(row)
    rules = scoring_rules(item.get("question") or {})
    symbolic = bool(item.get("symbolic_answer") or rules["case_sensitive"] or rules["punctuation_sensitive"])
    if row["submission_method"] == TYPED:
        notes = (row["ocr_responses"] or {}).get("notes") or {}
        if any(note in entry for entry in notes.get(str(row["question_number"])) or [] for note in UNCERTAIN_SLIDES):
            return None, "Check the student's slide."
        # Older submissions stored these reader notes in the mark's reason.
        if any(note in (row["reason"] or "") for note in UNCERTAIN_SLIDES):
            return None, "Check the student's slide."
        if not text and any(work):
            return None, "Check the work on the student's slide."
    if not text or (row["submission_method"] == SCAN and answer_rules._norm(text) in answer_rules._BLANK_WORDS):
        if row["submission_method"] == SCAN:
            return None, "Check the blank reading on the paper."
        answer = ("blank", "")
    else:
        answer = _written(text, symbolic)
        if not answer[1]:
            return None, "Check this answer on the paper."
    return (row["points_possible"], answer, tuple(_written(line, symbolic) for line in work)), None


def _assignment(cur, teacher_id, assignment_id, class_id, *, lock=False):
    cur.execute(
        """SELECT a.title, a.questions, a.answer_key, a.content_json, a.key_corrections
             FROM assignments a JOIN classes c ON c.teacher_id = a.teacher_id
            WHERE a.teacher_id = %s::uuid AND a.assignment_id = %s::uuid AND c.class_id = %s::uuid"""
        + (" FOR NO KEY UPDATE OF a" if lock else ""),
        (teacher_id, assignment_id, class_id),
    )
    row = cur.fetchone()
    if row is None:
        raise LookupError("Sheet or class not found.")
    return row


def _papers(cur, assignment_id, class_id):
    cur.execute(
        """SELECT s.submission_id::text, s.student_id::text, s.status, s.submission_method, s.ocr_responses,
                  CASE WHEN s.student_id IS NULL THEN 'No name yet'
                       ELSE COALESCE(NULLIF(st.display_name, ''), NULLIF(s.student_name, ''), 'Student') END AS name
             FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
             LEFT JOIN students st ON st.student_id = s.student_id AND st.class_id = %s::uuid
            WHERE s.assignment_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
              AND s.approved_at IS NULL AND s.status = ANY(%s)
            ORDER BY (s.status = 'graded'), st.class_number NULLS LAST, s.created_at, s.submission_id""",
        (class_id, assignment_id, class_id, list(WAITING)),
    )
    return {row["submission_id"]: dict(row) for row in cur.fetchall()}


def _grades(cur, papers, *, question=None, lock=False):
    if not papers:
        return []
    cur.execute(
        """SELECT grade_id::text, submission_id::text, mark_revision::text, question_number, student_response,
                  points_possible, points_earned, teacher_override, decided_by, needs_review, reason, feedback,
                  read_confidence
             FROM grades WHERE submission_id = ANY(%s::uuid[])"""
        + (" AND question_number = %s" if question is not None else "")
        + " ORDER BY grade_id"
        + (" FOR UPDATE" if lock else ""),
        (list(papers), question) if question is not None else (list(papers),),
    )
    order = {submission_id: index for index, submission_id in enumerate(papers)}
    rows = [{**papers[row["submission_id"]], **row} for row in cur.fetchall()]
    return sorted(rows, key=lambda row: order[row["submission_id"]])


def _person(row):
    return {"submission_id": row["submission_id"], "name": row["name"]}


def _preview(anchor, targets, mode, items):
    state = [(row["grade_id"], row["mark_revision"]) for row in sorted(targets, key=lambda row: row["grade_id"])]
    key = items[anchor["question_number"]]["correct_answer"]
    payload = [mode, anchor["grade_id"], anchor["mark_revision"], key, state]
    return sha256(json.dumps(payload, default=str).encode()).hexdigest()


def _same_on_paper(anchor, rows, item):
    key, issue = _reading(anchor, item)
    if issue:
        return [], 0, 0
    targets, kept, unsure = [], 0, 0
    for row in rows:
        if row["grade_id"] == anchor["grade_id"]:
            continue
        candidate, excluded = _reading(row, item)
        if excluded:
            if row["points_possible"] == anchor["points_possible"] and _written(
                (row["student_response"] or "").strip(), bool(item.get("symbolic_answer"))
            ) == key[1]:
                unsure += 1
        elif candidate == key:
            if row["teacher_override"]:
                kept += 1
            elif needs_mark(row) or row["points_earned"] != anchor["points_earned"]:
                targets.append(row)
    return targets, kept, unsure


def _items(assignment):
    return {item["question_number"]: item for item in grade_review.grading_key(assignment)}


def _spreads(cur, teacher_id, assignment_id, class_id, grades):
    cur.execute(
        """SELECT anchor_grade_id::text, mode, changes, result FROM grade_spreads
            WHERE teacher_id = %s::uuid AND assignment_id = %s::uuid AND class_id = %s::uuid AND undo_result IS NULL
            ORDER BY created_at, spread_id""",
        (teacher_id, assignment_id, class_id),
    )
    revisions = {g["grade_id"]: g for g in grades}
    for spread in cur.fetchall():
        rows = [revisions[change["grade_id"]] for change in spread["changes"]
                if change["grade_id"] in revisions and revisions[change["grade_id"]]["mark_revision"] == change["applied"]]
        if rows:
            yield spread, rows


def paper_matches(cur, teacher_id, assignment_id, class_id, submission_id, items):
    if not class_id:
        return {}
    try:
        _assignment(cur, teacher_id, assignment_id, class_id)
    except LookupError:
        return {}
    grades = _grades(cur, _papers(cur, assignment_id, class_id))
    by_question = defaultdict(list)
    for row in grades:
        by_question[row["question_number"]].append(row)
    live = {spread["anchor_grade_id"]: {**spread["result"], "papers": [_person(row) for row in rows]}
            for spread, rows in _spreads(cur, teacher_id, assignment_id, class_id, grades) if spread["mode"] == "paper"}
    matches = {}
    for row in grades:
        if row["submission_id"] != submission_id:
            continue
        n = row["question_number"]
        targets, kept, unsure = _same_on_paper(row, by_question[n], items.get(n))
        spread = live.get(row["grade_id"])
        if targets or spread:
            matches[row["grade_id"]] = {
                "papers": [_person(target) for target in targets], "kept_yours": kept, "unsure": unsure,
                "preview": _preview(row, targets, "paper", items) if targets and row["teacher_override"] else None,
                "spread": spread,
            }
    return matches


def _groups(rows, item):
    grouped = defaultdict(list)
    on_paper = []
    for row in rows:
        if row["teacher_override"]:
            continue
        key, issue = _reading(row, item)
        if issue:
            if needs_mark(row):
                on_paper.append({**_person(row), "why": issue})
        else:
            # Settled answers have their own groups, split by draft points.
            pending = bool(needs_mark(row))
            grouped[(key, pending, None if pending else row["points_earned"])].append(row)
    return grouped, on_paper


def _group_view(rows, items, *, spread=None):
    anchor = rows[0]
    draft = {row["points_earned"] for row in rows}
    return {
        "anchor": anchor["grade_id"], "wrote": anchor["student_response"], "work": _work(anchor),
        "possible": anchor["points_possible"], "draft": draft.pop() if len(draft) == 1 else None,
        "why": anchor["reason"], "papers": [_person(row) for row in rows],
        "preview": _preview(anchor, rows, "group", items) if spread is None else None, "spread": spread,
    }


def questions(cur, teacher_id, assignment_id, class_id):
    assignment = _assignment(cur, teacher_id, assignment_id, class_id)
    items = _items(assignment)
    papers = _papers(cur, assignment_id, class_id)
    grades = _grades(cur, papers)
    by_question = defaultdict(list)
    done = defaultdict(list)
    for row in grades:
        by_question[row["question_number"]].append(row)
    for spread, rows in _spreads(cur, teacher_id, assignment_id, class_id, grades):
        if spread["mode"] == "group":
            done[rows[0]["question_number"]].append(_group_view(rows, items, spread=spread["result"]))

    questions = []
    marks_left = marks_given = answers = 0
    for n, item in sorted(items.items()):
        grouped, on_paper = _groups(by_question[n], item)
        pending = [_group_view(rows, items) for (_, needs, _), rows in grouped.items() if needs]
        settled = [_group_view(rows, items) for (_, needs, _), rows in grouped.items() if not needs]
        if pending or settled or on_paper or done[n]:
            questions.append({
                "n": n, "text": item["question"].get("question_text"), "key": item["correct_answer"],
                "groups": pending + done[n], "settled": settled, "on_paper": on_paper, "marks_left": len(pending),
            })
        marks_left += len(pending)
        marks_given += len(done[n])
        answers += sum(len(group["papers"]) for group in pending + done[n])
    ready = grade_review.batch_ready_ids(cur, list(papers))
    ready_set = set(ready)
    remaining = [{**_person(paper), "why": "Finish reviewing this paper."}
                 for sid, paper in papers.items() if sid not in ready_set]
    return {"title": assignment["title"], "waiting": len(papers), "first_id": next(iter(papers), None),
            "marks_left": marks_left, "marks_given": marks_given, "answers": answers,
            "questions": questions, "ready": ready, "on_paper": remaining}


def _scope(cur, teacher_id, grade_id):
    cur.execute(
        """SELECT s.assignment_id::text, COALESCE(s.class_id, a.class_id)::text AS class_id, g.question_number
             FROM grades g JOIN submissions s ON s.submission_id = g.submission_id
             JOIN assignments a ON a.assignment_id = s.assignment_id
            WHERE a.teacher_id = %s::uuid AND g.grade_id = %s::uuid""",
        (teacher_id, grade_id),
    )
    row = cur.fetchone()
    if not row or not row["class_id"]:
        raise LookupError("Mark or class not found.")
    return row["assignment_id"], row["class_id"], row["question_number"]


def _result_on_retry(cur, teacher_id, spread_id, grade_id, mode, points, preview):
    cur.execute(
        """SELECT anchor_grade_id::text, mode, points, preview, result, undo_result FROM grade_spreads
            WHERE teacher_id = %s::uuid AND spread_id = %s::uuid""",
        (teacher_id, spread_id),
    )
    stored = cur.fetchone()
    if stored is None:
        return None
    if (stored["anchor_grade_id"], stored["mode"], stored["points"], stored["preview"]) != (
        grade_id, mode, points, preview
    ) or stored["undo_result"] is not None:
        raise Changed(STALE)
    return stored["result"]


def give(cur, teacher_id, grade_id, *, spread_id, mode, points: Decimal, preview):
    assignment_id, class_id, n = _scope(cur, teacher_id, grade_id)
    items = _items(_assignment(cur, teacher_id, assignment_id, class_id, lock=True))
    retried = _result_on_retry(cur, teacher_id, spread_id, grade_id, mode, points, preview)
    if retried is not None:
        return retried
    locked = grade_review.lock_submissions(cur, assignment_id=assignment_id, class_id=class_id)
    papers = {sid: row for sid, row in _papers(cur, assignment_id, class_id).items() if sid in locked}
    grades = _grades(cur, papers, question=n, lock=True)
    anchor = next((row for row in grades if row["grade_id"] == grade_id), None)
    if anchor is None:
        raise Changed(STALE)
    item = items.get(n)
    _, issue = _reading(anchor, item)
    if issue:
        raise ValueError(issue)
    if not points.is_finite() or not 0 <= points <= anchor["points_possible"]:
        raise ValueError(f"The mark must be between 0 and {anchor['points_possible']:g}.")
    kept = unsure = 0
    if mode == "paper":
        if not anchor["teacher_override"] or points != anchor["points_earned"]:
            raise Changed(STALE)
        targets, kept, unsure = _same_on_paper(anchor, grades, item)
    else:
        groups, _ = _groups(grades, item)
        targets = next((group for group in groups.values() if group[0]["grade_id"] == grade_id), [])
    if not targets or preview != _preview(anchor, targets, mode, items):
        raise Changed(STALE)

    changes, ready_now = [], 0
    for row in targets:
        cur.execute(
            """UPDATE grades SET points_earned = %s, decided_by = 'teacher', needs_review = false,
                                 teacher_override = true, reason = %s, feedback = %s
                WHERE grade_id = %s::uuid RETURNING mark_revision::text""",
            (points, REASON, REASON, row["grade_id"]),
        )
        before = {field: row[field] for field in MARK_FIELDS}
        if before["points_earned"] is not None:
            before["points_earned"] = str(before["points_earned"])
        changes.append({"grade_id": row["grade_id"], "before": before, "applied": cur.fetchone()["mark_revision"],
                        "question": n, "key": item["correct_answer"]})
    for sid, status in {row["submission_id"]: row["status"] for row in targets}.items():
        ready_now += grade_review.settle_status(cur, sid) == "graded" and status != "graded"
    result = {"spread_id": spread_id, "changed": len(changes), "points": float(points), "ready_now": ready_now,
              "kept_yours": kept, "unsure": unsure}
    cur.execute(
        """INSERT INTO grade_spreads (spread_id, teacher_id, assignment_id, class_id, anchor_grade_id, mode,
                                      preview, points, changes, result)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (spread_id, teacher_id, assignment_id, class_id, grade_id, mode, preview, points, Json(changes), Json(result)),
    )
    return result


def undo(cur, teacher_id, spread_id):
    cur.execute(
        "SELECT assignment_id::text, class_id::text FROM grade_spreads WHERE spread_id = %s AND teacher_id = %s",
        (spread_id, teacher_id),
    )
    scope = cur.fetchone()
    if scope is None:
        raise LookupError("Mark not found.")
    assignment_id, class_id = scope["assignment_id"], scope["class_id"]
    items = _items(_assignment(cur, teacher_id, assignment_id, class_id, lock=True))
    cur.execute("SELECT changes, undo_result FROM grade_spreads WHERE spread_id = %s FOR UPDATE", (spread_id,))
    spread = cur.fetchone()
    if spread is None:
        raise LookupError("Mark not found.")
    if spread["undo_result"] is not None:
        return spread["undo_result"]

    locked = grade_review.lock_submissions(cur, assignment_id=assignment_id, class_id=class_id)
    papers = set(_papers(cur, assignment_id, class_id)).intersection(locked)
    restored, submissions = 0, set()
    for change in spread["changes"]:
        if items.get(change["question"], {}).get("correct_answer") != change["key"]:
            continue
        before = change["before"]
        cur.execute(
            """UPDATE grades SET points_earned = %s, decided_by = %s, needs_review = %s,
                                 teacher_override = %s, reason = %s, feedback = %s
                WHERE grade_id = %s AND mark_revision = %s AND submission_id = ANY(%s::uuid[])
                RETURNING submission_id::text""",
            (*[before[field] for field in MARK_FIELDS], change["grade_id"], change["applied"], list(papers)),
        )
        row = cur.fetchone()
        if row:
            restored += 1
            submissions.add(row["submission_id"])
    for sid in sorted(submissions):
        grade_review.settle_status(cur, sid)
    result = {"restored": restored, "skipped": len(spread["changes"]) - restored}
    cur.execute("UPDATE grade_spreads SET undo_result = %s WHERE spread_id = %s", (Json(result), spread_id))
    return result
