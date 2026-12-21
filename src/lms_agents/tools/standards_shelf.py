"""The standards tabs of Curriculum: a state's own list and the teacher's uploads (Phase 124).

Each standard with its wording, the teacher's taught mark, the HMH lessons and units that teach it and how many sheets the
class has on it. Everything is read from what is stored; the only thing that changes is the mark (`class_standards`), which
belongs to the class and the code, so it shows on every tab that lists the code. No model call and no student data.
"""
from __future__ import annotations

from typing import Any, Optional

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import textbook_match, textbook_standards
from src.lms_agents.tools.class_intelligence import _extract_standard_codes
from src.lms_agents.tools.course_standards import course_catalog
from src.lms_agents.tools.curriculum_units import _natural_key, load_state_units
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.grade_levels import grade_overlap_sql
from src.lms_agents.tools.standards_match import code_key, standards_subject
from src.lms_agents.tools.standards_coverage import classroom_coverage

MAX_OWN = 1500


def _class_row(cur, class_id: str) -> dict:
    cur.execute(
        """SELECT c.teacher_id, c.course_id, c.name, c.grade_level, c.subject, t.state_code
             FROM classes c LEFT JOIN teachers t ON t.teacher_id = c.teacher_id WHERE c.class_id = %s::uuid""",
        (class_id,),
    )
    row = cur.fetchone()
    return dict(row) if row else {}


def loaded_states(cur) -> list[str]:
    cur.execute("""SELECT DISTINCT state_code FROM standards_frameworks f
                    WHERE tier = 'state' AND is_active AND state_code IS NOT NULL AND f.uploaded_by IS NULL
                      AND EXISTS (SELECT 1 FROM standards s WHERE s.framework_id = f.framework_id)""")
    return sorted(row["state_code"] for row in cur.fetchall())


def coverage(cur, class_id: str, teacher_id: str, codes: list[str]) -> dict[str, dict]:
    """By code key: {taught, taught_at, sheets, hmh: [lesson], plan: [unit name]} for each of these codes."""
    from src.lms_agents.tools.class_pacing import _load
    from src.lms_agents.tools.class_standards import _sheets_by_code
    from src.lms_agents.tools.class_textbook import pages_for, rows_for

    out = {code_key(code): {"taught": False, "taught_at": None, "sheets": 0, "hmh": [], "plan": []} for code in codes}
    cur.execute("SELECT standard_code, taught_at FROM class_standards_taught WHERE class_id = %s::uuid", (class_id,))
    for row in cur.fetchall():
        if entry := out.get(code_key(row["standard_code"])):
            entry.update(taught=True, taught_at=row["taught_at"].isoformat() if row["taught_at"] else None)
    kept = textbook_standards.kept_for(cur, class_id)       # HMH's own codes, the teacher's pick or Lulia's match (Phase 132)
    for candidate in textbook_match.candidates(rows_for(cur, class_id), pages_for(cur, class_id)):
        for code in (c["code"] for c in textbook_standards.of_lesson(candidate, kept)[0]):
            if entry := out.get(code_key(code)):
                entry["hmh"].append({"key": candidate["key"], "unit": candidate["unit_label"], "label": candidate["lesson_label"],
                                     "title": candidate["title"]})

    def in_plan(code: str, unit: Optional[str]) -> None:
        entry = out.get(code_key(code))
        if entry is not None and unit and unit not in entry["plan"]:
            entry["plan"].append(unit)

    cur.execute("SELECT unit_name, standards_scheduled FROM curriculum_calendar WHERE class_id = %s::uuid "
                "ORDER BY COALESCE(sort_order, week_number), calendar_id", (class_id,))
    for row in cur.fetchall():
        for code in _extract_standard_codes(row["standards_scheduled"]):
            in_plan(code, row["unit_name"])
    for unit in _load(cur, class_id).get("units") or []:
        for lesson in unit.get("lessons") or []:
            if not lesson.get("archived"):
                for code in lesson.get("target_standards") or []:
                    in_plan(code, unit.get("name"))
    for code, sheets in _sheets_by_code(cur, teacher_id, class_id, codes).items():
        out[code_key(code)]["sheets"] = len(sheets)
    return out


def _view(standard: dict, cover: dict[str, dict]) -> dict:
    return {"code": standard["code"], "description": standard["description"], "grade_level": standard.get("grade_level"),
            "tier": standard.get("tier"), "framework_name": standard.get("framework_name"),
            **cover[code_key(standard["code"])]}


