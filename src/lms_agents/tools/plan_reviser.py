"""The teacher tells Lulia what to change in a week's preview (Phase 62).

Like a sheet's refine (decision 28), this patches what is stored instead of planning
again. The model returns only the days it changed. Code keeps every other day byte for
byte, holds a change to the days the teacher named and to the chosen standards, and
keeps each day's minutes. Student names never reach the model or the stored days.
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import copy
import json
import logging
import os
import re
from typing import Any, Optional

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools import chat_pictures, rectangle_plate, sheet_counts, week_materials, week_story
from src.lms_agents.tools.roster_privacy import load_roster
from src.lms_agents.tools.week_focus import clean_note, hold_days_to_focus, missing_standards, scrub_students

log = logging.getLogger(__name__)

MAX_MESSAGE_CHARS = 600
MAX_UNDO = 10
MAX_CHAT = 40
MAX_MODEL_TOKENS = 8192
TEMPLATES = ("worksheet", "morning_work", "homework_packet", "quiz_test", "exit_ticket", "slides", "interactive")
TROUBLE = "I couldn't make that change. Try saying it another way."
NO_SHEETS_CHANGED = "The sheets stay as they were."
DAY_WORDS = {
    "mon": r"mon(?:day)?s?",
    "tue": r"tue(?:s|sday)?s?",
    "wed": r"wed(?:s|nesday)?s?",
    "thu": r"thu(?:r|rs|rsday)?s?",
    "fri": r"fri(?:day)?s?",
}
DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday"}


class PlanProblem(ValueError):
    """Something the teacher can act on. The message is shown to them."""


def named_days(message: str) -> set[str]:
    """The days a request names. None named means the request is about the whole week."""
    return {
        day for day, pattern in DAY_WORDS.items()
        if re.search(rf"(?<![a-z]){pattern}(?![a-z])", message or "", re.IGNORECASE)
    }


def _extract_json(text: str) -> Optional[dict]:
    from src.lms_agents.crews.planning_crew import _extract_json as extract

    result = extract(text or "")
    return result if isinstance(result, dict) else None


def _outline_roster(teacher_id):
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        return load_roster(cur, teacher_id)
    finally:
        cur.close()
        conn.close()


def set_lesson_outline(plan_id: str, teacher_id: str, day: str, req) -> dict:
    """Edit one proposed lesson locally, before any approved build or generation."""
    from src.lms_agents.tools import day_shape, lesson_collection

    data = _load_plan(plan_id, teacher_id)["plan_data"]
    revision = int(data.get("revision") or 0)
    if revision != req.revision:
        raise PlanProblem("This preview changed. Reload it before editing.")
    if (not (data.get("day_shape") or {}).get("by_lesson") or data.get("reader_lesson_date")
            or day in (data.get("humanities_days") or {})):
        raise PlanProblem("Use the original planning options to edit this lesson.")
    days = data.get("daily_plans") or []
    updated = copy.deepcopy(days)
    lesson = next((d for d in updated if _day_key(d.get("day")) == day), None)
    if not lesson:
        raise PlanProblem("That day is no longer in the preview.")
    roster = _outline_roster(teacher_id)

    def clean(value, size=180):
        text = " ".join(value.split())
        if (lesson_collection._field(text, size) != text or roster.hide(text) != text
                or re.search(r"</?[A-Za-z][^>]*>|\b\d{3}[- .]\d{3}[- .]\d{4}\b", text)):
            raise PlanProblem("Use short, plain text without student names, contact details, links or markup.")
        return text

    objectives = [clean(s) for s in req.objectives]
    if not all(objectives):
        raise PlanProblem("Give the lesson a learning objective.")
    if (lesson.get("pacing_lesson") or {}).get("i_can") and objectives != day_shape.learning_objectives(lesson):
        raise PlanProblem("The learning objective is set by the textbook lesson.")
    if objectives != lesson.get("learning_objectives"):
        # Keep the formal plan and paced work-order topic in line with the board.
        lesson["objective"] = " ".join(objectives)
    lesson["learning_objectives"] = objectives
    lesson["lesson_connections"] = {
        **(lesson_collection.table_fields(lesson.get("lesson_connections")) if lesson.get("package_request") else {}),
        "terms": [clean(s) for s in req.terms if s.strip()],
        **{key: clean(getattr(req, key)) for key in ("example", "visual", "fact", "source", "evidence")},
    }
    lesson_collection.apply_additions(lesson, req.additions)
    if req.core is not None:
        current = {week_materials.kind_of(o) for o in lesson["work_orders"]} & set(lesson_collection.CORE)
        chosen = set(req.core)
        if chosen != current:
            if "quiz_test" in current - chosen and data["day_shape"].get("assessment_plan"):
                raise PlanProblem("Change the scheduled assessment in Pack setup.")
            # Explicit choices keep adding a quiz from removing the rest of the lesson.
            changes = [{"day": day, "kind": k, "do": "add" if k in chosen else "drop"} for k in lesson_collection.CORE]
            settled = _settle_revision(week_materials.apply(updated, changes), data["day_shape"])
            index = updated.index(lesson)
            updated[index] = settled[index]
            if {week_materials.kind_of(o) for o in updated[index]["work_orders"]} & set(lesson_collection.CORE) != chosen:
                raise PlanProblem("Review the materials for this day. Some choices cannot be combined.")
    if not any(d.get("work_orders") for d in updated):
        raise PlanProblem("Keep at least one material to build with this pack.")
    if updated == days:
        return _result(plan_id, data, False, "The outline is unchanged.", [])
    updates = {"daily_plans": updated, "revision": revision + 1,
               "undo": [*(data.get("undo") or []), days][-MAX_UNDO:]}
    _save(plan_id, teacher_id, revision, updates)
    return _result(plan_id, {**data, **updates}, True, "Updated the lesson outline.", [day])


def _day_key(day: Any) -> str:
    return str(day or "").strip().lower()[:3]


def _fit_minutes(procedures: list[dict], target: int) -> bool:
    """A changed day fills the same class period. Any small difference goes to its longest phase."""
    total = sum(p["duration_minutes"] for p in procedures)
    if not target or total == target:
        return True
    longest = max(procedures, key=lambda p: p["duration_minutes"])
    adjusted = longest["duration_minutes"] + (target - total)
    if adjusted < 1:
        return False
    longest["duration_minutes"] = adjusted
    return True


def _checked_procedures(raw: Any, original: list[dict]) -> Optional[list[dict]]:
    if raw is None:
        return copy.deepcopy(original)
    if not isinstance(raw, list) or not raw:
        return None
    phases = []
    for item in raw:
        if not isinstance(item, dict):
            return None
        phase = str(item.get("phase") or "").strip()
        description = str(item.get("description") or "").strip()
        try:
            minutes = int(item.get("duration_minutes"))
        except (TypeError, ValueError):
            return None
        if not phase or not description or minutes < 1:
            return None
        phases.append({
            "phase": phase[:80],
            "duration_minutes": minutes,
            "description": description[:1500],
            "standards_addressed": item.get("standards_addressed") or [],
        })
    target = sum(int(p.get("duration_minutes") or 0) for p in original if isinstance(p, dict))
    return phases if _fit_minutes(phases, target) else None


def _settle_revision(days, shape):
    from src.lms_agents.tools import day_shape
    settled = day_shape.settle_days(days, int(shape.get("period") or 50), shape.get("include") or [],
                                    by_lesson=bool(shape.get("by_lesson")), counts=shape.get("counts"))
    if settings := shape.get("assessment_plan"):
        try:
            day_shape.apply_assessment(settled, settings)
        except ValueError as exc:
            raise PlanProblem(str(exc)) from exc
    return settled


def _checked_work_orders(raw: Any, original: list[dict], count_asked: bool = False) -> list[dict]:
    """The changed materials. A sheet's question count changes only when the teacher asked about it (Phase 109)."""
    if not isinstance(raw, list) or not raw:
        return copy.deepcopy(original)
    orders = []
    for index, item in enumerate(raw[:6]):
        if not isinstance(item, dict):
            continue
        base = copy.deepcopy(original[index]) if index < len(original) else {
            "output_template_id": "worksheet", "variant": "worksheet", "question_count": 10,
            "difficulty_distribution": {"easy": 3, "medium": 4, "hard": 3}, "config": {}, "accommodations": [],
        }
        asked = item.get("output_template_id")
        config = dict(base.get("config") or {})
        if asked in TEMPLATES and asked != base.get("output_template_id"):
            base["output_template_id"] = asked
            base["variant"] = asked     # a stale variant would override the new format
            # The new format takes its own count; the class's is put on when the week is settled.
            base["question_count"] = config["question_count"] = sheet_counts.count_for(asked, None)
            config.pop("count_from", None)
        was = config.get("question_count", base.get("question_count"))
        if isinstance(item.get("config"), dict):
            config.update({k: v for k, v in item["config"].items() if k not in ("question_count", "count_from", "collection_item")})
        asked_config = item.get("config") if isinstance(item.get("config"), dict) else {}
        count = sheet_counts.whole(item.get("question_count")) or sheet_counts.whole(asked_config.get("question_count"))
        if count_asked and count and count <= sheet_counts.max_requested(base.get("output_template_id")) and count != was:
            base["question_count"] = config["question_count"] = count
            config["count_from"] = "teacher"
        base["config"] = config
        base["confirmed"] = False
        orders.append(base)
    return orders or copy.deepcopy(original)


