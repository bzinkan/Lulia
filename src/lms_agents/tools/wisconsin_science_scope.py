"""Identify career courses misfiled as core Wisconsin Science.

DPI lists the courses separately at https://dpi.wi.gov/cte. The HSF strand
is from the archived Health Science publication (media/41468). FCS codes
belong to Family and Consumer Sciences (media/41887). These bounds describe
the public legacy import only, not eligibility for any career course.
"""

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
