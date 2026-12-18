"""One class-level question worth reviewing. No model call and no student work in the response."""
from __future__ import annotations

import re

from src.lms_agents.tools import class_materials, class_pacing, class_standards, class_summary, class_summary_readings
from src.lms_agents.tools.answer_rules import grading_key
from src.lms_agents.tools.lulia_ask import _FINISHED, _MATERIAL, _own_class
from src.lms_agents.tools.roster_privacy import TOKEN_RE, load_roster


def _candidates(cur, teacher_id, class_id, assignment_id):
    if not _own_class(cur, teacher_id, class_id):
        raise LookupError("Class not found.")
    args = {"teacher": teacher_id, "class": class_id, "sheet": assignment_id}
    if assignment_id:
        # Opening an older material is an explicit request. Never fall back to a different sheet.
        cur.execute(f"SELECT a.assignment_id::text AS id FROM assignments a "
                    f"WHERE a.assignment_id = %(sheet)s::uuid AND {_MATERIAL}", args)
        sheet = cur.fetchone()
        if not sheet:
            raise LookupError("Material not found in this class.")
        return [sheet["id"]]
    cur.execute(
        f"""SELECT a.assignment_id::text AS id
              FROM assignments a JOIN submissions s USING (assignment_id)
             WHERE {_FINISHED} AND COALESCE(s.class_id, a.class_id) = %(class)s::uuid
               AND s.approved_at >= NOW() - INTERVAL '30 days' AND s.student_id IS NOT NULL
             GROUP BY a.assignment_id ORDER BY MAX(s.approved_at) DESC, a.assignment_id LIMIT 3""", args)
    return [row["id"] for row in cur.fetchall()]


def _text(value, roster, limit=180):
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if re.search(r"@|://|www\.|(?:\d[ ().-]*){7}|\b(?:student|school)\s*(?:id|number)\b", text, re.I):
        return ""
    return TOKEN_RE.sub("a student", roster.hide(text))[:limit]


def _standard(cur, class_id, code, roster):
    """Only the marked question can supply a code. Resolve it in the class's own catalog."""
    if not isinstance(code, str) or not code or _text(code, roster, 60) != code:
        return None, ""
    info = class_standards._class_info(cur, class_id)
    found = class_pacing._standards(cur, info, [code], target=True) or class_pacing._standards(cur, info, [code], target=False)
    if code not in found:
        return None, ""
    return code, _text(class_standards.topic_from_wording(found[code]["description"]), roster)


def _related(cur, teacher_id, class_id, assignment_id, code, roster):
    if not code:
        return None
    cur.execute(
        f"""SELECT a.assignment_id::text, a.title, a.version, a.output_template_id,
                   a.work_order->>'delivery' AS delivery, a.work_order->>'sheet_job' AS job
              FROM assignments a
             WHERE {_MATERIAL} AND a.assignment_id <> %(sheet)s::uuid
               AND a.source_assignment_id IS DISTINCT FROM %(sheet)s::uuid
               AND a.output_template_id IN ('warm_up', 'exit_ticket', 'worksheet', 'study_guide', 'slide_deck')
               AND (a.standards_ids ? %(code)s OR a.questions @> jsonb_build_array(
                    jsonb_build_object('standard_code', %(code)s::text)))
             ORDER BY a.output_template_id = 'warm_up' DESC, a.created_at DESC, a.assignment_id LIMIT 1""",
        {"class": class_id, "teacher": teacher_id, "sheet": assignment_id, "code": code})
    row = cur.fetchone()
    if not row:
        return None
    kind = class_materials.kind_of(row["output_template_id"], row["delivery"], row["job"])
    label = class_materials.label_of(kind)
    return {"assignment_id": row["assignment_id"], "title": _text(row["title"], roster) or label,
            "version": row["version"], "label": label}


def _insight(cur, teacher_id, class_id, summary, question, shared):
    aid, number = summary["assignment_id"], question["n"]
    cur.execute(
        f"""SELECT a.version, a.work_order->>'topic' AS topic, a.questions,
                   jsonb_build_object('questions', a.content_json->'questions') AS content_json
              FROM assignments a WHERE a.assignment_id = %(sheet)s::uuid AND {_MATERIAL}""",
        {"class": class_id, "teacher": teacher_id, "sheet": aid})
    row = cur.fetchone()
    if not row:
        return None
    # Never send a summary object, a key, or anything a learner wrote to a card or a generation request.
    source = next((item["question"] for item in grading_key(row) if item["question_number"] == number), {})
    roster = load_roster(cur, teacher_id)
    code, wording = _standard(cur, class_id, source.get("standard_code"), roster)
    stem = _text(source.get("question_text"), roster, 240)
    # A legacy warm-up can have a teacher-only note containing an example response.
    topic = _text((row["topic"] or "").partition("(Write new practice on this mistake:")[0], roster)
    focus = _text(source.get("skill"), roster) or wording or topic or stem
    if not focus:
        return None
    # A plan uses the authored skill or a catalog description, never a model's
    # explanation of a learner's answer or a copy of the original question.
    planning = {}
    skill = next((s for s in summary.get("skills", []) if s.get("follow_up") == number), None)
    plan_focus = _text(source.get("skill"), roster) or wording
    if skill and skill.get("planning_evidence") and plan_focus:
        planning = {"planning_evidence": skill["planning_evidence"], "planning_focus": plan_focus}
    if shared and shared.get("label"):
        label = class_summary_readings.clean_label(shared["label"], roster)
        if label and _text(label, roster) == label and not any(
                text and text.casefold() in label.casefold() for text in (shared["wrote"], question["key"])):
            focus = f"{focus} · {label}"
    return {
        **planning,
        "assignment_id": aid, "title": _text(summary["title"], roster) or "Class material", "version": row["version"],
        "counted": summary["counted"], "waiting": summary["waiting"]["needs"] + summary["waiting"]["ready"],
        "question_number": number, "marked": question["marked"], "lost_points": question["marked"] - question["right"],
        "shared_count": shared["students"] if shared else 0, "standard_code": code,
        "question_text": stem or None, "focus": focus,
        "related": _related(cur, teacher_id, class_id, aid, code, roster),
    }


def review_insight(cur, teacher_id, class_id, assignment_id=None, *, question_number=None):
    """Return the first eligible recent sheet's strongest question, or the requested selection."""
    for aid in _candidates(cur, teacher_id, class_id, assignment_id):
        summary = class_summary_readings.read_summary(cur, teacher_id, aid, class_id)
        questions = summary["questions"]
        pick = class_summary.review_priority(questions)
        if question_number is not None and (not pick or pick[0]["n"] != question_number):
            # A teacher can follow a skill-specific link in addition to the class-wide priority.
            # The question still has to be recommended on the latest approved results.
            if not any(s.get("follow_up") == question_number for s in summary.get("skills") or []):
                return None
            pick = class_summary.review_priority([q for q in questions if q["n"] == question_number])
        if pick:
            result = _insight(cur, teacher_id, class_id, summary, *pick)
            if result:
                return result
    return None


def intervention_focus(cur, teacher_id, class_id, assignment_id, question_number):
    """Recheck the exact selection at Create time. A stale or incomplete selection never picks another question."""
    if not assignment_id or type(question_number) is not int or question_number < 1:
        return None
    return review_insight(cur, teacher_id, class_id, assignment_id, question_number=question_number)
