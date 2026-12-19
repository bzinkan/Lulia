"""What a week of lessons is about, chosen by the teacher (Phase 62).

The planner used to look for curriculum rows dated to the week. Generated units have no
dates, so it was told there was no curriculum and picked a topic of its own. A focus is
the unit and standards the teacher chose, plus their own note. Code checks that the
choice belongs to the class and holds the finished plan to it. No model call here.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.class_intelligence import (
    _extract_standard_codes,
    _taught_codes,
    get_current_curriculum_context,
)
from src.lms_agents.tools.course_standards import course_catalog
from src.lms_agents.tools.create_catalog import reference
from src.lms_agents.tools.curriculum_units import grade_fits, load_state_units, standard_details
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.pacing_week import bind_pacing_day
from src.lms_agents.tools.roster_privacy import TOKEN_RE

MAX_NOTE_CHARS = 600


class FocusProblem(ValueError):
    """A choice the teacher can fix. The message is shown to them."""


def clean_note(note: Optional[str]) -> str:
    return re.sub(r"\s+", " ", note or "").strip()[:MAX_NOTE_CHARS]


def _class_info(cur, class_id: str) -> dict:
    cur.execute(
        """SELECT c.teacher_id, c.course_id, c.grade_level, c.subject, t.state_code, COALESCE(ci.has_curriculum, false) AS has_curriculum
             FROM classes c
             LEFT JOIN teachers t ON t.teacher_id = c.teacher_id
             LEFT JOIN class_intelligence ci ON ci.class_id = c.class_id
            WHERE c.class_id = %s::uuid""",
        (class_id,),
    )
    row = cur.fetchone()
    return dict(row) if row else {}


def focus_options(class_id: str) -> dict:
    """The units this class can cover: its curriculum, else its state's topics."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = _class_info(cur, class_id)
        rows: list[dict] = []
        taught: set[str] = set()
        if info.get("has_curriculum"):
            cur.execute(
                """SELECT calendar_id, unit_name, topic, standards_scheduled, unit_status
                     FROM curriculum_calendar
                    WHERE class_id = %s::uuid
                    ORDER BY COALESCE(sort_order, week_number), calendar_id""",
                (class_id,),
            )
            rows = [dict(r) for r in cur.fetchall()]
            taught = _taught_codes(cur, class_id)
        catalog = course_catalog(cur, info["teacher_id"], class_id) if info.get("course_id") else None
    finally:
        cur.close()
        conn.close()

    grade, subject, state = info.get("grade_level"), info.get("subject"), info.get("state_code")
    if rows:
        all_codes = [c for r in rows for c in _extract_standard_codes(r["standards_scheduled"]) if c]
        course_rows = {s["code"]: reference(s) for s in (catalog or {}).get("standards", [])}
        details = standard_details(set(all_codes) - course_rows.keys(), state, grade, subject, info.get("teacher_id"))
        details.update(course_rows)
        context = get_current_curriculum_context(class_id) or {}
        units = []
        for row in rows:
            codes = list(dict.fromkeys(c for c in _extract_standard_codes(row["standards_scheduled"]) if c))
            units.append({
                "unit_id": str(row["calendar_id"]),
                "name": row["unit_name"] or "Unit",
                "summary": row["topic"] or "",
                "status": row["unit_status"],
                "standards": [
                    {
                        **(details.get(c) or {}),
                        "code": c,
                        "tier": (details.get(c) or {}).get("tier"),
                        "description": (details.get(c) or {}).get("description"),
                        "grade_level": (details.get(c) or {}).get("grade_level"),
                        "other_grade": bool(details.get(c)) and not grade_fits(details[c].get("grade_level"), grade),
                        "taught": c in taught,
                    }
                    for c in codes
                ],
            })
        return {
            "source": "curriculum",
            "state_code": state,
            "note": None,
            "current_unit_id": context.get("current_calendar_id") or units[0]["unit_id"],
            "units": units,
        }

    if state and grade and subject:
        available = catalog if catalog is not None else load_state_units(state, grade, subject)
        if available["units"]:
            return {
                "source": "national" if available["is_fallback"] else "state",
                "framework_name": available.get("framework_name"),
                "state_code": state,
                "note": available["note"],
                "current_unit_id": None,
                "units": [
                    {
                        "unit_id": unit["unit_id"],
                        "name": unit["name"],
                        "summary": unit["strand"],
                        "status": None,
                        "standards": [
                            {**(reference(s) if s.get("framework_id") and s.get("standard_id") else {"code": s["code"], "description": s["description"]}),
                             "taught": False}
                            for s in unit["standards"]
                        ],
                    }
                    for unit in available["units"]
                ],
            }
    return {"source": "none", "state_code": state, "note": catalog.get("note") if catalog else None,
            "available_tier": catalog.get("available_tier") if catalog else None,
            "current_unit_id": None, "units": []}


