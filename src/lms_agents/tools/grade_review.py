"""A grade is a draft until the teacher approves it (Phase 55).

Lulia reads and marks a paper; nothing counts until the teacher says so. Approving
writes the paper's mastery in the caller's transaction, so a paper and its mastery
cannot disagree. Every function works on the caller's cursor and commits nothing.

A paper is ``needs_you`` (flagged, or something only the teacher can settle),
``ready`` (clean, waiting for approval) or ``approved``.
"""
from __future__ import annotations

from typing import Optional
from uuid import uuid4

from psycopg2.extras import Json

from src.lms_agents.tools.answer_rules import grading_key, has_key, rubric_applies, score_answer, tidy

# A student's own copy of a sheet, scanned or turned in on Google Classroom: one of them counts.
PAPER_METHODS = ("scan_batch", "classroom_slides")
CREDIT_LINE = 0.7               # a question counts as correct for mastery at this share of its points


class NotReady(ValueError):
    """The paper cannot be approved yet. ``reasons`` says what is left."""

    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


def review_state(status: Optional[str], approved_at) -> str:
    if approved_at:
        return "approved"
    return "ready" if status == "graded" else "needs_you"


# ---------------------------------------------------------------------------
# Mastery
# ---------------------------------------------------------------------------
def mastery_rows(grades: list[dict], questions: list[dict]) -> list[tuple[str, int, int, float]]:
    """``(standard, total, correct, percent)`` per standard on this paper."""
    standard_of = {q.get("question_number"): q.get("standard_code") for q in questions}
    by_standard: dict[str, list[int]] = {}
    for grade in grades:
        standard = standard_of.get(grade["question_number"])
        if not standard:
            continue
        tally = by_standard.setdefault(standard, [0, 0])
        tally[0] += 1
        if float(grade.get("points_earned") or 0) >= float(grade.get("points_possible") or 1) * CREDIT_LINE:
            tally[1] += 1
    return [(s, t, c, round(c / max(t, 1) * 100, 1)) for s, (t, c) in by_standard.items()]


def _assignment(cur, assignment_id: str) -> dict:
    cur.execute("SELECT teacher_id, questions, answer_key, content_json, key_corrections "
                "FROM assignments WHERE assignment_id = %s::uuid", (assignment_id,))
    row = cur.fetchone()
    return _as_dict(cur, row) or {}


def _as_dict(cur, row) -> Optional[dict]:
    if row is None or isinstance(row, dict):
        return row
    return {column.name: value for column, value in zip(cur.description, row)}


def _grades(cur, submission_id: str) -> list[dict]:
    cur.execute("SELECT grade_id::text, question_number, student_response, points_earned, points_possible, "
                "read_confidence, decided_by, teacher_override, needs_review, correct_answer "
                "FROM grades WHERE submission_id = %s::uuid ORDER BY question_number", (submission_id,))
    return [_as_dict(cur, row) for row in cur.fetchall()]


def write_mastery(cur, paper: dict) -> int:
    """Replace this paper's mastery rows with what its grades say now."""
    cur.execute("DELETE FROM student_mastery WHERE submission_id = %s::uuid", (paper["submission_id"],))
    if not paper.get("student_id"):
        return 0
    items = grading_key(_assignment(cur, paper["assignment_id"]))
    questions = [{**item["question"], "question_number": item["question_number"]} for item in items]
    rows = mastery_rows(_grades(cur, paper["submission_id"]), questions)
    for standard, total, correct, percent in rows:
        cur.execute(
            """INSERT INTO student_mastery
               (mastery_id, student_id, standard_id, total_questions, correct_questions,
                mastery_percentage, trend, submission_id)
               VALUES (%s, %s::uuid, %s, %s, %s, %s, 'stable', %s::uuid)""",
            (str(uuid4()), paper["student_id"], standard, total, correct, percent, paper["submission_id"]),
        )
    return len(rows)


