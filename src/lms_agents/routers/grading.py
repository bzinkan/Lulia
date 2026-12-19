"""Grading routes — submissions, grades, review."""
import asyncio
import os
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field, StrictInt

from src.lms_agents.crews.grading_crew import TYPED_METHOD, grade_digital_submission, grade_manual_submission
from src.lms_agents.tools import (classroom_work, grade_review, lulia_watchers, name_reader, paper_comments, plain_pages,
                                 storage)
from src.lms_agents.tools import same_answer, trouble_notes
from src.lms_agents.tools import private_files
from src.lms_agents.tools.gradebook import marks_on_papers, sheet_paper_possible, short_words
from src.lms_agents.tools.standards_match import lookup_standard_descriptions
from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403

router = APIRouter(prefix="", tags=["Grading"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _assert_assignment_owner(assignment_id: str, teacher_id: str, conn) -> None:
    cur = conn.cursor()
    cur.execute("SELECT teacher_id FROM assignments WHERE assignment_id = %s::uuid", (assignment_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")
    assert_owner_or_403(teacher_id, row[0])


def _assert_submission_owner(submission_id: str | UUID, teacher_id: str, conn) -> None:
    cur = conn.cursor()
    cur.execute(
        """SELECT a.teacher_id
           FROM submissions s
           JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE s.submission_id = %s::uuid""",
        (str(submission_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Submission not found")
    assert_owner_or_403(teacher_id, row[0])


def _assert_student_owner(student_id: Optional[str], teacher_id: str, conn) -> None:
    """A paper can only be recorded against the caller's own student."""
    if not student_id:
        return
    cur = conn.cursor()
    cur.execute(
        "SELECT c.teacher_id FROM students st JOIN classes c ON c.class_id = st.class_id "
        "WHERE st.student_id::text = %s",
        (str(student_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found")
    assert_owner_or_403(teacher_id, row[0])


def _assert_grade_owner(grade_id: str | UUID, teacher_id: str, conn) -> None:
    cur = conn.cursor()
    cur.execute(
        """SELECT a.teacher_id
           FROM grades g
           JOIN submissions s ON s.submission_id = g.submission_id
           JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE g.grade_id = %s::uuid""",
        (str(grade_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Grade not found")
    assert_owner_or_403(teacher_id, row[0])


@router.post("/submissions/upload")
async def upload_submission(teacher_id: str = Depends(require_teacher)):
    """Retired. This route sent a whole page, Name line included, to the reader
    (decision 10). A scan now goes through a batch, which blanks it first."""
    return JSONResponse(
        {"error": "Send scans through a scan batch (POST /scan-batches), which removes the Name line first."},
        status_code=410,
    )


class DigitalSubmission(BaseModel):
    assignment_id: str
    student_id: Optional[str] = None
    student_name: Optional[str] = None
    responses: dict  # {1: "answer", 2: "answer"}


@router.post("/submissions/digital")
async def digital_submission(
    req: DigitalSubmission,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Grade digital quiz responses."""
    _assert_assignment_owner(req.assignment_id, teacher_id, conn)
    _assert_student_owner(req.student_id, teacher_id, conn)
    result = grade_digital_submission(
        assignment_id=req.assignment_id,
        responses=req.responses,
        student_id=req.student_id,
        student_name=req.student_name,
    )
    return result


class ManualSubmission(BaseModel):
    assignment_id: str
    student_id: Optional[str] = None
    student_name: Optional[str] = None
    scores: dict  # {1: 5, 2: 3}


@router.post("/submissions/manual")
async def manual_submission(
    req: ManualSubmission,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Teacher enters scores directly."""
    _assert_assignment_owner(req.assignment_id, teacher_id, conn)
    _assert_student_owner(req.student_id, teacher_id, conn)
    result = grade_manual_submission(
        assignment_id=req.assignment_id,
        scores=req.scores,
        student_id=req.student_id,
        student_name=req.student_name,
    )
    return result


@router.get("/submissions/needs-review")
async def needs_review(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List papers flagged for the teacher."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT s.*, a.title as assignment_title
           FROM submissions s
           JOIN assignments a ON s.assignment_id = a.assignment_id
           WHERE s.status = 'needs_review' AND s.approved_at IS NULL
             AND a.teacher_id = %s::uuid
           ORDER BY s.created_at DESC""",
        (teacher_id,),
    )
    subs = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"submissions": subs}


@router.get("/submissions/{submission_id}")
async def get_submission(
    submission_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Get submission with grades."""
    _assert_submission_owner(submission_id, teacher_id, conn)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM submissions WHERE submission_id = %s", (str(submission_id),))
    sub = cur.fetchone()
    if not sub:
        cur.close()
        return JSONResponse({"error": "Submission not found"}, status_code=404)

    cur.execute(
        "SELECT * FROM grades WHERE submission_id = %s ORDER BY question_number",
        (str(submission_id),),
    )
    grades = [dict(r) for r in cur.fetchall()]
    cur.close()

    result = dict(sub)
    result["grades"] = grades
    return result


@router.get("/submissions")
async def list_submissions(
    assignment_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    class_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List the teacher's submissions, optionally filtered by assignment, status,
    and class/environment. A paper carries its own class (a sheet can be printed
    for two); older rows fall back to the sheet's. The JOIN gives teacher-scoping."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    conditions = ["a.teacher_id = %s::uuid"]
    params = [teacher_id]
    if assignment_id:
        _assert_assignment_owner(assignment_id, teacher_id, conn)
        conditions.append("s.assignment_id = %s::uuid")
        params.append(assignment_id)
    if status == "approved":
        conditions.append("s.approved_at IS NOT NULL")
    elif status == "ready":
        conditions.append("s.approved_at IS NULL AND s.status = 'graded'")
    elif status in ("needs_you", "needs_review"):
        conditions.append("s.approved_at IS NULL AND s.status <> 'graded'")
    elif status:
        conditions.append("s.status = %s")
        params.append(status)
    if class_id:
        conditions.append("COALESCE(s.class_id, a.class_id) = %s::uuid")
        params.append(class_id)
    where = f"WHERE {' AND '.join(conditions)}"
    params.append(limit)
    # Percentage is earned/possible across the submission's grades (NULL until
    # something is graded). GROUP BY the PK so `s.*` is legal in Postgres.
    # What is left on each paper, so the Review list can say why it waits (Phase 191): the questions nothing
    # could mark (they block approval, grade_review.open_questions) and the ones Lulia flagged to check. A mark
    # the teacher gives clears both. The class number orders a sheet's papers as its review queue does.
    cur.execute(
        f"SELECT s.*, a.title AS assignment_title, COALESCE(s.class_id, a.class_id) AS effective_class_id, "
        f"MIN(st.class_number) AS class_number, "
        f"COUNT(*) FILTER (WHERE s.approved_at IS NULL AND s.status IN ('graded', 'needs_review')) "
        f"OVER (PARTITION BY s.assignment_id, COALESCE(s.class_id, a.class_id)) AS sheet_waiting, "
        # Compute availability before the class-wide LIMIT. The first 500 papers can omit a sheet's approved ones.
        f"BOOL_OR(COUNT(*) FILTER (WHERE g.question_number IS NOT NULL AND g.points_possible > 0 AND g.points_earned IS NOT NULL) > 0 "
        f"AND s.approved_at IS NOT NULL AND s.student_id IS NOT NULL) "
        f"OVER (PARTITION BY s.assignment_id, COALESCE(s.class_id, a.class_id)) AS has_approved_item_marks, "
        f"ROUND(100.0 * SUM(g.points_earned) / NULLIF(SUM(g.points_possible), 0), 1) AS percentage, "
        f"ARRAY_AGG(g.question_number ORDER BY g.question_number) "
        f"  FILTER (WHERE g.decided_by = 'none' AND NOT g.teacher_override) AS open_questions, "
        f"ARRAY_AGG(g.question_number ORDER BY g.question_number) "
        f"  FILTER (WHERE g.needs_review AND NOT g.teacher_override AND g.decided_by IS DISTINCT FROM 'none') "
        f"  AS check_questions "
        f"FROM submissions s "
        f"JOIN assignments a ON s.assignment_id = a.assignment_id "
        f"LEFT JOIN students st ON st.student_id = s.student_id "
        f"LEFT JOIN grades g ON g.submission_id = s.submission_id "
        f"{where} GROUP BY s.submission_id, a.title, a.class_id ORDER BY s.created_at DESC LIMIT %s",
        params,
    )
    subs = [dict(r) for r in cur.fetchall()]
    for sub in subs:
        sub["review_state"] = grade_review.review_state(sub.get("status"), sub.get("approved_at"))
        sub["open_questions"] = [n for n in sub.get("open_questions") or [] if n is not None]
        sub["check_questions"] = [n for n in sub.get("check_questions") or [] if n is not None]
    cur.close()
    return {"submissions": subs}


# ---------------------------------------------------------------------------
# Review: a grade is a draft until the teacher approves it
# ---------------------------------------------------------------------------
class GradeChange(BaseModel):
    criterion_scores: Optional[dict[str, StrictInt]] = None
    points_earned: Optional[float] = None
    student_response: Optional[str] = Field(None, max_length=2000)


class ApproveMany(BaseModel):
    submission_ids: list[UUID] = Field(max_length=200)


class KeyFix(BaseModel):
    question_number: int
    correct_answer: str = Field(min_length=1, max_length=400)


def _review_queue(cur, sub: dict) -> list[str]:
    """Papers of this sheet and class still waiting, the ones that need the teacher first."""
    cur.execute(
        """SELECT s.submission_id::text
           FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
           LEFT JOIN students st ON st.student_id = s.student_id
           WHERE s.assignment_id = %s::uuid AND COALESCE(s.class_id, a.class_id) IS NOT DISTINCT FROM %s::uuid
             AND s.approved_at IS NULL
           ORDER BY (s.status = 'graded'), st.class_number NULLS LAST, s.created_at, s.submission_id""",
        (str(sub["assignment_id"]), sub["effective_class_id"]),
    )
    return [r["submission_id"] for r in cur.fetchall()]


def _next_sheet(cur, sub: dict, teacher_id: str) -> Optional[dict]:
    """Another sheet of this paper's class with papers still waiting, so finishing one sheet leads to the next
    (Phase 191). It is the top one on the Review list: the sheet whose newest paper came in last. Its first
    paper is the head of its own queue."""
    class_id = sub["effective_class_id"]
    if not class_id:
        return None
    cur.execute(
        """SELECT s.assignment_id::text AS assignment_id, a.title,
                  COUNT(*) FILTER (WHERE s.approved_at IS NULL) AS waiting
           FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE a.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid AND s.assignment_id <> %s::uuid
           GROUP BY s.assignment_id, a.title
           HAVING COUNT(*) FILTER (WHERE s.approved_at IS NULL) > 0
           ORDER BY MAX(s.created_at) DESC, s.assignment_id
           LIMIT 1""",
        (teacher_id, class_id, str(sub["assignment_id"])),
    )
    row = cur.fetchone()
    if not row:
        return None
    queue = _review_queue(cur, {"assignment_id": row["assignment_id"], "effective_class_id": class_id})
    if not queue:
        return None
    return {"assignment_id": row["assignment_id"], "title": row["title"], "waiting": len(queue), "first_id": queue[0]}


@router.get("/submissions/{submission_id}/review", dependencies=[Depends(private_files.file_session)])
async def review_submission(
    submission_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """One paper for the teacher: the scanned pages (name blanked), and for each
    question what Lulia read, the key, the mark and why."""
    _assert_submission_owner(submission_id, teacher_id, conn)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT s.submission_id::text, s.assignment_id::text, s.student_id::text, s.student_name, s.status,
                  s.class_id::text, COALESCE(s.class_id, a.class_id)::text AS effective_class_id,
                  s.approved_at, s.submission_method, s.grader, s.ocr_responses, a.title AS assignment_title,
                  a.questions, a.answer_key, a.content_json, a.key_corrections, c.name AS class_name
           FROM submissions s
           JOIN assignments a ON a.assignment_id = s.assignment_id
           LEFT JOIN classes c ON c.class_id = COALESCE(s.class_id, a.class_id)
           WHERE s.submission_id = %s::uuid""",
        (str(submission_id),),
    )
    sub = dict(cur.fetchone())
    items = grade_review.grading_key(sub)
    text_of = {item["question_number"]: item["question"].get("question_text") or "" for item in items}
    cur.execute(
        """SELECT grade_id::text, question_number, student_response, correct_answer, points_earned, points_possible,
                  ai_points, reason, decided_by, needs_review, teacher_override, read_confidence,
                  comment, comment_by, comment_basis, criterion_scores
           FROM grades WHERE submission_id = %s::uuid ORDER BY question_number""",
        (str(submission_id),),
    )
    questions = [{**dict(r), "question_text": text_of.get(r["question_number"], "")} for r in cur.fetchall()]
    from src.lms_agents.tools.answer_rules import rubric_applies
    rubric = (sub.get("content_json") or {}).get("analytic_rubric")
    for q in questions:
        if rubric_applies(rubric, q["question_number"]):
            q["analytic_rubric"] = rubric
        # the comment the student will read, if it still fits the mark (Phase 137)
        q.update(paper_comments.view(q))
        q.pop("comment_basis", None)
    if not sub["approved_at"] and sub["effective_class_id"]:
        matches = same_answer.paper_matches(cur, teacher_id, sub["assignment_id"], sub["effective_class_id"],
                                            sub["submission_id"], {item["question_number"]: item for item in items})
        for q in questions:
            q["same"] = matches.get(q["grade_id"])
    comments_class = paper_comments.class_of_paper(cur, str(submission_id))
    comments = {"on": paper_comments.comments_on(cur, comments_class), "class_id": comments_class}
    # Student slides from Google Classroom: what was typed in the steps, and the student's own copy.
    classroom = None
    if sub["submission_method"] == TYPED_METHOD:
        work = (sub.get("ocr_responses") or {}).get("work")
        for q in questions:
            q["work"] = (work or {}).get(str(q["question_number"])) or []
        classroom = classroom_work.paper_of(cur, str(submission_id)) or {"url": None, "note": None}
    cur.execute("SELECT DISTINCT page_number, storage_key FROM scan_pages WHERE submission_id = %s::uuid "
                "AND storage_key IS NOT NULL ORDER BY page_number", (str(submission_id),))
    bucket = os.environ.get("S3_BUCKET_SCANS", "lulia-scans")
    pages = [{"page": r["page_number"], "url": storage.presigned_get(bucket, r["storage_key"])} for r in cur.fetchall()]
    # A copy printed without codes: where its name is written, for the teacher alone (plain_pages, Phase 181).
    # It may be any of the teacher's students, since one stack can hold two classes (Phase 188).
    cur.execute("SELECT MIN(name_key) AS name_key, BOOL_OR(code = %s) AS plain, "
                "BOOL_OR(POSITION(%s IN COALESCE(note, '')) > 0) AS read_name FROM scan_pages "
                "WHERE submission_id = %s::uuid", (plain_pages.PLAIN, name_reader.READ, str(submission_id)))
    found = cur.fetchone() or {}
    name_key, plain = found.get("name_key"), bool(found.get("plain"))
    # Its student is the name Lulia read on it (Phase 189): the page shows the picture beside it, to check.
    read_name = bool(plain and sub.get("student_id") and found.get("read_name"))
    taken: list[str] = []
    if plain:                       # students who already have a paper of this sheet are not offered again
        cur.execute("SELECT DISTINCT student_id::text AS student_id FROM submissions WHERE assignment_id = %s::uuid "
                    "AND student_id IS NOT NULL AND submission_id <> %s::uuid",
                    (str(sub["assignment_id"]), str(submission_id)))
        taken = [r["student_id"] for r in cur.fetchall()]
    name_picture = None
    if name_key:
        try:
            name_picture = storage.presigned_get(bucket, name_key)
        except Exception:  # noqa: BLE001 - the paper is still shown without it
            name_picture = None
    queue = _review_queue(cur, sub)
    here = queue.index(sub["submission_id"]) if sub["submission_id"] in queue else -1
    after = [q for q in queue[here + 1:] + queue[:max(here, 0)] if q != sub["submission_id"]]
    paper_blockers = [] if sub.get("approved_at") else grade_review.blockers(cur, sub)
    still = [] if sub.get("approved_at") else grade_review.open_questions(cur, sub["submission_id"])
    # How far through this sheet's papers for this class the teacher is (Phase 136).
    cur.execute(
        """SELECT COUNT(*) AS papers, COUNT(*) FILTER (WHERE s.approved_at IS NOT NULL) AS reviewed
           FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE s.assignment_id = %s::uuid AND COALESCE(s.class_id, a.class_id) IS NOT DISTINCT FROM %s::uuid""",
        (str(sub["assignment_id"]), sub["effective_class_id"]),
    )
    progress = dict(cur.fetchone())
    next_sheet = _next_sheet(cur, sub, teacher_id)
    trouble = trouble_notes.paper_note(questions, items)      # for the teacher only (Phase 102)
    if trouble and trouble.get("focus"):
        try:
            words = lookup_standard_descriptions(cur, [trouble["focus"]["code"]], teacher_id=teacher_id, class_id=sub["effective_class_id"])
            trouble["focus"]["words"] = short_words(words.get(trouble["focus"]["code"]) or "") or None
        except Exception:  # noqa: BLE001 - wording is a help, never a failure
            pass
    # Where this paper's gradebook cell is, and a typed score, missing mark or excuse that covers it (Phase 149).
    book = marks_on_papers(cur, [sub["submission_id"]]).get(sub["submission_id"])
    if book and book["possible"] is None:
        book["possible"] = sheet_paper_possible(cur, book["class_id"], sub["assignment_id"])
    cur.close()
    earned = sum(float(q["points_earned"] or 0) for q in questions)
    possible = sum(float(q["points_possible"] or 0) for q in questions)
    for field in ("questions", "answer_key", "content_json", "key_corrections", "ocr_responses"):
        sub.pop(field, None)
    return {**sub, "review_state": grade_review.review_state(sub["status"], sub.get("approved_at")),
            "pages": pages, "name_picture": name_picture, "plain": plain, "taken": taken, "read_name": read_name,
            "classroom": classroom, "grades": questions, "blockers": paper_blockers, "trouble": trouble,
            "comments": comments, "gradebook": book,
            "earned": round(earned, 2),
            "possible": round(possible, 2), "percentage": round(earned / possible * 100, 1) if possible else None,
            "next_id": after[0] if after else None, "waiting": len(queue), "open_questions": still,
            "next_sheet": next_sheet,
            "progress": {"reviewed": int(progress["reviewed"]), "papers": int(progress["papers"])}}


@router.patch("/grades/{grade_id}")
async def change_grade(
    grade_id: UUID,
    body: GradeChange,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """The teacher sets a mark, corrects what Lulia read, or both. A corrected reading the rules cannot mark goes to
    the judge at once, marked the way the class's other answers to that question were (Phase 136)."""
    _assert_grade_owner(grade_id, teacher_id, conn)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        out = grade_review.change_grade(cur, str(grade_id), points=body.points_earned, read=body.student_response,
                                        criterion_scores=body.criterion_scores)
        lulia_watchers.touch(cur, teacher_id)
        conn.commit()
    except ValueError as exc:
        conn.rollback()
        raise HTTPException(status_code=422, detail=str(exc))
    finally:
        cur.close()
    pending = out.pop("pending", None) or []
    if pending:
        out["judged"] = await _judge_after(pending)
    return out


async def _judge_after(pending: list[dict]) -> int:
    """Run the judge on what a teacher's change left for it. A judge that cannot be reached leaves it flagged."""
    from src.lms_agents.crews.grading_crew import judge_stack
    try:
        return await asyncio.to_thread(judge_stack, pending)
    except Exception:  # noqa: BLE001 - the answers stay flagged for the teacher
        return 0


class SameAnswerMark(BaseModel):
    spread_id: UUID
    mode: Literal["paper", "group"]
    points: Decimal = Field(ge=0, allow_inf_nan=False)
    preview: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.post("/grades/{grade_id}/same")
def give_same_answer_mark(
    grade_id: UUID, body: SameAnswerMark, teacher_id: str = Depends(require_teacher), conn=Depends(get_db),
):
    with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            result = same_answer.give(cur, teacher_id, str(grade_id), spread_id=str(body.spread_id),
                                      mode=body.mode, points=body.points, preview=body.preview)
            lulia_watchers.touch(cur, teacher_id)
            return result
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except same_answer.Changed as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/grade-spreads/{spread_id}/undo")
def undo_same_answer_mark(spread_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            result = same_answer.undo(cur, teacher_id, str(spread_id))
            lulia_watchers.touch(cur, teacher_id)
            return result
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/review-questions/{assignment_id}")
def review_questions(
    assignment_id: UUID, class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db),
):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            return same_answer.questions(cur, teacher_id, str(assignment_id), str(class_id))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


def _approve_one(conn, submission_id: str, teacher_id: str, *, ready_only: bool = False) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        out = grade_review.approve(cur, submission_id, teacher_id, ready_only=ready_only)
        lulia_watchers.touch(cur, teacher_id)
        conn.commit()
        return out
    except grade_review.NotReady:
        conn.rollback()
        raise
    finally:
        cur.close()


@router.post("/submissions/approve")
async def approve_many(body: ApproveMany, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Approve several papers. One that is not ready is skipped and named, never forced."""
    approved, skipped = [], []
    for submission_id in body.submission_ids:
        _assert_submission_owner(submission_id, teacher_id, conn)
        try:
            _approve_one(conn, str(submission_id), teacher_id, ready_only=True)
            approved.append(str(submission_id))
        except grade_review.NotReady as exc:
            skipped.append({"submission_id": str(submission_id), "reasons": exc.reasons})
    return {"approved": approved, "skipped": skipped}


@router.post("/submissions/{submission_id}/approve")
async def approve_submission(submission_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The teacher approves this paper, so it counts."""
    _assert_submission_owner(submission_id, teacher_id, conn)
    try:
        return _approve_one(conn, str(submission_id), teacher_id)
    except grade_review.NotReady as exc:
        return JSONResponse({"error": str(exc), "blockers": exc.reasons}, status_code=409)


@router.post("/submissions/{submission_id}/reopen")
async def reopen_submission(submission_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Take an approved paper back to a draft."""
    _assert_submission_owner(submission_id, teacher_id, conn)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        out = grade_review.reopen(cur, str(submission_id))
        lulia_watchers.touch(cur, teacher_id)
        conn.commit()
    finally:
        cur.close()
    return out


@router.post("/assignments/{assignment_id}/key-fix")
async def fix_answer_key(assignment_id: UUID, body: KeyFix, teacher_id: str = Depends(require_teacher),
                         conn=Depends(get_db)):
    """The key was wrong: use this answer and mark the waiting papers again: the rules first, then the judge for what
    they cannot settle, so a fixed key leaves nothing for the teacher to mark by hand (Phase 136)."""
    _assert_assignment_owner(str(assignment_id), teacher_id, conn)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        out = grade_review.fix_key(cur, str(assignment_id), body.question_number, body.correct_answer)
        lulia_watchers.touch(cur, teacher_id)
        conn.commit()
    except LookupError as exc:
        conn.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        conn.rollback()
        raise HTTPException(status_code=422, detail=str(exc))
    finally:
        cur.close()
    pending = out.pop("pending", None) or []
    out["judged"] = await _judge_after(pending) if pending else 0
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("""SELECT COUNT(*) AS n FROM grades g JOIN submissions s ON s.submission_id = g.submission_id
                       WHERE s.assignment_id = %s::uuid AND s.approved_at IS NULL AND g.question_number = %s
                         AND g.decided_by = 'none' AND NOT g.teacher_override""",
                    (str(assignment_id), body.question_number))
        out["still_yours"] = cur.fetchone()["n"]
    finally:
        cur.close()
    return out