def _focus_standard(row):
    standard = reference(row) if row.get("standard_id") and row.get("framework_id") else {
        "code": row["code"], "description": row["description"],
    }
    return {**standard, "other_grade": bool(row.get("other_grade"))}


def resolve_focus(class_id: str, unit_id: Optional[str], codes: Optional[list[str]], note: Optional[str]) -> dict:
    """The teacher's choice, checked against what this class really has."""
    note = clean_note(note)
    if not unit_id:
        if not note:
            raise FocusProblem("Choose a unit, or tell Lulia what you're covering this week.")
        return {"unit_id": None, "unit_name": None, "summary": "", "standards": [], "note": note}

    unit = next((u for u in focus_options(class_id)["units"] if u["unit_id"] == unit_id), None)
    if unit is None:
        raise FocusProblem("That unit isn't in this class.")
    wanted = set(codes or [])
    known = {s["code"] for s in unit["standards"]}
    if wanted - known:
        raise FocusProblem("One of those standards isn't in this unit.")
    if known and not wanted:
        raise FocusProblem("Choose at least one standard for this week.")
    return {
        "unit_id": unit["unit_id"],
        "unit_name": unit["name"],
        "summary": unit["summary"],
        "standards": [
            _focus_standard(s)
            for s in unit["standards"] if s["code"] in wanted
        ],
        "note": note,
    }


def current_unit_focus(class_id: str) -> Optional[dict]:
    """The class's current unit, for a plan requested without a choice."""
    options = focus_options(class_id)
    if options["source"] != "curriculum":
        return None
    unit = next((u for u in options["units"] if u["unit_id"] == options["current_unit_id"]), None)
    if unit is None:
        return None
    still_to_teach = [s for s in unit["standards"] if not s["taught"]] or unit["standards"]
    return {
        "unit_id": unit["unit_id"],
        "unit_name": unit["name"],
        "summary": unit["summary"],
        "standards": [
            _focus_standard(s)
            for s in still_to_teach
        ],
        "note": "",
    }


def standards_text(focus: dict) -> str:
    return "\n".join(
        f"- {s['code']}: {s.get('description') or 'wording not on file'}" +
        (f" ({s['framework_name']}, {s['tier']})" if s.get("framework_name") else "")
        for s in focus.get("course_standards", focus["standards"])
    )


def brief_topic(focus: dict, hidden_note: str = "") -> Optional[str]:
    """The brief's Topic. Checked standards bind by themselves: given a Topic as well, the
    brief wrote `excludes` that ruled out standards the teacher had chosen."""
    if focus.get("standards"):
        return None
    return focus.get("unit_name") or hidden_note


