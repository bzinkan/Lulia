"""
Scan & Grade Crew — processes submissions and grades them.

Chain: Intake → Read → Rules → Store → Judge (only what the rules cannot prove)
A scanned stack's answers to one question are judged together, after every copy is read
(``judge_stack``), so the same answer gets the same mark (Phase 134).
Supports: scanned copies, typed copies (student slides), digital quiz, manual entry

Every answer is stored with a reason for the teacher and who decided it
(``rules``, ``model``, ``none`` when nothing could, or ``teacher``). A graded paper
is a draft: mastery is written when the teacher approves it (``grade_review``).
"""
import logging
from uuid import uuid4

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.answer_matcher import judge_answers, judge_class, judge_model
from src.lms_agents.tools.answer_rules import grading_key, key_is_usable, score_answer, tidy
from src.lms_agents.tools.quiz_key import scoring_rules, teacher_scored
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
        "ai_points": None if item.get("analytic_rubric") else 0.0, "read_confidence": None, "needs_review": True,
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
    judge_later: bool = False,
) -> dict:
    """
    Grade ONE student's scanned copy: every page (front and back, or a packet)
    goes to the reader in one call. ``force_review`` sends the result to the
    teacher whatever the reader said (a page is missing, the student is unknown).
    ``class_id`` is the class the code on the page said; without one the student's
    class is used. A sheet with no answer key is stored for the teacher without a
    model call. ``judge_later`` leaves what the rules cannot prove flagged and lists it
    as ``pending``, for ``judge_stack`` once the whole stack is read.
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
    pending: list[dict] | None = [] if judge_later and not read_failed else None
    with usage_context(agent="grade_judge", **usage):
        grades_list = _grade_responses(responses, key_items, confidence, student_name=detected_name, pending=pending)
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
        "pending": [{**item, "submission_id": submission_id, "assignment_id": str(assignment_id),
                     "label": detected_name, "forced": force_review} for item in pending or []],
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
    marks: dict[int, dict] | None = None,
    only: set[int] | None = None,
    who: list[str] | None = None,
) -> dict:
    """Grade ONE student's typed copy (student slides or a Google Form on Google Classroom, Phase 126).

    ``responses`` are what code found in the answer boxes, so there is no reading to doubt and
    no reader is called. ``notes`` say what the teacher should know about a question, and a
    question with one is always flagged. ``work`` is what was typed in the steps: shown to the
    teacher, never marked. ``roster`` hides every name on the teacher's class lists before the
    judge is asked, in the answer, the question and the key alike (decision 10).

    For a Google Form (``form_answers``): ``marks`` are the picks code has already marked, ``only`` the questions
    the Form has, and ``who`` one-way marks of the name and email on the response, kept to know the student again.
    """
    assignment = _get_assignment(assignment_id)
    if not assignment:
        return {"error": "Assignment not found"}
    class_id = class_id or _class_of(student_id, assignment)
    key_items = [item for item in grading_key(assignment) if only is None or item["question_number"] in only]
    stored = {str(number): text for number, text in responses.items()}
    if who:
        stored["who"] = list(who)
    if work:
        stored["work"] = {str(number): lines for number, lines in work.items()}
    if notes:
        stored["notes"] = {str(number): entries for number, entries in notes.items()}
    if not key_is_usable(key_items):
        return _store_without_key(assignment_id, key_items, student_id=student_id, student_name=student_name,
                                  method=method, file_url=None, responses=stored, class_id=class_id)

    usage = {"teacher_id": assignment.get("teacher_id"), "work_order_id": f"GRADE-{assignment_id}"}
    # A student on the class list is already a token; anyone else's own name is taken out by the judge call.
    label = None if roster is not None and student_id else student_name
    with usage_context(agent="grade_judge", **usage):
        grades_list = _grade_responses(responses, key_items, student_name=label, roster=roster, marks=marks)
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
    # An overall manual mark cannot substitute for the writing rubric. Keep that response
    # on the review page even if the teacher only entered the other questions' marks.
    writing = {n: item for n, item in key_items.items() if item.get("analytic_rubric")}
    manual_scores = {int(number): value for number, value in scores.items()}
    for qnum, pts in {**dict.fromkeys(writing, 0), **manual_scores}.items():
        item = key_items.get(qnum)
        possible = item["points"] if item else max(float(pts), 1.0)
        if qnum in writing:
            grades_list.append({"question_number": qnum, "student_response": "", "correct_answer": item["correct_answer"],
                                "points_earned": 0, "points_possible": possible, "reason": "Score the writing rubric.",
                                "feedback": "Score the writing rubric.", "decided_by": "none", "ai_points": None,
                                "needs_review": True})
            continue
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

    status = "needs_review" if writing else "graded"
    submission_id = _store_submission(
        assignment_id, student_id, student_name, "manual",
        None, scores, None, None, status, None, _class_of(student_id, assignment),
    )
    _store_grades(submission_id, grades_list)
    if student_id and not writing:  # numeric teacher-entered marks can count immediately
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
        "status": status,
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


def judge_item(item: dict, read, verdict: dict) -> dict:
    """What the judge is given for one answer the rules left (``item`` from ``grading_key``)."""
    rules = scoring_rules(item["question"])
    exact = rules["case_sensitive"] or rules["punctuation_sensitive"]
    return {
        "n": item["question_number"],
        "question": item["question"].get("question_text") or "",
        "key": item["correct_answer"],
        "also_accept": item["acceptable_alternatives"],
        "scoring_notes": item["scoring_notes"],
        "points": item["points"],
        "student_answer": str(read).strip() if exact else tidy(read),
        **({"scoring_rules": rules} if exact or rules["require_units"] or rules.get("required_form") else {}),
        **({"criteria": verdict["criteria"]} if verdict.get("criteria") else {}),
        "asks": verdict.get("asks"),
        "value": verdict.get("value"),
    }


def judged_mark(got: dict | None, verdict: dict) -> tuple[float, str, bool, str]:
    """``(share, decided_by, needs_review, reason)`` for an answer the rules left. The teacher is asked to look
    at part credit, at anything the judge was unsure of, at a read in doubt, and at every answer to a two-part
    question that does not have both parts."""
    if not got:
        reason = " ".join(part for part in (NOT_JUDGED_REASON, verdict["reason"]) if part)
        return 0.0, "none", True, reason
    reason = " ".join(part for part in (got["reason"], verdict["reason"]) if part)
    review = verdict["needs_review"] or not got["sure"] or 0 < got["share"] < 1
    if verdict.get("asks") and got["share"] < 1:
        review = True
    return got["share"], "model", bool(review), reason


def _grade_responses(
    responses: dict,
    key_items: list[dict],
    confidence: dict | None = None,
    *,
    student_name: str | None = None,
    roster=None,
    pending: list[dict] | None = None,
    marks: dict[int, dict] | None = None,
) -> list[dict]:
    """Grade each answer. The rules decide what they can prove; everything else goes
    to one judge call for the whole copy, or, with a ``pending`` list, is added to it and
    left flagged for ``judge_stack``. An answer nothing could decide scores 0
    and is flagged, so it can never pass for a clean mark. With a ``roster``, every
    name on it is hidden from the judge the same way in the question, the key and the
    answer, so a key that is a name still matches."""
    decided: list[tuple[dict, object, float | None, dict]] = []
    for_judge: list[dict] = []
    for item in key_items:
        number = item["question_number"]
        read = responses.get(str(number), responses.get(number))
        read_conf = _read_confidence(confidence, number)
        # A pick from a Form's list is marked already; a writing rubric always waits for the teacher.
        given = (marks or {}).get(number)
        if (item.get("analytic_rubric") or item.get("review_criteria") or teacher_scored(item["question"])
                or item["question"].get("criteria")):
            given = None
        verdict = given or score_answer(item["question"], item, read, read_conf)
        decided.append((item, read, read_conf, verdict))
        if verdict["share"] is None:
            for_judge.append(judge_item(item, read, verdict))

    if roster is not None:
        for_judge = [roster.hide_all(item) for item in for_judge]
    if pending is not None:
        verdicts = {item["question_number"]: verdict for item, _, _, verdict in decided}
        pending.extend({**item, "verdict": {k: verdicts[item["n"]].get(k) for k in ("reason", "needs_review", "asks")}}
                       for item in for_judge)
        judged = {}
    else:
        judged = judge_answers(for_judge, student_label=student_name) if for_judge else {}

    grades = []
    for item, read, read_conf, verdict in decided:
        number = item["question_number"]
        share, decided_by, reason, review = (verdict["share"], verdict["decided_by"],
                                             verdict["reason"], verdict["needs_review"])
        if share is None:
            got = judged.get(number)
            if got and roster is not None:
                got = {**got, "reason": roster.restore(got["reason"])}
            share, decided_by, review, reason = judged_mark(got, verdict)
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
            "ai_points": None if item.get("analytic_rubric") or item.get("review_criteria") or teacher_scored(item["question"]) else points,
            "read_confidence": read_conf,
            "needs_review": bool(review),
        })
    return grades


def _marked_before(assignment_id: str, items: list[dict]) -> dict[int, list[dict]]:
    """Answers to these questions the teacher has already passed or marked by hand, so a paper scanned later is
    marked the way theirs were: ``{question: [{"answer", "mark", "label"}]}``."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT g.question_number, g.student_response, g.correct_answer, s.student_name,
                      g.points_earned / NULLIF(g.points_possible, 0) AS mark
               FROM grades g JOIN submissions s ON s.submission_id = g.submission_id
               WHERE s.assignment_id = %s::uuid AND g.question_number = ANY(%s)
                 AND (s.approved_at IS NOT NULL OR g.teacher_override) AND COALESCE(g.student_response, '') <> ''
                 AND NOT (s.submission_id::text = ANY(%s))
               ORDER BY g.teacher_override DESC, s.approved_at DESC NULLS LAST LIMIT 400""",
            (assignment_id, sorted({i["n"] for i in items}), sorted({i["submission_id"] for i in items})),
        )
        out: dict[int, list[dict]] = {}
        current = {i["n"]: i["key"] for i in items}
        for r in cur.fetchall():
            if r["mark"] is not None and r["correct_answer"] == current.get(r["question_number"]):
                out.setdefault(r["question_number"], []).append(
                    {"answer": r["student_response"], "mark": round(float(r["mark"]), 2), "label": r["student_name"]})
        return out
    finally:
        cur.close()
        conn.close()


def judge_stack(pending: list[dict]) -> int:  # noqa: C901 - one pass: judge, store, settle each paper
    """Judge what the rules left on a stack of scanned copies, question by question across the class, and put
    the marks on the stored papers. ``pending`` is every copy's list from ``grade_scan_pages``. A paper the
    teacher has approved, or a mark they set meanwhile, is left alone. Returns the number of answers marked."""
    sheets: dict[str, list[dict]] = {}
    for item in pending:
        sheets.setdefault(item["assignment_id"], []).append(item)
    marked = 0
    for assignment_id, items in sheets.items():
        assignment = _get_assignment(assignment_id) or {}
        with usage_context(agent="grade_judge", teacher_id=assignment.get("teacher_id"),
                           work_order_id=f"GRADE-{assignment_id}"):
            judged = judge_class([{**item, "key": (item["submission_id"], item["n"]), "key_answer": item["key"]}
                                  for item in items], before=_marked_before(assignment_id, items))
        model = _resolved_model(judge_model())
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            from src.lms_agents.tools.grade_review import lock_submissions
            lock_submissions(cur, ids={item["submission_id"] for item in items})
            for item in items:
                got = judged.get((item["submission_id"], item["n"]))
                if not got:
                    continue
                share, decided_by, review, reason = judged_mark(got, item["verdict"])
                points = round(share * float(item["points"]), 2)
                cur.execute(
                    """UPDATE grades g SET points_earned = %s, ai_points = %s, reason = %s, feedback = %s,
                              decided_by = %s, needs_review = %s
                       FROM submissions s WHERE s.submission_id = g.submission_id AND s.approved_at IS NULL
                         AND g.submission_id = %s::uuid AND g.question_number = %s
                         AND g.decided_by = 'none' AND NOT g.teacher_override""",
                    (points, points, reason, reason, decided_by, review, item["submission_id"], item["n"]),
                )
                marked += cur.rowcount
            for submission_id in {item["submission_id"] for item in items}:
                forced = any(item["forced"] for item in items if item["submission_id"] == submission_id)
                cur.execute("SELECT question_number, needs_review, decided_by FROM grades WHERE submission_id = %s::uuid "
                            "ORDER BY question_number", (submission_id,))
                rows = cur.fetchall()
                flagged = [r["question_number"] for r in rows if r["needs_review"]]
                used = any(r["decided_by"] == "model" for r in rows)
                cur.execute(
                    """UPDATE submissions SET status = %s, flagged_questions = %s,
                              grader = COALESCE(grader, '{}'::jsonb) || %s
                       WHERE submission_id = %s::uuid AND approved_at IS NULL""",
                    ("needs_review" if flagged or forced else "graded", Json(flagged),
                     Json({"judge": model if used else None}), submission_id),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()
    return marked
