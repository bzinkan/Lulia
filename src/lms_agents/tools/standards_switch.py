"""Route new work by grade without changing a saved framework, standard ID or taught code.

A single 6–8 row can remain visible in grade 7 after grades 6 and 8 switch.
NULL follows the original grade rules, zero is history only, and bit g admits
grade g (0 is kindergarten). The ordinary grade, ownership, subject and
framework checks still apply. Exact snapshots use the original identity.
"""
from src.lms_agents.tools.grade_levels import grade_label, grade_span


# Only the approved edition is active. Keep the previous public import
# available for uncovered placements and exact saved references while its
# successor is active in the same state. Never include arbitrary inactive rows.
CURRENT_SQL = """(f.is_active = true OR
    (f.superseded_by IS NOT NULL AND f.tier='state' AND f.uploaded_by IS NULL
     AND EXISTS (SELECT 1 FROM standards_frameworks successor
                 WHERE successor.framework_id=f.superseded_by AND successor.is_active
                   AND successor.tier='state' AND successor.state_code=f.state_code
                   AND successor.uploaded_by IS NULL)))"""


def grade_mask(grade):
    span = grade_span(grade_label(grade))
    if not span:
        return 0
    return sum(1 << g for g in range(span[0], span[1] + 1))


def visible_sql(grade=None, *, high_school=False):
    """Only interpolate a computed integer. The grade comes from a request."""
    mask = grade_mask("9-12") if high_school else grade_mask(grade)
    if not mask:
        return "(s.catalog_grades IS NULL OR s.catalog_grades > 0)"
    return f"(s.catalog_grades IS NULL OR (s.catalog_grades & {mask}) <> 0)"


def visible_at(row, grade):
    scope = row.get("catalog_grades")
    return scope is None or bool(scope & grade_mask(grade))
