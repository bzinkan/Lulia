"""One standard of a class: its wording, its sheets, and whether it is taught.

Any standard the class can use may be marked (Phase 124): one in its units, one its HMH lessons carry, or one of its
subject in a state's, the national or the teacher's own list. A sheet being made says nothing about what happened in the room, so only the teacher's
tap marks a standard as taught. Progress and the class's position follow that mark.
No model call and no student data.
"""
from __future__ import annotations

import re
from typing import Optional

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.class_intelligence import (
    _extract_standard_codes,
    _taught_codes,
    auto_advance_position,
)
from src.lms_agents.tools.curriculum_units import grade_fits, standard_details
from src.lms_agents.tools.course_standards import load_course_catalog
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_match import OWN_STANDARDS_SQL, code_key, standards_subject

SHEETS_SHOWN = 5
TOPIC_MAX_CHARS = 180
_SENTENCE_END = re.compile(r"(?<!e\.g\.)(?<!i\.e\.)(?<=[.!?])\s+")


def topic_from_wording(wording: Optional[str]) -> str:
    """A standard's first sentence, short enough to be the Topic of a sheet."""
    text = re.sub(r"\s+", " ", wording or "").strip()
    if not text:
        return ""
    first = _SENTENCE_END.split(text, maxsplit=1)[0]
    if len(first) > TOPIC_MAX_CHARS:
        first = first[:TOPIC_MAX_CHARS].rsplit(" ", 1)[0]
    return first.rstrip(" .,;:")


def _class_info(cur, class_id: str) -> dict:
    cur.execute(
        """SELECT c.teacher_id, c.course_id, c.grade_level, COALESCE(tc.subject, c.subject) AS subject, t.state_code
             FROM classes c LEFT JOIN teachers t ON t.teacher_id = c.teacher_id
             LEFT JOIN teacher_courses tc ON tc.course_id = c.course_id AND tc.teacher_id = c.teacher_id
                                         AND t.workspace_environment = 'high_school'
            WHERE c.class_id = %s::uuid""",
        (class_id,),
    )
    row = cur.fetchone()
    return dict(row) if row else {}


def details_for_class(class_id, info, codes):
    """Resolve course selections by framework, with the regular class lookup for other codes."""
    course = load_course_catalog(class_id) if info.get("course_id") else None
    return standard_details(codes, info.get("state_code"), info.get("grade_level"),
                            info.get("subject"), info.get("teacher_id"), course=course)


def _scheduled_codes(cur, class_id: str) -> list[str]:
    cur.execute(
        """SELECT standards_scheduled FROM curriculum_calendar
            WHERE class_id = %s::uuid
            ORDER BY COALESCE(sort_order, week_number), calendar_id""",
        (class_id,),
    )
    codes: list[str] = []
    for row in cur.fetchall():
        for code in _extract_standard_codes(row["standards_scheduled"]):
            if code and code not in codes:
                codes.append(code)
    return codes


