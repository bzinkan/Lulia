"""Resolve a teacher's choices for ordinary assessments across Create and planned work."""
from __future__ import annotations

import re

from src.lms_agents.tools import assessment_plan, sheet_level


LABELS = {"quiz": "Quiz", "unit_test": "Unit test", "exam": "Cumulative exam"}


def ordinary(order: dict) -> bool:
    # Source-specific writers have their own evidence, fidelity and length rules.
    return (order.get("output_template_id") == "quiz_test"
            and order.get("source") != "teacher_file"
            and not any(order.get(k) for k in ("reader_source", "browser_material", "shape_reference",
                                                "picture_notes", "humanities_sources", "interactive_template_id")))


def safe_settings(cur, teacher_id, class_id, settings: dict) -> dict:
    """Keep plans scoped to the selected class. Only names and codes are teacher-supplied free text."""
    if not settings.get("skills"):
        return settings
    from src.lms_agents.tools import class_standards, roster_privacy
    roster = roster_privacy.load_roster(cur, teacher_id)
    info = None
    for skill in settings["skills"]:
        if any(roster.hide(skill.get(k)) != skill.get(k) for k in ("name", "code")):
            raise ValueError("Describe the skill without student names.")
        code = skill.get("code")
        if code:
            if not class_id:
                raise ValueError("Choose the class for these standard codes.")
            if info is None:
                info = class_standards._class_info(cur, class_id)
            if str(info.get("teacher_id")) != str(teacher_id) or not class_standards._known(cur, class_id, info, code):
                raise ValueError("Choose a standard available for this class.")
    return settings


def validated_settings(teacher_id, class_id, request) -> dict:
    from contextlib import closing
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection
    settings = request.model_dump(exclude_none=True, exclude_unset=True)
    if not settings.get("skills"):
        return settings
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        return safe_settings(cur, teacher_id, class_id, settings)


def completed_skills(cur, teacher_id: str, class_id: str, *, current_unit=False):
    """Teacher-visible suggestions, drawn only from completed lessons in curriculum order."""
    from src.lms_agents.tools import key_terms, roster_privacy, today_lesson
    roster = roster_privacy.load_roster(cur, teacher_id)
    pacing = today_lesson._pacing_map(teacher_id, class_id) or {}
    units = [{"lessons": [lesson for lesson in unit.get("lessons") or []
                          if not lesson.get("archived") and lesson.get("kind") != "assessment"]}
             for unit in pacing.get("units") or []]
    if current_unit:
        current = key_terms.current_unit(units)
        units = [current] if current else units[-1:]
    out, seen = [], set()
    for unit in reversed(units):
        for lesson in reversed(unit["lessons"]):
            if lesson.get("status") != "completed":
                continue
            drive = lesson.get("source") == "google_drive"
            title = today_lesson._safe(lesson.get("title"), roster, drive=drive)[:160].strip()
            goal = today_lesson._safe(lesson.get("i_can") or lesson.get("objective"), roster, drive=drive)
            name = (goal or title)[:180].strip()
            if not name or name.casefold() in seen:
                continue
            try:
                assessment_plan.AssessmentSkill(name=name)
            except ValueError:
                continue
            seen.add(name.casefold())
            out.append({"name": name, "lesson": title})
    return out


def settle(order, curriculum=None):
    """The same settled plan travels through the durable worker and synchronous generation."""
    if not ordinary(order):
        return
    raw = order.get("assessment_plan") or {}
    codes = [] if "notes" in raw else list(dict.fromkeys(s["code"] for s in raw.get("skills") or [] if s.get("code")))
    if codes:
        if order.get("no_standards"):
            raise ValueError("Remove the standard codes or turn standards back on.")
        if order.get("catalog_standards") and set(codes) - set(order.get("standards_ids") or []):
            raise ValueError("Choose skills for the selected course standard.")
        order.update(standards_ids=codes, standards_origin="catalog" if order.get("catalog_standards") else "selected")
    plan = assessment_plan.make_plan(order, curriculum)
    if "notes" in raw:
        plan["notes"] = list(dict.fromkeys([*raw["notes"], *plan["notes"]]))
    if curriculum:
        by_code = {s["code"]: s.get("description") for s in curriculum.get("standards") or [] if s.get("code")}
        names = {s["name"].casefold() for s in plan["skills"]}
        for skill in plan["skills"]:
            code = skill.get("code")
            if code and skill["name"] == code and by_code.get(code):
                label = " ".join(by_code[code].split())[:180].strip()
                if label and label.casefold() not in names:
                    skill["name"] = label
                    names.add(label.casefold())
    order.update(assessment_plan=plan, question_count=plan["question_count"], level=plan["level"],
                 difficulty_distribution=sheet_level.split(plan["level"], plan["question_count"]))