# ---------------------------------------------------------------------------
# Approving
# ---------------------------------------------------------------------------
def _paper(cur, submission_id: str) -> dict:
    cur.execute(
        "SELECT submission_id::text, assignment_id::text, student_id::text, status, approved_at, submission_method "
        "FROM submissions WHERE submission_id = %s::uuid FOR UPDATE",
        (submission_id,),
    )
    row = _as_dict(cur, cur.fetchone())
    if not row:
        raise LookupError("Submission not found")
    return row


def open_questions(cur, submission_id: str) -> list[int]:
    """The questions of a paper that nothing could mark and the teacher has not marked yet."""
    cur.execute("SELECT question_number FROM grades WHERE submission_id = %s::uuid "
                "AND decided_by = 'none' AND NOT teacher_override ORDER BY question_number", (submission_id,))
    return [(_as_dict(cur, row) or {}).get("question_number") for row in cur.fetchall()]


def numbers_words(numbers: list[int]) -> str:
    """"Question 4", "Questions 4 and 7", "Questions 2, 4 and 7"."""
    if len(numbers) == 1:
        return f"Question {numbers[0]}"
    return f"Questions {', '.join(str(n) for n in numbers[:-1])} and {numbers[-1]}"


def blockers(cur, paper: dict) -> list[str]:
    """What must be settled before this paper can count."""
    reasons: list[str] = []
    if not paper.get("student_id"):
        reasons.append("Say whose paper this is.")
    still = open_questions(cur, paper["submission_id"])
    if still:
        reasons.append(f"{numbers_words(still)} still need{'s' if len(still) == 1 else ''} your mark.")
    if paper.get("student_id") and paper.get("submission_method") in PAPER_METHODS:
        cur.execute(
            "SELECT 1 FROM submissions WHERE assignment_id = %s::uuid AND student_id = %s::uuid "
            "AND submission_method = ANY(%s) AND approved_at IS NOT NULL AND submission_id <> %s::uuid LIMIT 1",
            (paper["assignment_id"], paper["student_id"], list(PAPER_METHODS), paper["submission_id"]),
        )
        if cur.fetchone():
            reasons.append("This student already has an approved paper for this sheet. Reopen that one first.")
    return reasons


def approve(cur, submission_id: str, teacher_id: str, *, ready_only: bool = False) -> dict:
    """Make a paper count. Raises ``NotReady`` with what is left to settle."""
    paper = _paper(cur, submission_id)
    if paper.get("approved_at"):
        return {"submission_id": submission_id, "review_state": "approved", "already": True}
    reasons = blockers(cur, paper)
    if ready_only and not reasons and not batch_ready_ids(cur, [submission_id]):
        reasons = ["This paper still needs individual review."]
    if reasons:
        raise NotReady(reasons)
    cur.execute("UPDATE submissions SET approved_at = NOW(), approved_by = %s::uuid, status = 'graded' "
                "WHERE submission_id = %s::uuid", (teacher_id, submission_id))
    cur.execute("UPDATE grades SET mark_revision = gen_random_uuid() WHERE submission_id = %s::uuid", (submission_id,))
    write_mastery(cur, paper)
    return {"submission_id": submission_id, "review_state": "approved", "already": False}


def reopen(cur, submission_id: str) -> dict:
    """Take a paper back to a draft. Its mastery goes, and any key fix made since is applied."""
    paper = _paper(cur, submission_id)
    cur.execute("DELETE FROM student_mastery WHERE submission_id = %s::uuid", (submission_id,))
    item_by_number = {i["question_number"]: i for i in grading_key(_assignment(cur, paper["assignment_id"]))}
    for grade in _grades(cur, submission_id):
        item = item_by_number.get(grade["question_number"])
        # A final question mark can itself be the correction.
        if item and not grade["teacher_override"] and has_key(item["correct_answer"]) \
                and item["correct_answer"].strip() != (grade["correct_answer"] or "").strip():
            _rescore(cur, grade, item)
    cur.execute("SELECT BOOL_OR(needs_review) AS flagged FROM grades WHERE submission_id = %s::uuid", (submission_id,))
    row = cur.fetchone()
    flagged = row["flagged"] if isinstance(row, dict) else row[0]
    status = "needs_review" if flagged else "graded"
    cur.execute("UPDATE submissions SET approved_at = NULL, approved_by = NULL, status = %s "
                "WHERE submission_id = %s::uuid", (status, submission_id))
    return {"submission_id": submission_id, "review_state": review_state(status, None)}


