"""
Scan & Grade Crew — processes submissions and grades them.

Chain: Intake → Read → Rules → Judge (only what the rules cannot prove) → Store
Supports: scanned copies, typed copies (student slides), digital quiz, manual entry

Every answer is stored with a reason for the teacher and who decided it
(``rules``, ``model``, ``none`` when nothing could, or ``teacher``). A graded paper
is a draft: mastery is written when the teacher approves it (``grade_review``).
"""
import logging
from uuid import uuid4

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.answer_matcher import judge_answers, judge_model
from src.lms_agents.tools.answer_rules import grading_key, key_is_usable, score_answer, tidy
from src.lms_agents.tools.claude_client import llm_provider, split_provider
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.grade_review import approve as approve_paper
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.ocr_processor import process_pages_with_vision, reader_model

log = logging.getLogger(__name__)

NO_KEY_REASON = "This sheet has no answer key, so Lulia did not grade this question."
NOT_READ_REASON = "Lulia could not read this copy. Check the page and enter the mark."
NOT_JUDGED_REASON = "Lulia could not judge this answer, so it needs you."


def _get_assignment(assignment_id: str) -> dict | None:
    """Fetch assignment with questions and answer key."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM assignments WHERE assignment_id = %s", (assignment_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


def _store_submission(
    assignment_id: str, student_id: str | None, student_name: str | None,
    method: str, raw_file_url: str | None, ocr_responses: dict | None,
    confidence: dict | None, flagged: list | None, status: str,
    grader: dict | None = None, class_id: str | None = None,
) -> str:
    """Store a submission record. ``grader`` names the models that read and judged
    it; ``class_id`` is the class this paper belongs to, which a sheet printed for
    two classes cannot say."""
    conn = get_connection()
    cur = conn.cursor()
    submission_id = str(uuid4())
    cur.execute(
        """INSERT INTO submissions
           (submission_id, assignment_id, student_id, student_name,
            submission_method, raw_file_url, ocr_responses, confidence_scores,
            flagged_questions, status, grader, class_id)
           VALUES (%s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::uuid)""",
        (submission_id, assignment_id, student_id, student_name,
         method, raw_file_url, Json(ocr_responses or {}),
         Json(confidence or {}), Json(flagged or []), status, Json(grader) if grader else None, class_id),
    )
    conn.commit()
    cur.close()
    conn.close()
    return submission_id


def _store_grades(submission_id: str, grades_list: list[dict]):
    """Store individual question grades, each with Lulia's reason and original score."""
    conn = get_connection()
    cur = conn.cursor()
    for g in grades_list:
        cur.execute(
            """INSERT INTO grades
               (grade_id, submission_id, question_number, student_response,
                correct_answer, points_earned, points_possible, feedback,
                needs_review, teacher_override, reason, decided_by, ai_points, read_confidence)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, false, %s, %s, %s, %s)""",
            (str(uuid4()), submission_id, g["question_number"],
             g.get("student_response", ""), g.get("correct_answer", ""),
             g["points_earned"], g["points_possible"],
             g.get("feedback", ""), g.get("needs_review", False),
             g.get("reason"), g.get("decided_by"), g.get("ai_points", g["points_earned"]),
             g.get("read_confidence")),
        )
    conn.commit()
    cur.close()
    conn.close()


def delete_submission(cur, submission_id: str) -> None:
    """Remove one stored submission, its grades and the mastery rows it wrote.
    On the caller's cursor: nothing is committed here."""
    cur.execute("DELETE FROM student_mastery WHERE submission_id = %s::uuid", (submission_id,))
    cur.execute("DELETE FROM grades WHERE submission_id = %s::uuid", (submission_id,))
    cur.execute("DELETE FROM submissions WHERE submission_id = %s::uuid", (submission_id,))


def _resolved_model(model: str) -> str:
    """The model a setting really runs on (a Claude id maps to OpenAI under that provider)."""
    provider, bare = split_provider(model)
    if (provider or llm_provider()) == "openai":
        from src.lms_agents.tools.openai_backend import map_model
        return map_model(bare)
    return bare or model


def _class_of(student_id: str | None, assignment: dict) -> str | None:
    """A paper's class: its student's, else the class the sheet is filed under."""
    if student_id:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT class_id::text FROM students WHERE student_id::text = %s", (str(student_id),))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row:
            return row[0]
    value = assignment.get("class_id")
    return str(value) if value else None


def _key_questions(key_items: list[dict]) -> list[dict]:
    return [{**item["question"], "question_number": item["question_number"]} for item in key_items]


