"""Read-only evidence for an explicitly named Idaho secondary social studies course."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path

from src.lms_agents.tools.grade_levels import grade_span
from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest


@lru_cache(maxsize=1)
def registry():
    path = Path(__file__).resolve().parents[1] / "config/idaho_social_courses.json"
    return json.loads(path.read_text(encoding="utf-8"))


def review(course_name, rows, preferred=(), *, grade, subject="Social Studies"):
    """Return PDF locations and unambiguous options. Never select or migrate rows."""
    if subject != "Social Studies" or not isinstance(course_name, str):
        return None
    index = registry()
    publication = PUBLICATIONS.get(index["source"])
    if (not publication or publication.state != "ID" or publication.subject != subject
            or publication.sha256 != index["sha256"]):
        return None
    query = " ".join(course_name.split()).casefold()
    courses = index["courses"]
    name = next((title for title in courses if title.casefold() == query), None)
    if not name:
        return None
    course = courses[name]
    band = grade_span(course["grade_band"])
    section = grade_span(grade)
    if not band or not section or not band[0] <= section[0] <= section[1] <= band[1]:
        return None

    published = Counter(item["digest"] for entry in courses.values()
                        for item in entry["statements"].values())
    candidates, saved, other_codes = defaultdict(list), defaultdict(set), defaultdict(set)
    for row in rows:
        if (row.get("tier") != "state" or row.get("state_code") != "ID"
                or row.get("subject") != subject or row.get("uploaded_by") is not None
                or not row.get("framework_id") or not row.get("standard_id") or not row.get("code")):
            continue
        # Do not expand aliases, course prefixes or adjacent grade labels.
        code = row["code"]
        identity = str(row["standard_id"])
        if identity in preferred:
            saved[code].add(identity)
        span = grade_span(row.get("grade_level"))
        if not span or span[1] < section[0] or span[0] > section[1]:
            continue
        token = wording_digest(row.get("description") or "")
        other_codes[token].add(code)
        if code in course["statements"]:
            candidates[code].append((identity, str(row["framework_id"]), token, span))

    pages, updates, locations = {}, {}, {}
    for code, item in course["statements"].items():
        token = item["digest"]
        group = candidates[code]
        shared = published[token] > 1 or bool(other_codes[token] - {code})
        locations[code] = {"page": item["page"], "shared": shared}
        if "through" in item:
            locations[code]["through"] = item["through"]
        if shared or not group or len({r[1] for r in group}) != 1:
            continue
        # Use the course band, including for HT2's wider printed prefix.
        exact = {key for key, _, digest, span in group if digest == token and span == band}
        if not exact:
            continue
        choices = saved[code]
        if choices and not choices <= exact:
            if len(choices) == 1 and any(key in choices and span == band for key, _, _, span in group):
                updates[min(choices)] = {"standard_id": min(exact), "page": item["page"]}
            continue
        pages[min(choices or exact)] = item["page"]
    return {
        "state": "ID", "course": name, "subject": subject, "grade_band": course["grade_band"],
        "edition": publication.edition, "url": publication.url, "info_url": publication.info_url,
        "publication_count": len(locations), "course_codes": locations,
        "pages": pages, "updates": updates,
    }