# ---------------------------------------------------------------------------
# Changing a mark
# ---------------------------------------------------------------------------
def lock_submissions(cur, *, ids=None, assignment_id=None, class_id=None):
    """Lock submissions in ID order before writing grades or settling their status."""
    if ids is not None:
        cur.execute("SELECT submission_id FROM submissions WHERE submission_id = ANY(%s::uuid[]) "
                    "ORDER BY submission_id FOR UPDATE", (list(ids),))
    else:
        cur.execute(
            """SELECT s.submission_id FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
                WHERE s.assignment_id = %s::uuid AND s.approved_at IS NULL"""
            + (" AND COALESCE(s.class_id, a.class_id) = %s::uuid" if class_id is not None else "")
            + " ORDER BY s.submission_id FOR UPDATE OF s",
            (assignment_id, class_id) if class_id is not None else (assignment_id,),
        )
    return {str(_as_dict(cur, row)["submission_id"]) for row in cur.fetchall()}


def settle_status(cur, submission_id: str) -> Optional[str]:
    """Set a waiting paper's status from its current marks and paper-level checks."""
    cur.execute(
        """SELECT approved_at, ARRAY(SELECT question_number FROM grades g
                                       WHERE g.submission_id = s.submission_id
                                         AND (g.needs_review OR (g.decided_by = 'none' AND NOT g.teacher_override))
                                    ORDER BY question_number) AS flags
             FROM submissions s WHERE s.submission_id = %s::uuid""",
        (submission_id,),
    )
    row = _as_dict(cur, cur.fetchone())
    if not row or row["approved_at"]:
        return None
    status = "needs_review" if row["flags"] or forced(cur, submission_id) else "graded"
    cur.execute("UPDATE submissions SET status = %s, flagged_questions = %s WHERE submission_id = %s::uuid",
                (status, Json(row["flags"]), submission_id))
    return status


_FORCE_CHECKS = """s.student_id IS NULL
    OR EXISTS (SELECT 1 FROM scan_pages p WHERE p.submission_id = s.submission_id AND p.note IS NOT NULL
                 AND BTRIM(REGEXP_REPLACE(REPLACE(p.note, %s, ''),
                                          'Page [0-9, ]+ is from the earlier scan[.]', '', 'g')) <> '')
    OR EXISTS (SELECT 1 FROM classroom_papers c WHERE c.submission_id = s.submission_id AND c.note IS NOT NULL)"""


def batch_ready_ids(cur, submission_ids):
    """Ready papers in input order, including the checks used at batch approval time."""
    from src.lms_agents.tools import name_reader

    cur.execute(
        f"""SELECT s.submission_id::text AS submission_id FROM submissions s
             WHERE s.submission_id = ANY(%s::uuid[]) AND s.approved_at IS NULL AND s.status = 'graded'
               AND NOT ({_FORCE_CHECKS})
               AND NOT EXISTS (SELECT 1 FROM grades g WHERE g.submission_id = s.submission_id
                                AND (g.needs_review OR (g.decided_by = 'none' AND NOT g.teacher_override)))
               AND NOT (s.submission_method = ANY(%s) AND EXISTS (
                   SELECT 1 FROM submissions other
                    WHERE other.assignment_id = s.assignment_id AND other.student_id = s.student_id
                      AND other.submission_method = ANY(%s) AND other.approved_at IS NOT NULL))""",
        (submission_ids, name_reader.READ, list(PAPER_METHODS), list(PAPER_METHODS)),
    )
    ready = {(_as_dict(cur, row) or {})["submission_id"] for row in cur.fetchall()}
    return [sid for sid in submission_ids if sid in ready]