def _totals(grades_list: list[dict]) -> tuple[float, float, float]:
    earned = sum(g["points_earned"] for g in grades_list)
    possible = sum(g["points_possible"] for g in grades_list)
    return round(earned, 1), round(possible, 1), round(earned / max(possible, 1) * 100, 1)


def _store_without_key(assignment_id: str, key_items: list[dict], *, student_id: str | None, student_name: str | None,
                       method: str, file_url: str | None, responses: dict, class_id: str | None) -> dict:
    """A sheet with no answer key: every question waits for the teacher, and no model is called."""
    grades_list = [{
        "question_number": item["question_number"],
        "student_response": str(responses.get(str(item["question_number"])) or ""),
        "correct_answer": "", "points_earned": 0.0, "points_possible": item["points"],
        "feedback": NO_KEY_REASON, "reason": NO_KEY_REASON, "decided_by": "none",
        "ai_points": 0.0, "read_confidence": None, "needs_review": True,
    } for item in key_items]
    submission_id = _store_submission(assignment_id, student_id, student_name, method, file_url,
                                      responses, {}, [], "needs_review",
                                      {"reader": None, "judge": None, "no_key": True}, class_id)
    _store_grades(submission_id, grades_list)
    earned, possible, percentage = _totals(grades_list)
    return {"submission_id": submission_id, "student_name": student_name, "status": "needs_review",
            "total_earned": earned, "total_possible": possible, "percentage": percentage,
            "grades": grades_list, "flagged_questions": [g["question_number"] for g in grades_list],
            "ocr_confidence": {}, "no_key": True}


def grade_scan_pages(
    assignment_id: str,
    pages: list[bytes],
    student_id: str | None = None,
    student_name: str | None = None,
    file_url: str | None = None,
    *,
    method: str = "scan_batch",
    force_review: bool = False,
    class_id: str | None = None,
) -> dict:
    """
    Grade ONE student's scanned copy: every page (front and back, or a packet)
    goes to the reader in one call. ``force_review`` sends the result to the
    teacher whatever the reader said (a page is missing, the student is unknown).
    ``class_id`` is the class the code on the page said; without one the student's
    class is used. A sheet with no answer key is stored for the teacher without a
    model call.
    """
    log.info(f"[Grading] Processing {len(pages)} scanned page(s) for assignment {assignment_id}")

    # Intake: get assignment and answer key
    assignment = _get_assignment(assignment_id)
    if not assignment:
        return {"error": "Assignment not found"}

    class_id = class_id or _class_of(student_id, assignment)
    key_items = grading_key(assignment)
    if not key_is_usable(key_items):
        return _store_without_key(assignment_id, key_items, student_id=student_id, student_name=student_name,
                                  method=method, file_url=file_url, responses={}, class_id=class_id)

    usage = {"teacher_id": assignment.get("teacher_id"), "work_order_id": f"GRADE-{assignment_id}"}

    # Read: copy what the student wrote
    with usage_context(agent="scan_reader", **usage):
        ocr_result = process_pages_with_vision(pages, _key_questions(key_items))
    responses = ocr_result.get("responses", {})
    confidence = ocr_result.get("confidence", {})
    read_failed = bool(ocr_result.get("failed")) or not responses
    # PII policy: OCR never extracts names (CLAUDE.md #10). student_name is always the
    # teacher-supplied value from the roster picker. Legacy ocr_result.get("student_name")
    # preserved defensively in case older callers still return it; it will be None in all
    # current paths.
    detected_name = student_name or ocr_result.get("student_name")

    # Grade each question: the rules first, the judge for what they cannot prove
    with usage_context(agent="grade_judge", **usage):
        grades_list = _grade_responses(responses, key_items, confidence, student_name=detected_name)
    if read_failed:
        for g in grades_list:
            g.update(reason=NOT_READ_REASON, feedback=NOT_READ_REASON, decided_by="none", needs_review=True)

    flagged = [g["question_number"] for g in grades_list if g.get("needs_review")]
    # Nothing read at all (no reader, or a blank scan) is never "graded".
    status = "needs_review" if (flagged or force_review or read_failed) else "graded"

    grader = {"reader": _resolved_model(reader_model()),
              "judge": _resolved_model(judge_model()) if any(g.get("decided_by") == "model" for g in grades_list) else None}

    # Store
    submission_id = _store_submission(
        assignment_id, student_id, detected_name, method,
        file_url, responses, confidence, flagged, status, grader, class_id,
    )
    _store_grades(submission_id, grades_list)

    earned, possible, percentage = _totals(grades_list)
    return {
        "submission_id": submission_id,
        "student_name": detected_name,
        "status": status,
        "total_earned": earned,
        "total_possible": possible,
        "percentage": percentage,
        "grades": grades_list,
        "flagged_questions": flagged,
        "ocr_confidence": confidence,
    }


