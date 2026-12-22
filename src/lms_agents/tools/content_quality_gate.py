"""Content quality gate for launch artifacts."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

PASSING_SCORE = 80
REVIEW_SCORE = 60

# A repeat found since 2026-12-07 carries this on its issue. Before it, a sheet's own
# earlier versions counted, so an edited sheet whose question wording did not change
# "repeated" itself; a stored repeat without it is scored again (needs_rescore).
FRESHNESS_RULE = 2


def _reading_load(assignment, questions, issues):
    """Flag dense student prompts for review. This heuristic cannot certify reading level."""
    from src.lms_agents.tools.grade_levels import grade_label, grade_to_int
    wo = assignment.get("work_order")
    wo = wo if isinstance(wo, dict) else {}
    label = grade_label(assignment.get("grade_level") or wo.get("grade_level"))
    grade = 0 if label == "K-2" else grade_to_int(label)
    stems = [str(q.get("question_text") or q.get("prompt") or q.get("text") or "")
             for q in questions if isinstance(q, dict)]
    lengths = [(n, len(re.findall(r"[^\W\d_]+", text))) for n, text in enumerate(stems, 1) if text.strip()]
    if grade is None or not 0 <= grade <= 12 or not lengths:
        issues.append(_issue("grade_unverified", "warning", "Check reading load against the intended grade."))
        return 75
    # Only check student directions. Passages and the private script are separate.
    limit = 12 if grade <= 2 else 32 if grade <= 5 else 50 if grade <= 8 else 75
    dense = [str(n) for n, count in lengths if count > limit]
    if dense:
        issues.append(_issue("reading_load", "warning",
                             "Check long prompts for this grade. Review items " + ", ".join(dense) + "."))
        return 65
    return 85


def score_assignment_payload(assignment: dict, dna: dict | None = None, history: list[dict] | None = None) -> dict:
    """Pure scoring function used by the API and tests."""
    issues: list[dict] = []
    from src.lms_agents.tools.quiz_key import corrected_copy
    assignment = corrected_copy(assignment)
    questions = assignment.get("questions") or []
    answer_key = assignment.get("answer_key") or {}
    standards = assignment.get("standards_ids") or []
    file_paths = assignment.get("file_paths") or {}
    template = assignment.get("output_template_id") or ""

    standards_score = 100 if standards else 55
    if not standards:
        issues.append(_issue("standards_missing", "warning", "No standards are attached to this artifact."))

    grade_fit_score = _reading_load(assignment, questions, issues)

    style_match_score = _style_score(template, dna, issues)
    completeness_score = _completeness_score(assignment, questions, issues)
    answer_key_score = _answer_key_score(questions, answer_key, issues)
    if template == "quiz_test" and isinstance(answer_key, dict) and questions:
        from src.lms_agents.tools.quiz_key import key_issues
        if problems := key_issues({"questions": questions}, answer_key):
            answer_key_score = 0
            issues.append(_issue("assessment_key", "blocker", " ".join(problems[:4])))
        from src.lms_agents.tools.trust import assessment_hold
        if reason := assessment_hold(assignment):
            issues.append(_issue("assessment_review", "blocker", reason))
        if plan := (assignment.get("work_order") or {}).get("assessment_plan"):
            from src.lms_agents.tools.assessment_quality import assess
            report = assess(assignment.get("content_json") or {"questions": questions}, plan, answer_key)
            if report["issues"]:
                standards_score = 0
                issues.append(_issue("assessment_coverage", "blocker", " ".join(report["issues"][:4])))
            for note in report["advisories"][:5]:
                issues.append(_issue("assessment_design", "warning", note))
    freshness_score = _freshness_score(questions, history or [], issues)
    render_score = _render_score(assignment, file_paths, issues)

    scores = [
        standards_score,
        grade_fit_score,
        style_match_score,
        completeness_score,
        answer_key_score,
        freshness_score,
        render_score,
    ]
    overall = round(sum(scores) / len(scores))
    blockers = [i for i in issues if i["severity"] == "blocker"]
    if blockers:
        status = "failed"
    elif overall >= PASSING_SCORE:
        status = "passed"
    elif overall >= REVIEW_SCORE:
        status = "needs_review"
    else:
        status = "failed"

    return {
        "overall_score": overall,
        "standards_score": standards_score,
        "grade_fit_score": grade_fit_score,
        "style_match_score": style_match_score,
        "completeness_score": completeness_score,
        "answer_key_score": answer_key_score,
        "freshness_score": freshness_score,
        "render_score": render_score,
        "status": status,
        "issues": issues,
    }


def _issue(code: str, severity: str, message: str) -> dict:
    return {"code": code, "severity": severity, "message": message}


def _style_score(template: str, dna: dict | None, issues: list[dict]) -> int:
    if not dna:
        issues.append(_issue("dna_missing", "warning", "No classroom DNA summary is available yet."))
        return 70
    style = dna.get("style_json") or {}
    source_patterns = style.get("source_patterns") or {}
    preferred = set(style.get("preferred_formats") or [])
    preferred.update(source_patterns.get("artifact_type_distribution") or {})
    if not preferred:
        return 75
    if template in preferred or (template == "quiz_test" and "assessment" in preferred):
        return 95
    issues.append(_issue("style_partial", "info", "Artifact is usable, but not an obvious match to uploaded material shapes."))
    return 78


def _completeness_score(assignment: dict, questions: list, issues: list[dict]) -> int:
    if assignment.get("status") not in ("complete", "ready"):
        issues.append(_issue("not_complete", "blocker", "Artifact is not complete yet."))
        return 35
    if assignment.get("output_template_id") == "uploaded_resource":
        return 90
    if not questions and _is_library_artifact(assignment):
        # Hand-built library materials (slide decks, Worksheet Library sheets without
        # structured source JSON) are complete files, not question lists.
        return 90
    if not questions:
        issues.append(_issue("questions_missing", "blocker", "No questions or student-facing items were found."))
        return 30
    if len(questions) < 3:
        issues.append(_issue("too_short", "warning", "Artifact has fewer than three questions."))
        return 70
    return 95


def _answer_key_score(questions: list, answer_key: Any, issues: list[dict]) -> int:
    if not questions:
        return 65
    if not answer_key:
        issues.append(_issue("answer_key_missing", "blocker", "No answer key is attached."))
        return 35
    if isinstance(answer_key, dict):
        keys = answer_key.get("answer_key") or answer_key.get("answers") or []
    elif isinstance(answer_key, list):
        keys = answer_key
    else:
        keys = []
    if len(keys) < len(questions):
        issues.append(_issue("answer_key_partial", "warning", "Answer key has fewer entries than the question set."))
        return 68
    return 95


def _freshness_score(questions: list, history: list[dict], issues: list[dict]) -> int:
    texts = [str(q.get("question_text") or q.get("prompt") or q.get("text") or "") for q in questions if isinstance(q, dict)]
    digest = hashlib.sha256(json.dumps(texts, sort_keys=True).encode()).hexdigest()[:32]
    for h in history:
        if h.get("content_fingerprint") == digest:
            repeat = _issue("duplicate_content", "blocker", "This appears to repeat recently generated content.")
            repeat.update(rule=FRESHNESS_RULE,
                          repeats=str(h["assignment_id"]) if h.get("assignment_id") else None)
            issues.append(repeat)
            return 20
    if len(texts) != len(set(texts)):
        issues.append(_issue("duplicate_questions", "warning", "Some questions repeat inside this artifact."))
        return 70
    return 95


def _is_library_artifact(assignment: dict) -> bool:
    file_paths = assignment.get("file_paths")
    return isinstance(file_paths, dict) and file_paths.get("source") in ("library", "worksheet_library")


def _render_score(assignment: dict, file_paths: Any, issues: list[dict]) -> int:
    if assignment.get("output_format") == "file":
        if isinstance(file_paths, dict) and (file_paths.get("original_file") or file_paths.get("original_url")):
            return 95
        issues.append(_issue("file_missing", "blocker", "Uploaded file artifact has no stored file URL."))
        return 30
    if isinstance(file_paths, dict) and file_paths.get("error"):
        issues.append(_issue("render_error", "blocker", f"Renderer reported: {file_paths.get('error')}"))
        return 25
    if isinstance(file_paths, dict) and (
        file_paths.get("student_html") or file_paths.get("html") or file_paths.get("url")
        or file_paths.get("asset_url") or file_paths.get("slides_url")
    ):
        return 95
    issues.append(_issue("render_unverified", "warning", "No rendered preview was found."))
    return 72


def run_quality_for_assignment(assignment_id: str, teacher_id: str) -> dict:
    from src.lms_agents.tools.teacher_dna import get_class_dna

    assignment = _fetch_assignment(assignment_id, teacher_id)
    if not assignment:
        raise ValueError("Assignment not found")
    dna = get_class_dna(str(assignment["class_id"]), teacher_id) if assignment.get("class_id") else None
    history = _fetch_history(assignment)
    score = score_assignment_payload(assignment, dna=dna, history=history)
    return _store_score(assignment, score)


def _fetch_assignment(assignment_id: str, teacher_id: str) -> dict | None:
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT assignment_id, plan_id, class_id, teacher_id, title,
                      output_template_id, output_format, standards_ids, questions,
                      answer_key, qa_report, status, file_paths, approval_status, work_order, content_json, key_corrections
               FROM assignments
               WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid""",
            (assignment_id, teacher_id),
        )
        row = cur.fetchone()
        cur.close()
        return dict(row) if row else None
    finally:
        conn.close()


