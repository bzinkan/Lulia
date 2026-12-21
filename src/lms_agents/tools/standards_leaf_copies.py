"""Recover repeated exact leaves only in documented public course hierarchies."""
import re

from src.lms_agents.tools.grade_levels import grade_label, grade_span
from src.lms_agents.tools.standards_grade_copies import GRADE_EDITIONS, grade_choice, grade_copies
from src.lms_agents.tools.standards_sources import (
    PUBLICATIONS, REFERENCE, SOURCE_HOLDS, wording_digest,
)


_PINNED = {
    "wv-math-2024": ("2024", "964892ee12fa49cb16f8025fe53d3f42b767134e7afcb146cb8be054ca02e649"),
    "tn-social-2017": ("2017", "675b11ef19d279ebf5b36294245ab20669a7539d4702fff9454632d908af96e7"),
    "mn-social-2021": ("2021", "f73ea8221924d19a98236e0df4504659f2183b5cf3032fc7f54a79d4827a9ecf"),
}
_TN = {"AH": "Ancient History", "E": "Economics", "P": "Psychology", "S": "Sociology",
       "W": "World History And Geography"}
_WV = {
    "AMM": ("Advanced Mathematical Modeling", r"AM\.[FMNPS]\.[1-9]"),
    "C": ("Calculus", r"C\.(?:A|DA|G)\.[1-9]"),
    "TMS": ("Transition Mathematics for Seniors", r"TM\.(?:ACE|ARE|AS|EG|F|FB|MG|NQR|SP)\.[1-9]"),
}


def _scope(row):
    return row.get("state_code"), row.get("subject"), str(row.get("framework_id"))


def _public(row):
    return (row.get("tier") == "state" and row.get("uploaded_by") is None
            and not row.get("course_id") and row.get("framework_id") and row.get("standard_id")
            and row.get("code") and row.get("domain") and (row.get("description") or "").strip())


def _nj_copies(grade, candidates):
    """The two layouts distinguish the 13.b statement from 13.c in both trees."""
    name = "nj-social-2020"
    code = "6.1.12.EconNE.13.b"
    other = "6.1.12.ECONNE.13.C"
    source = PUBLICATIONS[name]
    held = SOURCE_HOLDS.get(name, ())
    if (grade not in {"9", "10", "11", "12"} or len(candidates) != 4
            or (source.state, source.subject, source.edition) != ("NJ", "Social Studies", "2020")
            or source.sha256 != "239775853c7188bb2fda8e47d93a7c2b6c08a4caee83e6e56e37bedb786a44ef"
            or source.companion_sha256 != "a68519b94bd6aa8eea5ba11088e114bf43a24e134f5f51e2c223c74e853ec606"
            or code.upper() in held or other in held
            or not {"6.1.12.ECONEM.5.A", "6.2.12.ECONGE.1.A"}.issubset(held)):
        return []
    index = (source.wording or {}).get(grade, {})
    if not index.get(code.upper()) or not index.get(other) or index[code.upper()] == index[other]:
        return []
    scope = ("NJ", "Social Studies", str(candidates[0].get("framework_id")))
    if (len({str(r.get("standard_id")) for r in candidates}) != 4
            or any(not _public(r) or _scope(r) != scope or r["code"] != code
                   or r.get("grade_level") != "9-12" for r in candidates)):
        return []
    groups = [[r for r in candidates if wording_digest(r["description"]) == index[k]]
              for k in (code.upper(), other)]
    if any(len(group) != 2 or group[0]["description"] != group[1]["description"] for group in groups):
        return []
    return groups[0]


def _nj_ancestry(paths, other, by_id, parents):
    """Two matching Era 13 trees, each with exactly one leaf of each reading."""
    if any(str(row["standard_id"]) in parents for row in other):
        return False
    alternate = [_path(r, by_id) for r in other]
    domain = "U.S. History: America in the World"
    era = "Era 13 - Postwar United States: Civil Rights and Social Change (1945 to early 1970s)"
    if any(len(path) != 3 or path[0]["domain"] != domain or _signature(path[1:]) != [
        ("[1]", domain, era), ("6.1", domain, domain),
    ] for path in paths + alternate):
        return False
    def branch(path):
        return str(path[1]["standard_id"]), str(path[2]["standard_id"])

    branches = {branch(p) for p in paths}
    return (len({parent for parent, _ in branches}) == len({root for _, root in branches}) == 2
            and branches == {branch(p) for p in alternate})


def printed_copies(state, grade, subject, candidates):
    """Possible exact copies, never a choice without the complete grade tree."""
    grade = grade_label(grade)
    name = REFERENCE.get((state, grade, subject))
    if name == "nj-social-2020":
        return _nj_copies(grade, candidates)
    if name in GRADE_EDITIONS:
        return grade_copies(name, state, grade, subject, candidates)
    if name not in _PINNED or grade not in {"9", "10", "11", "12"}:
        return []
    source = PUBLICATIONS[name]
    if ((source.edition, source.sha256) != _PINNED[name] or not source.wording
            or (source.state, source.subject) != (state, subject)
            or len(candidates) != (4 if state == "MN" else 3)):
        return []
    first = candidates[0]
    code = first.get("code")
    if (not code or code in SOURCE_HOLDS.get(name, ()) or code not in source.codes.get(grade, ())
            or len({str(r.get("standard_id")) for r in candidates}) != len(candidates)
            or any(not _public(r) or _scope(r) != (state, subject, str(first["framework_id"]))
                   or r.get("code") != code for r in candidates)):
        return []
    for row in candidates:
        span = grade_span(row.get("grade_level"))
        if not span or not span[0] <= int(grade) <= span[1]:
            return []
    digest = source.wording.get(grade, {}).get(code)
    copies = [r for r in candidates if wording_digest(r["description"]) == digest]
    if len(copies) != 2 or copies[0]["description"] != copies[1]["description"]:
        return []
    if state == "WV":
        if (grade == "9" or not re.fullmatch(r"M\.(?:A[12]HS|GHS|AMM|C|TMS)\.[1-9]\d?", code)
                or any(r.get("grade_level") != "10-12" for r in copies)):
            return []
    elif any(r.get("grade_level") != "9-12" for r in candidates):
        return []
    return copies


