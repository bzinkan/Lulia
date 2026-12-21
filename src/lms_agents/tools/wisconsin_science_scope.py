"""Identify career courses misfiled as core Wisconsin Science.

DPI lists the courses separately at https://dpi.wi.gov/cte. The HSF strand
is from the archived Health Science publication (media/41468). FCS codes
belong to Family and Consumer Sciences (media/41887). These bounds describe
the public legacy import only, not eligibility for any career course.
"""

from collections import defaultdict
import hashlib
import re


# Each tuple is one section (a, b, ...). HSF numbers continue across the
# elementary, middle and high school columns. A zero means no elementary item.
_HSF = {
    "1": ((3, 6, 9), (2, 4, 6), (3, 6, 9), (3, 6, 10)),
    "2": ((5, 10, 15), (3, 6, 9), (2, 4, 6)),
    "3": ((1, 3, 6), (0, 1, 3), (1, 2, 3), (0, 1, 3), (1, 3, 6)),
    "4": ((3, 7, 11), (4, 8, 12), (1, 4, 7)),
    "5": ((2, 5, 8), (2, 5, 8), (1, 2, 6), (0, 1, 3)),
    "6": ((3, 7, 11), (3, 6, 9)),
    "7": ((3, 6, 9), (1, 3, 5), (1, 3, 6), (2, 4, 6), (2, 5, 9)),
    "8": ((3, 6, 9), (3, 6, 9), (2, 6, 13)),
    "9": ((2, 6, 10), (2, 5, 8), (2, 4, 6)),
    "10": ((3, 6, 9), (3, 6, 9), (4, 8, 12), (3, 6, 9)),
    "11": ((1, 3, 8), (2, 5, 8), (5, 12, 22)),
}
_BANDS = {"1-K": "e", "6-8": "m", "9-12": "h"}


def _health(grade, code):
    band = _BANDS.get(grade)
    m = re.fullmatch(r"HSF([1-9]|1[01])(?:\.([a-e])(?:\.([1-9][0-9]?)\.([emh]))?)?", code)
    if not band or not m:
        return False
    if not m[2]:
        return True
    index = ord(m[2]) - ord("a")
    if index >= len(_HSF[m[1]]):
        return False
    if not m[3]:
        return True
    limits = (0, *_HSF[m[1]][index])
    offset = "emh".index(band)
    return m[4] == band and limits[offset] < int(m[3]) <= limits[offset + 1]


# Match the complete normalized strand and its section sizes. The same
# initials or a word like "nutrition" in a science lesson are insufficient.
_FCS = {
    "CAFS": ("integrate knowledge, skills, and practices required for careers in food production and services.",
             (4, 10, 3, 3, 13, 3)),
    "CCLC": ("integrate multiple life roles and responsibilities in family, work, and community settings.",
             (5, 8, 6)),
    "CFR": ("evaluate management practices related to human, economic, and environmental resources.",
            (8, 4, 3, 3, 4, 4, 6)),
    "CS": ("integrate knowledge, skills, and practices needed for a career in consumer services.",
           (6, 8, 8, 5, 8)),
    "EEC": ("integrate knowledge, skills, and practices required for careers in early childhood, "
            "education, and services.", (6, 5, 5, 7, 5, 6)),
    "FP": ("evaluate the significance of family and the effects that parenting roles and responsibilities "
           "have on strengthening the well-being of individuals, families, and society.", (5, 5, 4, 4, 7, 5)),
    "FSD": ("integrate the knowledge, skills, and practices required for careers in food science, "
            "food technology, dietetics, and nutrition.", (4, 6, 6, 2, 4, 7, 7)),
    "HD": ("analyze factors that influence human development.", (3, 5, 3)),
    "HIF": ("integrate knowledge, skills, and practices required for careers in housing, interiors, and furnishings.",
            (5, 3, 5, 4, 2, 2, 3, 6, 1)),
    "HS": ("evaluate the significance of family and its effects on the well-being of individuals and society.",
           (6, 4, 5, 6, 6)),
    "HTR": ("synthesize knowledge, skills, and practices required for careers in hospitality, tourism, and recreation.",
            (5, 4, 4, 8, 7)),
    "IR": ("demonstrate respectful and caring relationships in the family, workplace, and community.",
           (6, 5, 7, 6, 7, 4)),
    "NW": ("demonstrate nutrition and wellness practices that enhance individual and family wellbeing.",
           (4, 4, 4, 5, 3)),
    "TFA": ("integrate knowledge, skills, and practices required for careers in textiles and apparel.",
            (4, 4, 6, 4, 4, 3, 4)),
}


