"""A teacher's own units, such as "Module 6: Fractions" (Phase 63).

The teacher names a unit and says what is in it. One cheap model call may suggest
standards, chosen only from a closed list of the state's standards for this grade and
the grades next to it, and nothing is saved until the teacher saves it. Code checks every
code on save. A unit may mix domains, borrow from another grade, and share a standard
with another unit. Full Year generation never replaces these units.
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import logging
import os
import re
from typing import Any, Optional
from uuid import uuid4

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.class_intelligence import (
    _extract_standard_codes,
    _taught_codes,
    auto_advance_position,
    mark_has_curriculum,
)
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.course_standards import course_catalog
from src.lms_agents.tools.curriculum_units import grade_fits, load_state_units
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.grade_levels import grade_to_int
from src.lms_agents.tools.standards_match import code_key
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.roster_privacy import load_roster

log = logging.getLogger(__name__)

TEACHER_SOURCE = "teacher"
MAX_UNITS_PER_CLASS = 40
MAX_UNITS_PER_LIST = 20
MAX_STANDARDS_PER_UNIT = 30
MAX_TEXT_CHARS = 4000
MAX_NAME_CHARS = 120
MAX_SUMMARY_CHARS = 300
MAX_SUGGESTED = 10
MAX_CANDIDATES = 400
_GRADES = ["K", *[str(n) for n in range(1, 13)]]
_UNIT_START = re.compile(r"(?:,\s*|;\s*|\s+)(?=(?:module|unit|chapter|topic)\s+\d)", re.IGNORECASE)
_LIST_MARK = re.compile(r"^\s*(?:[-*•]+|\d+[.)])\s+")
_UNIT_NUMBER = re.compile(r"^\s*(?:module|unit|chapter|topic)\s+\d+\s*[:.)\u2010-\u2015-]?\s*", re.IGNORECASE)
NO_SUGGESTION = "Lulia couldn't suggest standards right now. You can search and add them."


class UnitProblem(ValueError):
    """Something the teacher can fix. The message is shown to them."""


def _one_line(text: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", text if isinstance(text, str) else "").strip()[:limit]


def _unit_key(name: Any) -> str:
    """A unit name compared loosely: case, dashes, spacing and a leading "Unit 3:" don't matter."""
    text = _UNIT_NUMBER.sub("", name if isinstance(name, str) else "")
    text = re.sub(r"[\u2010-\u2015\u2212-]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _nearby_grades(grade: str) -> list[str]:
    number = grade_to_int(grade)
    if number is None or number < 0 or number > 12:
        return [str(grade)]
    grades = [str(grade)]
    if number > 0:
        grades.append(_GRADES[number - 1])
    if number < 12:
        grades.append(_GRADES[number + 1])
    return grades


def _class_row(cur, class_id: str) -> dict:
    cur.execute(
        """SELECT c.teacher_id, c.course_id, c.grade_level, c.subject, t.state_code
             FROM classes c LEFT JOIN teachers t ON t.teacher_id = c.teacher_id
            WHERE c.class_id = %s::uuid""",
        (class_id,),
    )
    row = cur.fetchone()
    if not row:
        raise LookupError("Class not found")
    return dict(row)


def unit_catalog(class_id: str, *, suggestions: bool = False) -> dict:
    """State units and standards for a class. Studio suggestions use the course's selected rows.

    A teacher picking standards manually can also use the class grade and its neighbors.
    `in_class` marks a suggested unit the class already has under the same name.
    """
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = _class_row(cur, class_id)
        cur.execute(
            """SELECT cc.unit_name FROM curriculum_calendar cc
                 JOIN class_intelligence ci ON ci.class_id = cc.class_id
                WHERE cc.class_id = %s::uuid AND ci.has_curriculum""",
            (class_id,),
        )
        existing = {_unit_key(row["unit_name"]) for row in cur.fetchall()}
        course = course_catalog(cur, info["teacher_id"], class_id) if info.get("course_id") else None
    finally:
        cur.close()
        conn.close()
    grade = str(info.get("grade_level") or "").strip()
    subject = str(info.get("subject") or "").strip()
    state = info.get("state_code")
    base = {"class_grade": grade, "subject": subject, "state_code": state, "note": None,
            "standards": [], "state_units": []}
    if not grade or not subject:
        return {**base, "note": "Add a grade and subject to this class first."}
    if not state:
        return {**base, "note": "Add your state to your profile so Lulia can find your standards."}

    if course is None:
        found = grade_catalog(state, grade, subject)
    else:
        base.update(subject=course["subject"], course_id=course["course_id"])
        rows = [_unit_standard(row, grade, grade) for row in course["standards"]]
        if not suggestions:
            # Manual selection can extend the course, including to an adjacent grade.
            already = {s["code"] for s in rows}
            options = grade_catalog(state, grade, course["subject"])
            rows.extend(s for s in options["standards"] if s["code"] not in already)
        found = {**course, "standards": rows}
    base["note"] = found["note"]
    base["state_units"] = [
        {
            "name": unit["name"],
            "codes": [s["code"] for s in unit["standards"]],
            "in_class": _unit_key(unit["name"]) in existing,
        }
        for unit in found["units"]
    ]
    return {**base, "standards": found["standards"]}


def _unit_standard(standard: dict, grade: str, fallback_grade: str) -> dict:
    label = standard.get("grade_level") or fallback_grade
    return {"code": standard["code"], "tier": standard.get("tier"), "description": standard["description"],
            "standard_id": standard.get("standard_id"), "framework_id": standard.get("framework_id"),
            "subject": standard.get("subject"),
            "grade": label, "domain": standard.get("topic") or standard.get("strand") or "",
            "other_grade": not grade_fits(label, grade)}


def grade_catalog(state: str, grade: str, subject: str) -> dict:
    """A state's real standards for a grade and the grades beside it, the grade's own first, with no class needed:
    {note, units (the grade's own), standards}. ``fallback`` is set when the state is not loaded and these are Common Core."""
    seen: set[str] = set()
    standards: list[dict] = []
    own: dict = {"note": None, "units": [], "is_fallback": False}
    blocked = set()
    for index, nearby in enumerate(_nearby_grades(grade)):
        loaded = load_state_units(state, nearby, subject)
        if index == 0:
            own = loaded
            blocked.update(loaded.get("conflicting_codes") or ())
        elif bool(loaded.get("is_fallback")) != bool(own.get("is_fallback")):
            # A state's list and Common Core are never mixed. A grade beside the class's joins only when it
            # comes from the same place, or Common Core codes would be offered as the state's own.
            continue
        for unit in loaded["units"]:
            for standard in unit["standards"]:
                if standard["code"] in seen or code_key(standard["code"]) in blocked:
                    continue
                seen.add(standard["code"])
                standards.append(_unit_standard(standard, grade, nearby))
    standards.sort(key=lambda s: s["other_grade"])     # stable: the class's own grade comes first
    return {"note": own.get("note"), "units": own.get("units") or [], "fallback": bool(own.get("is_fallback")),
            "standards": standards}


def parse_unit_list(text: str) -> list[dict]:
    """A pasted list becomes units: one per line, or split before each "Module 3" on one line."""
    lines = [line for line in re.split(r"[\r\n]+", text or "") if line.strip()]
    if len(lines) == 1:
        lines = _UNIT_START.split(lines[0])
    units = []
    for line in lines:
        entry = _one_line(_LIST_MARK.sub("", line).strip(" ,;"), MAX_NAME_CHARS)
        if not entry:
            continue
        _, colon, after = entry.partition(":")
        units.append({"name": entry, "summary": after.strip() if colon else ""})
    if not units:
        raise UnitProblem("Type at least one unit.")
    if len(units) > MAX_UNITS_PER_LIST:
        raise UnitProblem(f"Add up to {MAX_UNITS_PER_LIST} units at a time.")
    return units


def _suggest(entries: list[dict], catalog: dict, teacher_id: str, client=None) -> Optional[dict[int, list[str]]]:
    """One cheap call. Returns the codes per unit, or None when the model could not answer."""
    from src.lms_agents.tools.curriculum_generator import _extract_json

    if client is None and not llm_api_key("openai"):
        return None
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        roster = load_roster(cur, teacher_id)
    finally:
        cur.close()
        conn.close()
    candidates = catalog["standards"][:MAX_CANDIDATES]
    listing = "\n".join(f"[grade {s['grade']}] {s['code']}: {s['description'][:190]}" for s in candidates)
    asked = "\n".join(
        f"{index}. {roster.hide(entry['ask'])}" for index, entry in enumerate(entries)
    )
    user = f"""A grade {catalog['class_grade']} {catalog['subject']} teacher describes their units in their own words.
Choose the standards each unit directly teaches, from this list only.

UNITS:
{asked}

STANDARDS:
{listing}

RULES:
- Use the class's own grade ({catalog['class_grade']}) whenever a standard there fits.
- Use another grade only when the unit names a skill the class's grade does not contain.
- Choose only standards the named skills directly teach. Fewer is better than a loose fit.
- A standard may appear in more than one unit. If nothing fits a unit, give it an empty list.

Return a JSON object: {{"units": [{{"index": 0, "codes": ["CODE"]}}]}}
Respond with ONLY the JSON object."""
    try:
        model = client or get_client(provider="openai", api_key=llm_api_key("openai"))
        model_id = os.environ.get("OPENAI_UNITS_MODEL") or model_for("fast")
        with usage_context(agent="custom_units", teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=2048,
                system="You match a teacher's units to education standards. You only use codes from the list.",
                messages=[{"role": "user", "content": user}],
            )
        reply = _extract_json(response_text(response))
    except Exception as exc:  # noqa: BLE001
        log.warning(f"[CustomUnits] Suggestion failed: {exc}")
        return None
    if not isinstance(reply, dict) or not isinstance(reply.get("units"), list):
        return None
    picks: dict[int, list[str]] = {}
    for item in reply["units"]:
        if isinstance(item, dict) and isinstance(item.get("index"), int) and isinstance(item.get("codes"), list):
            picks[item["index"]] = [c for c in item["codes"] if isinstance(c, str)]
    return picks


def draft_units(
    class_id: str,
    teacher_id: str,
    text: str,
    name: Optional[str] = None,
    single: bool = False,
    client=None,
) -> dict:
    """Suggested units for the teacher to review. Nothing is stored."""
    text = (text or "")[:MAX_TEXT_CHARS]
    if single:
        title, about = _one_line(name, MAX_NAME_CHARS), _one_line(text, MAX_SUMMARY_CHARS)
        if not title and not about:
            raise UnitProblem("Name the unit or say what's in it.")
        entries = [{"name": title or about[:MAX_NAME_CHARS], "summary": about if title else "",
                    "ask": f"{title}: {about}".strip(": ")}]
    else:
        entries = [{**entry, "ask": entry["name"]} for entry in parse_unit_list(text)]

    catalog = unit_catalog(class_id, suggestions=True)
    known = [s["code"] for s in catalog["standards"]]
    # A listed unit named like one of the state's units gets that unit's standards, with no model call.
    by_name = {} if single else {_unit_key(u["name"]): set(u["codes"]) for u in catalog["state_units"]}
    fixed = {i: by_name[_unit_key(e["name"])] for i, e in enumerate(entries) if _unit_key(e["name"]) in by_name}
    open_entries = [i for i in range(len(entries)) if i not in fixed]
    picks: Optional[dict[int, list[str]]] = None
    if not open_entries:
        picks = {}
    elif known:
        asked = _suggest([entries[i] for i in open_entries], catalog, teacher_id, client=client)
        if asked is not None:
            picks = {open_entries[n]: codes for n, codes in asked.items() if 0 <= n < len(open_entries)}
    units = []
    for index, entry in enumerate(entries):
        if index in fixed:
            codes = [code for code in known if code in fixed[index]][:MAX_STANDARDS_PER_UNIT]
        else:
            chosen = set((picks or {}).get(index) or [])
            codes = [code for code in known if code in chosen][:MAX_SUGGESTED]
        units.append({"name": entry["name"], "summary": entry["summary"], "codes": codes})
    note = catalog["note"] or (None if picks is not None else NO_SUGGESTION)
    return {"units": units, "suggested": picks is not None, "note": note}


def _checked_unit(unit: dict, allowed: set[str], roster) -> dict:
    name = _one_line(unit.get("name"), MAX_NAME_CHARS + 1)
    summary = _one_line(unit.get("summary"), MAX_SUMMARY_CHARS)
    if not name:
        raise UnitProblem("Give every unit a name.")
    if len(name) > MAX_NAME_CHARS:
        raise UnitProblem(f"Keep unit names under {MAX_NAME_CHARS} characters.")
    # Unit names and summaries are sent to the planner, so a student's name can't live in them.
    if roster.hide(name) != name or roster.hide(summary) != summary:
        raise UnitProblem("Take the student's name out of this unit. Unit names are shared with Lulia's AI.")
    codes = list(dict.fromkeys(c.strip() for c in unit.get("standards") or [] if isinstance(c, str) and c.strip()))
    if len(codes) > MAX_STANDARDS_PER_UNIT:
        raise UnitProblem(f"A unit can have up to {MAX_STANDARDS_PER_UNIT} standards.")
    if set(codes) - allowed:
        raise UnitProblem("One of those standards isn't available for this class.")
    return {"name": name, "summary": summary, "standards": codes}


def save_units(class_id: str, teacher_id: str, units: list[dict], *, extra_allowed: frozenset = frozenset()) -> list[dict]:
    """Adds the teacher's units after the class's existing ones. ``extra_allowed`` are codes an HMH unit of the class's
    own book brings from a grade further away (Phase 165): the teacher was told its grade and chose it."""
    allowed = {s["code"] for s in unit_catalog(class_id)["standards"]} | set(extra_allowed)
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid FOR UPDATE", (class_id,))
        roster = load_roster(cur, teacher_id)
        checked = [_checked_unit(unit, allowed, roster) for unit in units]

        # Generated units from before the class was marked were never shown. Don't reveal them now.
        cur.execute(
            """DELETE FROM curriculum_calendar cc
                WHERE cc.class_id = %s::uuid AND cc.generation_source = 'ai_generated'
                  AND NOT EXISTS (SELECT 1 FROM class_intelligence ci
                                   WHERE ci.class_id = cc.class_id AND ci.has_curriculum)""",
            (class_id,),
        )
        cur.execute(
            """SELECT COUNT(*) AS units, COALESCE(MAX(COALESCE(sort_order, week_number)), 0) AS last
                 FROM curriculum_calendar WHERE class_id = %s::uuid""",
            (class_id,),
        )
        existing = cur.fetchone()
        if existing["units"] + len(checked) > MAX_UNITS_PER_CLASS:
            raise UnitProblem(f"A class can have up to {MAX_UNITS_PER_CLASS} units.")

        saved = []
        for offset, unit in enumerate(checked, start=1):
            calendar_id, seq = str(uuid4()), existing["last"] + offset
            cur.execute(
                """INSERT INTO curriculum_calendar
                   (calendar_id, class_id, week_number, unit_name, topic, standards_scheduled,
                    is_assessment_week, unit_status, sort_order, generation_source)
                   VALUES (%s, %s::uuid, %s, %s, %s, %s, false, 'planned', %s, %s)""",
                (calendar_id, class_id, seq, unit["name"], unit["summary"], Json(unit["standards"]), seq, TEACHER_SOURCE),
            )
            saved.append({"calendar_id": calendar_id, "unit_number": seq, **unit})
        mark_has_curriculum(cur, class_id)
        conn.commit()
        return saved
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def update_unit(class_id: str, teacher_id: str, calendar_id: str, unit: dict) -> dict:
    """Edits any unit. An edited generated unit becomes the teacher's, so Full Year keeps it."""
    allowed = {s["code"] for s in unit_catalog(class_id)["standards"]}
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid FOR UPDATE", (class_id,))
        cur.execute(
            """SELECT standards_scheduled, unit_status, generation_source FROM curriculum_calendar
                WHERE calendar_id = %s::uuid AND class_id = %s::uuid""",
            (calendar_id, class_id),
        )
        row = cur.fetchone()
        if not row:
            raise LookupError("That unit isn't in this class.")
        allowed |= set(_extract_standard_codes(row["standards_scheduled"]))     # an uploaded code stays valid
        checked = _checked_unit(unit, allowed, load_roster(cur, teacher_id))

        taught = _taught_codes(cur, class_id)
        finished = bool(checked["standards"]) and set(checked["standards"]) <= taught
        status = row["unit_status"]
        if finished and status != "skipped":
            status = "completed"
        elif not finished and status == "completed":
            status = "in_progress"
        source = TEACHER_SOURCE if row["generation_source"] == "ai_generated" else row["generation_source"]
        cur.execute(
            """UPDATE curriculum_calendar
                  SET unit_name = %s, topic = %s, standards_scheduled = %s, unit_status = %s, generation_source = %s
                WHERE calendar_id = %s::uuid""",
            (checked["name"], checked["summary"], Json(checked["standards"]), status, source, calendar_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    auto_advance_position(class_id)
    return {"calendar_id": calendar_id, **checked}


def _renumber(cur, class_id: str) -> int:
    cur.execute(
        """UPDATE curriculum_calendar cc SET sort_order = ranked.position
             FROM (SELECT calendar_id,
                          ROW_NUMBER() OVER (ORDER BY COALESCE(sort_order, week_number), calendar_id) AS position
                     FROM curriculum_calendar WHERE class_id = %s::uuid) ranked
            WHERE cc.calendar_id = ranked.calendar_id""",
        (class_id,),
    )
    return cur.rowcount


def delete_unit(class_id: str, calendar_id: str) -> dict:
    """Removes a unit. Sheets and taught marks belong to the class and stay."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid FOR UPDATE", (class_id,))
        cur.execute(
            "DELETE FROM curriculum_calendar WHERE calendar_id = %s::uuid AND class_id = %s::uuid",
            (calendar_id, class_id),
        )
        if cur.rowcount == 0:
            raise LookupError("That unit isn't in this class.")
        remaining = _renumber(cur, class_id)
        if remaining:
            mark_has_curriculum(cur, class_id)
        else:
            cur.execute(
                """UPDATE class_intelligence
                      SET has_curriculum = false, current_calendar_id = NULL, position_source = 'auto'
                    WHERE class_id = %s::uuid""",
                (class_id,),
            )
        conn.commit()
        return {"deleted": True, "units_left": remaining}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def reorder_units(class_id: str, calendar_ids: list[str]) -> dict:
    """Puts the class's units in the teacher's order. Every unit must be listed once."""
    ordered = [str(c) for c in calendar_ids]
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid FOR UPDATE", (class_id,))
        cur.execute("SELECT calendar_id FROM curriculum_calendar WHERE class_id = %s::uuid", (class_id,))
        existing = {str(r["calendar_id"]) for r in cur.fetchall()}
        if len(ordered) != len(set(ordered)) or set(ordered) != existing:
            raise UnitProblem("Your units changed. Refresh the page and try again.")
        for position, calendar_id in enumerate(ordered, start=1):
            cur.execute(
                "UPDATE curriculum_calendar SET sort_order = %s WHERE calendar_id = %s::uuid",
                (position, calendar_id),
            )
        conn.commit()
        return {"status": "ok"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
