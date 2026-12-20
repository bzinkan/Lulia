"""Georgia CASE high school course standards, following the published parent links."""
from collections import defaultdict
import re


_LEVELS = ["09", "10", "11", "12"]
_HIGH = ("9", "10", "11", "12")
_SECTIONS = {
    "Science": ("Grade Level", "High School Science 9-12"),
    "Math": ("Domain", "High School Mathematics"),
    "Social Studies": ("Grade Level", "High School Social Studies 9-12"),
}
# Course number -> printed code prefix and number of top-level content standards.
# Exclude co-requisite support and the two enhanced sequences that repeat
# grade 8, Algebra, Advanced Algebra and Precalculus content.
_COURSES = {
    "Science": {
        "40.05100": ("SC", 6), "40.06400": ("SES", 6), "26.06110": ("SEV", 5),
        "40.01100": ("SPS", 10), "40.08100": ("SP", 6), "26.01200": ("SB", 6),
        "40.02100": ("SAST", 6), "26.07300": ("SAP", 5), "40.09300": ("SFS", 5),
        "26.03100": ("SBO", 6), "26.06100": ("SEC", 5), "26.07200": ("SEN", 5),
        "26.06500": ("SEPI", 5), "40.06300": ("SG", 6), "40.04100": ("SM", 5),
        "26.05100": ("SMI", 8), "40.07100": ("SO", 7), "26.07100": ("SZ", 5),
    },
    "Math": {
        "27.08110": ("A", 10), "27.08310": ("AA", 8), "27.08430": ("AFA", 8),
        "27.08210": ("G", 11), "27.07910": ("AFM", 7), "27.08500": ("AMDM", 12),
        "27.08900": ("CRM", 6), "27.08630": ("HM", 7), "27.08800": ("SR", 5),
        "27.08600": ("MIG", 9), "27.08000": ("EC", 5), "27.07520": ("DE", 5),
        "27.07700": ("MVC", 4), "27.08530": ("LACS", 8), "27.08410": ("PC", 7),
        "27.07800": ("C", 6),
    },
    "Social Studies": {
        "45.05700": ("SSCG", 18), "45.01500": ("SSP", 14), "45.03100": ("SSSoc", 12),
        "45.08100": ("SSUSH", 23), "45.07100": ("SSWG", 6), "45.08300": ("SSWH", 22),
        "45.06700": ("SSPFL", 12), "45.06100": ("SSE", 22), "45.01900": ("SSSUSS", 7),
        "45.06000": ("SSINSS", 7),
    },
}


def _codes(subject, prefix, count, codes):
    if subject == "Math":
        if not all(re.fullmatch(prefix + r"\.[A-Z]+\.[1-9]\d*", code) for code in codes):
            return False
        return {int(code.rsplit(".", 1)[1]) for code in codes} == set(range(1, count + 1))
    groups = {
        "SSP": {"FR": 2, "BF": 5, "BC": 3, "VB": 3, "SP": 1},
        "SSSoc": {"FR": 3, "C": 3, "SC": 4, "IC": 2},
        "SSE": {"F": 4, "PF": 10, "MI": 3, "IN": 2, "MA": 3},
    }.get(prefix, {"": count})
    expected = {f"{prefix}{stem}{i}" for stem, size in groups.items() for i in range(1, size + 1)}
    if prefix == "SSSUSS":
        # The first code and all its child elements use a lowercase L.
        expected.remove("SSSUSS1")
        expected.add("SSSUSSl")
    return expected == codes


def georgia_high_school(subject, document, items, parents):
    """Extend the validated state CASE package without treating an elective as a grade."""
    if subject not in _COURSES:
        return
    courses = _COURSES[subject]
    selected = {}
    for key, row in items.items():
        number = row.get("humanCodingScheme")
        if row.get("CFItemType") != "Course" or number not in courses:
            continue
        parent = parents.get(key)
        folder = items.get(parent, {})
        if (number in selected.values() or parents.get(parent) != document["identifier"]
                or (folder.get("CFItemType"), folder.get("fullStatement")) != _SECTIONS[subject]
                or row.get("educationLevel") != _LEVELS or folder.get("educationLevel") != _LEVELS):
            raise ValueError(f"{number}: conflicting CASE high school course or grade")
        selected[key] = number
    if not selected:
        return  # A standalone primary grade fixture has no high school section.
    if set(selected.values()) != set(courses):
        raise ValueError("Incomplete Georgia high school course list")

    grouped = defaultdict(dict)
    for key, row in items.items():
        if row.get("CFItemType") != "Content Standard":
            continue
        parent = parents.get(key)
        group = items.get(parent, {})
        if group.get("CFItemType") in {"Cluster", "Domain"}:
            parent = parents.get(parent)
        if parent not in selected:
            continue  # Includes G.MM.1.4, a child of G.MM.1, and shared literacy skills.
        number = selected[parent]
        code = row.get("humanCodingScheme") or ""
        if subject == "Math" and code == courses[number][0] + ".MP":
            continue
        # Only these three current items omit their own level. Both the
        # named domain and the owning course must explicitly say 9–12.
        inherited = (number == "45.06100" and code in {"SSEF2", "SSEF3", "SSEF4"}
                     and "educationLevel" not in row and group.get("CFItemType") == "Domain"
                     and group.get("fullStatement") == "Fundamentals of Economic Decision-Making")
        if group.get("educationLevel") != _LEVELS or (row.get("educationLevel") != _LEVELS and not inherited):
            raise ValueError(f"{code}: conflicting CASE high school level")
        text = (row.get("fullStatement") or "").strip()
        if not text or code in grouped[number]:
            raise ValueError(f"{code}: missing or duplicate high school content")
        grouped[number][code] = text
    for number, (prefix, count) in courses.items():
        rows = grouped[number]
        if len(rows) != count or not _codes(subject, prefix, count, set(rows)):
            raise ValueError(f"{number}: check Georgia high school code inventory")
        for code, text in rows.items():
            yield _HIGH, code, text
