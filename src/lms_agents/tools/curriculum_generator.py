"""
Curriculum Generator — builds a scope & sequence from state standards.

For teachers who don't have a pacing guide. `curriculum_units` works out, with no
model call, which standards a class really has and the state's own topics. From those:

  - "one_unit"  — the topic the teacher picked, with exactly that topic's standards
  - "full_year" — every standard, grouped and ordered into units by the model

The model writes names, summaries and order. Code decides which standards are in the
curriculum: an unknown code is dropped and a missing one is put back. If the model
fails, the state's own topics are the units.

The result is stored in curriculum_calendar with generation_source='ai_generated' and
behaves like an uploaded pacing guide from then on.
"""
from src.lms_agents.tools.openai_backend import OpenAIMessagesClient
from src.lms_agents.tools.model_roles import model_for
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
import json
import logging
import os
import re
from uuid import uuid4

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.class_intelligence import _extract_standard_codes, mark_has_curriculum
from src.lms_agents.tools.course_standards import load_course_catalog
from src.lms_agents.tools.curriculum_units import load_state_units
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.standards_match import STATE_NAMES

log = logging.getLogger(__name__)

SONNET = os.getenv("OPENAI_CURRICULUM_MODEL") or model_for("routine")
MAX_UNITS = 10
MAX_UNIT_WEEKS = 18


def _get_client() -> OpenAIMessagesClient:
    return get_client(api_key=llm_api_key())


def _available_units(class_id: str | None, state_code: str, grade_level: str, subject: str) -> dict:
    catalog = load_course_catalog(class_id, state_code) if class_id else None
    return catalog if catalog is not None else load_state_units(state_code, grade_level, subject)


def _fetch_state_standards(
    state_code: str,
    grade_level: str,
    subject: str,
) -> list[dict]:
    """The class's real standards for a state (Common Core if the state has none)."""
    return load_state_units(state_code, grade_level, subject)["standards"]


def _extract_json(text: str) -> dict | list | None:
    """Extract JSON from a Claude response."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"```(?:json)?\s*\n?([\s\S]*?)\n?```", text)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    # Find outermost { or [
    for start_char, end_char in [("{", "}"), ("[", "]")]:
        start = text.find(start_char)
        if start >= 0:
            depth = 0
            for i in range(start, len(text)):
                if text[i] == start_char:
                    depth += 1
                elif text[i] == end_char:
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(text[start : i + 1])
                        except json.JSONDecodeError:
                            break
    return None


def _ask_for_json(system: str, user: str, max_tokens: int) -> dict | None:
    """One model call. None on any failure, because the callers have a plain fallback."""
    try:
        resp = _get_client().messages.create(
            model=SONNET,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        result = _extract_json(response_text(resp))
    except Exception as e:
        log.warning(f"[CurrGen] Model call failed: {e}")
        return None
    if not isinstance(result, dict):
        log.warning("[CurrGen] Model reply was not a JSON object")
        return None
    return result


def _clean_text(value, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:limit]


def _clean_weeks(value) -> int | None:
    try:
        weeks = int(value)
    except (TypeError, ValueError):
        return None
    return weeks if 1 <= weeks <= MAX_UNIT_WEEKS else None


def _standards_text(standards: list[dict]) -> str:
    return "\n".join(f"- {s['code']}: {s['description']}" for s in standards)


def _designer_prompt(grade_level: str, subject: str) -> str:
    return (
        f"You are an expert curriculum designer for grade {grade_level} {subject}. "
        f"You know how teachers actually sequence their year: foundational skills first, "
        f"building to more complex applications."
    )


def _unit_from_topic(topic_unit: dict, codes: list[str] | None = None) -> dict:
    """A unit that is one of the state's topics, written with no model."""
    return {
        "unit_name": topic_unit["name"],
        "topic": topic_unit.get("strand") or topic_unit["name"],
        "estimated_weeks": None,
        "standards": codes if codes is not None else [s["code"] for s in topic_unit["standards"]],
        "rationale": "",
    }