def _fetch_history(assignment: dict) -> list[dict]:
    """The teacher's recent sheets, leaving out this sheet and every version it was made
    from (`source_assignment_id`, back to the first). An edit, a change by message or a new
    look copies questions through word for word, so those versions are the sheet itself."""
    if not assignment.get("teacher_id"):
        return []
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """WITH RECURSIVE own(id, source, depth) AS (
                   SELECT assignment_id, source_assignment_id, 0
                     FROM assignments WHERE assignment_id = %s::uuid
                   UNION ALL
                   SELECT a.assignment_id, a.source_assignment_id, own.depth + 1
                     FROM assignments a JOIN own ON a.assignment_id = own.source
                    WHERE own.depth < 50
               )
               SELECT assignment_id, content_fingerprint
               FROM generation_history
               WHERE teacher_id = %s::uuid
                 AND assignment_id NOT IN (SELECT id FROM own)
               ORDER BY created_at DESC
               LIMIT 50""",
            (str(assignment["assignment_id"]), str(assignment["teacher_id"])),
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        return rows
    finally:
        conn.close()


def _store_score(assignment: dict, score: dict) -> dict:
    from psycopg2.extras import Json, RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """INSERT INTO content_quality_scores
               (assignment_id, plan_id, teacher_id, class_id, overall_score,
                standards_score, grade_fit_score, style_match_score,
                completeness_score, answer_key_score, freshness_score,
                render_score, status, issues_json, updated_at)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
               RETURNING *""",
            (
                str(assignment["assignment_id"]),
                str(assignment["plan_id"]) if assignment.get("plan_id") else None,
                str(assignment["teacher_id"]),
                str(assignment["class_id"]) if assignment.get("class_id") else None,
                score["overall_score"],
                score["standards_score"],
                score["grade_fit_score"],
                score["style_match_score"],
                score["completeness_score"],
                score["answer_key_score"],
                score["freshness_score"],
                score["render_score"],
                score["status"],
                Json(score["issues"]),
            ),
        )
        row = dict(cur.fetchone())
        conn.commit()
        cur.close()
        return row
    finally:
        conn.close()