def other_subject(grade, code, domain):
    """For public WI Science rows only. The caller checks ownership and course."""
    if domain == "hsf/health science foundations":
        return _health(grade, code)
    if grade != "9-12":
        return False
    m = re.fullmatch(r"FCS\.([A-Z]{2,4})\.1(?:\.([A-I])(?:\.([abi])\.([1-9][0-9]?)?)?)?", code)
    if not m or m[1] not in _FCS:
        return False
    title, sections = _FCS[m[1]]
    if domain != "students will " + title:
        return False
    if not m[2]:
        return True
    index = ord(m[2]) - ord("A")
    if index >= len(sections):
        return False
    if not m[3]:
        return True
    # Two intermediate items lack their final digit in the import.
    if not m[4]:
        return code in {"FCS.FSD.1.D.i.", "FCS.NW.1.A.i."}
    if code in {"FCS.FSD.1.D.i.2", "FCS.NW.1.A.i.4"} or code.startswith(("FCS.FSD.1.G.a.", "FCS.HTR.1.D.a.")):
        return False
    if code.startswith("FCS.CAFS.1.E.b.") and 5 <= int(m[4]) <= 11:
        return False
    return int(m[4]) <= sections[index]


# Separate publication linked at https://dpi.wi.gov/sped/topics/essential-elements
# https://dpi.wi.gov/media/48639/download?inline (PDF pages, starting at 1).
# SHA256 0f69bd03186425f330e680d318d34818dbe770ee0c28234b965cc932bf3619fc
# Each digest covers all three *labeled* level statements in the printed
# table, through the end of Initial Level, before Connections. Normalize
# whitespace within each statement, sort, join with LF and hash UTF-8.
# Only include single-parent ladders confirmed in this legacy framework.
_LEVELS = {
    "EE.5-PS1-2": ("PS1.A", "ccedab597771379680ebf7092c030415831b12a9fa3fc30474c7963fd86e519f"),  # p. 15
    "EE.5-PS1-3": ("PS1.A", "c187b3378b45a13c3ada69fe598fad18bae94145efc3ea6514d4bd07eab7e7f5"),  # p. 16
    "EE.5-PS3-1": ("PS3.D", "966b8b2c54af835b3fcf3b59fa06f1ce899dec52b0d746c1add54e2f864aaa74"),  # p. 18
    "EE.5-LS1-1": ("LS1.C", "9fd33cd10b82228f0c04e11789aeefad74a61220c727e2e888a7a34ba2666783"),  # p. 19
    "EE.5-LS2-1": ("LS2.A", "10aa1ac049c503115a0967e7ec26c564213385ba33e1f50ce10d833eed9f6b92"),  # p. 20
    "EE.5-ESS3-1": ("ESS3.C", "2de3ad85e89d2d240840078761b6770c98a470bdf3813692f6ab35321c471955"),  # p. 23
    "EE.MS-PS1-2": ("PS1.A", "6896af6445f74ae7a8269cb151381ff45f5e3e519adb462afbc29919bae9bc8c"),  # p. 24
    "EE.MS-PS2-2": ("PS2.A", "bccef17a04676ad3644ea29518f601e41cf6a3c877af5c10899772ff35c0772d"),  # p. 25
    "EE.MS-PS4-2": ("PS4.A", "046662a87e2916ced5ddba4df299c309c60cb8e53f6f81f041c70814c160eac3"),  # p. 27
    "EE.MS-LS1-3": ("LS1.A", "34e39b8712b296e9ab6a3a9908ee4b6b3eaa4b485235b53eb5c14bbd4b1ac3fa"),  # p. 28
    "EE.MS-LS2-2": ("LS2.A", "23f4207f90785f375dafbb9a663e6900f0c2b7215168c9dae5f6aeed8078cb41"),  # p. 30
    "EE.MS-LS3-2": ("LS3.B", "fd3c5c72c8fe4f455f505735edcb429a700911956b59a826b25f8f6bd1b27e4e"),  # p. 31
    "EE.MS-ESS1-1": ("ESS1.B", "05e46ab41b4817de39b1313719fb1abdc06c18b48a86de0cd235f092c978a907"),  # p. 32
    "EE.MS-ESS2-1": ("ESS2.A", "495c0e1367ccb36aba5b510b1f3597c1895c83ef5aaef8e75787bd593c4c556b"),  # p. 33
    "EE.MS-ESS2-2": ("ESS2.A", "f8beb863f982feae9785e1a06c8971bf91aa9685849646e127a5461ccd80662d"),  # p. 34
    "EE.MS-ESS2-6": ("ESS2.D", "17dc9a867bb1409d7bd7ac5441bad74b25af2074e3cabf05c39bad31ad0c1dd9"),  # p. 35
    "EE.MS-ESS3-1": ("ESS3.A", "8776a2e1c51cd3d809965f6ac7fe4e7f751476cee8d1f9ce6125d1867eece99c"),  # p. 36
    "EE.MS-ESS3-3": ("ESS3.C", "9f2f1978ad492006d61ce67680e5711aa68e36106a73529a58ab477e46b753ee"),  # p. 37
    "EE.HS-LS4-3": ("LS4.C", "b93329cc01ecab5b8a1e747c563f8ec3ed62908a145a05ec45235f6c7441d517"),  # p. 61
}
_GRADE_BANDS = {"5": ("1-5", ("1", "2", "3", "4", "5")),
                "MS": ("6-8", ("6", "7", "8")), "HS": ("9-12", ("9", "10", "11", "12"))}
