"""Evidence Loop V1: group graded work into reteach recommendations."""
from __future__ import annotations

from collections import defaultdict
from typing import Optional
from uuid import uuid4

from src.lms_agents.tools.reteach_generator import build_reteach_artifacts


def analyze_assignment_misconceptions(assignment_id: str, teacher_id: str, class_id: Optional[str] = None) -> dict:
    """What one class's papers of a sheet say. A sheet can be printed for two classes, so the class is the one the teacher
    is looking at (`class_id`), else the sheet's own; the other class's papers are never read (decision 39)."""
    assignment = _fetch_assignment(assignment_id, teacher_id, class_id)
    if not assignment:
        raise ValueError("Assignment not found")
    if not assignment.get("class_id"):
        # misconception_events / reteach_recommendations.class_id are NOT NULL
        # and the inserts cast str(class_id)::uuid, so a class-less assignment
        # would otherwise fail deep inside the write with "None"::uuid.
        raise ValueError("Assignment is not attached to a class; reteach analysis needs a class")

    rows = _fetch_low_scoring_grades(assignment_id, str(assignment["class_id"]))
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        label = _label_for(row, assignment)
        grouped[label].append(row)

    groups = [_group_payload(label, items) for label, items in grouped.items()]
    groups.sort(key=lambda g: g["count"], reverse=True)
    topic = _topic_for(assignment)
    summary = _summary(topic, groups)
    artifacts = build_reteach_artifacts(topic, groups, assignment.get("subject"))

    _replace_events(assignment, grouped)
    recommendation = _store_recommendation(assignment, summary, groups, artifacts)
    _update_class_intelligence(assignment, groups)
    return recommendation


def latest_reteach_recommendations(class_id: str, teacher_id: str, limit: int = 10) -> list[dict]:
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT *
               FROM reteach_recommendations
               WHERE class_id = %s::uuid AND teacher_id = %s::uuid
               ORDER BY created_at DESC
               LIMIT %s""",
            (class_id, teacher_id, limit),
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        return rows
    finally:
        conn.close()


def serialize_recommendation(row: dict) -> dict:
    """Return the frontend-facing Evidence Loop shape from a DB row."""
    groups = row.get("student_groups_json") or []
    artifacts = row.get("recommended_artifacts_json") or []
    mini_lesson_move = None
    for artifact in artifacts:
        if isinstance(artifact, dict) and artifact.get("type") == "mini_lesson":
            moves = artifact.get("moves") or []
            mini_lesson_move = moves[0] if moves else artifact.get("title")
            break
    return {
        **row,
        "status": row.get("teacher_status"),
        "recommendation_json": {
            "summary": row.get("summary"),
            "class_need": {
                "students_needing_support": sum(int(g.get("count") or 0) for g in groups if isinstance(g, dict)),
            },
            "suggested_groups": groups,
            "reteach_plan": {"mini_lesson": mini_lesson_move},
            "generated_practice": artifacts,
            "evidence": row.get("evidence_json") or [],
        },
    }


def _fetch_assignment(assignment_id: str, teacher_id: str, class_id: Optional[str] = None) -> dict | None:
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT a.assignment_id, a.teacher_id, c.class_id, a.title,
                      a.output_template_id, a.standards_ids, a.questions,
                      c.subject, c.grade_level
               FROM assignments a
               LEFT JOIN classes c ON c.class_id = COALESCE(%s::uuid, a.class_id) AND c.teacher_id = a.teacher_id
               WHERE a.assignment_id = %s::uuid AND a.teacher_id = %s::uuid""",
            (class_id, assignment_id, teacher_id),
        )
        row = cur.fetchone()
        cur.close()
        return dict(row) if row else None
    finally:
        conn.close()