def _totals(groups: list[dict]) -> dict:
    every = {s["code"]: s for group in groups for s in group["standards"]}.values()
    return {"standards": len(every), "taught": sum(1 for s in every if s["taught"]), "with_hmh": sum(1 for s in every if s["hmh"]),
            "with_sheets": sum(1 for s in every if s["sheets"])}


def state_conflict(class_id: str, teacher_id: str, state_code: Optional[str], code: str) -> Optional[dict]:
    """Read competing public entries for a visible, still-disputed code. No teacher records are returned."""
    from contextlib import closing

    from src.lms_agents.tools.curriculum_units import _fetch_rows
    from src.lms_agents.tools.grade_levels import grade_label
    from src.lms_agents.tools.standards_coverage import state_selection
    from src.lms_agents.tools.standards_scope import prepare_state_rows
    from src.lms_agents.tools.standards_match import STATE_NAMES
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, canonical_code, wording_digest

    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        info = _class_row(cur, class_id)
        if not info or str(info["teacher_id"]) != str(teacher_id):
            return None
        state = (state_code or info.get("state_code") or "").strip().upper()
        grade = grade_label(info.get("grade_level"))
        subject = standards_subject((info.get("subject") or "").strip())
        if state not in STATE_NAMES or not grade or not subject:
            return None
        if info.get("course_id") and course_catalog(cur, teacher_id, class_id, state) is not None:
            return None
        rows = _fetch_rows(cur, grade, subject, "f.tier = 'state' AND f.state_code = %s", (state,))
    selected, conflicts, _ = state_selection(state, grade, subject, rows)
    key = code_key(code)
    if key not in conflicts or not any(s["code"] == code for s in selected):
        return None

    publication = PUBLICATIONS.get(REFERENCE.get((state, grade, subject)))
    index = (publication.wording or {}).get(grade) if publication else None
    groups = {}
    for row in prepare_state_rows(state, grade, subject, rows):
        if code_key(row["code"]) != key:
            continue
        label = row["grade_level"]
        text = " ".join((row["description"] or "").split())
        identity = (row["framework_id"], label, row["code"], text)
        if identity in groups:
            groups[identity]["count"] += 1
            continue
        wording = "unindexed"
        if index is not None:
            expected = index.get(canonical_code(row["code"]))
            wording = "absent" if not expected else "matched" if wording_digest(text) == expected else "changed"
        groups[identity] = dict(code=row["code"], description=text, grade_level=label,
                                framework_name=row["framework_name"], count=1, wording=wording)
    ordered = sorted(groups.values(), key=lambda x: (x["wording"] != "matched", x["framework_name"] or "",
                                                     x["grade_level"] or "", x["code"], x["description"]))
    return dict(code=code, state_code=state, subject=subject, grade=grade, total=len(ordered), variants=ordered[:20])