def latest_quality_for_assignment(assignment_id: str, teacher_id: str) -> dict | None:
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT q.*
               FROM content_quality_scores q
               JOIN assignments a ON a.assignment_id = q.assignment_id
               WHERE q.assignment_id = %s::uuid AND a.teacher_id = %s::uuid
               ORDER BY q.created_at DESC
               LIMIT 1""",
            (assignment_id, teacher_id),
        )
        row = cur.fetchone()
        cur.close()
        return dict(row) if row else None
    finally:
        conn.close()


def needs_rescore(quality: dict | None) -> bool:
    """A stored score (a row or a pack's summary of one) that called the sheet a repeat
    before FRESHNESS_RULE: it may have matched the sheet's own earlier version."""
    if not isinstance(quality, dict):
        return False
    issues = quality.get("issues_json") or quality.get("issues") or []
    return any(isinstance(i, dict) and i.get("code") == "duplicate_content" and i.get("rule") != FRESHNESS_RULE
               for i in issues)


def current_quality(assignment_id: str, teacher_id: str) -> dict | None:
    """The sheet's latest score, scored again once when it is a repeat found by the old rule."""
    existing = latest_quality_for_assignment(assignment_id, teacher_id)
    if needs_rescore(existing):
        try:
            return run_quality_for_assignment(assignment_id, teacher_id)
        except ValueError:
            return existing
    return existing


def set_assignment_approval(assignment_id: str, teacher_id: str, status: str) -> dict:
    if status not in {"approved", "needs_changes", "regenerate", "unreviewed"}:
        raise ValueError("Invalid approval status")
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        if status == "approved":
            cur.execute(
                """SELECT status
                   FROM content_quality_scores
                   WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid
                   ORDER BY updated_at DESC, created_at DESC
                   LIMIT 1""",
                (assignment_id, teacher_id),
            )
            quality = cur.fetchone()
            if not quality or quality["status"] != "passed":
                conn.rollback()
                raise ValueError("Assignment must pass the quality gate before approval")
        cur.execute(
            """UPDATE assignments
               SET approval_status = %s,
                   approved_at = CASE WHEN %s = 'approved' THEN NOW() ELSE approved_at END
               WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid
               RETURNING assignment_id, approval_status, approved_at""",
            (status, status, assignment_id, teacher_id),
        )
        row = cur.fetchone()
        if not row:
            conn.rollback()
            raise ValueError("Assignment not found")
        conn.commit()
        cur.close()
        return dict(row)
    finally:
        conn.close()