def _checked_objectives(raw: Any) -> list[str]:
    """A changed lesson's "I can" lines for the board: one or two short ones. None given, and the day keeps its own."""
    if not isinstance(raw, list):
        return []
    lines = [clean_note(item)[:200] for item in raw if isinstance(item, str)]
    return [line for line in lines if line][:2]


def _comparable(day: dict) -> str:
    """A day without the bookkeeping mark, to tell a real change from a repeat."""
    plain = copy.deepcopy(day)
    for order in plain.get("work_orders") or []:
        if isinstance(order.get("config"), dict):
            order["config"].pop("teacher_changed", None)
    return json.dumps(plain, sort_keys=True, default=str)


def apply_changes(days: list[dict], changes: Any, focus: dict, allowed_days: set[str],
                  count_asked: bool = False) -> tuple[list[dict], list[str]]:
    """The new week and the days that really changed. Anything that fails a check stays as it was."""
    by_key = {_day_key(d.get("day")): d for d in days}
    replaced: dict[str, dict] = {}
    for raw in changes if isinstance(changes, list) else []:
        if not isinstance(raw, dict):
            continue
        key = _day_key(raw.get("day"))
        original = by_key.get(key)
        if original is None or key in replaced or (allowed_days and key not in allowed_days):
            continue
        procedures = _checked_procedures(raw.get("procedures"), original.get("procedures") or [])
        if procedures is None:
            log.warning(f"[PlanReviser] Rejected a change to {key}: its lesson phases did not pass")
            continue
        new_day = copy.deepcopy(original)
        new_day["title"] = str(raw.get("title") or original.get("title") or "").strip()[:160]
        new_day["topic"] = clean_note(raw.get("topic"))[:120] or original.get("topic") or new_day["title"]
        if isinstance(raw.get("standards"), list):
            new_day["standards"] = raw["standards"]
        new_day["procedures"] = procedures
        # A lesson that became another lesson once kept the old one's "I can" lines on the board.
        if objectives := _checked_objectives(raw.get("learning_objectives")):
            new_day["learning_objectives"] = objectives
        # A new topic must not inherit a previous lesson's facts, visuals or scoring criteria.
        if original.get("lesson_connections") and new_day["topic"].casefold() != str(
                original.get("topic") or original.get("title") or "").casefold():
            new_day["lesson_connections"] = {}
            if objectives:
                new_day["objective"] = " ".join(objectives)
            elif new_day["topic"]:
                new_day["objective"] = new_day["topic"]
                new_day["learning_objectives"] = []
        new_day["work_orders"] = _checked_work_orders(raw.get("work_orders"), original.get("work_orders") or [], count_asked)
        held = week_story.revised(hold_days_to_focus([new_day], focus)[0], raw, original)
        if _comparable(held) == _comparable(original):
            continue
        for order in held.get("work_orders") or []:
            order.setdefault("config", {})["teacher_changed"] = True    # never swap this day for a shelf sheet
        replaced[key] = held
    week = [replaced.get(_day_key(d.get("day")), d) for d in days]
    return week, [_day_key(d.get("day")) for d in days if _day_key(d.get("day")) in replaced]


