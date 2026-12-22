"""Use NJDOE's 2023 hierarchy on a temporary copy of a public grade list."""
from __future__ import annotations

from collections import Counter, defaultdict
import re


# In-process only. A stored field or teacher upload cannot manufacture this marker.
_DATA_LITERACY = object()


def _published(grade):
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE

    edition = PUBLICATIONS.get(REFERENCE.get(("NJ", grade, "Math")))
    if (not edition or edition.state != "NJ" or edition.subject != "Math" or edition.edition != "2023"
            or not edition.wording or grade not in edition.wording):
        return frozenset()
    return edition.codes.get(grade, frozenset())


def _public(row, grade):
    return (row.get("tier") == "state" and row.get("state_code") == "NJ" and row.get("subject") == "Math"
            and row.get("grade_level") == grade and row.get("framework_id") and row.get("standard_id")
            and row.get("uploaded_by") is None and not row.get("course_id"))


def cluster_lookup(grade, code):
    """Grade-specific keys that need the full NJ tree before a new match."""
    from src.lms_agents.tools.standards_match import code_key

    key = code_key(code)
    if not isinstance(grade, str) or not re.fullmatch(r"[K1-8]", grade) or not key.startswith(grade + "."):
        return False
    published = _published(grade)
    if not published:
        return False
    if re.fullmatch(r"[K1-5]\.(M|DL)\.[A-Z]\.?\d+", key):
        return True
    return key not in published and any(item.startswith(key + ".") for item in published)


def requires_context(row):
    """Do not return a new state match without the complete grade catalog."""
    return (row.get("tier") == "state" and row.get("state_code") == "NJ" and row.get("subject") == "Math"
            and row.get("uploaded_by") is None and cluster_lookup(row.get("grade_level"), row.get("code")))


def is_projected_data_literacy(row):
    """The NJ Data Literacy math strand is distinct from ELA literacy strands."""
    grade = row.get("grade_level")
    return (row.get("_nj_math") is _DATA_LITERACY and bool(_public(row, grade))
            and row.get("domain") == "Data Literacy" and row.get("code") in _published(grade))


def project_clusters(grade, rows, counts=None):
    """Keep the actual numbered expectations, never infer missing numbers or merge editions.

    NJ's newer import uses domain -> cluster -> expectation, while an older
    spelling can sit under a generic placeholder. Only the former is considered
    here. A complete sibling set is required for each individual cluster.
    """
    from src.lms_agents.tools.curriculum_units import _SUPPORT_HEADING, _one_line, clean_standards

    published = _published(grade)
    if not published or not rows or not isinstance(grade, str) or not re.fullmatch(r"[K1-8]", grade):
        return rows
    if len({r.get("framework_id") for r in rows}) != 1 or not all(_public(r, grade) for r in rows):
        return rows
    by_id = {str(r["standard_id"]): r for r in rows}
    if len(by_id) != len(rows):
        return rows
    children = defaultdict(list)
    for row in rows:
        if row.get("parent_id"):
            children[str(row["parent_id"])].append(row)
    expected = defaultdict(set)
    for code in published:
        if re.fullmatch(rf"{grade}\.[A-Z]+\.[A-Z]\.\d+", code):
            expected[code.rsplit(".", 1)[0]].add(code)

    def text_present(row):
        text = _one_line(row.get("description"))
        return text and not _SUPPORT_HEADING.match(text)

    # Identify roots by their real links. A label without an attached tree
    # cannot serve as evidence, even when its spelling occurs in the publication.
    roots = Counter(r.get("code") for r in rows if not r.get("parent_id"))
    siblings = Counter((str(r.get("parent_id")), r.get("code")) for r in rows)
    hide, data, objectives = set(), set(), set()
    for identity, cluster in by_id.items():
        key = cluster.get("code")
        if key not in expected or key in published:
            continue
        root_id = str(cluster.get("parent_id"))
        root = by_id.get(root_id)
        domain = key.rsplit(".", 1)[0]
        if (not root or root.get("parent_id") or root.get("code") != domain or domain in published
                or roots[domain] != 1 or siblings[root_id, key] != 1
                or not cluster.get("domain") or cluster["domain"] != root.get("domain")
                or not text_present(root) or not text_present(cluster)):
            continue
        members = children[identity]
        if (len(members) != len(expected[key]) or {c.get("code") for c in members} != expected[key]
                or any(c.get("domain") != cluster["domain"] or not text_present(c) for c in members)):
            continue
        if domain == f"{grade}.DL":
            if cluster["domain"] != "Data Literacy":
                continue
            data.update(str(c["standard_id"]) for c in members)
        hide.add(identity)
        objectives.update(expected[key])
    if not hide:
        return rows

    # Blanking only the cluster code retains descriptions and all parent links.
    # Its enclosing domain is no longer mistaken for a standalone objective.
    projected = [
        {**row, "code": ""} if identity in hide else
        {**row, "_nj_math": _DATA_LITERACY} if identity in data else row
        for identity, row in by_id.items()
    ]
    visible = {r["code"]: r for r in clean_standards(projected, "Math")}
    if not objectives.issubset(visible):
        return rows
    headers = {code.rsplit(".", 2)[0] for code in objectives}
    if any(r["code"] not in headers and visible.get(r["code"]) != r
           for r in clean_standards(rows, "Math")):
        return rows
    return projected