def forced(cur, submission_id: str) -> bool:
    """A paper that goes to the teacher whatever its marks say: no student, a missing page, a second copy. A note
    that only says where a page or a name came from holds nothing back."""
    from src.lms_agents.tools import name_reader
    cur.execute(
        f"SELECT ({_FORCE_CHECKS}) AS forced FROM submissions s WHERE s.submission_id = %s::uuid",
        (name_reader.READ, submission_id),
    )
    row = _as_dict(cur, cur.fetchone()) or {}
    return bool(row.get("forced"))


WHOSE_NOTES = ("This paper has no Lulia code. Say whose it is.", "The class number was not filled in clearly.")


def named(cur, submission_id: str) -> None:
    """The teacher said whose a scanned paper is: what its pages said about not knowing goes, and a draft that
    nothing else holds back is ready for "Approve the N" (Phase 181). A name Lulia had read on it (Phase 189) is
    the teacher's now, so what its pages said about the reading goes too."""
    from src.lms_agents.tools import name_reader
    for note in WHOSE_NOTES + (name_reader.READ, name_reader.KEPT_BOTH):
        cur.execute("UPDATE scan_pages SET note = NULLIF(BTRIM(REPLACE(note, %s, '')), '') "
                    "WHERE submission_id = %s::uuid AND note IS NOT NULL", (note, submission_id))
    cur.execute("UPDATE scan_pages SET note = NULLIF(BTRIM(REGEXP_REPLACE(note, 'No student has class number [0-9]+[.]', '')), '') "
                "WHERE submission_id = %s::uuid AND note IS NOT NULL", (submission_id,))
    settle_status(cur, submission_id)


def for_the_judge(cur, grade: dict, item: dict, verdict: dict) -> dict:
    """An answer the rules could not settle, as ``grading_crew.judge_stack`` takes it."""
    from src.lms_agents.crews.grading_crew import judge_item
    cur.execute("SELECT assignment_id::text, student_name FROM submissions WHERE submission_id = %s::uuid",
                (grade["submission_id"],))
    paper = _as_dict(cur, cur.fetchone()) or {}
    return {**judge_item(item, grade["student_response"], verdict), "submission_id": grade["submission_id"],
            "assignment_id": paper.get("assignment_id"), "label": paper.get("student_name"),
            "forced": forced(cur, grade["submission_id"]),
            "verdict": {k: verdict.get(k) for k in ("reason", "needs_review", "asks")}}


def _rescore(cur, grade: dict, item: dict, pending: Optional[list] = None) -> bool:
    """Mark one stored answer again from its stored reading. What the rules cannot settle is added to ``pending``
    for the judge, and stays flagged until it has been. True when it is flagged for the teacher."""
    confidence = float(grade["read_confidence"]) if grade.get("read_confidence") is not None else None
    verdict = score_answer(item["question"], item, grade["student_response"], confidence)
    if verdict["share"] is None:
        share, decided_by, review = 0.0, "none", True
        reason = "The key changed and Lulia cannot mark this answer by rule, so it needs you."
        if pending is not None and tidy(grade["student_response"]):
            pending.append(for_the_judge(cur, grade, item, verdict))
    else:
        share, decided_by, review, reason = verdict["share"], verdict["decided_by"], verdict["needs_review"], verdict["reason"]
    points = round(share * float(grade["points_possible"] or 1), 2)
    cur.execute(
        "UPDATE grades SET points_earned = %s, ai_points = %s, correct_answer = %s, reason = %s, feedback = %s, "
        "decided_by = %s, needs_review = %s WHERE grade_id = %s::uuid",
        (points, None if decided_by == "none" else points, item["correct_answer"], reason, reason, decided_by, review, grade["grade_id"]),
    )
    return bool(review)


