"""Identify paired subject-literacy sections in four legacy public ELA lists.

These are real standards. Only the core grade-unit view groups them with
'literacy in' other subjects, which curriculum_units already separates.
Keep direct, course and historical lookups independent of this projection.
"""
from collections import defaultdict
import re

from src.lms_agents.tools.grade_levels import grade_label


_SOURCES = {"IA": "ia-ela-2024", "MS": "ms-ela-2025", "NJ": "nj-ela-2023", "RI": "ri-ela-2021"}
_BANDS = {"6": "6-8", "7": "6-8", "8": "6-8", "9": "9-10", "10": "9-10", "11": "11-12", "12": "11-12"}
_READING = ("Key Ideas and Details", "Craft and Structure", "Integration of Knowledge and Ideas",
            "Range of Reading and Level of Text Complexity")
_WRITING = ("Text Types and Purposes", "Production and Distribution of Writing",
            "Research to Build and Present Knowledge", "Range of Writing")
_DOMAINS = {
    "RH": "Reading Standards for Literacy in History/Social Studies",
    "RST": "Reading Standards for Literacy in Science and Technical Subjects",
    "WHST": "Writing Standards for Literacy in History/Social Studies, Science, and Technical Subjects",
}
_MISSISSIPPI = {
    "RH": "Reading History/Social Studies (RH)",
    "RST": "Reading Science and Technical Subjects (RST)",
    "WHST": "Writing in History/Social Studies, Science, and Technical Subjects (WHST)",
}
_NEW_JERSEY = {
    "RH": "Progress Indicators Reading History and Social Studies",
    "RST": "Progress Indicators Reading Science and Technical Subjects",
    "WHST": "Progress Indicators for Writing History, Science and Technical Subjects",
}


def _headings(state, grade, band, key, strand, number):
    """The code, stored grade, domain and enclosing section must agree on both copies."""
    heading = (_WRITING if strand == "WHST" else _READING)[(number - 1) // 3]
    domain = _DOMAINS[strand]
    level = grade if band == "6-8" else band
    if state == "IA":
        return {(key, level, domain, "[1]", heading), (key, band, heading, "[0]", heading)}
    if state == "MS":
        if strand == "WHST":
            domain = "Writing Standards for History/Social Studies, Science, and Technical Subjects"
        return {(key, grade, domain, "[1]", heading), (key, band, _MISSISSIPPI[strand], "[1]", heading)}
    common = ("CCSS.ELA-Literacy." + key, level, domain + " 6—12", "[1]", heading)
    if state == "NJ":
        return {common, (key, level, _NEW_JERSEY[strand], "[1]", heading)}
    if state == "RI" and band == "9-10" and strand == "RH":
        return {common, ("CCSS.ELA-LITERACY." + key, band, heading + ":", "[0]", heading + ":")}
    return set()


def _signature(row, by_id):
    parent = by_id.get(str(row.get("parent_id")))
    if (not parent or not (row.get("description") or "").strip() or parent.get("domain") != row.get("domain")
            or parent.get("grade_level") != row.get("grade_level")):
        return None
    return (row.get("code"), row.get("grade_level"), row.get("domain"), parent.get("code"), parent.get("description"))


def core_ela_rows(state, grade, rows, counts=None):
    grade = grade_label(grade)
    band = _BANDS.get(grade)
    if not band or state not in _SOURCES or not rows:
        return rows
    from src.lms_agents.tools.curriculum_units import clean_standards
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_DISAGREEMENTS, canonical_code

    name = REFERENCE.get((state, grade, "ELA"))
    source = PUBLICATIONS.get(name)
    if (name != _SOURCES[state] or not source or not source.wording
            or (source.state, source.subject, source.edition) != (state, "ELA", name.rsplit("-", 1)[-1])):
        return rows
    expected = source.codes.get(grade)
    if (not expected or expected != source.wording.get(grade, {}).keys()
            or any(code_key(c).startswith(("RH.", "RST.", "WHST."))
                   for c in expected.union(SOURCE_DISAGREEMENTS.get(name, ())))):
        return rows
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if (len(by_id) != len(rows) or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("state_code") != state or r.get("subject") != "ELA"
                   or r.get("course_id") or r.get("tier") != "state" or r.get("uploaded_by") is not None for r in rows)):
        return rows

    sections = defaultdict(list)
    for row in rows:
        key = code_key(row.get("code"))
        if re.fullmatch(rf"(?:RH|RST|WHST)\.{band}\.(?:[1-9]|10)", key):
            sections[key].append(row)
    domains = {}
    for key, pair in sections.items():
        if len(pair) != 2 or pair[0].get("parent_id") == pair[1].get("parent_id"):
            continue
        strand, _, number = key.split(".")
        signatures = {_signature(r, by_id) for r in pair}
        if signatures == _headings(state, grade, band, key, strand, int(number)):
            domains[key] = _DOMAINS[strand]
    if not domains:
        return rows

    # Preserve the tree so that no lettered part becomes a new standalone
    # objective. Reject any change in the remaining ordered grade list.
    before = clean_standards(rows, "ELA")
    if not expected.issubset({canonical_code(r["code"]) for r in before}):
        return rows
    projected = [{**r, "domain": domains[key]} if (key := code_key(r.get("code"))) in domains else r
                 for r in rows]
    kept = [r for r in before if code_key(r["code"]) not in domains]
    if len(kept) == len(before) or clean_standards(projected, "ELA") != kept:
        return rows
    if counts is not None:
        counts["other_subject_rows"] = counts.get("other_subject_rows", 0) + len(before) - len(kept)
    return projected
