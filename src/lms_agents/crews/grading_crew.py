"""
Scan & Grade Crew — processes submissions and grades them.

Chain: Intake → OCR → Confidence Check → Grading → Report
Supports: phone scan, upload scan, digital quiz, manual entry
"""
import json
import logging
import os
from uuid import uuid4

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.answer_matcher import grade_question
from src.lms_agents.tools.ocr_processor import pages_of, process_pages_with_vision

log = logging.getLogger(__name__)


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
) -> str:
    """Store a submission record."""
    conn = get_connection()
    cur = conn.cursor()
    submission_id = str(uuid4())
    cur.execute(
        """INSERT INTO submissions
           (submission_id, assignment_id, student_id, student_name,
            submission_method, raw_file_url, ocr_responses, confidence_scores,
            flagged_questions, status)
           VALUES (%s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (submission_id, assignment_id, student_id, student_name,
         method, raw_file_url, Json(ocr_responses or {}),
         Json(confidence or {}), Json(flagged or []), status),
    )
    conn.commit()
    cur.close()
    conn.close()
    return submission_id


def _store_grades(submission_id: str, grades_list: list[dict]):
    """Store individual question grades."""
    conn = get_connection()
    cur = conn.cursor()
    for g in grades_list:
        cur.execute(
            """INSERT INTO grades
               (grade_id, submission_id, question_number, student_response,
                correct_answer, points_earned, points_possible, feedback,
                needs_review, teacher_override)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, false)""",
            (str(uuid4()), submission_id, g["question_number"],
             g.get("student_response", ""), g.get("correct_answer", ""),
             g["points_earned"], g["points_possible"],
             g.get("feedback", ""), g.get("needs_review", False)),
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


def _update_mastery(student_id: str | None, grades_list: list[dict], questions: list[dict],
                    submission_id: str | None = None):
    """Update student_mastery table with grading results. ``submission_id`` ties
    the rows to the submission, so they go when it is replaced."""
    if not student_id:
        return
    # Group grades by standard
    by_standard: dict[str, dict] = {}
    for g in grades_list:
        qnum = g["question_number"]
        # Find the standard for this question
        for q in questions:
            if q.get("question_number") == qnum:
                std = q.get("standard_code", "")
                if std:
                    if std not in by_standard:
                        by_standard[std] = {"total": 0, "correct": 0}
                    by_standard[std]["total"] += 1
                    if g.get("points_earned", 0) >= g.get("points_possible", 1) * 0.7:
                        by_standard[std]["correct"] += 1
                break

    conn = get_connection()
    cur = conn.cursor()
    for std, data in by_standard.items():
        pct = round(data["correct"] / max(data["total"], 1) * 100, 1)
        cur.execute(
            """INSERT INTO student_mastery
               (mastery_id, student_id, standard_id, total_questions,
                correct_questions, mastery_percentage, trend, submission_id)
               VALUES (%s, %s::uuid, %s, %s, %s, %s, 'stable', %s::uuid)""",
            (str(uuid4()), student_id, std, data["total"], data["correct"], pct, submission_id),
        )
    conn.commit()
    cur.close()
    conn.close()


def grade_scan_submission(
    assignment_id: str,
    image_bytes: bytes,
    student_id: str | None = None,
    student_name: str | None = None,
    file_url: str | None = None,
) -> dict:
    """
    Full grading pipeline for a scanned image submission.
    Intake → OCR → Confidence → Grade → Store
    """
    return grade_scan_pages(assignment_id, pages_of(image_bytes), student_id=student_id,
                            student_name=student_name, file_url=file_url)


def grade_scan_pages(
    assignment_id: str,
    pages: list[bytes],
    student_id: str | None = None,
    student_name: str | None = None,
    file_url: str | None = None,
    *,
    method: str = "phone_scan",
    force_review: bool = False,
) -> dict:
    """
    Grade ONE student's scanned copy: every page (front and back, or a packet)
    goes to the reader in one call. ``force_review`` sends the result to the
    teacher whatever the reader said (a page is missing, the student is unknown).
    """
    log.info(f"[Grading] Processing {len(pages)} scanned page(s) for assignment {assignment_id}")

    # Intake: get assignment and answer key
    assignment = _get_assignment(assignment_id)
    if not assignment:
        return {"error": "Assignment not found"}

    questions = assignment.get("questions", [])
    answer_key_data = assignment.get("answer_key", {})
    ak_items = answer_key_data.get("answer_key", []) if isinstance(answer_key_data, dict) else []

    # OCR: extract responses using vision
    ocr_result = process_pages_with_vision(pages, questions)
    responses = ocr_result.get("responses", {})
    confidence = ocr_result.get("confidence", {})
    flagged = ocr_result.get("flagged", [])
    # PII policy: OCR never extracts names (CLAUDE.md #10). student_name is always the
    # teacher-supplied value from the roster picker. Legacy ocr_result.get("student_name")
    # preserved defensively in case older callers still return it; it will be None in all
    # current paths.
    detected_name = student_name or ocr_result.get("student_name")

    # Grade each question
    grades_list = _grade_responses(responses, questions, ak_items, confidence)

    # Determine status. Nothing read at all (no reader, or a blank scan) is never "graded".
    status = "needs_review" if (flagged or force_review or not responses) else "graded"

    # Store
    submission_id = _store_submission(
        assignment_id, student_id, detected_name, method,
        file_url, responses, confidence, flagged, status,
    )
    _store_grades(submission_id, grades_list)
    _update_mastery(student_id, grades_list, questions, submission_id)

    total_earned = sum(g["points_earned"] for g in grades_list)
    total_possible = sum(g["points_possible"] for g in grades_list)

    return {
        "submission_id": submission_id,
        "student_name": detected_name,
        "status": status,
        "total_earned": round(total_earned, 1),
        "total_possible": round(total_possible, 1),
        "percentage": round(total_earned / max(total_possible, 1) * 100, 1),
        "grades": grades_list,
        "flagged_questions": flagged,
        "ocr_confidence": confidence,
    }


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

    questions = assignment.get("questions", [])
    answer_key_data = assignment.get("answer_key", {})
    ak_items = answer_key_data.get("answer_key", []) if isinstance(answer_key_data, dict) else []

    grades_list = _grade_responses(responses, questions, ak_items)

    submission_id = _store_submission(
        assignment_id, student_id, student_name, "digital",
        None, responses, None, None, "graded",
    )
    _store_grades(submission_id, grades_list)
    _update_mastery(student_id, grades_list, questions, submission_id)

    total_earned = sum(g["points_earned"] for g in grades_list)
    total_possible = sum(g["points_possible"] for g in grades_list)

    return {
        "submission_id": submission_id,
        "status": "graded",
        "total_earned": round(total_earned, 1),
        "total_possible": round(total_possible, 1),
        "percentage": round(total_earned / max(total_possible, 1) * 100, 1),
        "grades": grades_list,
    }


def grade_manual_submission(
    assignment_id: str,
    scores: dict,
    student_id: str | None = None,
    student_name: str | None = None,
) -> dict:
    """Teacher enters scores directly."""
    log.info(f"[Grading] Processing manual entry for assignment {assignment_id}")

    assignment = _get_assignment(assignment_id)
    if not assignment:
        return {"error": "Assignment not found"}

    questions = assignment.get("questions", [])
    grades_list = []
    for qnum_str, pts in scores.items():
        qnum = int(qnum_str)
        correct_answer = ""
        possible = 1.0
        for q in questions:
            if q.get("question_number") == qnum:
                correct_answer = q.get("answer", "")
                break

        grades_list.append({
            "question_number": qnum,
            "student_response": f"({pts} pts)",
            "correct_answer": correct_answer,
            "points_earned": float(pts),
            "points_possible": possible,
            "feedback": "Manually entered by teacher",
            "needs_review": False,
        })

    submission_id = _store_submission(
        assignment_id, student_id, student_name, "manual",
        None, scores, None, None, "graded",
    )
    _store_grades(submission_id, grades_list)
    _update_mastery(student_id, grades_list, questions, submission_id)

    total_earned = sum(g["points_earned"] for g in grades_list)
    total_possible = sum(g["points_possible"] for g in grades_list)

    return {
        "submission_id": submission_id,
        "status": "graded",
        "total_earned": round(total_earned, 1),
        "total_possible": round(total_possible, 1),
        "percentage": round(total_earned / max(total_possible, 1) * 100, 1),
        "grades": grades_list,
    }


def _points(value) -> float:
    try:
        pts = float(value)
    except (TypeError, ValueError):
        return 1.0
    return pts if pts > 0 else 1.0


def _norm_answer(text: str) -> str:
    return " ".join(str(text).lower().replace(",", " ").split()).strip(" .")


def _same_answer(response: str, alternatives: list[str]) -> bool:
    """The response is, word for word, one of the answers the key also accepts."""
    got = _norm_answer(response)
    return bool(got) and any(got == _norm_answer(a) for a in alternatives)


def _grade_responses(
    responses: dict,
    questions: list[dict],
    ak_items: list[dict],
    confidence: dict | None = None,
) -> list[dict]:
    """Grade a set of responses against questions and answer key."""
    grades = []

    for q in questions:
        qnum = q.get("question_number", 0)
        correct = q.get("answer", "")
        possible, alternatives = 1.0, []

        # Override correct answer from rubric if available; the rubric also
        # carries what the question is worth and the other answers it accepts.
        for ak in ak_items:
            if ak.get("question_number") == qnum:
                correct = ak.get("correct_answer", correct)
                possible = _points(ak.get("points"))
                alternatives = [str(a) for a in (ak.get("acceptable_alternatives") or []) if str(a).strip()]
                break
        correct = "" if correct is None else str(correct)

        student_resp = responses.get(str(qnum), responses.get(qnum, ""))
        conf = float((confidence or {}).get(str(qnum), 1.0))
        needs_review = conf < 0.5

        if not student_resp:
            grades.append({
                "question_number": qnum,
                "student_response": "",
                "correct_answer": correct,
                "points_earned": 0.0,
                "points_possible": possible,
                "feedback": "No response detected",
                "needs_review": needs_review,
            })
            continue

        student_resp = str(student_resp)
        if _same_answer(student_resp, alternatives):
            result = {"points_earned": 1.0, "points_possible": 1.0,
                      "feedback": "Correct (an accepted answer)"}
        else:
            result = grade_question(student_resp, correct)
        share = float(result["points_earned"]) / max(float(result["points_possible"] or 1), 1e-9)
        grades.append({
            "question_number": qnum,
            "student_response": student_resp,
            "correct_answer": correct,
            "points_earned": round(share * possible, 2),
            "points_possible": possible,
            "feedback": result["feedback"],
            "needs_review": needs_review or result.get("needs_review", False),
        })

    return grades