def _fetch_low_scoring_grades(assignment_id: str, class_id: Optional[str] = None) -> list[dict]:
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT g.grade_id, g.submission_id, g.question_number,
                      g.student_response, g.correct_answer, g.points_earned,
                      g.points_possible, g.feedback, s.student_id, s.student_name
               FROM grades g
               JOIN submissions s ON s.submission_id = g.submission_id
               JOIN assignments a ON a.assignment_id = s.assignment_id
               WHERE s.assignment_id = %s::uuid
                 AND (%s::uuid IS NULL OR COALESCE(s.class_id, a.class_id) = %s::uuid)
                 AND s.approved_at IS NOT NULL
                 AND COALESCE(g.points_earned, 0) < COALESCE(g.points_possible, 1) * 0.7
               ORDER BY g.question_number ASC, s.created_at ASC""",
            (assignment_id, class_id, class_id),
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        return rows
    finally:
        conn.close()


def _question_for(row: dict, assignment: dict) -> dict:
    qnum = row.get("question_number")
    for q in assignment.get("questions") or []:
        if isinstance(q, dict) and q.get("question_number") == qnum:
            return q
    return {}


def _label_for(row: dict, assignment: dict) -> str:
    q = _question_for(row, assignment)
    text = " ".join(str(x or "").lower() for x in [
        row.get("student_response"), row.get("feedback"), q.get("question_text"), q.get("standard_code"),
    ])
    subject = (assignment.get("subject") or "").lower()
    if "weather" in text and "erosion" in text:
        return "weathering_erosion_confusion"
    if "claim" in text and "evidence" in text:
        return "claim_evidence_confusion"
    if "graph" in text or "scale" in text:
        return "graph_or_scale_misread"
    if "fraction" in text or "denominator" in text:
        return "fraction_part_whole_confusion"
    if "math" in subject:
        return "procedure_or_computation_error"
    if "science" in subject:
        return "science_vocabulary_or_model_error"
    if "social" in subject or "history" in subject:
        return "source_context_or_evidence_gap"
    if "ela" in subject or "english" in subject:
        return "evidence_reasoning_gap"
    return "needs_targeted_reteach"


def _group_payload(label: str, items: list[dict]) -> dict:
    evidence = [str(i.get("student_response") or "").strip() for i in items if i.get("student_response")]
    students = [i.get("student_name") or (str(i.get("student_id")) if i.get("student_id") else "Student") for i in items]
    return {
        "label": label,
        "count": len(items),
        "students": sorted(set(students)),
        "evidence": evidence[:5],
        "recommended_action": _action_for(label),
        "confidence": min(0.95, 0.55 + len(items) * 0.08),
    }


def _action_for(label: str) -> str:
    actions = {
        "weathering_erosion_confusion": "Use side-by-side examples and a sort to separate breaking down from movement.",
        "claim_evidence_confusion": "Model claim, evidence, and reasoning with color-coded examples.",
        "graph_or_scale_misread": "Reteach how to read axes, units, and intervals before interpreting the trend.",
        "fraction_part_whole_confusion": "Use area models to reconnect numerator, denominator, and whole.",
        "procedure_or_computation_error": "Use worked examples and error analysis before independent practice.",
        "science_vocabulary_or_model_error": "Connect vocabulary to a diagram and have students revise explanations.",
        "source_context_or_evidence_gap": "Model sourcing and context before students cite evidence.",
        "evidence_reasoning_gap": "Use a sentence frame that links evidence to the claim.",
    }
    return actions.get(label, "Run a short reteach, then give a three-question check.")


def _topic_for(assignment: dict) -> str:
    standards = assignment.get("standards_ids") or []
    if standards:
        return str(standards[0])
    return assignment.get("title") or "recent exit ticket"


def _summary(topic: str, groups: list[dict]) -> str:
    if not groups:
        return f"No major reteach need detected for {topic}. Students who submitted work are mostly on track."
    top = groups[0]
    return (
        f"Main reteach need for {topic}: {top['count']} student response"
        f"{'' if top['count'] == 1 else 's'} show {top['label'].replace('_', ' ')}."
    )


def _replace_events(assignment: dict, grouped: dict[str, list[dict]]) -> None:
    from psycopg2.extras import Json
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM misconception_events WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid AND class_id = %s::uuid",
            (str(assignment["assignment_id"]), str(assignment["teacher_id"]), str(assignment["class_id"])),
        )
        for label, items in grouped.items():
            for item in items:
                q = _question_for(item, assignment)
                cur.execute(
                    """INSERT INTO misconception_events
                       (misconception_id, class_id, teacher_id, assignment_id,
                        submission_id, grade_id, student_id, question_number,
                        standard_code, subject, topic, misconception_label,
                        misconception_description, evidence_text, confidence,
                        recommended_action)
                       VALUES (%s, %s::uuid, %s::uuid, %s::uuid, %s::uuid, %s::uuid,
                               %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        str(uuid4()), str(assignment["class_id"]), str(assignment["teacher_id"]),
                        str(assignment["assignment_id"]), str(item["submission_id"]),
                        str(item["grade_id"]), str(item["student_id"]) if item.get("student_id") else None,
                        item.get("question_number"), q.get("standard_code"),
                        assignment.get("subject"), _topic_for(assignment), label,
                        label.replace("_", " "), item.get("student_response"),
                        min(0.95, 0.55 + len(items) * 0.08), _action_for(label),
                    ),
                )
        conn.commit()
        cur.close()
    finally:
        conn.close()


def _store_recommendation(assignment: dict, summary: str, groups: list[dict], artifacts: list[dict]) -> dict:
    from psycopg2.extras import Json, RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        evidence = [{"label": g["label"], "evidence": g["evidence"]} for g in groups]
        cur.execute(
            """INSERT INTO reteach_recommendations
               (recommendation_id, class_id, teacher_id, assignment_id, topic,
                summary, student_groups_json, recommended_artifacts_json,
                evidence_json, teacher_status, updated_at)
               VALUES (%s, %s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, 'draft', NOW())
               RETURNING *""",
            (
                str(uuid4()), str(assignment["class_id"]), str(assignment["teacher_id"]),
                str(assignment["assignment_id"]), _topic_for(assignment), summary,
                Json(groups), Json(artifacts), Json(evidence),
            ),
        )
        row = dict(cur.fetchone())
        conn.commit()
        cur.close()
        return row
    finally:
        conn.close()


def _update_class_intelligence(assignment: dict, groups: list[dict]) -> None:
    if not groups:
        return
    from psycopg2.extras import Json
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """UPDATE class_intelligence
               SET common_misconceptions = (
                   SELECT COALESCE(jsonb_agg(DISTINCT x), '[]'::jsonb)
                   FROM jsonb_array_elements(COALESCE(common_misconceptions, '[]'::jsonb) || %s::jsonb) AS t(x)
               ),
               last_updated = NOW()
               WHERE class_id = %s::uuid""",
            (Json([{"topic": _topic_for(assignment), "label": g["label"], "count": g["count"]} for g in groups[:5]]),
             str(assignment["class_id"])),
        )
        conn.commit()
        cur.close()
    finally:
        conn.close()
