"""Reuse a unit's planning guidance only for a verified, still-generating material."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
import json
import logging
from uuid import UUID

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import db, lesson_collection, pedagogy_director, roster_privacy, week_focus

log = logging.getLogger(__name__)

# Select teaching constraints, never the planner's free-form notes, class intelligence,
# suggested names, lesson/video instructions, KB excerpts or reference examples.
_SECTIONS = {
    "content_scope": ("in_scope_domains", "out_of_scope_domains", "grade_specific_notes"),
    "developmental_constraints": (
        "cognitive_stage", "attention_span_min", "max_reading_level_lexile",
        "max_sentence_length_words", "working_memory_instruction_cap", "caps_apply_to", "caps_exempt",
    ),
    "layout_directives": (
        "min_font_size_pt", "body_font_size_pt", "min_whitespace_pct", "answer_box_min_height_in",
        "every_question_needs_image", "mascot_required", "equation_orientation", "handwriting_lines_required",
    ),
    "content_rules": (
        "allowed_tier_3_terms", "banned_terms", "word_problem_contexts_allowed",
        "word_problem_contexts_banned", "subject_specific_requirements",
    ),
}


def _field(value):
    # Only the schema's constraints can cross into the next prompt. Do not
    # forward unknown nested objects even under a permitted planner key.
    if value is None or isinstance(value, (str, int, float)):
        return value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    raise ValueError("Malformed unit guidance")


def _project(data, order, roster):
    grade, subject = str(order["grade_level"]), order["subject"]
    source = data["pedagogy_brief"]
    pack = pedagogy_director.load_pack(grade, subject)
    if (not pack or not isinstance(source, dict) or not source.get("_pack_id")
            or source["_pack_id"] != pack["_pack_id"] or source["_pack_id"] != data["pedagogy_pack_id"]
            or str(source.get("grade_level", grade)) != grade):
        return None
    # A planner sometimes canonicalizes "Math" to "Mathematics". Neither the actual
    # class nor its approved subject may change, even within one subject family.
    if source.get("subject", subject) != subject:
        canonical = pedagogy_director.load_pack(grade, source["subject"])
        if not canonical or canonical["_pack_id"] != pack["_pack_id"]:
            return None
    if order["output_template_id"] in source.get("template_recommendation", {}).get("banned_for_this_task", []):
        return None
    brief = {}
    for key, fields in _SECTIONS.items():
        section = source.get(key, {})
        brief[key] = {k: _field(section[k]) for k in fields if k in section}
    if not brief["developmental_constraints"] and not brief["content_scope"]:
        return None
    tiers = source.get("content_rules", {}).get("vocabulary_tier_caps", {})
    if tiers:
        brief["content_rules"]["vocabulary_tier_caps"] = {
            k: _field(tiers[k]) for k in ("tier_1_pct", "tier_2_pct", "tier_3_pct") if k in tiers}
    for key in ("hard_bans_inherited", "assessment_modes_banned", "assessment_modes_preferred", "scaffolds_required"):
        if key in source:
            brief[key] = _field(source[key])
    # The snapshot can be yesterday's lesson for a warm-up. The signed sequence
    # includes only the permitted days for an early quiz or study guide.
    lesson = order["lesson_collection"]
    goals = lesson["objectives"]
    topic = order.get("topic")
    if order.get("unit_sequence"):
        goals = [g for day in order["unit_sequence"] for g in day["objectives"]]
        topic = " / ".join(day["topic"] for day in order["unit_sequence"] if day.get("topic"))
    elif order.get("delivery") == "student_slides":
        topic = next(day["topic"] for day in data["daily_plans"] if day["day"] == lesson["day"])
    elif order["output_template_id"] == "warm_up" and (topic or "").startswith("Earlier skills students need before: "):
        goals = [topic]
    if not goals or not topic:
        return None
    brief.update(
        grade_level=grade, subject=subject, grade_band=pack["grade_band"],
        _grade_band=pack["grade_band"], _pack_id=pack["_pack_id"], pack_id=pack["_pack_id"],
        question_count=order["question_count"],
        template_recommendation={"primary": order["output_template_id"]},
        topic_scope={"topic": topic, "includes": goals,
                     "excludes": _field(source.get("topic_scope", {}).get("excludes", []))},
    )
    # Use the current trusted pack's instructional guidance, not the unit writer's example.
    brief = week_focus.scrub_students(roster.hide_all(brief))
    brief["_instructional_design"] = {k: deepcopy(v) for k, v in pack["instructional_design"].items() if k != "example"}
    return pedagogy_director.fit_brief_to_sheet(brief, order)


def _verified(data, order, assignment_id):
    from src.lms_agents.crews import planning_crew

    if (data["day_shape"]["package_request"]["mode"] != "unit" or data.get("reader_lesson_date")
            or data.get("humanities_days") or not data.get("pedagogy_brief")
            or data["subject"] != order["subject"] or data["grade_level"] != order["grade_level"]):
        return False
    progress = data["generation_progress"]
    slots = progress["materials"]
    # Rebuild the same approved work orders as prepare_plan_materials and retry.
    # A length or template match alone cannot distinguish two days or a stale edit.
    built = planning_crew._build_plan_work_orders(
        order["plan_id"], data, order["class_id"], order["teacher_id"], data["subject"], data["grade_level"])
    if (len(slots) != len(built) or progress["total"] != len(built)
            or progress["build_sig"] != planning_crew.build_signature(built)):
        return False
    ids = [job["assignment_id"] for job in slots]
    if len(set(ids)) != len(ids) or assignment_id not in ids:
        return False
    i = ids.index(assignment_id)
    slot = slots[i]
    if (slot.get("source") not in {"generate", "generate_fallback", "retry"}
            or slot["day"] != built[i]["day"] or slot["template"] != built[i]["template"]):
        return False
    expected = built[i]["work_order"]
    actual = json.dumps(order, sort_keys=True)
    if actual == json.dumps(expected, sort_keys=True, default=str):
        return True
    if slot["source"] != "retry":
        return False
    from src.lms_agents.tools.pack_changes import legacy_retry_schedule
    replacement = legacy_retry_schedule(data, slot, expected)
    return actual == json.dumps(replacement, sort_keys=True, default=str)


def for_order(work_order: dict) -> dict | None:
    """Fall back to the regular material brief for anything outside an approved unit."""
    if not isinstance(work_order, dict) or work_order.get("package_mode") != "unit":
        return None
    if (not isinstance(work_order.get("output_template_id"), str)
            or not work_order.get("lesson_collection") or work_order.get("source_assignment_id")
            or work_order.get("prepared") or work_order.get("quarantined") or work_order.get("week_version_profile")
            or work_order.get("output_template_id") not in lesson_collection.ADAPTABLE | {"vocab_cards"}):
        return None
    try:
        # owned_job established this principal after checking the signed callback.
        # Never set the teacher scope from a caller-supplied work order.
        actor, teacher = db._principal.get()
        if actor != "teacher" or not teacher or teacher != work_order["teacher_id"]:
            return None
        plan_id, class_id = (str(UUID(work_order[k])) for k in ("plan_id", "class_id"))
        with closing(db.get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """SELECT p.plan_data, a.assignment_id::text AS assignment_id
                   FROM lesson_plans p JOIN classes c ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id
                   JOIN assignments a ON a.plan_id=p.plan_id AND a.class_id=p.class_id AND a.teacher_id=p.teacher_id
                   WHERE p.teacher_id=%s AND p.class_id=%s AND p.plan_id=%s
                     AND p.status='generating' AND p.approved_at IS NOT NULL AND c.archived_at IS NULL
                     AND c.grade_level=%s AND c.subject=%s
                     AND a.work_order_id=%s AND a.status='generating'
                     AND a.prepared_at IS NULL AND a.source_assignment_id IS NULL LIMIT 2""",
                (teacher, class_id, plan_id, work_order["grade_level"], work_order["subject"], work_order["work_order_id"]),
            )
            rows = cur.fetchall()
            if len(rows) != 1:
                return None
            row = rows[0]
            roster = roster_privacy.load_roster(cur, teacher)
        if _verified(row["plan_data"], work_order, row["assignment_id"]):
            return _project(row["plan_data"], work_order, roster)
    except Exception as exc:
        log.warning("Unit guidance unavailable (%s). Using the material brief.", type(exc).__name__)
    return None