def _load_plan(plan_id: str, teacher_id: str) -> dict:
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            "SELECT plan_id, class_id, status, plan_data FROM lesson_plans WHERE plan_id = %s::uuid AND teacher_id = %s::uuid",
            (plan_id, teacher_id),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if not row:
        raise LookupError("Plan not found")
    if row["status"] != "suggested":
        raise PlanProblem("This week is already being built, so the preview can't change.")
    return {**row, "plan_data": week_materials.preview_without_retired_orders(row["plan_data"] or {})}


def _save(plan_id: str, teacher_id: str, seen_revision: int, updates: dict) -> None:
    """Writes only if nobody changed or approved the preview during the model call."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """UPDATE lesson_plans SET plan_data = plan_data || %s
                WHERE plan_id = %s::uuid AND teacher_id = %s::uuid AND status = 'suggested'
                  AND COALESCE((plan_data->>'revision')::int, 0) = %s""",
            (Json(updates), plan_id, teacher_id, seen_revision),
        )
        saved = cur.rowcount == 1
        conn.commit()
    finally:
        cur.close()
        conn.close()
    if not saved:
        raise PlanProblem("This preview just changed. Check it and try again.")


def _result(plan_id: str, data: dict, applied: bool, reply: str, changed: list[str],
            own_days: list[str] | None = None) -> dict:
    return {
        "plan_id": plan_id,
        "applied": applied,
        "reply": reply,
        "changed_days": changed,
        "own_days": own_days or [],
        "daily_plans": rectangle_plate.preview_days(data.get("daily_plans") or [], data.get("subject")),
        "revision": int(data.get("revision") or 0),
        "can_undo": bool(data.get("undo")),
        "chat": data.get("chat") or [],
        "focus_missing": data.get("focus_missing") or [],
    }


def _prompts(data: dict, days_for_model: list[dict], hidden_message: str, allowed_days: set[str],
             focus: dict, hidden_note: str, sheets_any_day: bool = False, picture_notes: dict | None = None,
             built: bool = False) -> tuple[str, str]:
    grade, subject = data.get("grade_level"), data.get("subject")
    standards = "\n".join(
        f"- {s['code']}: {s.get('description') or 'wording not on file'}" for s in focus.get("standards") or []
    ) or "(the teacher chose no specific standards)"
    which = (
        ("Change the lessons of only these days: " if sheets_any_day else "Change only these days: ")
        + ", ".join(DAY_NAMES[d] for d in sorted(allowed_days, key=list(DAY_NAMES).index))
        + (". Their request about sheets is for every day they mean." if sheets_any_day else "")
        if allowed_days else "The request is about the week, so change only the days it really affects."
    )
    if built:
        # A week that is already built (Phase 197): only the lessons of the days named, and code sees to their sheets.
        which += (" This week is already built and its sheets are made. Change only the lessons of those days, and "
                  "leave \"materials\" and \"own_days\" empty: code makes again the sheets a changed lesson needs.")
    system = (
        f"You revise a teacher's weekly lesson plan for grade {grade} {subject}. Do what the teacher asks, and "
        "change nothing they did not ask about. Keep each lesson at grade level with a modeled example before "
        "practice, and keep the same number of minutes in each changed day. Refer to students only as "
        "they appear in the teacher's words; never invent a student's name."
    )
    pacing_rule = (
        'Keep the date, assigned lesson, and its standards. Use What are we covering? to change the schedule. '
        "An assigned lesson's comes_later names skills the class has not reached: bring none in unless the teacher asks."
        if focus.get("paced") else ""
    )
    # A picture pasted with the message (Phase 144), in words. Code hands it to the writer of each sheet it is for.
    shown = chat_pictures.for_prompt(
        picture_notes,
        "Use it to understand what they are asking for. A lesson you change is written fresh; never copy a sentence "
        "from the picture. When they want a sheet built like the picture, list that sheet under \"picture_for\" (and "
        "under \"materials\" as an add when the day does not have it yet); code hands the picture to the sheet's "
        "writer. Leave \"picture_for\" empty when the picture is only about a lesson.")
    picture_block = f"\n{shown}\n" if shown else ""
    # A science week's story (Phase 176): a changed lesson gets a question of its own.
    story_field = ('\n      "step": "the day\'s step, as in the plan",'
                   '\n      "question": "the question this day\'s lesson answers, in a student\'s words, ending with ?",'
                   if any(isinstance(d, dict) and "question" in d for d in days_for_model) else "")
    picture_field = '\n  "picture_for": [{"day": "wed", "kind": "worksheet"}],' if shown else ""
    user = f"""THIS WEEK COVERS:
