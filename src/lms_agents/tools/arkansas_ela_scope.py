"""Separate Arkansas course objectives from the new core grade picker.

The 2016 course documents identify course number and grades on page 2.
The two Creative Writing offerings reuse identifiers. These lists establish
course provenance only and cannot decide between courses or select wording.
The 2024 Strategic Reading standards use different, grade-specific codes.
https://dese.ade.arkansas.gov/Offices/learning-services/curriculum-support/english-language-arts-standards-and-courses
"""
from collections import defaultdict

from src.lms_agents.tools.grade_levels import grade_label


# Published identifiers by strand. All ranges start at one and have no gaps.
# Archived Strategic Reading (358140), grades 6–8, pp. 6–13.
# https://dese.ade.arkansas.gov/Files/20201209124407_Strategic_Reading_2016.pdf
_READING = (("ER", 1, 8, "Engaging the Reader"), ("CS", 2, 10, "Comprehension Strategies"),
            ("RT", 3, 8, "Response to Text"), ("VD", 4, 9, "Vocabulary Development"))
# Creative Writing (417020), pp. 5–7. Semester 417010 also prints R.1.1–4 and W.2.1–9.
# https://dese.ade.arkansas.gov/Files/20201209112149_Creative_Writing_One_Year_2016.pdf
# https://dese.ade.arkansas.gov/Files/20201209112302_Creative_Writing_One_Semester_2016.pdf
_WRITING = (("R", 1, 6, "Reading"), ("W", 2, 10, "Writing"), ("SL", 3, 4, "Speaking & Listening"))
# Dramatic Literature (416010), pp. 5–9.
# https://dese.ade.arkansas.gov/Files/20201209115047_Dramatic_Literature_2016.pdf
_DRAMA = (("DE", 1, 11, "Dramatic Elements"), ("CE", 2, 3, "Creative Expression"),
          ("CE", 3, 3, "Creative Expression"))
# Journalism I–IV (415000, 415010, 415020, 415030), pp. 6–13 of each course.
# https://dese.ade.arkansas.gov/Files/20201209121159_Journalism_I_2016.pdf
# https://dese.ade.arkansas.gov/Files/20201209121120_Journalism_II_2016.pdf
# https://dese.ade.arkansas.gov/Files/20201209121051_Journalism_III_2016.pdf
# https://dese.ade.arkansas.gov/Files/20201209120954_Journalism_IV_2016.pdf
_NEWS = (("LE", 1, 4, "Law and Ethics"), ("H", 2, 3, "History"), ("MO", 3, 4, "Management and Organization"),
         ("D", 4, 3, "Design"), ("W", 5, 13, "Writing"), ("PH", 6, 5, "Photography"),
         ("P", 7, 3, "Publishing"))
_COURSES = {"SR": _READING, "CW": _WRITING, "DL": _DRAMA, **dict.fromkeys(("JI", "JII", "JIII", "JIV"), _NEWS)}
_CODES = {
    f"{prefix}.{strand}.{course}.{number}": (
        "6-8" if course == "SR" else "9-12", domain, "Standard 3." if prefix == "SL" else f"{strand}."
    )
    for course, headings in _COURSES.items()
    for prefix, strand, last, domain in headings
    for number in range(1, last + 1)
}


def is_course_code(code):
    return code in _CODES


def core_rows(grade, rows, counts=None):
    """Keep the stored tree and IDs. Blank only proven course leaves in a complete public core view."""
    from src.lms_agents.tools.curriculum_units import clean_standards
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, canonical_code

    grade = grade_label(grade)
    if grade not in {"6", "7", "8", "9", "10", "11", "12"}:
        return rows
    name = REFERENCE.get(("AR", grade, "ELA"))
    source = PUBLICATIONS.get(name)
    if name != "ar-ela-2023" or not source or (source.state, source.subject, source.edition) != ("AR", "ELA", "2023"):
        return rows
    expected = source.codes.get(grade)
    if (not expected or not source.wording or expected != source.wording.get(grade, {}).keys()
            or not expected.isdisjoint(_CODES)):
        return rows
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if (len(by_id) != len(rows) or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("course_id") or r.get("tier") != "state"
                   or r.get("state_code") != "AR" or r.get("subject") != "ELA"
                   or r.get("uploaded_by") is not None for r in rows)):
        return rows
    if not expected.issubset({canonical_code(r["code"]) for r in clean_standards(rows, "ELA")}):
        return rows

    band = "6-8" if grade in {"6", "7", "8"} else "9-12"
    parents = {str(r["parent_id"]) for r in rows if r.get("parent_id")}
    groups = defaultdict(list)
    for row in rows:
        code = canonical_code(row.get("code") or "")
        if code in _CODES:
            groups[code].append(row)

    def matches(row, code, domain, heading):
        parent = by_id.get(str(row.get("parent_id")))
        root = by_id.get(str(parent.get("parent_id"))) if parent else None
        return (root and not root.get("parent_id") and str(row["standard_id"]) not in parents
                and row["code"] == code and parent.get("code") == heading and root.get("code") == "[0]"
                and root.get("description") == domain
                and all(r.get("grade_level") == band and r.get("domain") == domain for r in (row, parent, root)))

    hidden = {code for code, group in groups.items() if _CODES[code][0] == band
              and all(matches(r, code, *_CODES[code][1:]) for r in group)}
    if not hidden:
        return rows
    if counts is not None:
        counts["other_course_rows"] = counts.get("other_course_rows", 0) + sum(len(groups[k]) for k in hidden)
    return [{**r, "code": ""} if r.get("code") in hidden else r for r in rows]
