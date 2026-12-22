"""Separate repeated local outline numbers in New Mexico's legacy science catalog.

The six state additions in section 6.29.10.8 of
https://www.srca.nm.gov/wp-content/uploads/attachments/06.029.0010.pdf
print a space before NM. The imported separator is a dot. The proof below
is only for recognizing outline labels. It does not resolve, rename or
certify any standard, including the two with similar national identifiers.
"""

from collections import defaultdict
import re


# Local spellings, exact imported band and parent heading.
_ADDITIONS = {
    "1-SS-1.NM": ("1-2", "Science and Society"),
    "5-SS-1.NM": ("3-5", "Science and Society"),
    "MS-ESS3-3.NM": ("6-8", "Human Impacts"),
    "HS-SS-1.NM": ("9-12", "Science and Society"),
    "HS-SS-2.NM": ("9-12", "Science and Society"),
    "HS-LS2-7.NM": ("9-12", "Interdependent Relationships in Ecosystems"),
}
_DOMAINS = {"I:": "Scientific Thinking and Practice", "II:": "Content of Science",
            "III:": "Science and Society"}
# Every old grade outline restarts numbering in these twelve branches.
# Some branches continue across nested [3] subheadings.
_BRANCHES = (
    ("I:", "I:", "A."), ("I:", "I:", "B."), ("I:", "I:", "C."),
    ("II:", "I:", "I:"), ("II:", "I:", "II:"), ("II:", "I:", "III:"),
    ("II:", "II:", "I:"), ("II:", "II:", "II:"), ("II:", "II:", "III:"),
    ("II:", "III:", "I:"), ("II:", "III:", "II:"), ("III:", "I:", "I:"),
)
_LENGTHS = {
    "1": (2, 1, 1, 2, 1, 2, 4, 2, 3, 3, 2, 4),
    "5": (5, 2, 4, 6, 4, 5, 4, 3, 3, 3, 4, 2),
    "6": (3, 3, 2, 4, 4, 2, 3, 2, 2, 4, 8, 2),
    "7": (2, 3, 3, 5, 1, 1, 7, 13, 6, 2, 3, 3),
    "8": (3, 3, 2, 10, 6, 8, 3, 3, 3, 3, 3, 4),
    "9-12": (5, 6, 5, 15, 11, 12, 9, 13, 7, 7, 12, 19),
}


def _complete_index(grade, rows, cleaned, by_id):
    from src.lms_agents.tools.standards_sources import (
        PUBLICATIONS, REFERENCE, SOURCE_HOLDS, canonical_code, wording_digest,
    )

    name = REFERENCE.get(("NM", grade, "Science"))
    source = PUBLICATIONS.get(name)
    if (name != "nm-science-2018" or not source or not source.wording or not source.companion_sha256
            or (source.state, source.subject, source.edition) != ("NM", "Science", "STEM-Ready 2018")):
        return False
    expected = source.codes.get(grade)
    if (not expected or source.wording.get(grade, {}).keys() != expected
            or any(re.fullmatch(r"\d+\.", c) for c in expected.union(SOURCE_HOLDS.get(name, ())))):
        return False
    have = {canonical_code(r.get("code")) for r in cleaned}
    visible = {str(r.get("standard_id")) for r in cleaned}
    additions = {key.removesuffix(".NM") + " NM": key for key in _ADDITIONS}
    missing = expected - have
    if not missing or missing != expected.intersection(additions) or missing & SOURCE_HOLDS.get(name, set()):
        return False
    for printed in missing:
        local = additions[printed]
        variants = [r for r in rows if canonical_code(r.get("code")) in {printed, local}]
        if len(variants) != 1:
            return False
        item = variants[0]
        parent = by_id.get(str(item.get("parent_id")))
        label, domain = _ADDITIONS[local]
        if (item.get("code") != local or str(item["standard_id"]) not in visible
                or wording_digest(item.get("description")) != source.wording[grade][printed]
                or not parent or parent.get("parent_id") or parent.get("code") != "[0]"
                or parent.get("description") != domain
                or any(r.get("domain") != domain or r.get("grade_level") != label for r in (item, parent))):
            return False
    return True


def _outline(label, rows, by_id):
    from src.lms_agents.tools.standards_match import code_key

    paths, keys, headings = defaultdict(list), set(), {}
    parents = {str(r["parent_id"]) for r in rows if r.get("parent_id")}
    for item in rows:
        code = item.get("code") or ""
        if not re.fullmatch(r"\d+\.", code_key(code)):
            continue
        if not re.fullmatch(r"[1-9]\d?\.", code) or str(item["standard_id"]) in parents:
            return set()
        trail = [item]
        for _ in range(4):
            node = by_id.get(str(trail[-1].get("parent_id")))
            if not node:
                return set()
            trail.append(node)
            if not node.get("parent_id"):
                break
        trail.reverse()
        root = trail[0]
        path = tuple(r.get("code") for r in trail[:3])
        if (root.get("parent_id") or path not in _BRANCHES or len(trail) not in (4, 5)
                or (len(trail) == 5 and trail[3].get("code") != "[3]")
                or root.get("description") != _DOMAINS[path[0]]
                or any(r.get("domain") != root["description"] or r.get("grade_level") != label
                       or not (r.get("description") or "").strip() for r in trail)):
            return set()
        for i, node in enumerate(trail[:3], 1):
            if headings.setdefault(path[:i], node["standard_id"]) != node["standard_id"]:
                return set()
        paths[path].append(int(code[:-1]))
        keys.add(code)
    if any(sorted(paths[p]) != list(range(1, n + 1))
           for p, n in zip(_BRANCHES, _LENGTHS[label], strict=True)):
        return set()
    return keys


def repeated_numbers(grade, rows, cleaned):
    """Return blocked numbers only, preserving all other planner and review entries."""
    from src.lms_agents.tools.curriculum_units import grade_fits
    from src.lms_agents.tools.standards_coverage import conflicting_codes

    label = "9-12" if grade in {"9", "10", "11", "12"} else grade
    if label not in _LENGTHS:
        return set()
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if (len(by_id) != len(rows) or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("framework_name") != "New Mexico Learning Standards"
                   or r.get("state_code") != "NM" or r.get("tier") != "state" or r.get("subject") != "Science"
                   or r.get("uploaded_by") is not None or r.get("course_id") is not None
                   or not r.get("grade_level") or not grade_fits(r.get("grade_level"), grade) for r in rows)
            or not _complete_index(grade, rows, cleaned, by_id)):
        return set()
    return _outline(label, rows, by_id).intersection(conflicting_codes(cleaned, rows))
