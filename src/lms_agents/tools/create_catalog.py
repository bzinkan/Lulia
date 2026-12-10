"""Catalog identity carried by High School Studio materials."""
from src.lms_agents.tools.grade_levels import grade_overlap_sql
from src.lms_agents.tools.standards_match import standards_subject
from src.lms_agents.tools.worksheet_library import normalize_standard_code


def grade_filter(grade):
    """Include kindergarten-led bands such as K-2 when browsing grade 1 or 2."""
    condition, params = grade_overlap_sql("s.grade_level", grade)
    if grade not in ("1", "2", "3", "4", "5", "6", "7", "8"):
        return condition, params
    return (f"({condition} OR substring(upper(s.grade_level) from '^K-([0-9]+)$')::int >= %s)",
            [*params, int(grade)])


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
    grade_sql, grade_params = grade_filter(browse_grade)
    cur.execute(
        f"""SELECT s.standard_id, s.framework_id, s.code, s.description, s.grade_level, s.subject,
                   f.name AS framework_name, f.tier, f.state_code
            FROM standards s JOIN standards_frameworks f USING (framework_id)
            JOIN teachers t ON t.state_code = f.state_code
            WHERE t.teacher_id = %s::uuid AND f.tier = 'state' AND f.is_active
              AND s.standard_id = %s::uuid AND lower(s.subject) = lower(%s) AND {grade_sql}""",
        (teacher_id, standard_id, standards_subject(ctx["subject"]), *grade_params),
    )
    return cur.fetchone()


def reference(row):
    """Snapshot from a DB row. UUIDs are JSON strings in both the thread and the work order."""
    return {
        "standard_id": str(row["standard_id"]), "framework_id": str(row["framework_id"]),
        "framework_name": row["framework_name"], "code": row["code"],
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