TYPED_METHOD = "classroom_slides"


def grade_typed_copy(
    assignment_id: str,
    responses: dict[int, str],
    *,
    notes: dict[int, list[str]] | None = None,
    work: dict[int, list[str]] | None = None,
    student_id: str | None = None,
    student_name: str | None = None,
    class_id: str | None = None,
    roster=None,
    force_review: bool = False,
    method: str = TYPED_METHOD,
) -> dict:
    """Grade ONE student's typed copy (student slides turned in on Google Classroom, Phase 126).

    ``responses`` are what code found in the answer boxes, so there is no reading to doubt and
    no reader is called. ``notes`` say what the teacher should know about a question, and a
    question with one is always flagged. ``work`` is what was typed in the steps: shown to the
    teacher, never marked. ``roster`` hides every name on the teacher's class lists before the
    judge is asked, in the answer, the question and the key alike (decision 10).
    """
    assignment = _get_assignment(assignment_id)
    if not assignment:
        return {"error": "Assignment not found"}
    class_id = class_id or _class_of(student_id, assignment)
    key_items = grading_key(assignment)
    stored = {str(number): text for number, text in responses.items()}
    if work:
        stored["work"] = {str(number): lines for number, lines in work.items()}
    if not key_is_usable(key_items):
        return _store_without_key(assignment_id, key_items, student_id=student_id, student_name=student_name,
                                  method=method, file_url=None, responses=stored, class_id=class_id)

    usage = {"teacher_id": assignment.get("teacher_id"), "work_order_id": f"GRADE-{assignment_id}"}
    # A student on the class list is already a token; anyone else's own name is taken out by the judge call.
    label = None if roster is not None and student_id else student_name
    with usage_context(agent="grade_judge", **usage):
        grades_list = _grade_responses(responses, key_items, student_name=label, roster=roster)
    for g in grades_list:
        told = (notes or {}).get(g["question_number"])
        if not told:
            continue
        said = " ".join(told)
        # A blank's own words are about a scanned page; what code saw on the slide says more.
        g["reason"] = said if not g["student_response"] else f"{g['reason']} {said}".strip()
        g["feedback"], g["needs_review"] = g["reason"], True

    flagged = [g["question_number"] for g in grades_list if g.get("needs_review")]
    status = "needs_review" if (flagged or force_review) else "graded"
    grader = {"reader": None,
              "judge": _resolved_model(judge_model()) if any(g.get("decided_by") == "model" for g in grades_list) else None}
    submission_id = _store_submission(assignment_id, student_id, student_name, method, None, stored, None, flagged,
                                      status, grader, class_id)
    _store_grades(submission_id, grades_list)
    earned, possible, percentage = _totals(grades_list)
    return {"submission_id": submission_id, "student_name": student_name, "status": status, "total_earned": earned,
            "total_possible": possible, "percentage": percentage, "grades": grades_list, "flagged_questions": flagged}


def grade_digital_submission(
    assignment_id: str,
    responses: dict,
    student_id: str | None = None,
    student_name: str | None = None,
) -> dict:
    """Grade a digital quiz submission (responses already extracted)."""
    log.info(f"[Grading] Processing digital submission for assignment {assignment_id}")

    assignment = _get_assignment(assignment_id)
    if not assignment:
        return {"error": "Assignment not found"}

    key_items = grading_key(assignment)
    usage = {"teacher_id": assignment.get("teacher_id"), "work_order_id": f"GRADE-{assignment_id}"}
    with usage_context(agent="grade_judge", **usage):
        grades_list = _grade_responses(responses, key_items, student_name=student_name)
    flagged = [g["question_number"] for g in grades_list if g.get("needs_review")]
    status = "needs_review" if flagged else "graded"
    grader = {"reader": None,
              "judge": _resolved_model(judge_model()) if any(g.get("decided_by") == "model" for g in grades_list) else None}

    submission_id = _store_submission(
        assignment_id, student_id, student_name, "digital",
        None, responses, None, flagged, status, grader, _class_of(student_id, assignment),
    )
    _store_grades(submission_id, grades_list)

    earned, possible, percentage = _totals(grades_list)
    return {
        "submission_id": submission_id,
        "status": status,
        "total_earned": earned,
        "total_possible": possible,
        "percentage": percentage,
        "grades": grades_list,
    }


