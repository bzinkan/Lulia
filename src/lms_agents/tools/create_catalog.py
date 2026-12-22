"""Catalog identity carried by High School Studio materials."""
from src.lms_agents.tools.grade_levels import grade_overlap_sql
from src.lms_agents.tools.standards_match import STATE_NAMES, STANDARDS_SUBJECTS, code_key, standards_subject
from src.lms_agents.tools.standards_switch import CURRENT_SQL, visible_sql
from src.lms_agents.tools.worksheet_library import normalize_standard_code


def grade_filter(grade):
    """Include kindergarten-led bands such as K-2 when browsing grade 1 or 2."""
    return grade_overlap_sql("translate(trim(s.grade_level), '–—', '--')", grade)


def browse_rows(cur, state, grade, subject):
    """The full public list, its review metadata and the rows available for new work."""
    from src.lms_agents.tools.curriculum_units import _fetch_rows, clean_standards
    from src.lms_agents.tools.standards_coverage import state_selection
    from src.lms_agents.tools.standards_sources import source_disagreement

    if state not in STATE_NAMES or subject not in STANDARDS_SUBJECTS.values():
        return [], [], [], []
    raw = _fetch_rows(cur, grade, subject, "f.tier = 'state' AND f.state_code = %s AND f.uploaded_by IS NULL", (state,))
    items, conflicts, matches = state_selection(state, grade, subject, raw)
    # Only absence can trigger fallback. A hold, cleanup, filter or page
    # boundary must never turn a state list into a national list.
    if not raw and grade in ("K", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"):
        items = clean_standards(_fetch_rows(cur, grade, subject, "f.tier = 'national'", ()), subject)
    blocked = set(conflicts) | {code_key(r["code"]) for r in items if source_disagreement(r)}
    return items, conflicts, matches, [r for r in items if code_key(r["code"]) not in blocked]


def selected_row(cur, teacher_id, ctx, standard_id, browse_grade):
    if not standard_id or not ctx.get("studio_course"):
        return None
    if browse_grade is None:
        from src.lms_agents.tools.course_standards import course_catalog

        course = course_catalog(cur, teacher_id, ctx["class_id"])
        return next((s for s in (course or {}).get("standards", [])
                     if str(s["standard_id"]) == standard_id), None)

    if browse_grade not in ("K", "1", "2", "3", "4", "5", "6", "7", "8"):
        return None
    subject = standards_subject(ctx["subject"])
    if subject in STANDARDS_SUBJECTS.values():
        cur.execute("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))
        teacher = cur.fetchone()
        if not teacher:
            return None
        _, _, _, choices = browse_rows(cur, teacher["state_code"], browse_grade, subject)
        return next((s for s in choices if s["standard_id"] == standard_id), None)

    grade_sql, grade_params = grade_filter(browse_grade)
    cur.execute(
        f"""SELECT s.standard_id, s.framework_id, s.code, s.description, s.grade_level, s.subject,
                   f.name AS framework_name, f.tier, f.state_code
            FROM standards s JOIN standards_frameworks f USING (framework_id)
            JOIN teachers t ON t.state_code = f.state_code
            WHERE t.teacher_id = %s::uuid AND f.tier = 'state' AND {CURRENT_SQL}
              AND f.uploaded_by IS NULL AND {visible_sql(browse_grade)}
              AND s.standard_id = %s::uuid AND lower(s.subject) = lower(%s) AND {grade_sql}""",
        (teacher_id, standard_id, subject, *grade_params),
    )
    return cur.fetchone()


def reference(row):
    """Snapshot from a DB row. UUIDs are JSON strings in both the thread and the work order."""
    return {
        "standard_id": str(row["standard_id"]), "framework_id": str(row["framework_id"]),
        "framework_name": row["framework_name"], "code": row["code"],
        **({"catalog_code": row["catalog_code"]} if row.get("catalog_code") else {}),
        "short": normalize_standard_code(row["code"]) or row["code"],
        "description": row["description"], "grade_level": row["grade_level"],
        "subject": row["subject"], "state_code": row.get("state_code"), "tier": row["tier"],
    }


def teaching_direction(work_order):
    if work_order.get("standards_origin") != "catalog":
        return ""
    return "\n".join([
        f"Write for the grade {work_order['grade_level']} section. Use age-appropriate examples and presentation.",
        "The teacher chose this specific skill. Keep its prerequisites and assessed difficulty at its stated level.",
        *(f"Grade {row['grade_level']} · {row['framework_name']} · {row['code']}: {row['description']}"
          for row in work_order["catalog_standards"]),
    ])