def _write_one_unit(topic_unit: dict, grade_level: str, subject: str, framework_name: str) -> dict:
    """The picked topic with its exact standards. The model only describes it."""
    user = f"""A teacher is planning one unit of grade {grade_level} {subject}.

FRAMEWORK: {framework_name}
UNIT: {topic_unit['name']}
STANDARDS IN THIS UNIT:
{_standards_text(topic_unit['standards'])}

Return a JSON object:
{{
  "topic": "one plain sentence, at most 16 words, saying what students learn in this unit",
  "estimated_weeks": 3,
  "rationale": "one sentence on how these standards build on each other"
}}

Respond with ONLY the JSON object."""
    reply = _ask_for_json(_designer_prompt(grade_level, subject), user, max_tokens=1024) or {}
    unit = _unit_from_topic(topic_unit)
    unit["topic"] = _clean_text(reply.get("topic"), 200) or unit["topic"]
    unit["estimated_weeks"] = _clean_weeks(reply.get("estimated_weeks"))
    unit["rationale"] = _clean_text(reply.get("rationale"), 500)
    return unit


def settle_year(model_units, topic_units: list[dict]) -> list[dict]:
    """Holds the model's plan to the real standards: each exactly once, none invented."""
    topic_of = {s["code"]: unit["unit_id"] for unit in topic_units for s in unit["standards"]}
    placed: set[str] = set()
    settled: list[dict] = []
    for raw in model_units if isinstance(model_units, list) else []:
        if not isinstance(raw, dict) or not isinstance(raw.get("standards"), list):
            continue
        codes = []
        for code in raw["standards"]:
            code = code.strip() if isinstance(code, str) else ""
            if code in topic_of and code not in placed:
                placed.add(code)
                codes.append(code)
        if not codes:
            continue
        settled.append({
            "unit_name": _clean_text(raw.get("unit_name"), 120) or f"Unit {len(settled) + 1}",
            "topic": _clean_text(raw.get("topic"), 200),
            "estimated_weeks": _clean_weeks(raw.get("estimated_weeks")),
            "standards": codes,
            "rationale": _clean_text(raw.get("rationale"), 500),
        })
    if not settled:
        return [_unit_from_topic(unit) for unit in topic_units]

    for topic_unit in topic_units:
        missing = [s["code"] for s in topic_unit["standards"] if s["code"] not in placed]
        if not missing:
            continue
        unit_id = topic_unit["unit_id"]
        home = max(settled, key=lambda u: sum(topic_of[c] == unit_id for c in u["standards"]))
        if any(topic_of[c] == unit_id for c in home["standards"]):
            home["standards"].extend(missing)
        else:
            settled.append(_unit_from_topic(topic_unit, missing))
    return settled


def _plan_full_year(available: dict, grade_level: str, subject: str) -> list[dict]:
    standards, topic_units = available["standards"], available["units"]
    target = min(MAX_UNITS, max(len(topic_units), round(len(standards) / 5)))
    highest = min(MAX_UNITS, target + 2)
    by_topic = "\n\n".join(
        f"{unit['name']}:\n{_standards_text(unit['standards'])}" for unit in topic_units
    )
    user = f"""Create a full-year scope and sequence for grade {grade_level} {subject}.

FRAMEWORK: {available['framework_name']}
STANDARDS ({len(standards)} total), under the framework's own topics:

{by_topic}

Group these standards into {target} to {highest} teaching units across a school year of
about 36 weeks. Keep a topic's standards together unless splitting a large topic helps.
Order the units the way a teacher would teach them, foundations first.

Return a JSON object:
{{
  "units": [
    {{
      "unit_name": "teacher-friendly name",
      "topic": "one plain sentence, at most 16 words, saying what students learn",
      "estimated_weeks": 3,
      "standards": ["CODE1", "CODE2"],
      "rationale": "one sentence on why this unit comes here in the year"
    }}
  ]
}}

IMPORTANT:
- Use every standard code above exactly once, copied exactly
- Unit names read like a teacher's ("Fractions: Building Understanding"), not a code
- Respond with ONLY the JSON object"""
    reply = _ask_for_json(_designer_prompt(grade_level, subject), user, max_tokens=8192) or {}
    return settle_year(reply.get("units"), topic_units)