def revision(order: dict, plan: dict, action: str):
    """Preserve the blueprint, including points and difficulty, for a parallel form."""
    from copy import deepcopy
    plan = deepcopy(plan)
    if action == "regenerate":
        order["revision_instructions"] += (" Keep the same skills, weights, demand, allowed formats and time. "
                                           "Use new contexts, values and choices. Solve the new version independently.")
    if action == "make_shorter":
        plan["question_count"] = max(len(plan["skills"]), min(order["question_count"], plan["question_count"]))
        for key in ("minutes", "total_points", "format_counts", "notes"):
            plan.pop(key, None)
        for skill in plan["skills"]:
            skill.pop("question_count", None)
            skill.pop("points", None)
    if action in ("make_easier", "add_ell_support"):
        plan["level"] = "easier"
    order["assessment_plan"] = plan
    settle(order)


def _quiz_block(day):
    """Read a single scheduled quiz, excluding reviews and mixed activity blocks."""
    steps = day.get("procedures")
    if not day.get("package_request") or not isinstance(steps, list):
        return None
    matches = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        phase = str(step.get("phase") or "").strip()
        if day.get("package_schedule") == 1:
            # The scheduled block is a planning estimate, including when the
            # teacher permits later completion. It never starts a countdown.
            phase = re.sub(r"\b(?:illustrated|written|individual|independent|cumulative|untimed)\s+(?=quiz$)",
                           "", phase, flags=re.I)
        if re.fullmatch(r"(?:independent(?: application| practice)?[\s:–-]+)?"
                        r"(?:(?:monday|tuesday|wednesday|thursday|friday|short|unit|weekly) )?quiz", phase, re.I):
            matches.append(step.get("duration_minutes", step.get("minutes")))
    if len(matches) == 1 and type(matches[0]) is int and 1 <= matches[0] <= 240:
        return matches[0]
    return None


def for_day(order, day, shape, source):
    """An explicit plan wins over class counts. Every new quiz keeps its purpose."""
    if not ordinary(order):
        return
    chosen = shape.get("assessment_plan") or {}
    title = (day.get("pacing_lesson") or {}).get("title") or day.get("title") or day.get("topic")
    purpose = chosen.get("purpose") or assessment_plan.purpose_from_text(title) or "quiz"
    config = source.get("config") or {}
    if chosen and (config.get("count_from") == "teacher" or source.get("confirmed")):
        revised = config.get("question_count") or source.get("question_count")
        if revised and revised != chosen.get("question_count"):
            chosen = assessment_plan.week_settings(chosen, revised_count=revised)
    order["assessment_plan"] = {"purpose": purpose, **chosen}
    if purpose == "quiz" and not chosen.get("minutes") and (minutes := _quiz_block(day)):
        order["assessment_plan"]["minutes"] = minutes
    # The count already shown on a preview also applies to inferred tests and exams.
    order["assessment_count_explicit"] = True
    if chosen.get("skills"):
        order["topic"] = " / ".join(s["name"] for s in chosen["skills"])
    settle(order)
    order["refinement_config"] = {**(order.get("refinement_config") or {}), "question_count": order["question_count"]}