def change_grade(cur, grade_id: str, *, points: Optional[float] = None, read: Optional[str] = None,
                 criterion_scores: dict | None = None) -> dict:
    """The teacher sets a mark, corrects what Lulia read, or both. Lulia's first score
    stays in ``ai_points``. A corrected reading is marked again by the rules unless a
    score came with it. An approved paper's mastery follows the change."""
    cur.execute("SELECT s.submission_id FROM submissions s JOIN grades g ON g.submission_id = s.submission_id "
                "WHERE g.grade_id = %s::uuid FOR UPDATE OF s", (grade_id,))
    cur.execute(
        """SELECT g.grade_id::text, g.submission_id::text, g.question_number, g.student_response, g.points_earned,
                  g.points_possible, g.decided_by AS was, s.assignment_id::text, s.student_id::text, s.approved_at,
                  a.content_json->'analytic_rubric' AS analytic
           FROM grades g JOIN submissions s ON s.submission_id = g.submission_id
           JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE g.grade_id = %s::uuid FOR UPDATE OF g, s""",
        (grade_id,),
    )
    grade = _as_dict(cur, cur.fetchone())
    if not grade:
        raise LookupError("Grade not found")
    analytic = grade.get("analytic")
    if rubric_applies(analytic, grade["question_number"]):
        from src.lms_agents.tools.humanities_rubrics import score_rubric
        if points is not None:
            raise ValueError("Choose a score for each writing criterion.")
        if criterion_scores is None and (read is None or grade.get("approved_at")):
            raise ValueError("Score each criterion, or reopen this paper to correct its reading.")
        if criterion_scores is not None:
            earned = score_rubric(analytic, criterion_scores)
            reason, marked = "You scored the writing rubric.", True
        else:
            earned, reason, marked = 0, "Reading corrected. Score the writing rubric.", False
        cur.execute("""UPDATE grades SET points_earned = %s, points_possible = %s, criterion_scores = %s, ai_points = NULL,
                          student_response = COALESCE(%s, student_response), reason = %s, feedback = %s,
                          decided_by = %s, needs_review = %s, teacher_override = %s WHERE grade_id = %s::uuid""",
                    (earned, analytic["total_points"], Json(criterion_scores) if marked else None, read, reason, reason,
                     "teacher" if marked else "none", not marked, marked, grade_id))
        if grade.get("approved_at"):
            write_mastery(cur, grade)
        return {"grade_id": grade_id, "submission_id": grade["submission_id"], "points_earned": earned,
                "points_possible": analytic["total_points"], "criterion_scores": criterion_scores,
                "needs_review": not marked, "decided_by": "teacher" if marked else "none"}
    if criterion_scores is not None:
        raise ValueError("This question does not use a writing rubric.")
    possible = float(grade["points_possible"] or 1)
    if points is not None and not 0 <= points <= possible:
        raise ValueError(f"The mark must be between 0 and {possible:g}.")

    response, reason, decided_by, flagged = grade["student_response"], None, "teacher", False
    pending: list[dict] = []
    if read is not None:
        response = read
        items = {i["question_number"]: i for i in grading_key(_assignment(cur, grade["assignment_id"]))}
        item = items.get(grade["question_number"])
        verdict = score_answer(item["question"], item, read) if item else {"share": None, "reason": ""}
        if points is None and grade.get("approved_at") and (verdict["share"] is None or verdict.get("needs_review")):
            raise ValueError("Give a mark or reopen this paper to correct the reading.")
        if points is None and verdict.get("decided_by") == "none":
            # Transcribing work alone cannot stand in for scoring a performance.
            points, decided_by, flagged = float(grade["points_earned"] or 0), "none", True
            reason = verdict["reason"]
        elif points is None and verdict["share"] is not None:
            points = round(verdict["share"] * possible, 2)
            flagged = bool(verdict.get("needs_review"))
            reason = f"You corrected what Lulia read. {verdict['reason']}"
        elif points is None:
            points, decided_by, flagged = float(grade["points_earned"] or 0), "none", True
            reason = "You corrected what Lulia read. Lulia cannot mark this by rule, so enter the mark."
            if item and tidy(read) and not grade.get("approved_at"):        # the judge marks it next (Phase 136)
                pending.append(for_the_judge(cur, {**grade, "student_response": read}, item, verdict))
    if points is None:
        raise ValueError("Give a mark or a corrected reading.")
    if read is None and grade.get("was") == "none":          # it waited for the teacher, and now has their mark
        reason = "You marked this."

    cur.execute(
        "UPDATE grades SET points_earned = %s, student_response = %s, reason = COALESCE(%s, reason), "
        "feedback = COALESCE(%s, feedback), decided_by = %s, needs_review = %s, "
        "teacher_override = (%s <> 'none') WHERE grade_id = %s::uuid",
        (points, response, reason, reason, decided_by, flagged, decided_by, grade_id),
    )
    if grade.get("approved_at"):
        write_mastery(cur, {"submission_id": grade["submission_id"], "assignment_id": grade["assignment_id"],
                            "student_id": grade["student_id"]})
    return {"grade_id": grade_id, "submission_id": grade["submission_id"], "points_earned": points,
            "points_possible": possible, "student_response": response, "decided_by": decided_by,
            "needs_review": flagged, "reason": reason, "pending": pending}