Unit: {focus.get('unit_name') or 'as the teacher described'}
Teacher's note: {hidden_note or '(none)'}
Chosen standards:
{standards}

THE CURRENT PLAN:
{json.dumps(days_for_model, ensure_ascii=False)}

THE TEACHER SAYS:
{hidden_message}
{picture_block}
{which}

Each day's sheets are its work_orders. Code makes and counts them, so never change them inside "days": list a sheet
to add, drop, recount or reformat under "materials", only when the teacher asks for it. The kinds of sheet are
warm_up (a short review sheet for the Warm-up), teacher_guide (the teacher's own page for direct instruction, with board
pictures), worksheet, challenge (a harder sheet on the
same skill), fluency (quick practice), student_slides, exit_ticket and quiz_test. A worksheet's format can be worksheet, morning_work or homework_packet. A "warm-up worksheet" is a warm_up, not a worksheet.
{pacing_rule}
If the request needs a different unit or standard, change nothing and say they can choose it under "What are we covering?".
If it is only a question, answer it and change nothing.
When the teacher wants days with no lesson from Lulia (left blank or open, kept for their own project or plans, run by
themselves), list those days under "own_days" and put nothing about them in "days" or "materials": code asks the
teacher before it keeps them, and the lessons planned for them move on to the next school days.