def _path(leaf, by_id):
    """Only a finite, complete path within a single scope can be evidence."""
    path = [leaf]
    while path[-1].get("parent_id"):
        parent = by_id.get(str(path[-1]["parent_id"]))
        if (len(path) >= 4 or not parent or not _public(parent) or _scope(parent) != _scope(leaf)
                or parent.get("grade_level") != leaf.get("grade_level")):
            return []
        path.append(parent)
    return path


def _signature(path):
    return [(r.get("code"), r["domain"], r["description"]) for r in path]


def _wv_course(path, symbol, current):
    from src.lms_agents.tools.west_virginia_math import _COURSES

    if len(path) != 4:
        return False
    leaf, cluster, strand, root = path
    if symbol in _COURSES:
        title, archived, marker, old_marker = _COURSES[symbol]
        label = "9-11"
    else:
        title, marker = _WV[symbol]
        archived, old_marker, label = title, rf"M\.{symbol}\.[A-D]", "12"
    return (leaf["grade_level"] == ("10-12" if current else label)
            and root["code"] == "[0]" and root["domain"] == root["description"] == (title if current else archived)
            and strand["code"] == "[1]" and strand["domain"] == strand["description"] == leaf["domain"]
            and cluster["domain"] == leaf["domain"] and re.fullmatch(marker if current else old_marker, cluster["code"]))


def _tn_course(paths, old):
    """A named course/topic tree and a separate one-level topic copy."""
    short, full = sorted(paths, key=len)
    if len(short) != 2 or len(full) != 3 or len(old) != 2:
        return None
    leaf, topic, course = full
    title = _TN.get(leaf["code"].split(".")[0])
    if (not title or topic["code"] != "[1]" or course["code"] != "[0]"
            or leaf["domain"] != topic["domain"] or topic["domain"] != course["domain"]
            or course["description"] != title or course["domain"] != title):
        return None
    for item, parent in (short, old):
        if (parent["code"] != "[0]" or parent["domain"] != item["domain"]
                or item["domain"] != parent["description"][:255]):
            # Legacy domains are capped at 255 characters. The complete
            # heading below always comes from the untruncated parent text.
            return None
    # The older outline uses BC/AD in exactly the same historical date ranges.
    label = re.sub(r"(?<=\d) BCE\b", " BC", topic["description"])
    label = re.sub(r"(?<=\d) CE\b", " AD", label)
    if label and short[1]["description"].startswith(label + ": Students will "):
        return leaf
    return None


def _confirmed(state, copies, group, by_id, parents):
    if state in {"OH", "IN", "TN", "KS", "LA"} and copies[0]["subject"] != "Social Studies":
        return grade_choice(state, copies, group, by_id, parents)
    if any(str(r["standard_id"]) in parents for r in copies):
        return None
    paths = [_path(r, by_id) for r in copies]
    other = [r for r in group if r not in copies]
    if not all(paths):
        return None
    if state == "TN":
        if str(other[0]["standard_id"]) not in parents:
            return _tn_course(paths, _path(other[0], by_id))
        return None
    if _signature(paths[0]) != _signature(paths[1]):
        return None
    if state == "NJ":
        if not _nj_ancestry(paths, other, by_id, parents):
            return None
    elif state == "MN":
        # Both unprinted variants must be the two copies' own identical
        # parent headings, never additional objectives under the same code.
        if (len(paths[0]) != 3 or not re.fullmatch(r"9\.5\.(?:23|25)\.[1-9]", copies[0]["code"])
                or {str(p[1]["standard_id"]) for p in paths} != {str(r["standard_id"]) for r in other}
                or _signature(paths[0])[-1] != ("5", "Ethnic Studies", "Ethnic Studies")):
            return None
    elif state == "WV":
        symbol = copies[0]["code"].split(".")[1]
        if (str(other[0]["standard_id"]) in parents or not _wv_course(paths[0], symbol, True)
                or not _wv_course(_path(other[0], by_id), symbol, False)):
            return None
    else:
        return None
    # Same printed code, wording, grade and complete ancestry. ID is only
    # a stable representative for new work. Saved row references are unchanged.
    return min(copies, key=lambda r: str(r["standard_id"]))


def repeated_leaf_choices(state, grade, subject, rows, variants):
    name = REFERENCE.get((state, grade_label(grade), subject))
    if name != "nj-social-2020" and name not in _PINNED and name not in GRADE_EDITIONS:
        return {}
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if len(by_id) != len(rows):
        return {}
    parents = {str(r["parent_id"]) for r in rows if r.get("parent_id")}
    choices = {}
    for key, group in variants.items():
        copies = printed_copies(state, grade, subject, group)
        if copies and (chosen := _confirmed(state, copies, group, by_id, parents)):
            choices[str(chosen["standard_id"])] = key
    return choices
