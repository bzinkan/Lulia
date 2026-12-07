"""Ohio published ELA grade bands and Social Studies course lists, resolved against catalog rows."""
import hashlib
import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

ELA_SOURCE = "https://education.ohio.gov/Topics/Learning-in-Ohio/English-Language-Art/English-Language-Arts-Standards"
HISTORY_SOURCE = "https://education.ohio.gov/Topics/Learning-in-Ohio/Social-Studies/Ohio-s-Learning-Standards-for-Social-Studies"

# State Social Studies editions in the imported catalog use two different code orders.
_COURSES = {
    "american history": ("AH", "AMH"), "us history": ("AH", "AMH"), "united states history": ("AH", "AMH"),
    "american government": ("AG", "AMG"), "us government": ("AG", "AMG"), "government": ("AG", "AMG"),
    "modern world history": ("MWH", "MWH"),
}
_ENGLISH_BANDS = {
    "9": "9-10", "i": "9-10", "10": "9-10", "ii": "9-10", "9-10": "9-10",
    "11": "11-12", "iii": "11-12", "12": "11-12", "iv": "11-12", "11-12": "11-12",
}


def _course_name(name):
    name = re.sub(r"\b(honors|on[- ]level)\b", "", name.casefold())
    return " ".join(name.replace(".", "").replace("–", "-").split())


def _english_band(name):
    match = re.fullmatch(r"english(?: language arts)? (.+)", name)
    return _ENGLISH_BANDS.get(match[1]) if match else None


def ohio_humanities_defaults(name, subject, standards):
    name = _course_name(name)
    if subject == "ELA":
        band = _english_band(name)
        if band:
            pattern = re.compile(rf"(?:RL|RI|W|SL|L)\.{band}\.\d+")
            return [row for row in standards if pattern.fullmatch(row["code"])]
    if subject == "Social Studies" and name in _COURSES:
        current, previous = _COURSES[name]
        for base in (f"9-12.{current}", f"{previous}.9-12"):
            pattern = re.compile(re.escape(base) + r"\.\d+")
            rows = [row for row in standards if pattern.fullmatch(row["code"])]
            if rows:
                return rows
    return []


@lru_cache(maxsize=1)
def _review_receipts():
    manifest = Path(__file__).resolve().parents[1] / "config" / "ohio_humanities_reviews.json"
    return json.loads(manifest.read_text(encoding="utf-8"))


def preset_review(course, subject, candidates):
    """Bind a human decision to the published course/band and the actual imported edition."""
    name = _course_name(course)
    if subject == "ELA":
        preset, basis, source = _english_band(name), "grade_band", ELA_SOURCE
    else:
        preset, basis, source = _COURSES[name][0], "course", HISTORY_SOURCE
    key = f"OH/{subject}/{preset}"
    fields = ("code", "description", "framework_name", "grade_level", "strand", "topic")
    rows = [{field: row.get(field) for field in fields} for row in sorted(candidates, key=lambda s: s["code"])]
    edition = {"preset": key, "source": source, "standards": rows}
    digest = hashlib.sha256(json.dumps(edition, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    receipt = _review_receipts().get(key, {})
    try:
        date.fromisoformat(receipt.get("reviewed_at", ""))
        reviewed = bool(receipt.get("reviewer", "").strip()) and receipt.get("digest") == digest
    except (TypeError, ValueError):
        reviewed = False
    return {"recommendation_review_status": "reviewed" if reviewed else "pending_human_review",
            "recommendation_preset": key, "recommendation_digest": digest, "recommendation_basis": basis,
            "recommendation_source": source}