def state_shelf(class_id: str, state_code: Optional[str] = None) -> dict[str, Any]:
    """A state's real standards for the class's grade and subject, by the state's own topics. The teacher's own state unless
    another is asked for; only a state Lulia has is offered."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = _class_row(cur, class_id)
        states = loaded_states(cur)
        home = (info.get("state_code") or "").strip().upper() or None
        state = (state_code or home or "").strip().upper() or None
        grade, subject = str(info.get("grade_level") or "").strip(), str(info.get("subject") or "").strip()
        base = {"state_code": state, "home_state": home, "states": states, "class_grade": grade, "subject": subject,
                "coverage": {"status": "unavailable", "count": 0},
                "framework_name": None, "note": None, "units": [], "totals": _totals([])}
        if not state or not grade or not subject:
            return base
        loaded = course_catalog(cur, info["teacher_id"], class_id, state) if info.get("course_id") else None
        if loaded is None:
            loaded = load_state_units(state, grade, subject, for_review=True)
        standards = [s for unit in loaded["units"] for s in unit["standards"]]
        cover = coverage(cur, class_id, str(info["teacher_id"]), [s["code"] for s in standards]) if standards else {}
        review = classroom_coverage(state, grade, loaded.get("subject") or subject, standards,
                                    course=loaded.get("course_name"), conflicts=loaded.get("conflicting_codes"),
                                    source_matches=loaded.get("source_matches"), cursor=cur)
    finally:
        cur.close()
        conn.close()
    units = [{"unit_id": unit["unit_id"], "name": unit["name"], "strand": unit["strand"],
              "standards": [_view(s, cover) for s in unit["standards"]]} for unit in loaded["units"]]
    return {**base, "coverage": review, "available_tier": loaded.get("available_tier"), "is_fallback": loaded["is_fallback"], "framework_name": loaded["framework_name"], "note": loaded["note"], "units": units, "totals": _totals(units)}


def own_shelf(class_id: str, *, everything: bool = False) -> dict[str, Any]:
    """The standards this class's teacher uploaded, each file with its own list: the class's grade and subject, or every
    one. A standard with no grade or subject in its file is always shown."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = _class_row(cur, class_id)
        teacher_id = str(info["teacher_id"])
        subject = standards_subject(info.get("subject")) or ""
        grade_sql, grade_params = grade_overlap_sql("s.grade_level", info.get("grade_level") or "")
        cur.execute(
            f"""SELECT f.framework_id, f.name AS framework_name, f.authority, f.is_active, f.created_at, s.standard_id,
                       s.code, s.description, s.grade_level, s.subject, s.domain,
                       ((COALESCE(s.subject, '') = '' OR s.subject ILIKE %s) AND (COALESCE(s.grade_level, '') = '' OR {grade_sql})) AS here
                  FROM standards_frameworks f LEFT JOIN standards s ON s.framework_id = f.framework_id
                 WHERE f.tier = 'custom' AND f.uploaded_by = %s::uuid
                 ORDER BY f.created_at DESC, f.framework_id, s.standard_id""",
            (subject, *grade_params, teacher_id),
        )
        rows = [dict(row) for row in cur.fetchall()]
        shown = [row for row in rows if row["is_active"] and row["code"] and (everything or row["here"])][:MAX_OWN]
        cover = coverage(cur, class_id, teacher_id, sorted({row["code"] for row in shown})) if shown else {}
    finally:
        cur.close()
        conn.close()

    frameworks: dict[str, dict] = {}
    for row in rows:
        fw = frameworks.setdefault(str(row["framework_id"]), {
            "framework_id": str(row["framework_id"]), "name": row["framework_name"], "authority": row["authority"], "active": row["is_active"],
            "uploaded_at": row["created_at"].isoformat() if row["created_at"] else None, "total": 0, "here": 0, "units": []})
        if row["code"]:
            fw["total"] += 1
            fw["here"] += bool(row["here"])
    for row in shown:
        units = frameworks[str(row["framework_id"])]["units"]
        name = " · ".join(x for x in ((row["subject"] if everything else ""), (f"Grade {row['grade_level']}" if everything and row["grade_level"] else ""),
                                      row["domain"] or "Standards") if x)
        unit = next((u for u in units if u["name"] == name), None)
        if unit is None:
            unit = {"unit_id": f"{row['framework_id']}|{name}", "name": name, "strand": "", "standards": []}
            units.append(unit)
        if all(s["code"] != row["code"] for s in unit["standards"]):
            unit["standards"].append(_view(row, cover))
    for fw in frameworks.values():
        for unit in fw["units"]:
            unit["standards"].sort(key=lambda s: _natural_key(s["code"]))
    listed = list(frameworks.values())
    return {"coverage": {"status": "custom"}, "class_grade": str(info.get("grade_level") or ""), "subject": str(info.get("subject") or ""), "everything": everything,
            "frameworks": [fw for fw in listed if fw["active"]], "removed": [fw for fw in listed if not fw["active"]],
            "totals": _totals([unit for fw in listed if fw["active"] for unit in fw["units"]])}


def change_framework(teacher_id: str, framework_id: str, *, name: Optional[str] = None, active: Optional[bool] = None) -> dict:
    """Rename, remove or bring back one of the teacher's own uploads. Removing turns it off for every class and deletes
    nothing. Raises LookupError for one that is not theirs."""
    name = " ".join(name.split())[:160] if name is not None else None
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """UPDATE standards_frameworks SET name = COALESCE(NULLIF(%s, ''), name), is_active = COALESCE(%s, is_active)
                WHERE framework_id = %s::uuid AND tier = 'custom' AND uploaded_by = %s::uuid
            RETURNING framework_id, name, is_active""",
            (name, active, framework_id, teacher_id),
        )
        row = cur.fetchone()
        if not row:
            raise LookupError("Those standards are not yours to change.")
        conn.commit()
        return {"framework_id": str(row["framework_id"]), "name": row["name"], "active": row["is_active"]}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