def prompt_section(focus: dict, hidden_note: str = "") -> str:
    """The boundary of the week, for the planner. `hidden_note` has already had names removed."""
    lines = ["", "THE TEACHER CHOSE WHAT THIS WEEK COVERS. This is the boundary of every lesson:"]
    if focus.get("unit_name"):
        lines.append(f"- Unit: {focus['unit_name']}")
    if focus.get("summary"):
        lines.append(f"- About: {focus['summary']}")
    if hidden_note:
        lines.append(f"- The teacher's note, in their words: {hidden_note}")
    if "course_standards" in focus:
        lines.append("- Choose a coherent week from the course standards above that fits the teacher's topic. "
                     "Cite a code only when the lesson teaches it. Leave citations empty when none fits.")
    elif focus.get("standards"):
        lines.append(
            "- Teach only the standards listed under STANDARDS TO COVER. Do not use content from another unit "
            "or standard, not even as a hook or a scenario."
        )
        lines.append(
            '- The teacher checked every listed standard. Teach each one on at least one day and name it in that '
            'day\'s "standards". Do not leave one out. This choice outranks the Pedagogy Brief: where the '
            "brief's scope or banned terms would leave out a listed standard, teach the standard anyway."
        )
        borrowed = [s["code"] for s in focus["standards"] if s.get("other_grade")]
        if borrowed:
            lines.append(
                f"- {', '.join(borrowed)} come from another grade. The teacher chose them on purpose. Teach them "
                "at the level this class needs, as a skill that supports the unit, and do not drop them."
            )
    else:
        lines.append("- Stay on what the teacher named. Do not choose a different topic.")
    if hidden_note:
        lines.append("- Follow the note. If it names a day or an activity, put it on that day.")
    lines.append(
        '- Add a "topic" to every day: plain words, at most 10, naming what that day\'s material is about '
        '(for example "Parts of a plant cell"). The material is written from this topic.'
    )
    return "\n".join(lines) + "\n"


def scrub_students(value: Any) -> Any:
    """Takes student tokens out of plan text, so a name can never travel on to a later model call."""
    if isinstance(value, str):
        return TOKEN_RE.sub("a student", value)
    if isinstance(value, list):
        return [scrub_students(v) for v in value]
    if isinstance(value, dict):
        return {k: scrub_students(v) for k, v in value.items()}
    return value


def _kept_codes(codes: Any, allowed: set[str], fallback: list[str]) -> list[str]:
    kept = [c for c in codes if isinstance(c, str) and c in allowed] if isinstance(codes, list) else []
    return list(dict.fromkeys(kept)) or list(fallback)


def missing_standards(days: Any, focus: dict) -> list[str]:
    """The chosen standards no day of the plan teaches. A pacing map binds each date's own standards."""
    if focus.get("pacing_days"):
        return []
    cited: set[str] = set()
    for day in days if isinstance(days, list) else []:
        if not isinstance(day, dict):
            continue
        cited.update(c for c in day.get("standards") or [] if isinstance(c, str))
        for phase in day.get("procedures") or []:
            if isinstance(phase, dict):
                cited.update(c for c in phase.get("standards_addressed") or [] if isinstance(c, str))
    return [s["code"] for s in focus.get("standards") or [] if s["code"] not in cited]


def hold_days_to_focus(days: Any, focus: dict) -> list[dict]:
    """Every day cites only the chosen standards and carries a plain topic."""
    course_pool = "course_standards" in focus
    allowed_order = [s["code"] for s in focus.get("course_standards", focus.get("standards")) or []]
    allowed = set(allowed_order)
    held = []
    for raw in days if isinstance(days, list) else []:
        if not isinstance(raw, dict):
            continue
        day = scrub_students(raw)
        pacing_days = focus.get("pacing_days") or {}
        if pacing_days:
            day_key = str(day.get("day") or "").strip().lower()[:3]
            if day_key in pacing_days:
                held.append(bind_pacing_day(day, pacing_days[day_key], focus["pacing_instruction"][day_key]))
            continue
        day["topic"] = clean_note(day.get("topic"))[:120] or clean_note(day.get("title"))[:120]
        if allowed or course_pool:
            day_codes = _kept_codes(day.get("standards"), allowed, [] if course_pool else allowed_order)
            day["standards"] = day_codes
            for phase in day.get("procedures") or []:
                if isinstance(phase, dict):
                    phase["standards_addressed"] = _kept_codes(phase.get("standards_addressed"), allowed, day_codes)
            for order in day.get("work_orders") or []:
                if isinstance(order, dict):
                    order["standards_ids"] = _kept_codes(order.get("standards_ids"), allowed, day_codes)
        held.append(day)
    return held