def adaptation(order, original_qa, content, key, *, changed):
    """Do not transfer a passing review to different questions. Keep the parent's plan intact."""
    if not changed:
        return order, original_qa
    from collections import Counter
    from copy import deepcopy
    from src.lms_agents.tools.quiz_key import review_revision

    qa = {"approved": False, "checks": {"assessment_revision": {
        "pass": False, "notes": "Review the adapted questions and answers before sharing this copy."}}}
    if order.get("output_template_id") != "quiz_test" or not order.get("assessment_plan"):
        return order, qa
    order = deepcopy(order)
    plan = order["assessment_plan"]
    questions = content["questions"]
    # An authorized reduced set or extension can change the length. Recalculate its actual targets
    # from retained skill labels only. Never infer that a missing goal has been assessed.
    if len(questions) != plan["question_count"]:
        skills = {skill["name"]: {**skill, "points": 0, "question_count": 0} for skill in plan["skills"]}
        points = {str(item["question_number"]): item["points"] for item in key["answer_key"]}
        for q in questions:
            skill = skills.get(q.get("skill"))
            if not skill and len(skills) == 1 and not q.get("skill"):
                skill = next(iter(skills.values()))
            if skill:
                skill["points"] += points[str(q["question_number"])]
                skill["question_count"] += 1
        if sum(s["question_count"] for s in skills.values()) == len(questions):
            plan["skills"] = [s for s in skills.values() if s["question_count"]]
            plan["notes"] = [*plan.get("notes", []),
                             "The adapted copy has a different number of questions. Check coverage and time before use."]
            order["question_count"] = plan["question_count"] = len(questions)
            plan["total_points"] = sum(points.values())
            if plan.get("format_counts"):
                plan["format_counts"] = dict(Counter(q["question_type"] for q in questions if q.get("question_type")))
    review_revision(order, content, key, qa, changed=True)
    return order, qa


def printed_lines(question):
    kind = question.get("question_type")
    # Only an explicit oral short response can omit the writing area.
    # A performance can still require a drawing, rubric or written evidence.
    if kind == "short_answer" and question.get("response_mode") == "oral" and not question.get("criteria"):
        return 0
    if kind in ("multiple_choice", "multi_select"):
        return 1
    if kind == "performance" or question.get("response_mode") in ("draw", "model"):
        return 7
    if kind == "open_response" or question.get("criteria"):
        return max(4, min(9, len(question.get("criteria") or []) * 2))
    return 2


def without_old_explanations(content, corrections):
    """A new answer invalidates explanations and scoring notes written for the previous answer."""
    if not corrections:
        return content
    from src.lms_agents.tools.quiz_key import ANSWER_DETAILS as previous
    questions = []
    for q in content.get("questions") or []:
        if isinstance(q, dict) and str(q.get("question_number")) in corrections:
            q = {k: v for k, v in q.items() if k not in previous}
            q["answer"] = corrections[str(q["question_number"])]
        questions.append(q)
    return {**content, "questions": questions}


def key_notes(question, entry):
    """Plain text that belongs on the teacher copy and in the reviewer's view of the key."""
    from src.lms_agents.tools.answer_rules import accepted_alternatives
    notes = []
    cue = question.get("teacher_cue")
    if isinstance(cue, str) and cue.strip():
        notes.append("Teacher cue — " + cue.strip())
    alternatives = entry.get("acceptable_alternatives")
    if isinstance(alternatives, list):
        valid = accepted_alternatives(question, str(entry.get("correct_answer") or ""), alternatives)
        if valid:
            line = "Also accept " + ", ".join(map(str, valid)).rstrip()
            notes.append(line if line.endswith((".", "!", "?", "…")) else line + ".")
    if entry.get("scoring_notes"):
        # Each scored criterion already prints with its point value. Remove only
        # exact repetitions, never similar-but-distinct partial credit rules.
        from src.lms_agents.tools.quiz_key import criteria_for
        scoring = str(entry["scoring_notes"]).strip()
        printed = {str(c["criterion"]).strip() for c in criteria_for(question)}
        if scoring and scoring not in printed:
            notes.append(scoring)
    return " ".join(notes)


def scoring_guide(question):
    from src.lms_agents.tools.quiz_key import criteria_for
    return " • ".join(f"{c['points']} {'pt' if c['points'] == 1 else 'pts'} — {c['criterion']}"
                    for c in criteria_for(question))