def grade_manual_submission(
    assignment_id: str,
    scores: dict,
    student_id: str | None = None,
    student_name: str | None = None,
) -> dict:
    """Teacher enters scores directly. A score stays between 0 and what the question is worth."""
    log.info(f"[Grading] Processing manual entry for assignment {assignment_id}")

    assignment = _get_assignment(assignment_id)
    if not assignment:
        return {"error": "Assignment not found"}

    key_items = {item["question_number"]: item for item in grading_key(assignment)}
    grades_list = []
    for qnum_str, pts in scores.items():
        qnum = int(qnum_str)
        item = key_items.get(qnum)
        possible = item["points"] if item else max(float(pts), 1.0)
        earned = min(max(float(pts), 0.0), possible)
        grades_list.append({
            "question_number": qnum,
            "student_response": f"({pts} pts)",
            "correct_answer": item["correct_answer"] if item else "",
            "points_earned": earned,
            "points_possible": possible,
            "feedback": "Manually entered by teacher",
            "reason": "Entered by the teacher.",
            "decided_by": "teacher",
            "ai_points": None,
            "needs_review": False,
        })

    submission_id = _store_submission(
        assignment_id, student_id, student_name, "manual",
        None, scores, None, None, "graded", None, _class_of(student_id, assignment),
    )
    _store_grades(submission_id, grades_list)
    if student_id:              # the teacher entered these marks, so they count now
        conn = get_connection()
        cur = conn.cursor()
        try:
            approve_paper(cur, submission_id, str(assignment.get("teacher_id")))
            conn.commit()
        finally:
            cur.close()
            conn.close()

    earned, possible, percentage = _totals(grades_list)
    return {
        "submission_id": submission_id,
        "status": "graded",
        "total_earned": earned,
        "total_possible": possible,
        "percentage": percentage,
        "grades": grades_list,
    }


def _read_confidence(confidence: dict | None, number: int) -> float | None:
    """The reader's confidence in one answer. None for a typed answer; a read answer
    with no usable confidence counts as not sure."""
    if confidence is None:
        return None
    value = confidence.get(str(number), confidence.get(number))
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _grade_responses(
    responses: dict,
    key_items: list[dict],
    confidence: dict | None = None,
    *,
    student_name: str | None = None,
    roster=None,
) -> list[dict]:
    """Grade each answer. The rules decide what they can prove; everything else goes
    to one judge call for the whole copy. An answer nothing could decide scores 0
    and is flagged, so it can never pass for a clean mark. With a ``roster``, every
    name on it is hidden from the judge the same way in the question, the key and the
    answer, so a key that is a name still matches."""
    decided: list[tuple[dict, object, float | None, dict]] = []
    for_judge: list[dict] = []
    for item in key_items:
        number = item["question_number"]
        read = responses.get(str(number), responses.get(number))
        read_conf = _read_confidence(confidence, number)
        verdict = score_answer(item["question"], item, read, read_conf)
        decided.append((item, read, read_conf, verdict))
        if verdict["share"] is None:
            for_judge.append({
                "n": number,
                "question": item["question"].get("question_text") or "",
                "key": item["correct_answer"],
                "also_accept": item["acceptable_alternatives"],
                "scoring_notes": item["scoring_notes"],
                "points": item["points"],
                "student_answer": tidy(read),
            })

    if roster is not None:
        for_judge = [roster.hide_all(item) for item in for_judge]
    judged = judge_answers(for_judge, student_label=student_name) if for_judge else {}

    grades = []
    for item, read, read_conf, verdict in decided:
        number = item["question_number"]
        share, decided_by, reason, review = (verdict["share"], verdict["decided_by"],
                                             verdict["reason"], verdict["needs_review"])
        if share is None:
            got = judged.get(number)
            if got:
                share, decided_by = got["share"], "model"
                said = roster.restore(got["reason"]) if roster is not None else got["reason"]
                reason = " ".join(part for part in (said, reason) if part)
                review = review or not got["sure"] or share == 0.5
            else:
                share, decided_by, review = 0.0, "none", True
                reason = " ".join(part for part in (NOT_JUDGED_REASON, reason) if part)
        points = round(share * item["points"], 2)
        grades.append({
            "question_number": number,
            "student_response": "" if read is None else str(read),
            "correct_answer": item["correct_answer"],
            "points_earned": points,
            "points_possible": item["points"],
            "feedback": reason,
            "reason": reason,
            "decided_by": decided_by,
            "ai_points": points,
            "read_confidence": read_conf,
            "needs_review": bool(review),
        })
    return grades
