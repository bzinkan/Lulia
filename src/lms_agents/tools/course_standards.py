"""The shared standards for one Studio course, resolved against the teacher's state catalog."""
import re

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.curriculum_units import MAX_FULL_YEAR_STANDARDS, _fetch_rows, clean_standards, group_units
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_match import standards_subject
from src.lms_agents.tools.humanities_sources import pilot_enabled
from src.lms_agents.tools.ohio_humanities import ohio_humanities_defaults, preset_review

# Ohio's High School Mathematics Standards by Course, A1 and G columns.
# https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/Mathematics/Ohio-s-Learning-Standards-in-Mathematics/High-School-Mathematics-Standards-by-Course.xlsx.aspx
# The lettered indicators limit a course to that subpart of the standard.
OH_ALGEBRA_1 = frozenset("""
    N.Q.1 N.Q.2 N.Q.3 A.APR.1.a A.CED.1.a A.CED.1.b A.CED.2.a A.CED.2.b A.CED.3 A.CED.4.a
    A.REI.1 A.REI.3 A.REI.4 A.REI.5 A.REI.6.a A.REI.7 A.REI.10 A.REI.11 A.REI.12
    A.SSE.1 A.SSE.2 A.SSE.3 F.BF.1.a F.BF.2 F.BF.3.a F.BF.4.a F.IF.1 F.IF.2 F.IF.3
    F.IF.4.b F.IF.5.b F.IF.7.a F.IF.7.b F.IF.7.e F.IF.8.a.i F.IF.8.b.i F.IF.9.b
    F.LE.1 F.LE.2 F.LE.3 F.LE.5 S.ID.1 S.ID.2 S.ID.3 S.ID.5 S.ID.6.c S.ID.7 S.ID.8
""".split())
OH_GEOMETRY = frozenset("""
    G.C.1 G.C.2 G.C.3 G.C.4 G.C.5 G.CO.1 G.CO.2 G.CO.3 G.CO.4 G.CO.5 G.CO.6 G.CO.7
    G.CO.8 G.CO.9 G.CO.10 G.CO.11 G.CO.12 G.CO.13 G.CO.14 G.GMD.1 G.GMD.3 G.GMD.4
    G.GMD.5 G.GMD.6 G.GPE.1 G.GPE.4 G.GPE.5 G.GPE.6 G.GPE.7 G.MG.1 G.MG.2 G.MG.3
    G.SRT.1 G.SRT.2 G.SRT.3 G.SRT.4 G.SRT.5 G.SRT.6 G.SRT.7 G.SRT.8.a S.CP.1 S.CP.2
    S.CP.3 S.CP.4 S.CP.5 S.CP.6 S.CP.7 (+)S.CP.8 (+)S.CP.9
""".split())


def _recommended(name, subject, state, standards):
    if state != "OH":
        return []
    name = " ".join(re.sub(r"\b(honors|on[- ]level)\b", "", name.casefold()).split())
    if subject == "Math":
        course_codes = {"algebra 1": OH_ALGEBRA_1, "algebra i": OH_ALGEBRA_1, "geometry": OH_GEOMETRY}
        codes = course_codes.get(name, ())
        return [s for s in standards if s["code"] in codes]
    if subject == "Science":
        return [s for s in standards if s["strand"].casefold() == name]
    return ohio_humanities_defaults(name, subject, standards)


def course_catalog(cur, teacher_id, class_id, state_code=None, *, include_available=False):
    """Return None for an ordinary class. An unmapped Studio course has an empty scope."""
    cur.execute("""
        SELECT tc.course_id, tc.name, tc.subject, c.grade_level, t.state_code
          FROM classes c JOIN teacher_courses tc ON tc.course_id = c.course_id AND tc.teacher_id = c.teacher_id
          JOIN teachers t ON t.teacher_id = c.teacher_id
         WHERE c.class_id = %s AND c.teacher_id = %s AND t.workspace_environment = 'high_school'
    """, (class_id, teacher_id))
    course = cur.fetchone()
    if not course:
        return None
    state = (state_code or course["state_code"] or "").upper()
    subject = standards_subject(course["subject"]) or course["subject"]
    rows = _fetch_rows(cur, "9", subject, "f.tier = 'state' AND f.state_code = %s", (state,), high_school=True)
    available = clean_standards(rows, subject, include_parts=True)
    cur.execute("SELECT standard_ids::text[] AS ids FROM course_standard_selections WHERE course_id = %s AND state_code = %s",
                (course["course_id"], state))
    saved = cur.fetchone()
    recommendation = {}
    if saved:
        ids = set(saved["ids"])
        selected = [s for s in available if s["standard_id"] in ids]
        source = "teacher"
    else:
        selected = _recommended(course["name"], subject, state, available)
        if selected and subject in {"ELA", "Social Studies"}:
            review = preset_review(course["name"], subject, selected)
            if review["recommendation_review_status"] == "reviewed":
                recommendation = review
            else:
                if include_available and pilot_enabled(teacher_id, cur=cur):
                    recommendation = {**review, "recommendation_candidates": [s["standard_id"] for s in selected]}
                selected = []
        source = "recommended" if selected else "unmapped"
    result = {
        "course_id": str(course["course_id"]), "course_name": course["name"], "source": source,
        "state_code": state, "grade_level": course["grade_level"], "subject": subject,
        "framework_name": selected[0]["framework_name"] if selected else None, "is_fallback": False,
        "note": None if selected else "Choose this course’s standards in Curriculum under State Standards.",
        "full_year_available": 0 < len(selected) <= MAX_FULL_YEAR_STANDARDS,
        "standards": selected, "units": group_units(selected), **recommendation,
    }
    if include_available:
        result["available_standards"] = available
    return result


def load_course_catalog(class_id, state_code=None):
    """Internal planning entry point after the caller has authorized the class."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s AND course_id IS NOT NULL", (class_id,))
            owner = cur.fetchone()
            return course_catalog(cur, owner["teacher_id"], class_id, state_code) if owner else None
    finally:
        conn.close()