def generate_curriculum_from_standards(
    grade_level: str,
    subject: str,
    state_code: str,
    scope: str = "full_year",
    unit_id: str | None = None,
    teacher_id: str | None = None,
    class_id: str | None = None,
) -> dict:
    """Build a curriculum from the state's standards and store it for the class.

    Args:
        grade_level: e.g., "4", "K", "7"
        subject: e.g., "Math", "ELA", "Science"
        state_code: e.g., "OH", "TX", "CA"
        scope: "full_year" or "one_unit"
        unit_id: the state topic to build, required for "one_unit"
        teacher_id: the teacher paying for the model call
        class_id: the class to attach the curriculum to

    Returns:
        dict with the stored units and metadata, or {"error": ..., "units": []}.
    """
    log.info(
        f"[CurrGen] Generating {scope} curriculum: "
        f"grade={grade_level} subject={subject} state={state_code} unit={unit_id}"
    )
    available = _available_units(class_id, state_code, grade_level, subject)
    if not available["standards"]:
        return {
            "error": available.get("note") or (f"Lulia doesn't have {STATE_NAMES.get(str(state_code or '').upper(), state_code)} "
                                               f"{subject} standards for grade {grade_level} yet."),
            "units": [],
        }
    framework_name = available["framework_name"]
    log.info(f"[CurrGen] {len(available['standards'])} standards in {len(available['units'])} topics from {framework_name}")

    with usage_context(agent="curriculum", teacher_id=teacher_id):
        if scope == "one_unit":
            topic_unit = next((u for u in available["units"] if u["unit_id"] == unit_id), None)
            if topic_unit is None:
                return {"error": "Choose a unit from the list first.", "units": []}
            drafted = [_write_one_unit(topic_unit, grade_level, subject, framework_name)]
        elif scope == "full_year":
            if not available["full_year_available"]:
                return {
                    "error": "These standards span several courses, so build one unit at a time.",
                    "units": [],
                }
            drafted = _plan_full_year(available, grade_level, subject)
        else:
            return {"error": f"Unknown scope: {scope}", "units": []}

    log.info(f"[CurrGen] Drafted {len(drafted)} units")
    stored = (
        _store_generated_curriculum(class_id, drafted, replace_all=scope == "full_year")
        if class_id
        else drafted
    )
    return {
        "units": stored,
        "framework_name": framework_name,
        "state_code": state_code,
        "grade_level": grade_level,
        "subject": subject,
        "scope": scope,
        "is_fallback": available["is_fallback"],
        "note": available["note"],
        "standards_count": sum(len(u["standards"]) for u in drafted),
        "units_count": len(drafted),
        "class_id": class_id,
        "generation_source": "ai_generated",
    }


