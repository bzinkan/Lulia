"""Edition-specific review of the exact standards a teacher can see.

A raw import is not a review. Each receipt covers one jurisdiction, grade, subject
and ordered catalog. Source, edition or content changes invalidate the receipt.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from src.lms_agents.tools.grade_levels import grade_label
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, canonical_code, comparison


@lru_cache(maxsize=1)
def reviews():
    path = Path(__file__).resolve().parents[1] / "config" / "standards_reviews.json"
    return json.loads(path.read_text(encoding="utf-8"))


def digest(state, grade, subject, standards, source_url="", edition=""):
    fields = ("framework_id", "framework_name", "standard_id", "code", "description", "grade_level",
              "strand", "topic", "tier", "state_code", "subject")
    content = [{field: row.get(field) for field in fields} for row in standards]
    content.sort(key=lambda row: (str(row["code"]), str(row["standard_id"])))
    payload = [state, grade, subject, source_url, edition, content]
    if name := REFERENCE.get((state, grade, subject)):
        # An agency can replace a file in place without changing the URL or year.
        payload.append(PUBLICATIONS[name].sha256)
    data = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def conflicting_codes(standards, raw_rows):
    """Inspect identities before the cleaner chooses its representative row."""
    from src.lms_agents.tools.standards_match import code_key

    kept = {code_key(row["code"]) for row in standards}
    variants = {}
    for row in raw_rows:
        key = code_key(row["code"])
        if key in kept:
            variants.setdefault(key, set()).add(
                (str(row.get("framework_id")), " ".join((row.get("description") or "").split())))
    return sorted(key for key, meanings in variants.items() if len(meanings) > 1)


def classroom_coverage(state, grade, subject, standards, *, course=None, conflicts=None):
    """Explain differences next to the displayed codes without saving flags in lesson content."""
    from src.lms_agents.tools.standards_match import code_key

    review = coverage_for(state, grade, subject, standards, course=course, conflicts=conflicts)
    if course or review["status"] not in {"ambiguous", "unverified"}:
        return review
    publication = review.get("publication", {})
    changed = set(publication.get("different_wording", ()))
    extra = set(publication.get("unexpected", ()))
    blocked = set(review.get("conflicting_codes", ()))
    checks = {}
    for row in standards:
        code = row["code"]
        if row.get("tier") != "state" or row.get("state_code") != state:
            continue
        if code_key(code) in blocked:
            checks[code] = "conflict"
        elif canonical_code(code) in changed:
            checks[code] = "wording"
        elif canonical_code(code) in extra:
            checks[code] = "other"
    return {**review, "code_checks": checks} if checks else review


def coverage_for(state, grade, subject, standards, *, receipts=None, course=None, conflicts=None):
    """Used both by Curriculum and the read-only operator report. No student or teacher data."""
    grade = grade_label(grade)
    key = f"{state}/{grade}/{subject}" + (f"/{course}" if course else "")
    base = {"key": key, "count": len(standards)}
    publication = None
    if not course and all(r.get("tier") == "state" and r.get("state_code") == state for r in standards):
        publication = comparison(state, grade, subject, (r["code"] for r in standards), rows=standards)
        if publication:
            base["publication"] = publication
    if not standards:
        return {**base, "status": "unavailable"}
    if conflicts:
        return {**base, "status": "ambiguous", "conflicting_codes": conflicts}
    tiers = {row.get("tier") for row in standards}
    if tiers == {"national"}:
        if not course and (reference := comparison(state, grade, subject, ())):
            base["publication"] = reference
        return {**base, "status": "national_fallback"}
    if tiers == {"custom"}:
        return {**base, "status": "custom"}
    if tiers != {"state"} or any(r.get("state_code") != state for r in standards):
        return {**base, "status": "mixed"}
    record = (reviews() if receipts is None else receipts).get(key) or {}
    url = str(record.get("source_url") or "").strip()
    edition = str(record.get("edition") or "").strip()
    value = digest(state, grade, subject, standards, url, edition)
    base.update(status="unverified", digest=value)
    # An exact list of codes is necessary but never sufficient. Reviews for
    # an unrelated source or edition cannot attest to this agency publication.
    if publication and (
            publication["missing"] or publication["unexpected"] or publication.get("different_wording")
            or (publication.get("wording_available") and publication.get("matching_wording") != len(standards))
            or publication["expected"] != len(standards)
            or publication["source_url"] != url or publication["edition"] != edition):
        return base
    if not url.startswith("https://") or not edition:
        return base
    try:
        reviewed_at = date.fromisoformat(record.get("reviewed_at", ""))
        source = urlsplit(url)
    except (TypeError, ValueError):
        return base
    if (source.hostname and not source.username and not source.password and reviewed_at <= date.today()
            and str(record.get("reviewer") or "").strip() and record.get("digest") == value
            and all(r.get("framework_id") and r.get("standard_id") and r.get("description") for r in standards)):
        base.update(status="verified", source_url=url, edition=edition, reviewed_at=reviewed_at.isoformat())
    return base