Return a JSON object:
{{
  "reply": "one or two plain sentences about what you changed in the lessons; say nothing about sheets, code reports those; empty when only sheets change",
  "materials": [{{"day": "wed", "kind": "warm_up", "do": "add or drop or count or format", "questions": 4, "format": "only for do=format"}}],{picture_field}
  "own_days": ["thu"],
  "days": [
    {{
      "day": "wed",
      "title": "specific lesson title",
      "topic": "plain words, at most 10, naming what this day's material is about",{story_field}
      "learning_objectives": ["I can ..., one or two short lines for the board, for the lesson as you changed it"],
      "standards": ["code"],
      "procedures": [{{"phase": "Bell Ringer", "duration_minutes": 5, "description": "what happens", "standards_addressed": ["code"]}}]
    }}
  ]
}}

Put only days whose lesson you changed in "days", each one complete. When the teacher asks only about sheets, "days"
is empty and the lessons stay exactly as they are. Respond with ONLY the JSON object."""
    return system, user


def _model_view(days: list[dict], instruction: dict | None = None) -> list[dict]:
    return [
        {
            "day": d.get("day"),
            "date": d.get("date"),
            "title": d.get("title"),
            "topic": d.get("topic"),
            # The day's step and question in the week's story (Phase 176).
            **({"step": d["story"].get("step"), "question": d["story"].get("question")}
               if isinstance(d.get("story"), dict) else {}),
            **({"assigned_lesson": instruction[_day_key(d.get("day"))]}
               if instruction and _day_key(d.get("day")) in instruction else {}),
            **({"learning_objectives": d["learning_objectives"]} if d.get("learning_objectives") else {}),
            "standards": d.get("standards"),
            "procedures": d.get("procedures"),
            "work_orders": [
                {
                    "output_template_id": o.get("output_template_id"),
                    "question_count": o.get("question_count"),
                    "config": {k: v for k, v in (o.get("config") or {}).items() if k != "teacher_changed"},
                }
                for o in d.get("work_orders") or [] if isinstance(o, dict)
            ],
        }
        for d in days
    ]


def _ask(system: str, user: str, teacher_id: str, client=None) -> Optional[dict]:
    """The model's reply as JSON, or None when the call or the reply failed."""
    try:
        model = client or get_client(api_key=llm_api_key())
        model_id = model_for("planning")
        with usage_context(agent="week_plan_revise", teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=MAX_MODEL_TOKENS, system=system,
                messages=[{"role": "user", "content": user}],
            )
        return _extract_json(response_text(response))
    except Exception as exc:  # noqa: BLE001
        log.error(f"[PlanReviser] Model call failed: {exc}")
        return None


def revise_lessons(data: dict, teacher_id: str, message: str, allowed_days: set[str], *, client=None,
                   picture_notes: dict | None = None) -> dict:
    """The lessons of the days a message names, changed as the teacher asks, in a week that is already built
    (Phase 197). Like a preview's change it patches what is stored: the model returns only the days it changed and
    code keeps every other day byte for byte, holds the change to the days named and to the week's standards, and
    keeps each day's minutes. Nothing is stored here and no sheet is decided: ``pack_changes`` puts the new days in
    the plan and makes again the sheets they change. Returns {"days": the whole week, "changed": [day keys],
    "reply": str}. Blocking: one model call. Student names never reach the model or the days returned."""
    days = [d for d in data.get("daily_plans") or [] if isinstance(d, dict)]
    allowed = set(allowed_days) & {_day_key(d.get("day")) for d in days}
    if not allowed:
        return {"days": days, "changed": [], "reply": ""}
    focus = data.get("focus") or {"standards": [], "note": ""}
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        roster = load_roster(cur, teacher_id)
    finally:
        cur.close()
        conn.close()
    model_focus = {
        "unit_name": focus.get("unit_name"),
        "standards": focus.get("course_standards", focus.get("standards")),
        "paced": bool(focus.get("pacing_days")),
    }
    system, user = _prompts(
        data, roster.hide_all(_model_view(days, focus.get("pacing_instruction"))), roster.hide(clean_note(message)), allowed,
        roster.hide_all(model_focus), roster.hide(focus.get("note") or ""), picture_notes=picture_notes, built=True,
    )
    reply_data = _ask(system, user, teacher_id, client)
    if not reply_data:
        return {"days": days, "changed": [], "reply": TROUBLE}
    raw = reply_data.get("days")
    # The sheets are code's: a day's own list of them is never read from the model.
    changes = [{k: v for k, v in c.items() if k != "work_orders"} for c in raw if isinstance(c, dict)] if isinstance(raw, list) else []
    new_days, changed = apply_changes(days, changes, focus, allowed)
    was = {_day_key(d.get("day")): d for d in days}
    for day in new_days:
        # A sheet that was on the day's standards is on the standards the day has now. (Its warm-up reviews the
        # lesson before, so it keeps its own.) Without this a lesson moved to another standard kept its old sheets.
        key = _day_key(day.get("day"))
        old_codes = [str(c) for c in was[key].get("standards") or [] if c]
        new_codes = [str(c) for c in day.get("standards") or [] if c]
        if key in changed and new_codes != old_codes:
            for order in day.get("work_orders") or []:
                if isinstance(order, dict) and week_materials.kind_of(order) != "warm_up" \
                        and [str(c) for c in order.get("standards_ids") or []] == old_codes:
                    order["standards_ids"] = list(new_codes)
    if changed and isinstance(data.get("day_shape"), dict):
        # A changed day keeps the week's shape (Phase 84); every other day stays byte for byte.
        settled = _settle_revision(new_days, data["day_shape"])
        new_days = [fresh if _day_key(day.get("day")) in changed else day for day, fresh in zip(new_days, settled)]
    if changed and data.get("humanities_days"):
        from src.lms_agents.tools import plan_humanities
        fitted = plan_humanities.apply_days(new_days, data["humanities_days"])
        new_days = [fresh if _day_key(day.get("day")) in changed else day for day, fresh in zip(new_days, fitted)]
    changed = [key for key in changed
               if any(_day_key(d.get("day")) == key and _comparable(d) != _comparable(was[key]) for d in new_days)]
    said = roster.restore(clean_note(reply_data.get("reply"))[:500])
    if not changed:
        # It said what it would change and code kept the week as it was; or it only answered.
        return {"days": days, "changed": [], "reply": TROUBLE if changes else said or TROUBLE}
    new_days = [scrub_students(day) if _day_key(day.get("day")) in changed else day for day in new_days]
    return {"days": new_days, "changed": changed, "reply": said}