def _sheets_by_code(cur, teacher_id: str, class_id: str, codes: list[str]) -> dict[str, list[dict]]:
    """Finished sheets for each code, newest first. A prepared draft is not a sheet until kept."""
    from src.lms_agents.tools.create_orchestrator import template_label

    if not codes:
        return {}
    cur.execute(
        """SELECT a.assignment_id, a.title, a.output_template_id, a.created_at,
                  a.source_assignment_id, a.standards_ids
             FROM assignments a
            WHERE a.teacher_id = %s::uuid
              AND a.status IN ('complete', 'ready')
              AND (a.prepared_at IS NULL OR a.kept_at IS NOT NULL)
              AND (a.class_id = %s::uuid OR EXISTS (
                      SELECT 1 FROM sheet_codes sc
                       WHERE sc.assignment_id = a.assignment_id AND sc.class_id = %s::uuid))
              AND a.standards_ids ?| %s::text[]
            ORDER BY a.created_at DESC, a.assignment_id""",
        (teacher_id, class_id, class_id, codes),
    )
    rows = [dict(r) for r in cur.fetchall()]
    # A refined sheet replaces its earlier version in this list. A deck made from it does not.
    replaced = {
        (str(r["source_assignment_id"]), r["output_template_id"]) for r in rows if r["source_assignment_id"]
    }
    wanted = set(codes)
    sheets: dict[str, list[dict]] = {}
    for row in rows:
        if (str(row["assignment_id"]), row["output_template_id"]) in replaced:
            continue
        tagged = row["standards_ids"] if isinstance(row["standards_ids"], list) else []
        for code in {c for c in tagged if isinstance(c, str)} & wanted:
            sheets.setdefault(code, []).append({
                "assignment_id": str(row["assignment_id"]),
                "title": row["title"] or "Untitled sheet",
                "template_label": template_label(row["output_template_id"]),
                "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            })
    return sheets


def standards_for_class(class_id: str) -> dict:
    """Every standard in the class's curriculum, for the Curriculum page."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = _class_info(cur, class_id)
        codes = _scheduled_codes(cur, class_id)
        cur.execute(
            "SELECT standard_code, taught_at FROM class_standards_taught WHERE class_id = %s::uuid",
            (class_id,),
        )
        taught = {row["standard_code"]: row["taught_at"] for row in cur.fetchall()}
        sheets = _sheets_by_code(cur, str(info.get("teacher_id")), class_id, codes)
    finally:
        cur.close()
        conn.close()

    details = details_for_class(class_id, info, codes)
    return {
        "standards": {
            code: {
                "code": code,
                "description": (details.get(code) or {}).get("description"),
                "grade_level": (details.get(code) or {}).get("grade_level"),
                "other_grade": bool(details.get(code))
                and not grade_fits(details[code].get("grade_level"), info.get("grade_level")),
                "taught": code in taught,
                "taught_at": taught[code].isoformat() if code in taught else None,
                "sheets": sheets.get(code, [])[:SHEETS_SHOWN],
                "sheets_count": len(sheets.get(code, [])),
            }
            for code in codes
        }
    }


def _known(cur, class_id: str, info: dict, code: str) -> bool:
    """True for a standard this class can use: never a made-up code, another subject's or another teacher's upload."""
    if not code or not info:
        return False
    if code in _scheduled_codes(cur, class_id):
        return True
    cur.execute("SELECT to_regclass('public.class_textbook_lessons') IS NOT NULL AS present")
    if cur.fetchone()["present"]:
        cur.execute(
            "SELECT 1 FROM class_textbook_lessons WHERE class_id = %s::uuid AND (target_standards ? %s OR review_standards ? %s) LIMIT 1",
            (class_id, code, code),
        )
        if cur.fetchone():
            return True
    from src.lms_agents.tools.standards_switch import CURRENT_SQL
    subject = standards_subject(info.get("subject")) or ""
    cur.execute(
        f"""SELECT 1 FROM standards s JOIN standards_frameworks f ON f.framework_id = s.framework_id
             WHERE {CURRENT_SQL} AND {OWN_STANDARDS_SQL}
               AND (s.catalog_grades IS NULL OR s.catalog_grades > 0 OR f.superseded_by IS NOT NULL)
               AND s.subject ILIKE %s AND s.code = %s LIMIT 1""",
        (str(info["teacher_id"]), subject, code),
    )
    if cur.fetchone() is not None:
        return True

    # Some public social studies rows are filed under Science. Only admit the
    # exact codes the state picker retained for this class after conflict checks.
    from src.lms_agents.tools.standards_recovery import has_social_import
    from src.lms_agents.tools.standards_scope import projected_objectives

    state, grade = info.get("state_code"), info.get("grade_level")
    if not has_social_import(state, grade, subject):
        return False
    return any(row["code"] == code for row in projected_objectives(cur, state, grade, subject).values())


def standard_detail(class_id: str, code: str) -> Optional[dict]:
    """One standard for the panel any Curriculum tab opens, or None for one the class cannot use."""
    from src.lms_agents.tools.standards_shelf import coverage

    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = _class_info(cur, class_id)
        if not _known(cur, class_id, info, code):
            return None
        teacher_id = str(info["teacher_id"])
        cover = coverage(cur, class_id, teacher_id, [code])[code_key(code)]
        sheets = _sheets_by_code(cur, teacher_id, class_id, [code]).get(code, [])
    finally:
        cur.close()
        conn.close()
    found = details_for_class(class_id, info, [code]).get(code) or {}
    return {"code": code, "description": found.get("description"), "grade_level": found.get("grade_level"),
            "framework_name": found.get("framework_name"), "tier": found.get("tier"),
            "other_grade": bool(found) and not grade_fits(found.get("grade_level"), info.get("grade_level")),
            "taught": cover["taught"], "taught_at": cover["taught_at"], "sheets": sheets[:SHEETS_SHOWN], "sheets_count": len(sheets),
            "hmh": cover["hmh"], "plan": cover["plan"]}


def class_standard(class_id: str, code: str) -> Optional[dict]:
    """A standard this class can use with its wording, or None."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = _class_info(cur, class_id)
        if not _known(cur, class_id, info, code):
            return None
    finally:
        cur.close()
        conn.close()
    found = details_for_class(class_id, info, [code]).get(code) or {}
    if found.get("framework_id"):
        from src.lms_agents.tools.create_catalog import reference
        return reference(found)
    return {"code": code, "description": found.get("description")}


def set_standard_taught(class_id: str, teacher_id: str, code: str, taught: bool) -> dict:
    """The teacher's tap. Raises LookupError for a standard this class cannot use. Another spelling of the code in the
    class's units is marked with it, so one tap shows on every tab."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    taught_at = None
    try:
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid FOR UPDATE", (class_id,))
        cur.execute(
            "SELECT calendar_id, standards_scheduled, unit_status FROM curriculum_calendar WHERE class_id = %s::uuid",
            (class_id,),
        )
        units = [dict(r) for r in cur.fetchall()]
        key = code_key(code)
        spelled = {c for u in units for c in _extract_standard_codes(u["standards_scheduled"]) if c and code_key(c) == key}
        holding = [u for u in units if spelled & set(_extract_standard_codes(u["standards_scheduled"]))]
        cur.execute("SELECT standard_code FROM class_standards_taught WHERE class_id = %s::uuid", (class_id,))
        same = [row["standard_code"] for row in cur.fetchall() if code_key(row["standard_code"]) == key]
        # A mark can always be taken back, even for a standard no longer in any list of the class.
        if code not in spelled and not (same and not taught) and not _known(cur, class_id, _class_info(cur, class_id), code):
            raise LookupError("That standard is not one of this class's.")

        if taught:
            for each in sorted(spelled | {code}):
                cur.execute(
                    """INSERT INTO class_standards_taught (class_id, standard_code, taught_by)
                       VALUES (%s::uuid, %s, %s::uuid)
                       ON CONFLICT (class_id, standard_code) DO NOTHING""",
                    (class_id, each, teacher_id),
                )
            cur.execute(
                "SELECT taught_at FROM class_standards_taught WHERE class_id = %s::uuid AND standard_code = %s",
                (class_id, code),
            )
            taught_at = cur.fetchone()["taught_at"]
        else:
            cur.execute(
                "DELETE FROM class_standards_taught WHERE class_id = %s::uuid AND standard_code = ANY(%s)",
                (class_id, same),
            )

        done = _taught_codes(cur, class_id)
        for unit in holding:
            finished = set(_extract_standard_codes(unit["standards_scheduled"])) <= done
            status = "completed" if finished else ("in_progress" if unit["unit_status"] == "completed" else None)
            if status and status != unit["unit_status"]:
                cur.execute(
                    "UPDATE curriculum_calendar SET unit_status = %s WHERE calendar_id = %s",
                    (status, unit["calendar_id"]),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    auto_advance_position(class_id)
    return {"code": code, "taught": taught, "taught_at": taught_at.isoformat() if taught_at else None}