_DOMAINS = {"ESS": "Earth and Space", "LS": "Life", "PS": "Physical"}


def _complete_ladder(grade, key, group, by_id, parents):
    topic, expected = _LEVELS[key]
    label, grades = _GRADE_BANDS[key.split("-", 1)[0][3:]]
    idea = topic.split(".")[0]
    domain = _DOMAINS[idea[:-1]]
    if grade not in grades or len(group) != 3 or len({str(r.get("parent_id")) for r in group}) != 1:
        return False
    statements = []
    for row in group:
        if (row.get("code") != key or row.get("grade_level") != label or row.get("domain") != domain
                or str(row["standard_id"]) in parents):
            return False
        statements.append(" ".join((row.get("description") or "").split()))
    if hashlib.sha256("\n".join(sorted(statements)).encode("utf-8")).hexdigest() != expected:
        return False
    node = group[0]
    for marker in (topic, idea, "Domain"):
        node = by_id.get(str(node.get("parent_id")))
        if (not node or node.get("code") != marker or node.get("grade_level") != label
                or node.get("domain") != domain or not (node.get("description") or "").strip()):
            return False
    return not node.get("parent_id") and node["description"] == domain


def core_rows(grade, rows, counts=None):
    """Separate proven alternate levels in the public core view, never direct lookups."""
    from src.lms_agents.tools.curriculum_units import clean_standards, grade_fits
    from src.lms_agents.tools.grade_levels import grade_label
    from src.lms_agents.tools.standards_coverage import conflicting_codes
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_HOLDS

    grade = grade_label(grade)
    name = REFERENCE.get(("WI", grade, "Science"))
    source = PUBLICATIONS.get(name)
    if (name != "wi-science-2017" or not source or not source.wording
            or (source.state, source.subject, source.edition) != ("WI", "Science", "2017")):
        return rows
    expected = source.codes.get(grade)
    if (not expected or expected != source.wording.get(grade, {}).keys()
            or any(code_key(c) in _LEVELS for c in expected.union(SOURCE_HOLDS.get(name, ())))):
        return rows
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if (len(by_id) != len(rows) or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("framework_name") != "Wisconsin Learning Standards"
                   or r.get("state_code") != "WI" or r.get("tier") != "state" or r.get("subject") != "Science"
                   or r.get("uploaded_by") is not None or r.get("course_id") is not None
                   or not grade_fits(r.get("grade_level"), grade) for r in rows)):
        return rows
    parents = {str(r["parent_id"]) for r in rows if r.get("parent_id")}
    groups = defaultdict(list)
    for row in rows:
        key = code_key(row.get("code"))
        if key in _LEVELS:
            groups[key].append(row)
    complete = {key for key, group in groups.items() if _complete_ladder(grade, key, group, by_id, parents)}
    if not complete:
        return rows

    # Preserve links to headings. Do not turn a childless topic into an
    # objective, change an unrelated conflict or add a usable planning row.
    before = clean_standards(rows, "Science")
    blocked = set(conflicting_codes(before, rows))
    complete.intersection_update(blocked)
    if not complete:
        return rows
    projected = [{**r, "code": ""} if r.get("code") in complete else r for r in rows]
    after = clean_standards(projected, "Science")
    if (after != [r for r in before if code_key(r["code"]) not in complete]
            or set(conflicting_codes(after, projected)) != blocked - complete):
        return rows
    if counts is not None:
        counts["alternate_ladders"] = len(complete)
        counts["alternate_ladder_keys"] = sorted(complete)
    return projected