def revise_preview(plan_id: str, teacher_id: str, message: str, client=None, pictures: list | None = None) -> dict:
    """One message from the teacher, with any pictures pasted beside it (Phase 144). Blocking: the route runs it on a
    worker thread."""
    message = clean_note(message)[:MAX_MESSAGE_CHARS]
    if not message:
        raise PlanProblem("Tell Lulia what to change." if not pictures else "Say what to do with the picture.")
    try:
        picture_ids = chat_pictures.clean_ids(pictures)
    except chat_pictures.PictureProblem as exc:
        raise PlanProblem(str(exc)) from exc
    plan = _load_plan(plan_id, teacher_id)
    data = plan["plan_data"] or {}
    days = data.get("daily_plans") or []
    if not days:
        raise PlanProblem("There is no preview to change yet.")
    if client is None and not llm_api_key():
        raise PlanProblem("Lulia's AI isn't set up here.")
    revision = int(data.get("revision") or 0)
    focus = data.get("focus") or {"standards": [], "note": ""}
    allowed_days = named_days(message) & {_day_key(d.get("day")) for d in days}

    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        roster = load_roster(cur, teacher_id)
    finally:
        cur.close()
        conn.close()

    seen = picture_notes = None
    if picture_ids:
        try:
            seen = chat_pictures.together(chat_pictures.read(teacher_id, picture_ids, client=client))
        except chat_pictures.PictureProblem as exc:
            raise PlanProblem(str(exc)) from exc
        if not seen:
            raise PlanProblem(chat_pictures.UNREADABLE)
        picture_notes = chat_pictures.notes(seen, chat_pictures.without_names(teacher_id, message))

    model_focus = {
        "unit_name": focus.get("unit_name"),
        "standards": focus.get("course_standards", focus.get("standards")),
        "paced": bool(focus.get("pacing_days")),
    }
    system, user = _prompts(
        data, roster.hide_all(_model_view(days, focus.get("pacing_instruction"))), roster.hide(message), allowed_days,
        roster.hide_all(model_focus), roster.hide(focus.get("note") or ""),
        sheets_any_day=bool(allowed_days) and not week_materials.days_meant(message, allowed_days),
        picture_notes=picture_notes,
    )
    reply_data = _ask(system, user, teacher_id, client)

    chat = list(data.get("chat") or [])
    chat.append({"role": "teacher", "text": message, **({"pictures": picture_ids} if picture_ids else {})})
    if not reply_data:
        chat.append({"role": "lulia", "text": TROUBLE})
        updates = {"chat": chat[-MAX_CHAT:], "revision": revision + 1}
        _save(plan_id, teacher_id, revision, updates)
        return _result(plan_id, {**data, **updates}, False, TROUBLE, [])

    changes = reply_data.get("days")
    # Days the teacher keeps for their own plans (Phase 169) are only asked about here: nothing on them changes.
    own = own_days_asked(reply_data.get("own_days"), days, allowed_days)
    if own and isinstance(changes, list):
        changes = [c for c in changes if not (isinstance(c, dict) and _day_key(c.get("day")) in own)]
    if "materials" in reply_data and isinstance(changes, list):
        # Sheets come under "materials" alone: a day's own list once put a warm-up's 4 questions on the worksheet.
        changes = [{k: v for k, v in c.items() if k != "work_orders"} if isinstance(c, dict) else c for c in changes]
    new_days, changed = apply_changes(days, changes, focus, allowed_days,
                                      count_asked=sheet_counts.asks_about_count(message))
    asked = week_materials.clean_changes(reply_data.get("materials"), message, days,
                                         week_materials.days_meant(message, allowed_days))
    asked = [change for change in asked or [] if change.get("day") not in own]
    if asked:
        new_days = week_materials.apply(new_days, asked)
        changed = [key for key in (_day_key(d.get("day")) for d in days)
                   if key in changed or key in {c["day"] for c in asked}]
    if changed and isinstance(data.get("day_shape"), dict):
        # A changed day keeps the week's shape (Phase 84); every other day stays byte for byte.
        settled = _settle_revision(new_days, data["day_shape"])
        new_days = [fresh if str(day.get("day") or "").strip().lower()[:3] in changed else day
                    for day, fresh in zip(new_days, settled)]
    if data.get("humanities_days"):
        from src.lms_agents.tools import plan_humanities
        new_days = plan_humanities.apply_days(new_days, data["humanities_days"])
    shown_for: list[tuple[str, str]] = []
    if picture_notes:
        # The sheets the picture is for, held to the days and kinds the message names, once the sheets are settled.
        raw_for = reply_data.get("picture_for")
        shown_for = week_materials.picture_for(
            raw_for, message, new_days, week_materials.days_meant(message, allowed_days),
            fallback=not isinstance(raw_for, list) and chat_pictures.points_at(message))
        if shown_for:
            new_days = week_materials.with_pictures(new_days, shown_for, picture_notes)
            changed = [key for key in (_day_key(d.get("day")) for d in days)
                       if key in changed or key in {day for day, _ in shown_for}]
    # A day the request left exactly as it was did not change, whatever was asked of it.
    was = {_day_key(d.get("day")): d for d in days}
    changed = [key for key in changed
               if any(_day_key(d.get("day")) == key and _comparable(d) != _comparable(was[key]) for d in new_days)]
    about_lessons = roster.restore(clean_note(reply_data.get("reply"))[:500])
    if changes and not changed:
        about_lessons = TROUBLE        # it said what it would change, and code kept the week as it was
    if own:
        # Code's words, never the model's: nothing is kept until the teacher presses Keep.
        said = [DAY_NAMES[key] for key in own]
        about_lessons = " ".join(part for part in (
            ("Keep " + (said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1])
             + " as your own? Lulia will plan no lesson or sheet on " + ("it" if len(said) == 1 else "them") + "."),
            about_lessons if changed else "") if part)
    sheets = " ".join(part for part in (week_materials.described(days, new_days),
                                        week_materials.described_pictures(shown_for)) if part)
    question = message.rstrip().endswith("?") and not asked and not changes
    if not sheets and not question and (asked or week_materials.about_sheets(message)) and not (changed and not asked):
        sheets = NO_SHEETS_CHANGED
    reply = " ".join(part for part in (about_lessons, sheets) if part)
    if not reply:
        reply = ("I updated " + ", ".join(DAY_NAMES.get(d, d) for d in changed) + ".") if changed else "Nothing changed."
    if seen:
        reply = f"{chat_pictures.line(seen)} {reply}".strip()       # what Lulia saw, so the teacher can tell it was read
    chat.append({"role": "lulia", "text": reply, "changed_days": changed})
    updates: dict[str, Any] = {"chat": chat[-MAX_CHAT:], "revision": revision + 1}
    if changed:
        updates["daily_plans"] = scrub_students(new_days)
        updates["undo"] = [*(data.get("undo") or []), days][-MAX_UNDO:]
        updates["focus_missing"] = missing_standards(new_days, focus)
    _save(plan_id, teacher_id, revision, updates)
    return _result(plan_id, {**data, **updates}, bool(changed), reply, changed, own_dates(own, days))


