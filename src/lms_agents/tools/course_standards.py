"""The shared standards for one Studio course, resolved against the teacher's state catalog."""
import re

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.curriculum_units import MAX_FULL_YEAR_STANDARDS, _fetch_rows, clean_standards, group_units
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.humanities_sources import pilot_enabled
from src.lms_agents.tools.ohio_humanities import ohio_humanities_defaults, preset_review
from src.lms_agents.tools.standards_match import code_key, standards_subject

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


def _course_name(name):
    return " ".join(re.sub(r"\b(honors|on[- ]level)\b", "", name.casefold()).split())


# Subjects whose Ohio presets wait for a curriculum reviewer before they are Lulia's recommendation.
HUMANITIES = frozenset({"ELA", "Social Studies"})


def _recommended(name, subject, state, standards):
    if state != "OH":
        return []
    name = _course_name(name)
    if subject == "Math":
        course_codes = {"algebra 1": OH_ALGEBRA_1, "algebra i": OH_ALGEBRA_1, "geometry": OH_GEOMETRY}
        codes = course_codes.get(name, ())
        return [s for s in standards if s["code"] in codes]
    if subject == "Science":
        return [s for s in standards if s["strand"].casefold() == name]
    return ohio_humanities_defaults(name, subject, standards)


# Starter topics for teacher review. These identify published strands, not a complete course sequence.
# https://www.thecorestandards.org/Math/Content/HSA/ and https://www.nextgenscience.org/overview-dci
_STARTER_CODES = {
    "Math": {
        "algebra 1": r"(?:HSA\.CED\.[A-Z]\.\d+|HSA\.REI\.(?:A\.1|B\.3|C\.[56]))",
        "algebra 2": r"(?:HSA\.APR\.[BCD]\.\d+|HSN\.CN\.[ABC]\.\d+)",
        "geometry": r"HSG\.[A-Z]+\.[A-Z]\.\d+",
        "statistics": r"HSS\.(?:ID|IC)\.[A-Z]\.\d+",
    },
    "Science": {
        "biology": r"HS-LS[1-4]-\d+", "chemistry": r"HS-PS1-\d+",
        "physics": r"HS-PS[234]-\d+", "earth science": r"HS-ESS[1-3]-\d+",
    },
}


def _starter_ids(name, subject, available):
    name = _course_name(name)
    name = {"algebra i": "algebra 1", "algebra ii": "algebra 2"}.get(name, name)
    pattern = _STARTER_CODES.get(subject, {}).get(name)
    if subject == "ELA" and (match := re.fullmatch(r"(?:english|ela|english language arts) (9|10|11|12)", name)):
        band = "9-10" if int(match[1]) <= 10 else "11-12"
        pattern = rf"(?:RL|RI|W|SL|L)\.{band}\.\d+[A-Z]?"
    return [row["standard_id"] for row in available
            if _course_name(row["strand"]) == name or (pattern and re.fullmatch(pattern, code_key(row["code"])))]


