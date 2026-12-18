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


@lru_cache(maxsize=1)
def reviews():
    path = Path(__file__).resolve().parents[1] / "config" / "standards_reviews.json"
    return json.loads(path.read_text(encoding="utf-8"))


def digest(state, grade, subject, standards, source_url="", edition=""):
    fields = ("framework_id", "framework_name", "standard_id", "code", "description", "grade_level",
              "strand", "topic", "tier", "state_code", "subject")
    content = [{field: row.get(field) for field in fields} for row in standards]
    content.sort(key=lambda row: (str(row["code"]), str(row["standard_id"])))
    data = json.dumps([state, grade, subject, source_url, edition, content], sort_keys=True, default=str)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def coverage_for(state, grade, subject, standards, *, receipts=None, course=None):
    """Used both by Curriculum and the read-only operator report. No student or teacher data."""
    key = f"{state}/{grade}/{subject}" + (f"/{course}" if course else "")
    base = {"key": key, "count": len(standards)}
    if not standards:
        return {**base, "status": "unavailable"}
    tiers = {row.get("tier") for row in standards}
    if tiers == {"national"}:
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