def own_days_asked(raw: Any, days: list[dict], allowed_days: set[str]) -> list[str]:
    """The week's days, in order, the model says the teacher wants kept for their own plans. A day the message did
    not name is never one of them when it named days."""
    asked = {_day_key(item) for item in raw if isinstance(item, str)} if isinstance(raw, list) else set()
    keys = [_day_key(day.get("day")) for day in days]
    return [key for key in keys if key in asked and key in DAY_NAMES and (not allowed_days or key in allowed_days)]


def own_dates(keys: list[str], days: list[dict]) -> list[str]:
    """The dates of those days, as the preview has them."""
    out = []
    for day in days:
        if _day_key(day.get("day")) in keys and (on := str(day.get("date") or "")[:10]):
            out.append(on)
    return out


def set_day_standards(plan_id: str, teacher_id: str, day: str, codes: list[str]) -> dict:
    """The teacher's standards for one day of a paced preview (Phase 109). No model call. The choice is the lesson's, so
    every day of the week on that lesson takes it, and so do the next weeks that teach it."""
    from src.lms_agents.tools import lesson_standards
    from src.lms_agents.tools.class_pacing import PacingProblem, pacing_standard_wordings

    plan = _load_plan(plan_id, teacher_id)
    data = plan["plan_data"] or {}
    focus = copy.deepcopy(data.get("focus") or {})
    refs = focus.get("pacing_days") or {}
    ref = refs.get(day)
    if not ref:
        raise PlanProblem("This day's standards come from What are we covering?. Choose them there.")
    class_id = str(plan["class_id"])
    saved = lesson_standards.save_choice(class_id, teacher_id, ref["lesson_id"], codes)
    chosen = saved["lessons"][ref["lesson_id"]]["target_standards"]
    wording = pacing_standard_wordings(class_id, teacher_id, chosen, any_grade=True)
    if set(chosen) - wording.keys():
        raise PacingProblem("One of those standards isn't available for this class.")
    changed = [key for key, other in refs.items() if other.get("lesson_id") == ref["lesson_id"]]
    for key in changed:
        refs[key].update(target_standards=list(chosen), standards_from="teacher")
        refs[key]["borrowed_standards"] = [code for code in chosen if saved["standards"].get(code, {}).get("other_grade")]
        instruction = (focus.get("pacing_instruction") or {}).get(key)
        if instruction:
            instruction["target_standards"] = list(chosen)
    known = {s["code"]: s.get("description") for s in focus.get("standards") or []}
    known.update(wording)
    used = list(dict.fromkeys(code for other in refs.values() for code in other.get("target_standards") or []))
    focus["standards"] = [{"code": code, "description": known.get(code)} for code in used]

    def rebound(week: list[dict]) -> list[dict]:
        return [hold_days_to_focus([d], focus)[0] if _day_key(d.get("day")) in changed else d for d in week]

    new_days = rebound(data.get("daily_plans") or [])
    revision = int(data.get("revision") or 0)
    updates = {"daily_plans": new_days, "focus": focus, "revision": revision + 1,
               "focus_missing": missing_standards(new_days, focus)}
    if data.get("undo"):
        updates["undo"] = [rebound(week) for week in data["undo"]]     # an undo keeps the standards chosen since
    _save(plan_id, teacher_id, revision, updates)
    return {**_result(plan_id, {**data, **updates}, True, "", changed), "focus": focus,
            "lesson_standards": {"lessons": saved["lessons"], "standards": saved["standards"]}}