def units_for_class(class_id: str, grade_level: str, subject: str, state_code: str) -> dict:
    """The unit picker: the state's topics and which are already in this class's curriculum."""
    available = _available_units(class_id, state_code, grade_level, subject)
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT cc.standards_scheduled
                 FROM curriculum_calendar cc
                 JOIN class_intelligence ci ON ci.class_id = cc.class_id
                WHERE cc.class_id = %s AND ci.has_curriculum""",
            (class_id,),
        )
        scheduled = {
            code for row in cur.fetchall() for code in _extract_standard_codes(row["standards_scheduled"])
        }
    finally:
        cur.close()
        conn.close()
    return {
        "state_code": available["state_code"],
        "grade_level": available["grade_level"],
        "subject": available["subject"],
        "framework_name": available["framework_name"],
        "is_fallback": available["is_fallback"],
        "note": available["note"],
        "available_tier": available.get("available_tier"),
        "full_year_available": available["full_year_available"],
        "units": [
            {
                "unit_id": unit["unit_id"],
                "name": unit["name"],
                "strand": unit["strand"],
                "standards_count": unit["standards_count"],
                "codes": [s["code"] for s in unit["standards"]],
                "in_curriculum": all(s["code"] in scheduled for s in unit["standards"]),
            }
            for unit in available["units"]
        ],
    }


def _insert_unit(cur, class_id: str, unit: dict, seq: int) -> str:
    calendar_id = str(uuid4())
    cur.execute(
        """INSERT INTO curriculum_calendar
           (calendar_id, class_id, week_number, unit_name, topic,
            standards_scheduled, pacing_notes, is_assessment_week,
            unit_status, sort_order, generation_source)
           VALUES (%s, %s, %s, %s, %s, %s, %s, false, 'planned', %s, 'ai_generated')""",
        (
            calendar_id,
            class_id,
            seq,
            unit["unit_name"],
            unit.get("topic", ""),
            Json(unit["standards"]),
            unit.get("rationale", ""),
            seq,
        ),
    )
    return calendar_id


def _merge_one_unit(cur, class_id: str, unit: dict, generated: list[dict], next_seq: int) -> tuple[str, int]:
    """Puts a unit in the class without repeating a standard. A unit it replaces keeps its place and status."""
    codes = set(unit["standards"])
    name = unit["unit_name"].strip().lower()
    replaced: list[dict] = []
    for row in generated:
        row_codes = _extract_standard_codes(row["standards_scheduled"])
        if (row["unit_name"] or "").strip().lower() == name or (row_codes and set(row_codes) <= codes):
            replaced.append(row)
        elif codes & set(row_codes):
            cur.execute(
                "UPDATE curriculum_calendar SET standards_scheduled = %s WHERE calendar_id = %s",
                (Json([c for c in row_codes if c not in codes]), row["calendar_id"]),
            )
    if not replaced:
        return _insert_unit(cur, class_id, unit, next_seq), next_seq

    kept = replaced[0]
    cur.execute(
        """UPDATE curriculum_calendar
              SET unit_name = %s, topic = %s, standards_scheduled = %s, pacing_notes = %s
            WHERE calendar_id = %s""",
        (unit["unit_name"], unit.get("topic", ""), Json(unit["standards"]), unit.get("rationale", ""), kept["calendar_id"]),
    )
    if len(replaced) > 1:
        extra = [str(r["calendar_id"]) for r in replaced[1:]]
        cur.execute(
            """UPDATE class_intelligence SET current_calendar_id = %s
                WHERE class_id = %s AND current_calendar_id = ANY(%s::uuid[])""",
            (kept["calendar_id"], class_id, extra),
        )
        cur.execute("DELETE FROM curriculum_calendar WHERE calendar_id = ANY(%s::uuid[])", (extra,))
    return str(kept["calendar_id"]), kept["seq"]


def _store_generated_curriculum(class_id: str, units: list[dict], replace_all: bool) -> list[dict]:
    """Saves units and marks the class in one transaction, so a saved unit is always shown.

    A full year replaces the class's generated units. One unit replaces only the unit it
    repeats. A pacing guide the teacher uploaded is never removed.
    """
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    stored = []
    try:
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s FOR UPDATE", (class_id,))
        cur.execute("SELECT has_curriculum FROM class_intelligence WHERE class_id = %s", (class_id,))
        intel = cur.fetchone()
        cur.execute(
            """SELECT calendar_id, unit_name, standards_scheduled, generation_source,
                      COALESCE(sort_order, week_number, 0) AS seq
                 FROM curriculum_calendar
                WHERE class_id = %s
                ORDER BY seq, calendar_id""",
            (class_id,),
        )
        existing = [dict(r) for r in cur.fetchall()]
        generated = [r for r in existing if r["generation_source"] == "ai_generated"]

        # Units saved while the class was unmarked were never shown to the teacher.
        if generated and (replace_all or not (intel and intel["has_curriculum"])):
            cur.execute(
                "DELETE FROM curriculum_calendar WHERE calendar_id = ANY(%s::uuid[])",
                ([str(r["calendar_id"]) for r in generated],),
            )
            existing = [r for r in existing if r["generation_source"] != "ai_generated"]
            generated = []

        next_seq = max((r["seq"] for r in existing), default=0) + 1
        for unit in units:
            if replace_all:
                calendar_id, seq = _insert_unit(cur, class_id, unit, next_seq), next_seq
            else:
                calendar_id, seq = _merge_one_unit(cur, class_id, unit, generated, next_seq)
            next_seq = max(next_seq, seq + 1)
            stored.append({
                "calendar_id": calendar_id,
                "unit_number": seq,
                "unit_name": unit["unit_name"],
                "topic": unit.get("topic"),
                "standards": unit["standards"],
                "estimated_weeks": unit.get("estimated_weeks"),
                "rationale": unit.get("rationale"),
            })

        mark_has_curriculum(cur, class_id)
        conn.commit()
        log.info(f"[CurrGen] Stored {len(stored)} units for class {class_id}")
    except Exception as e:
        conn.rollback()
        log.error(f"[CurrGen] Failed to store curriculum: {e}")
        raise
    finally:
        cur.close()
        conn.close()

    return stored