def _state_course_rows(cur, state, subject, saved_ids):
    """Course sections share every high-school grade. Preserve each selected row's ID."""
    from src.lms_agents.tools.standards_coverage import conflicting_codes
    from src.lms_agents.tools.standards_recovery import has_social_import, social_copy
    from src.lms_agents.tools.standards_scope import excluded_reason
    from src.lms_agents.tools.standards_sources import source_disagreement

    if not state:
        return [], set()
    where = "f.tier = 'state' AND f.state_code = %s"
    rows = _fetch_rows(cur, "9", subject, where, (state,), high_school=True)
    conflicts = set()
    if subject == "Social Studies" and any(
            has_social_import(state, grade, subject) for grade in ("9", "10", "11", "12")):
        science = _fetch_rows(cur, "9", "Science", where, (state,), high_school=True)
        copies = [copy for row in science if (copy := social_copy(row))]
        # Do not let a recovered ID displace a competing native meaning.
        rows = rows + copies
        conflicts = set(conflicting_codes(copies, rows))
    elif subject != "Science" or state not in {"IL", "OR", "CA", "MA"}:
        # MA has a documented mixed import even though only the kindergarten
        # guide supports moving those entries into Social Studies.
        return [r for r in rows if not r.get("previous_edition") or str(r["standard_id"]) in saved_ids], {
            str(r["standard_id"]) for r in rows if r.get("previous_edition") and str(r["standard_id"]) in saved_ids
        }

    kept, prior_only = [], set()
    for row in rows:
        if (row.get("previous_edition") or excluded_reason(row) or source_disagreement(row)
                or code_key(row["code"]) in conflicts):
            # Keep the old checkbox until its owner removes it. Never include
            # these IDs in suggestions, or admit them again after a removal.
            key = str(row["standard_id"])
            if key not in saved_ids:
                continue
            prior_only.add(key)
        kept.append(row)
    return kept, prior_only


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
    cur.execute("SELECT standard_ids::text[] AS ids FROM course_standard_selections WHERE course_id = %s AND state_code = %s",
                (course["course_id"], state))
    saved = cur.fetchone()
    ids = set(saved["ids"]) if saved else set()

    rows, prior_only = _state_course_rows(cur, state, subject, ids)
    # If the new edition reuses a code, retain both identities in the
    # checkbox list. Never use the new wording for an old saved ID.
    historical = [r for r in rows if r.get("previous_edition")]
    rows = [r for r in rows if not r.get("previous_edition")]
    evidence = None
    indiana_course = state == "IN" and subject in ("Science", "Social Studies")
    idaho_course = state == "ID" and subject == "Social Studies"
    if include_available and idaho_course and rows:
        from src.lms_agents.tools.idaho_course_evidence import review as review_idaho
        evidence = review_idaho(course["name"], rows, ids, subject=subject, grade=course["grade_level"])
    if include_available and indiana_course and rows:
        from src.lms_agents.tools.indiana_course_evidence import review
        evidence = review(course["name"], rows, ids, subject=subject)
    preferred = ids | set(evidence["pages"]) if evidence else ids
    state_rows = clean_standards(rows, subject, include_parts=True, preferred_ids=preferred)
    if historical:
        old = clean_standards(historical, subject, include_parts=True, preferred_ids=ids)
        state_rows.extend(r for r in old if r["standard_id"] in ids)
    national_rows = []
    if state and (not state_rows or ids.difference(s["standard_id"] for s in state_rows)):
        national_rows = clean_standards(
            _fetch_rows(cur, "9", subject, "f.tier = 'national'", (), high_school=True),
            subject, include_parts=True, preferred_ids=ids)
    available = state_rows or national_rows
    available_tier = available[0]["tier"] if available else None
    recommendation = {}
    if saved:
        # Keep an explicit national choice when the state imports a new edition later.
        selected = [s for s in state_rows + national_rows if s["standard_id"] in ids]
        source = "teacher"
    else:
        selected = _recommended(course["name"], subject, state, state_rows)
        if selected and subject in HUMANITIES:
            review = preset_review(course["name"], subject, selected)
            if review["recommendation_review_status"] == "reviewed":
                recommendation = review
            else:
                if include_available and pilot_enabled(teacher_id, cur=cur):
                    recommendation = {**review, "recommendation_candidates": [s["standard_id"] for s in selected]}
                selected = []
        source = "recommended" if selected else "unmapped"
    fallback = bool(selected and selected[0]["tier"] == "national")
    framework = ", ".join(dict.fromkeys(s["framework_name"] for s in selected)) or None
    if fallback:
        note = f"This course uses national standards from {framework}."
    elif selected:
        note = None
    elif not state:
        note = "Choose your state in Settings before setting up this course’s standards."
    elif available_tier == "state":
        note = f"Choose the {state} standards you teach in Curriculum under Course standards."
    elif available_tier == "national":
        note = (f"Lulia has no high school {subject} standards for {state}. "
                "You can choose national standards for this course in Curriculum.")
    else:
        note = (f"Lulia has no high school {subject} standards for {state} or a national list for this subject. "
                "You can still plan from your own curriculum.")
    units = group_units(selected)
    for unit in units:
        if not unit["unit_id"]:
            # Imported rows without a domain still need a selectable topic in Curriculum and Next Week.
            unit["unit_id"] = f"course-{course['course_id']}"
            unit["name"] = unit["name"] or course["name"]
            for standard in unit["standards"]:
                standard["unit_id"] = unit["unit_id"]
    result = {
        "course_id": str(course["course_id"]), "course_name": course["name"], "source": source,
        "state_code": state, "grade_level": course["grade_level"], "subject": subject,
        "framework_name": framework, "is_fallback": fallback, "available_tier": available_tier, "note": note,
        "full_year_available": 0 < len(selected) <= MAX_FULL_YEAR_STANDARDS,
        "standards": selected, "units": units, **recommendation,
    }
    if include_available:
        result["available_standards"] = available
        if evidence and state_rows:
            pages = evidence["pages"]
            visible = {r["standard_id"]: pages[r["standard_id"]] for r in state_rows if r["standard_id"] in pages}
            updates = {}
            if evidence["updates"]:
                # Evaluate alternatives separately. Keep the saved version in
                # the picker and never include replacements in the bulk action.
                replacement_ids = {item["standard_id"] for item in evidence["updates"].values()}
                choices = clean_standards(rows, subject, include_parts=True, preferred_ids=replacement_ids)
                alternatives = {s["standard_id"]: s for s in choices}
                for old in selected:
                    change = evidence["updates"].get(old["standard_id"])
                    new = alternatives.get(change["standard_id"]) if change else None
                    if new and old["code"] == new["code"] and old["framework_id"] == new["framework_id"]:
                        updates[old["standard_id"]] = {**change, "description": new["description"]}
            result["course_evidence"] = {**evidence, "pages": visible, "updates": updates}
            result["suggested_standard_ids"] = list(visible)
        elif state_rows and (indiana_course or idaho_course):
            # A strand named Economics can belong to Indiana Studies. An
            # unrecognized course name requires a manual choice.
            result["suggested_standard_ids"] = []
        else:
            suggestions = _suggested_ids(course["name"], subject, state, state_rows, available)
            result["suggested_standard_ids"] = [key for key in suggestions if key not in prior_only]
    return result


def _suggested_ids(name, subject, state, state_rows, available):
    """What "Select suggested standards" adds. An Ohio humanities preset nobody has reviewed is never
    offered here: a pilot teacher already sees it as `recommendation_candidates`, and nobody else sees it."""
    preset = _recommended(name, subject, state, state_rows)
    if preset and subject in HUMANITIES and \
            preset_review(name, subject, preset)["recommendation_review_status"] != "reviewed":
        return []
    from src.lms_agents.tools.standards_sources import source_disagreement

    # Keep the complete manual picker, but never suggest a disputed public entry.
    eligible = [s for s in preset or available if not source_disagreement(s)]
    return [s["standard_id"] for s in eligible] if preset else _starter_ids(name, subject, eligible)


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
