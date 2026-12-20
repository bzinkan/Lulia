"""Match Indiana's published high school expectations within a named course.

Only show exact, scoped matches to a teacher editing a named course. A teacher
still has to select the standards and save. No inference from code prefixes.
"""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re

from src.lms_agents.tools.grade_levels import grade_span
from src.lms_agents.tools.standards_sources import canonical_code, wording_digest


# The IDOE course table uses full names and ampersands. Match only
# those published labels and the corresponding PDF titles.
_TABLE_LABELS = {
    "united states history": "U.S. History",
    "united states government": "U.S. Government",
    "geography & history of the world": "Geography and History of the World",
    "world history & civilization": "World History and Civilization",
}


@lru_cache(maxsize=1)
def registry():
    path = Path(__file__).resolve().parents[1] / "config" / "indiana_social_courses.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def science_registry():
    path = Path(__file__).resolve().parents[1] / "config" / "indiana_science_courses.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    for entry in catalog["courses"].values():
        statements = entry["statements"]
        entry["wording"] = {code: item["digest"] for code, item in statements.items()}
        entry["pages"] = {code: item["page"] for code, item in statements.items()}
    return catalog


def _words(value):
    # Less strict text may veto a match, never establish one.
    text = re.sub(r"\s+\(E\)$", "", " ".join(value.split())).casefold()
    return wording_digest(" ".join(re.findall(r"\w+", text)))


def review(course_name, rows, preferred=(), *, subject="Social Studies"):
    if subject not in ("Science", "Social Studies"):
        return None
    science = subject == "Science"
    catalog = science_registry() if science else registry()
    courses = catalog["courses"]
    query = " ".join(course_name.split()).casefold()
    if science and query == "integrated chemistry & physics":
        query = "integrated chemistry and physics"
    name = _TABLE_LABELS.get(query) or next((key for key in courses if key.casefold() == query), None)
    if name not in courses:
        return None
    source = courses[name]
    occurrences = Counter(code for entry in courses.values() for code in entry["wording"])
    printed = defaultdict(set)
    for entry in courses.values():
        for code, token in (entry["wording"] if science else entry["normalized_words"]).items():
            printed[token].add(code)
    candidates = defaultdict(list)
    saved_codes = defaultdict(set)
    for row in rows:
        if (row.get("tier") != "state" or row.get("state_code") != "IN"
                or row.get("subject") != subject or row.get("uploaded_by") is not None
                or not row.get("framework_id") or not row.get("standard_id")):
            continue
        code = canonical_code(row.get("code"))
        # The picker can also contain a saved grade band starting before 9.
        # Preserve that choice even though it cannot establish course evidence.
        if str(row["standard_id"]) in preferred:
            saved_codes[code].add(str(row["standard_id"]))
        span = grade_span(row.get("grade_level"))
        if span and 9 <= span[0] <= span[1] <= 12:
            candidates[code].append(row)
    # Science digests include the full bracketed clarifications. The Essential
    # label belongs to a course and is never inferred from the code alone.
    key_for_text = wording_digest if science else _words
    guide = source.get("guide", {})
    held = set(guide.get("held_codes", ()))
    pages, updates = {}, {}
    for code, digest in source["wording"].items():
        group = candidates[code]
        if (not group or code in held or occurrences[code] != 1
                or len({str(r["framework_id"]) for r in group}) != 1
                or any(printed[key_for_text(r.get("description") or "")] - {code} for r in group)):
            continue
        exact = [str(r["standard_id"]) for r in group if wording_digest(r.get("description")) == digest]
        if exact:
            # Multiple identical records may have different internal IDs. Never
            # replace a saved variant or make a saved selection disappear.
            saved = saved_codes[code]
            if saved and not saved.issubset(exact):
                if len(saved) == 1 and any(str(r["standard_id"]) in saved for r in group):
                    updates[min(saved)] = {"standard_id": min(exact), "page": source["pages"][code]}
                continue
            pages[min(saved or exact)] = source["pages"][code]
    if science:
        return {
            "course": name, "edition": catalog["edition"], "subject": subject,
            "url": source["url"], "info_url": catalog["info_url"],
            "publication_count": len(source["wording"]), "pages": pages, "updates": updates,
            "course_codes": {
                code: {"page": item["page"], "essential": item["essential"], "shared": occurrences[code] > 1}
                for code, item in source["statements"].items()
            },
        }
    return {"course": name, "edition": catalog["edition"], "implementation": catalog["implementation"],
            "url": source["url"], "info_url": catalog["info_url"], "adoption_url": catalog["adoption_url"],
            "updates": updates, "guide_url": guide.get("url"),
            "check_codes": sorted(held.union(guide.get("guide_only", ()))),
            "held_count": len(held),
            "shared_codes": sorted(code for code in source["wording"] if occurrences[code] > 1),
            "schedule_url": catalog["schedule_url"], "publication_count": len(source["wording"]), "pages": pages}