def set_question_counts(plan_id: str, teacher_id: str, counts: dict) -> dict:
    """The class's question counts on a preview already built (Phase 109). No model call; a number the teacher asked
    for in their own words stays."""
    plan = _load_plan(plan_id, teacher_id)
    data = plan["plan_data"] or {}
    shape = data.get("day_shape") if isinstance(data.get("day_shape"), dict) else {}
    if not shape.get("by_lesson"):
        raise PlanProblem("Build the preview again to use these question counts.")
    if planned := (shape.get("assessment_plan") or {}).get("question_count"):
        counts = {**counts, "quiz_test": planned}

    def settled(week: list[dict]) -> list[dict]:
        return [{**d, "work_orders": [sheet_counts.settle(o, counts) for o in d.get("work_orders") or [] if isinstance(o, dict)]}
                for d in week]

    revision = int(data.get("revision") or 0)
    updates: dict[str, Any] = {"daily_plans": settled(data.get("daily_plans") or []),
                               "day_shape": {**shape, "counts": counts}, "revision": revision + 1}
    if data.get("undo"):
        updates["undo"] = [settled(week) for week in data["undo"]]
    _save(plan_id, teacher_id, revision, updates)
    return _result(plan_id, {**data, **updates}, True, "", [])


def undo_preview(plan_id: str, teacher_id: str) -> dict:
    """Puts back the week as it was before the last change."""
    plan = _load_plan(plan_id, teacher_id)
    data = plan["plan_data"] or {}
    undo = list(data.get("undo") or [])
    if not undo:
        raise PlanProblem("There is nothing to undo.")
    revision = int(data.get("revision") or 0)
    previous = undo.pop()
    reply = "I put the week back the way it was."
    chat = [*(data.get("chat") or []), {"role": "lulia", "text": reply}]
    updates = {
        "daily_plans": previous, "undo": undo, "chat": chat[-MAX_CHAT:], "revision": revision + 1,
        "focus_missing": missing_standards(previous, data.get("focus") or {}),
    }
    _save(plan_id, teacher_id, revision, updates)
    return _result(plan_id, {**data, **updates}, True, reply, [])
