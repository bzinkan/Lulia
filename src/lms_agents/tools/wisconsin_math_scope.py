"""Read-only corrections for Wisconsin's archived public mathematics hierarchy."""

from collections import defaultdict
import hashlib


# Counts and SHA-256 of complete grade sets of numeric 'Not applicable.'
# leaves in the legacy comparison tables. See _placeholders for the format.
# The row identities and ordering can change on re-import. The paths, text
# and full sibling sets must still match. These are not publication hashes.
_MARKERS = {
    "1": (4, "37fce423fb1252192719ea297e12883786ffbef692fed8d380350dda4afc1b90"),
    "2": (7, "36e61b1dc3fb84e0b6f3a0333eeb61a01efa3c54888cefab9675df543a67ae37"),
    "3": (7, "14d1633229f08d26958d2c4d4ffd2990af5e004e829165e4551e80a47004becc"),
    "4": (7, "4d4f960d9092c6ec2e6d315081c295c7d55a0836b30dc6f4c674810acc1fb405"),
    "5": (8, "9f3b57ab5a7dd70a2a6fc4da9dd2490b526f020abf28db7df07753e28fb5998c"),
    "6": (9, "5f19bad5da5ec0ebec1c80c2d8b3061216d329fb1ad7a1d5b06a9b4c47a6f020"),
    "7": (3, "08713841901395278df7d0358728d90db15b33e00b086f585c1f168e120f8404"),
    "8": (8, "60bc56319f945697e07da728f81e81faebdffa4e19c21744fb45a044f798ae14"),
}
# Pin the archived six labels too. Their wording can differ from DPI's
# complete statements. Only the B.2 row being moved is an exact text match.
_NUMBER_SYSTEM = "340684c0fb1cee01efa802c92436135e6302d715ca03385248f29e0f12cba7c8"
_A, _B = "M.6.NS.A", "M.6.NS.B"
_A1, _B2, _B3, _B4 = _A + ".1", _B + ".2", _B + ".3", _B + ".4"


def _text(row):
    return " ".join((row.get("description") or "").split())


def _placeholders(grade, by_id, children, protected):
    from src.lms_agents.tools.standards_match import code_key

    count, digest = _MARKERS[grade]
    leaves = [r for r in by_id.values() if code_key(r.get("code")).isdigit()]
    if len(leaves) != count:
        return set()
    records = []
    for row in leaves:
        parent = by_id.get(str(row.get("parent_id")))
        root = by_id.get(str(parent.get("parent_id"))) if parent else None
        domain = row.get("domain")
        code = row["code"]
        if (not root or root.get("parent_id") or not domain or domain != parent.get("domain")
                or domain != root.get("domain") or _text(root) != domain or not _text(parent)
                or not code.isdigit() or code in protected or str(row["standard_id"]) in children
                or not _text(row).startswith("Not applicable.")):
            return set()
        siblings = children[str(parent["standard_id"])]
        if any(c.get("domain") != domain or not _text(c) for c in siblings):
            return set()
        records.append("|".join((domain, root.get("code") or "", parent.get("code") or "", code,
                                 _text(row), ",".join(sorted(c.get("code") or "" for c in siblings)))))
    if hashlib.sha256("\n".join(sorted(records)).encode("utf-8")).hexdigest() != digest:
        return set()
    return {r["code"] for r in leaves}


def _number_system(by_id, children, wording, held):
    """DPI 2021 reissue, PDF p.109. A.1 stands alone, B.2–4 belong together."""
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import wording_digest

    codes = {_A1, _B2, _B3, _B4}
    if (codes != {k for k in wording if k.startswith((_A + ".", _B + "."))}
            or {_A, _B} & wording.keys() or (codes | {_A, _B}).intersection(held)):
        return None
    leaves = [r for r in by_id.values() if code_key(r.get("code")) in codes]
    if len(leaves) != 4 or {r["code"] for r in leaves} != codes:
        return None
    numbered = {r["code"]: r for r in leaves}
    a = by_id.get(str(numbered[_A1].get("parent_id")))
    b = by_id.get(str(numbered[_B3].get("parent_id")))
    if not a or not b or a.get("code") != _A or b.get("code") != _B:
        return None
    root = by_id.get(str(a.get("parent_id")))
    if (not root or root.get("parent_id") or root.get("code") != "[0]"
            or _text(root) != "The Number System" or root["standard_id"] != b.get("parent_id")
            or any(r.get("domain") != "The Number System" or not _text(r) for r in (root, a, b, *leaves))
            or any(str(r["standard_id"]) in children for r in leaves)
            or sorted(c.get("code") or "" for c in children[str(a["standard_id"])]) != [_A1, _B2]
            or sorted(c.get("code") or "" for c in children[str(b["standard_id"])]) != [_B3, _B4]
            or wording_digest(numbered[_B2]["description"]) != wording[_B2]):
        return None
    archived = sorted((a, b, *leaves), key=lambda row: row["code"])
    if hashlib.sha256("\n".join(map(_text, archived)).encode("utf-8")).hexdigest() != _NUMBER_SYSTEM:
        return None
    return b["standard_id"]


def core_rows(grade, rows, counts=None):
    """Project only new public core choices. Preserve original IDs and saved references."""
    from src.lms_agents.tools.curriculum_units import clean_standards
    from src.lms_agents.tools.grade_levels import grade_label
    from src.lms_agents.tools.standards_coverage import conflicting_codes
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_HOLDS

    grade = grade_label(grade)
    name = REFERENCE.get(("WI", grade, "Math"))
    source = PUBLICATIONS.get(name)
    if (grade not in _MARKERS or name != "wi-math-2021" or not source or not source.wording
            or (source.state, source.subject, source.edition) != ("WI", "Math", "2021")):
        return rows
    wording = source.wording.get(grade)
    by_id = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if (not wording or source.codes.get(grade) != wording.keys() or len(by_id) != len(rows)
            or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("framework_name") != "Wisconsin Learning Standards"
                   or r.get("state_code") != "WI" or r.get("tier") != "state" or r.get("subject") != "Math"
                   or r.get("uploaded_by") is not None or r.get("course_id") is not None
                   or r.get("grade_level") != grade for r in rows)):
        return rows
    children = defaultdict(list)
    for row in rows:
        if row.get("parent_id"):
            children[str(row["parent_id"])].append(row)
    held = SOURCE_HOLDS.get(name, frozenset())
    markers = _placeholders(grade, by_id, children, wording.keys() | held)
    target = _number_system(by_id, children, wording, held) if grade == "6" else None
    if not markers and not target:
        return rows

    # Empty only the placeholder code so the parent still has a child. A
    # projection must preserve every other choice, including alternate goals,
    # and cannot resolve any unrelated ambiguity or promote a heading.
    projected = []
    for row in rows:
        if row.get("code") in markers:
            row = {**row, "code": ""}
        elif target and row.get("code") == _B2:
            row = {**row, "parent_id": target}
        projected.append(row)
    before = clean_standards(rows, "Math")
    after = clean_standards(projected, "Math")
    added = {_A1} if target else set()
    if ([r for r in after if r["code"] not in added] != [r for r in before if r["code"] not in markers]
            or added - {r["code"] for r in after}
            or set(conflicting_codes(after, projected)) != set(conflicting_codes(before, rows)) - markers):
        return rows
    if counts is not None:
        if target:
            counts["wisconsin_math_parent_links"] = 1
        if markers:
            counts["wisconsin_math_placeholders"] = _MARKERS[grade][0]
    return projected
