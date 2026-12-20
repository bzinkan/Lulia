"""Indiana's ten 2026 high school publications describe courses, not grade lists.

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


@lru_cache(maxsize=1)
def registry():
    path = Path(__file__).resolve().parents[1] / "config" / "indiana_social_courses.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _words(value):
    # Less strict text may veto a match, never establish one.
    text = re.sub(r"\s+\(E\)$", "", " ".join(value.split())).casefold()
    return wording_digest(" ".join(re.findall(r"\w+", text)))


def review(course_name, rows, preferred=()):
    catalog = registry()
    courses = catalog["courses"]
    name = next((key for key in courses if key.casefold() == " ".join(course_name.split()).casefold()), None)
    if not name:
        return None
    source = courses[name]
    occurrences = Counter(code for entry in courses.values() for code in entry["wording"])
    printed = defaultdict(set)
    for entry in courses.values():
        for code, token in entry["normalized_words"].items():
            printed[token].add(code)
    candidates = defaultdict(list)
    for row in rows:
        if (row.get("tier") != "state" or row.get("state_code") != "IN"
                or row.get("subject") != "Social Studies" or row.get("uploaded_by") is not None
                or not row.get("framework_id") or not row.get("standard_id")):
            continue
        span = grade_span(row.get("grade_level"))
        if span and 9 <= span[0] <= span[1] <= 12:
            candidates[canonical_code(row.get("code"))].append(row)
    pages = {}
    for code, digest in source["wording"].items():
        group = candidates[code]
        if (not group or occurrences[code] != 1
                or len({str(r["framework_id"]) for r in group}) != 1
                or any(printed[_words(r.get("description") or "")] - {code} for r in group)):
            continue
        exact = [str(r["standard_id"]) for r in group if wording_digest(r.get("description")) == digest]
        if exact:
            # Multiple identical records may have different internal IDs. Never
            # replace a saved variant or make a saved selection disappear.
            saved = {str(r["standard_id"]) for r in group}.intersection(preferred)
            if saved and not saved.issubset(exact):
                continue
            pages[min(saved or exact)] = source["pages"][code]
    return {"course": name, "edition": catalog["edition"], "implementation": catalog["implementation"],
            "url": source["url"], "info_url": catalog["info_url"], "adoption_url": catalog["adoption_url"],
            "schedule_url": catalog["schedule_url"], "publication_count": len(source["wording"]), "pages": pages}