def fix_key(cur, assignment_id: str, question_number: int, answer: str) -> dict:
    """The key itself was wrong. Store the right answer and mark every draft again from what was already read.
    The rules mark what they can here; what they cannot is returned as ``pending`` for the judge, which the caller
    runs after this commits (Phase 136: it used to wait for the teacher). A mark the teacher set is left alone,
    and approved papers wait until they are reopened."""
    answer = " ".join(str(answer).split())
    if not has_key(answer):
        raise ValueError("Give the right answer.")
    cur.execute("SELECT 1 FROM assignments WHERE assignment_id = %s::uuid FOR NO KEY UPDATE", (assignment_id,))
    lock_submissions(cur, assignment_id=assignment_id)
    cur.execute("UPDATE assignments SET key_corrections = COALESCE(key_corrections, '{}'::jsonb) || %s "
                "WHERE assignment_id = %s::uuid RETURNING questions, answer_key, content_json, key_corrections, "
                "output_template_id, work_order, qa_report", (Json({str(question_number): answer}), assignment_id))
    row = _as_dict(cur, cur.fetchone()) or {}
    items = {i["question_number"]: i for i in grading_key(row)}
    item = items.get(question_number)
    if not item:
        raise LookupError("That question is not on this sheet.")
    order = row.get("work_order") or {}
    qa = dict(row.get("qa_report") or {})
    if row.get("output_template_id") == "quiz_test" and order.get("assessment_plan") and not qa.get("from_file"):
        # Invalidate the old assessment review in the same transaction as the corrected key.
        # Approved papers keep their marks until the teacher explicitly reopens them.
        from src.lms_agents.tools import quiz_key
        corrected = quiz_key.corrected_copy(row)
        quiz_key.review_revision({**order, "output_template_id": "quiz_test"}, corrected["content_json"],
                                 corrected["answer_key"], qa, changed=True)
        cur.execute("UPDATE assignments SET qa_report = %s WHERE assignment_id = %s::uuid", (Json(qa), assignment_id))
    cur.execute(
        """SELECT g.grade_id::text, g.submission_id::text, g.student_response, g.points_possible, g.read_confidence,
                  g.teacher_override, s.approved_at
           FROM grades g JOIN submissions s ON s.submission_id = g.submission_id
           WHERE s.assignment_id = %s::uuid AND g.question_number = %s FOR UPDATE OF g""",
        (assignment_id, question_number),
    )
    rescored, kept, approved = 0, 0, 0
    pending: list[dict] = []
    for grade in [_as_dict(cur, row) for row in cur.fetchall()]:
        if grade["approved_at"]:
            approved += 1
        elif grade["teacher_override"]:
            kept += 1
        else:
            flagged = _rescore(cur, grade, item, pending)
            if flagged:
                cur.execute("UPDATE submissions SET status = 'needs_review' WHERE submission_id = %s::uuid",
                            (grade["submission_id"],))
            rescored += 1
    return {"question_number": question_number, "correct_answer": answer, "rescored": rescored,
            "kept_your_marks": kept, "approved_waiting": approved, "pending": pending}
