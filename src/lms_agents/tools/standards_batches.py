"""One receipt for an agency-staged state batch. No teacher data or external calls."""
from __future__ import annotations

from datetime import date
from functools import lru_cache
import hashlib
from itertools import combinations
import json
import re
from uuid import UUID

from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_HOLDS, page_hold


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def staged_title(state, publications, rows):
    """Match the file reader, including revisions to grade placement or wrapped text."""
    sources = sorted((p["id"], p["sha256"], p.get("companion_sha256", ""), p["edition"],
                      sorted(p["grades"].items())) for p in publications)
    records = sorted((r["subject"], r["grade_level"], r["code"], r["description"]) for r in rows)
    return f"{state} published standards ({_hash([sources, records])[:16]})"


def rows_digest(rows):
    """Keep raw IDs, parent links and exact text. Embeddings are populated separately."""
    fields = ("framework_id", "framework_name", "standard_id", "parent_id", "state_code",
              "tier", "subject", "grade_level", "code", "description", "domain")
    return _hash(sorted(([r.get(k) for k in fields] for r in rows), key=lambda x: str(x[2])))


def _index(state):
    return {f"{s}/{g}/{t}": (g, t, PUBLICATIONS[name], name)
            for (s, g, t), name in REFERENCE.items() if s == state}


def _expected_title(state, index, rows):
    sources = {name: {"id": name, "edition": pub.edition, "sha256": pub.sha256,
                      "companion_sha256": pub.companion_sha256,
                      "grades": {g: len(codes) for g, codes in pub.codes.items()}}
               for _, _, pub, name in index.values()}
    return staged_title(state, sources.values(), rows)


def matches_readback(state, record, rows):
    """Rebuild the stage title from the current references and the actual candidate rows."""
    return (approved_batch(state, record) and rows_digest(rows) == record["rows_digest"]
            and _expected_title(state, _index(state), rows) == record["title"])


def matches_active_batch(cur, state, record):
    """Read only an approved public framework. Detect changes outside the displayed grade."""
    cur.execute("""
        SELECT s.standard_id::text, s.parent_id::text, s.code, s.description, s.grade_level,
               s.subject, s.domain, s.framework_id::text, f.state_code, f.name AS framework_name, f.tier
        FROM standards s JOIN standards_frameworks f ON f.framework_id = s.framework_id
        WHERE f.framework_id = %s::uuid AND f.state_code = %s AND f.is_active
          AND f.tier = 'state' AND f.uploaded_by IS NULL
    """, (record["framework_id"], state))
    return matches_readback(state, record, cur.fetchall())


def _digest(state, title, framework_id, rows_hash, lists, index):
    sources = {key: (name, pub.sha256, pub.companion_sha256, pub.url, pub.edition)
               for key, (_, _, pub, name) in index.items()}
    return _hash([state, title, framework_id, rows_hash, lists, sources])


@lru_cache(maxsize=128)
def _sample_keys(seed, eligible, bands):
    # Search whole triples. A greedy first subject can rule out the only
    # possible high-school choice. The digest orders all admissible triples.
    ordered = sorted(eligible, key=lambda x: _hash([seed, x[0]]))
    for group in combinations(ordered, 3):
        if {band for _, band, _ in group} == bands and len({t for _, _, t in group}) == 3:
            return tuple(key for key, _, _ in group)
    raise ValueError("Three subjects, all available grade bands and five codes per list are required.")


def _sample(seed, index, lists):
    bands, eligible = set(), []
    for key, (grade, subject, pub, name) in index.items():
        n = int(grade) if grade != "K" else 0
        band = 0 if n <= 5 else 1 if n <= 8 else 2
        bands.add(band)
        codes = pub.codes[grade]
        if (pub.wording and len(codes) >= 5 and not codes.intersection(SOURCE_HOLDS.get(name, ()))
                and not any(page_hold({"tier": "state", "state_code": pub.state, "subject": subject, "code": code})
                            for code in codes)):
            eligible.append((key, band, subject))
    samples = {}
    for key in _sample_keys(seed, tuple(sorted(eligible)), frozenset(bands)):
        grade, _, pub, _ = index[key]
        codes = sorted(pub.codes[grade], key=lambda code: _hash([seed, key, code]))[:5]
        samples[key] = {"digest": lists[key], "codes": dict.fromkeys(codes)}
    return samples


def review_template(state, title, framework_id, rows, lists):
    """Called only after matching a complete DB readback to the pinned agency files."""
    index = _index(state)
    if title != _expected_title(state, index, rows):
        raise ValueError("The database title must match an agency-staged edition.")
    if set(lists) != set(index):
        raise ValueError("The candidate must cover all indexed lists in this state batch.")
    rows_hash = rows_digest(rows)
    seed = _digest(state, title, framework_id, rows_hash, lists, index)
    return {"title": title, "framework_id": framework_id, "rows_digest": rows_hash, "lists": lists,
            "digest": seed, "samples": _sample(seed, index, lists), "reviewer": "", "reviewed_at": ""}


def valid_sample(state, record, *, pending):
    """Validate the digest and the sample itself, including incomplete or failed checks."""
    return _validate_batch(state, record, mode="pending" if pending else "record")


def approved_batch(state, record):
    return _validate_batch(state, record, mode="approved")


def _validate_batch(state, record, *, mode):
    """Reject edited samples, partial results, drift in any list, and non-boolean decisions."""
    if not isinstance(state, str) or not re.fullmatch("[A-Z]{2}", state):
        return False
    if not isinstance(record, dict) or set(record) != {
            "title", "framework_id", "rows_digest", "lists", "digest", "samples", "reviewer", "reviewed_at"}:
        return False
    try:
        if mode == "pending":
            if record["reviewer"] != "" or record["reviewed_at"] != "":
                return False
        elif (not isinstance(record["reviewer"], str) or not record["reviewer"].strip()
              or date.fromisoformat(record["reviewed_at"]) > date.today()):
            return False
        if (not re.fullmatch(rf"{state} published standards \([0-9a-f]{{16}}\)", record["title"])
                or str(UUID(record["framework_id"])) != record["framework_id"]):
            return False
        index, lists = _index(state), record["lists"]
        if (not isinstance(lists, dict) or set(lists) != set(index)
                or not all(re.fullmatch("[0-9a-f]{64}", v) for v in [record["rows_digest"], *lists.values()])):
            return False
        seed = _digest(state, record["title"], record["framework_id"], record["rows_digest"], lists, index)
        if seed != record["digest"]:
            return False
        expected = _sample(seed, index, lists)
        samples = record["samples"]
        if not isinstance(samples, dict) or samples.keys() != expected.keys():
            return False
        for key, sample in expected.items():
            actual = samples[key]
            if (not isinstance(actual, dict) or actual.keys() != sample.keys()
                    or actual["digest"] != sample["digest"] or not isinstance(actual["codes"], dict)
                    or actual["codes"].keys() != sample["codes"].keys()
                    or any(v is not None and type(v) is not bool for v in actual["codes"].values())):
                return False
            decisions = actual["codes"].values()
            if mode == "pending" and any(v is not None for v in decisions):
                return False
            if mode == "approved" and not all(v is True for v in decisions):
                return False
        return True
    except (TypeError, ValueError, AttributeError):
        return False
