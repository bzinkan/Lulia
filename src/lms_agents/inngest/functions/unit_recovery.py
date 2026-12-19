"""One pre-publication repair for original, approved unit question sheets."""
from __future__ import annotations

import re
from copy import deepcopy

from psycopg2.extras import Json


def eligible(order: dict) -> bool:
    from src.lms_agents.tools.lesson_collection import ADAPTABLE

    return (order.get("package_mode") == "unit" and bool(order.get("lesson_collection"))
            and order.get("output_template_id") in ADAPTABLE | {"vocab_cards"}
            and not any(order.get(k) for k in (
                "prepared", "quarantined", "source_assignment_id", "week_version_profile",
                "browser_material", "interactive_template_id", "reader_source", "humanities_activity")))


def problem(order: dict, result: dict) -> str | None:
    """Catch structural store failures and hard QA holds, never minor review notes."""
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools import lesson_tables, week_figures

    content, key, qa = result.get("content") or {}, result.get("rubric") or {}, result.get("qa") or {}
    questions = content.get("questions")
    if not isinstance(questions, list) or len(questions) != order["question_count"]:
        return "question_count"
    if crew._package_key_issues(order, content, key):
        return "assessment_key"
    if lesson_tables.issue(order, content):
        return "lesson_record"
    if week_figures.letter_problems(content)[0]:
        return "figure_letters"
    if any(isinstance(d, dict) and d.get("severity") == "blocking" for d in qa.get("defects") or ()):
        return "blocking"
    checks = qa.get("checks") or {}
    if any(isinstance(checks.get(k), dict) and checks[k].get("pass") is False for k in crew.QA_FIXED_CHECKS):
        return "fixed_check"
    return None


def _stem_leaks(draft):
    blockers = [d for d in (draft.get("qa") or {}).get("defects") or []
                if isinstance(d, dict) and d.get("severity") == "blocking"]
    if not blockers or any(d.get("kind") != "answer_given_away" or type(d.get("question")) is not int
                           or d.get("repair_fields") or d.get("help_field") for d in blockers):
        return []
    return blockers


def shared_given_repair(order, latest):
    """A student can see the record and every other slide. Keep their givens.

    If the checker explicitly cites a different item, changing that item would
    still leave the answer on the record. Ask for reasoning on the affected
    question only, starting with the most recent independently checked draft.
    """
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools import lesson_collection

    if (order.get("delivery") != "student_slides" or not eligible(order)
            or not lesson_collection.table_fields(order["lesson_collection"]).get("record")
            or not (leaks := _stem_leaks(latest)) or problem(order, latest) != "blocking"
            or crew.revision_targets(latest["qa"]) != {d["question"] for d in leaks}):
        return None
    numbers = {q.get("question_number") for q in latest["content"]["questions"]}
    if numbers != set(range(1, order["question_count"] + 1)):
        return None
    notes = []
    for defect in leaks:
        number = defect["question"]
        refs = re.findall(r"\b(?:questions?|items?|Q)\s*(\d{1,3})\b(?:\s*(?:[-–—]|to|through)\s*(\d{1,3})\b)?",
                          str(defect.get("what")), re.I)
        if number not in numbers or not any(1 <= int(a) <= int(b or a) <= len(numbers)
                                            and not int(a) <= number <= int(b or a) for a, b in refs):
            return None
        notes.append(f"Question {number}: {defect['what']}")
    return "\n".join(notes) + (
        "\nRepair ONLY the question(s) at the start of these findings and their keys. "
        "The approved table and other questions are visible, so a printed value cannot be the answer. "
        "Keep the same skill, diagram, context, difficulty, points and response type. Ask for a short "
        "inference or calculation using the given values. Choose a new result and reasoning not shown "
        "or assessed elsewhere. Check every other question and the shared record. Include the givens "
        "needed on this slide and update the answer, accepted forms, scoring notes and solution work.")


def warm_up_repair(order, latest):
    """The best score may predate a successful scaffold repair and its new stem findings.

    Only remove a redundant scale from a unit-choice task. The two lengths, the approved
    source and the exact grid must independently agree. The resulting draft still needs QA.
    """
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools import rectangle_plate

    if (order.get("output_template_id") != "warm_up" or order.get("delivery")
            or not (leaks := _stem_leaks(latest)) or problem(order, latest) != "blocking"):
        return None
    checks = latest["qa"].get("checks") or {}
    if any(isinstance(checks.get(k), dict) and checks[k].get("pass") is False for k in crew.QA_FIXED_CHECKS):
        return None
    shared = order.get("lesson_collection") or {}
    dimensions = rectangle_plate.dimensions(shared)
    if not dimensions:
        return None
    unit, rows = dimensions
    content = deepcopy(latest["content"])
    questions = {q["question_number"]: q for q in content["questions"]}
    if not all(re.search(r"\b(?:which|what) unit\b", str(questions.get(d["question"], {}).get("question_text")), re.I)
               and re.search(r"\bunits?\b", str(d.get("what")), re.I) for d in leaks):
        return None
    scale = f"Each cell edge represents 1 {unit}; each cell represents 1 {unit}²."
    if scale not in str(shared.get("caption") or ""):
        return latest, None
    for defect in leaks:
        q = questions.get(defect["question"])
        if not q or q.get("question_type") != "short_answer":
            return latest, None
        visual = q.get("visual") or {}
        if not isinstance(visual, dict) or visual.get("type") != "rectangle_grid" or visual.get("compare"):
            return latest, None
        name, length, width = visual["name"], visual["columns"], visual["rows"]
        if (name, length, width) not in rows or visual.get("unit") != unit:
            return latest, None
        text = q.get("question_text") or ""
        given, separator, task = text.partition(" " + scale + " ")
        lengths = re.fullmatch(rf"{re.escape(name)} is {length} ([a-z]+) long and {width} ([a-z]+) wide\.", given, re.I)
        ask = re.match(rf"Which unit belongs with {re.escape(name)}[’']s (perimeter|area)\?", task, re.I)
        if (not separator or not ask or not lengths or scale in task
                or any(rectangle_plate._unit(word.lower()) != unit for word in lengths.groups())):
            return latest, None
        # Require the reviewer to cite the very clause being removed for this question.
        clause = scale.rstrip(".").split("; ")[0 if ask[1].lower() == "perimeter" else 1]
        if clause.casefold() not in str(defect.get("what") or "").casefold():
            return latest, None
        q["question_text"] = given + " " + task
    return latest, content


def claim(order: dict, aid: str, *, review=False) -> bool:
    """Commit before any recovery call. A crash after this point must never spend twice.

    Only a new untouched row has empty files. Both publication and the normal terminal
    failure callback replace this temporary marker with their actual result.
    """
    from src.lms_agents.tools import db, pack_changes, unit_brief
    from src.lms_agents.tools.google_integration_sync import transaction

    actor, owner = db._principal.get()
    if not eligible(order) or actor != "teacher" or not owner or owner != order.get("teacher_id"):
        return False
    # A successful structural recovery may still have minor findings. A review
    # claim cannot be re-used by either step, even after a worker crash.
    prior = Json({"unit_recovery_claim": 1} if review else {})
    marker = {"unit_review_claim" if review else "unit_recovery_claim": 1}
    with transaction() as cur:
        cur.execute(
            """SELECT p.plan_data, a.work_order_id, a.work_order, a.assigned_date, a.output_template_id, a.status
                 FROM assignments a JOIN lesson_plans p
                   ON a.plan_id=p.plan_id AND a.teacher_id=p.teacher_id AND a.class_id=p.class_id
                 JOIN classes c ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id
                WHERE a.assignment_id=%s AND p.teacher_id=%s AND p.class_id=%s AND p.plan_id=%s
                  AND p.status='generating' AND p.approved_at IS NOT NULL
                  AND c.archived_at IS NULL AND c.grade_level=%s AND c.subject=%s
                  AND a.version=1 AND a.source_assignment_id IS NULL AND a.prepared_at IS NULL
                  AND a.approved_at IS NULL AND a.approval_status='unreviewed' AND a.shared_at IS NULL
                  AND a.visibility='private' AND a.key_corrections='{}'::jsonb AND COALESCE(a.use_count,0)=0
                  AND a.status='generating' AND COALESCE(a.file_paths,'{}'::jsonb) IN ('{}'::jsonb,%s::jsonb)
                FOR NO KEY UPDATE OF a FOR SHARE OF p,c""",
            (aid, owner, order["class_id"], order["plan_id"], order["grade_level"], order["subject"], prior),
        )
        row = cur.fetchone()
        if not row or not pack_changes._matches_retry_order(row, order):
            return False
        data = row["plan_data"]
        try:
            if not unit_brief._verified(data, order, aid):
                return False
            slot = next(m for m in data["generation_progress"]["materials"] if m["assignment_id"] == aid)
            if slot.get("source") not in ("generate", "generate_fallback") or slot.get("revision_action"):
                return False
        except (KeyError, ValueError, TypeError, AttributeError, IndexError, StopIteration):
            return False
        cur.execute("""UPDATE assignments SET file_paths=%s
                       WHERE assignment_id=%s AND teacher_id=%s AND class_id=%s AND plan_id=%s
                         AND status='generating' AND COALESCE(file_paths,'{}'::jsonb) IN ('{}'::jsonb,%s::jsonb)""",
                    (Json(marker), aid, owner, order["class_id"], order["plan_id"], prior))
        return cur.rowcount == 1
