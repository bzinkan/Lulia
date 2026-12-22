"""Read-only inventory. Execute python -m scripts.audit_standards --help."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from itertools import chain, groupby
import json
from pathlib import Path
import sys

from src.lms_agents.tools.curriculum_units import clean_standards
from src.lms_agents.tools.standards_recovery import has_misfiled_social, public_grade, social_copy
from src.lms_agents.tools.grade_levels import grade_span
from src.lms_agents.tools.standards_switch import CURRENT_SQL, visible_at
from src.lms_agents.tools.standards_batches import matches_readback
from src.lms_agents.tools.standards_coverage import conflicting_codes, coverage_for, read_reviews, reviews, state_selection
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison, source_disagreement
from src.lms_agents.tools.standards_match import STATE_NAMES, STANDARDS_SUBJECTS, code_key


GRADES = ("K", *(str(n) for n in range(1, 13)))
SUBJECTS = tuple(STANDARDS_SUBJECTS.values())


def catalog(candidate=None):
    """One bounded read of public catalogs. Never scan teacher uploads or use paid model calls."""
    from src.lms_agents.tools.db import get_connection

    with closing(get_connection()) as conn:
        with conn.cursor() as control:
            control.execute("SET TRANSACTION READ ONLY")
        yield from catalog_rows(conn, candidate)


def catalog_rows(conn, candidate, *, current=None):
    from psycopg2.extras import RealDictCursor

    with conn.cursor(name="public_standards_audit", cursor_factory=RealDictCursor) as cur:
        cur.itersize = 2000
        cur.execute(f"""
            SELECT s.standard_id::text, s.parent_id::text, s.code, s.description, s.grade_level,
                   s.subject, s.domain, s.catalog_grades, s.framework_id::text, f.state_code, f.name AS framework_name,
                   f.tier, s.embedding IS NOT NULL AS embedded
              FROM standards s JOIN standards_frameworks f ON f.framework_id=s.framework_id
             WHERE f.uploaded_by IS NULL AND ((%s::uuid IS NULL AND {CURRENT_SQL} AND f.tier IN ('state','national'))
                    OR (f.framework_id = %s::uuid AND f.tier = 'state' AND NOT f.is_active AND f.superseded_by IS NULL))
               AND (%s::uuid IS NULL OR f.framework_id = %s::uuid)
             ORDER BY f.tier, f.state_code, s.subject, s.code, s.standard_id""", (candidate, candidate, current, current))
        yield from cur


def _analyze(state, grade, subject, rows, receipts, *, include_codes=False):
    counts = {}
    if state:
        cleaned, conflicts, matched = state_selection(state, grade, subject, rows, counts=counts)
    else:
        cleaned = clean_standards(rows, subject)
        conflicts, matched = conflicting_codes(cleaned, rows), []
    result = coverage_for(state, grade, subject, cleaned, receipts=receipts,
                          conflicts=conflicts, source_matches=matched)
    ids = {s["standard_id"] for s in cleaned}
    result["missing_embeddings"] = sum(1 for r in rows if str(r["standard_id"]) in ids and not r.get("embedded"))
    result["frameworks"] = sorted(set(r["framework_id"] for r in cleaned if r["framework_id"]))
    result["raw"] = len(rows)
    result.update(counts)
    if include_codes:
        result["reader_codes"] = sorted({r["code"] for r in cleaned})
        result["disputed_keys"] = sorted(set(conflicts) | {code_key(s["code"]) for s in cleaned if source_disagreement(s)})
    return result


def _catalog_grades(label):
    """Mirror the K labels accepted by _fetch_rows and grade_overlap_sql in the grade browser."""
    span = grade_span(label)
    return GRADES[span[0]:span[1] + 1] if span else ()


def subject_groups(rows):
    """Read Science once and retain only the proved, misfiled public objectives until Social Studies."""
    for (tier, state), region in groupby(rows, lambda r: (r["tier"], r.get("state_code"))):
        pending = []
        for subject, subset in groupby(region, lambda r: r.get("subject")):
            if tier == "state" and subject == "Science" and has_misfiled_social(state):
                yield (tier, state, subject), _collect_social(subset, pending)
            elif subject == "Social Studies" and pending:
                yield (tier, state, subject), chain(subset, pending)
                pending = []
            else:
                yield (tier, state, subject), subset
        if pending:
            yield (tier, state, "Social Studies"), pending


def _collect_social(rows, pending):
    for row in rows:
        if copy := social_copy(row):
            pending.append(copy)
        yield row


def inventory(rows, receipts=None, *, include_codes=False):
    """Stream one state/discipline at a time. All inputs ordered by tier, state_code, subject."""
    receipts = reviews() if receipts is None else receipts
    observed, other = {}, []
    batches = receipts.get("state_batches", {})
    batch_rows = defaultdict(list)
    excluded_state_rows = 0

    def active_rows():
        for row in rows:
            if row.get("is_active", True) is not True:
                continue
            state = row.get("state_code")
            batch = batches.get(state) if isinstance(batches, dict) and state and row["tier"] == "state" else None
            if isinstance(batch, dict) and batch.get("framework_id") == row.get("framework_id"):
                batch_rows[state].append(row)
            yield row

    # A public fixture may include retired editions. The database query already
    # selects either active rows or an explicit candidate and omits this flag.
    for (tier, state, subject), subset in subject_groups(active_rows()):
        if tier not in {"state", "national"}:
            continue
        if tier == "national":
            state = None
        elif state not in STATE_NAMES:
            # None is reserved for national fallback. A state row with no
            # jurisdiction must never fill this grade in every jurisdiction.
            excluded_state_rows += sum(1 for _ in subset)
            continue
        by_grade = defaultdict(list)
        unassigned = Counter()
        for row in subset:
            row = public_grade(row)
            label = row.get("grade_level")
            grades = _catalog_grades(label) if subject in SUBJECTS else ()
            if not grades:
                unassigned[label or "unspecified"] += 1
            for grade in grades:
                if visible_at(row, grade):
                    by_grade[grade].append(row)
        if unassigned:
            other.append({"state": state, "subject": subject, "grade_labels": dict(unassigned)})
        for grade, group_rows in by_grade.items():
            identity = state, grade, subject
            if identity in observed:
                raise ValueError("Expected one ordered group per state and subject.")
            observed[identity] = _analyze(state, grade, subject, group_rows, receipts, include_codes=include_codes)

    # A changed row in another grade must block the whole candidate. Bind
    # the exact raw rows too, including any additions hidden by the cleaner.
    blocked = sorted(s for s, items in batch_rows.items()
                     if not matches_readback(s, batches[s], items))
    for (state, _, _), row in observed.items():
        if state in blocked and row["status"] == "spot_checked":
            row.update(status="unverified")
            for field in ("source_url", "edition", "reviewed_at"):
                row.pop(field, None)
    cells = []
    for state in sorted(STATE_NAMES):
        for grade in GRADES:
            for subject in SUBJECTS:
                row = observed.get((state, grade, subject), {})
                catalog = "state"
                if not row.get("count") and (row.get("other_subject_rows") or row.get("uncoded_markers")):
                    catalog = "unavailable"
                elif not row.get("count"):
                    row = observed.get((None, grade, subject), {}) or row
                    catalog = "national" if row.get("count") else "unavailable"
                cell = {"state": state, "grade": grade, "subject": subject, "catalog": catalog,
                        "status": "unavailable", "count": 0, **row, "key": f"{state}/{grade}/{subject}"}
                if (state, grade, subject) in REFERENCE and "publication" not in cell:
                    # A national fallback is useful but supplies no state codes.
                    cell["publication"] = comparison(state, grade, subject, ())
                cells.append(cell)
    return {"total": len(cells), "summary": dict(Counter(r["status"] for r in cells)),
            **({"blocked_batches": blocked} if blocked else {}),
            **({"excluded_state_rows": excluded_state_rows} if excluded_state_rows else {}),
            "cells": cells, "other_subjects_or_course_labels": other}


def publication_report(result):
    cells = [row for row in result["cells"] if "publication" in row]
    complete = [r for r in cells if r["status"] in ("verified", "spot_checked", "unverified")
                and not r["publication"]["missing"] and not r["publication"]["unexpected"]
                and r["count"] == r["publication"]["expected"]]
    return {"indexed_grade_subjects": len(cells), "unindexed_grade_subjects": result["total"] - len(cells),
            "indexed_wording_lists": sum(bool(r["publication"].get("wording_available")) for r in cells),
            "matching_code_lists": len(complete),
            "matching_wording_lists": sum(r["publication"].get("matching_wording") == r["count"] for r in complete),
            "spot_checked_catalogs": sum(r["status"] == "spot_checked" for r in cells),
            "verified_catalogs": sum(r["status"] == "verified" for r in cells),
            "cells": cells}


def source_gap_report(result, *, catalog_inspected):
    """List missing official references. A missing reference says nothing about local availability."""
    gaps = [row for row in result["cells"] if "publication" not in row]
    fields = ("state", "subject", "catalog", "status") if catalog_inspected else ("state", "subject")
    groups = defaultdict(list)
    for row in gaps:
        groups[tuple(row[field] for field in fields)].append(row["grade"])
    report = {"indexed_grade_subjects": result["total"] - len(gaps),
              "unindexed_grade_subjects": len(gaps), "catalog_inspected": catalog_inspected,
              "by_subject": dict(Counter(row["subject"] for row in gaps)),
              "gaps": [{**dict(zip(fields, key)), "grades": grades} for key, grades in sorted(groups.items())]}
    if catalog_inspected:
        report["by_catalog"] = dict(Counter(row["catalog"] for row in gaps))
    return report


def _published_codes(published, evidence, row):
    """Partition only identifiers printed by the agency. Never export a catalog key."""
    missing = set(evidence.get("missing", ()))
    disputed = set(row.get("conflicting_codes", ()))
    disputed.update(code_key(code) for code in evidence.get("source_disagreements", ()))
    disputed.update(code_key(code) for code in evidence.get("source_review", ()))
    changed = set(evidence.get("different_wording", ()))
    groups = {"disputed": [], "wording": [], "missing": [], "exact": []}
    for code in sorted(published):
        if code in missing:
            # A search alias does not prove the printed code is present.
            groups["missing"].append(code)
        elif code_key(code) in disputed:
            # A single displayed representative can match despite other contenders.
            groups["disputed"].append(code)
        elif code in changed:
            groups["wording"].append(code)
        else:
            groups["exact"].append(code)
    return groups


def review_html(result, mode):
    """Only agency metadata, agency identifiers and comparison results leave the audit."""
    if mode not in {"none", "fixture", "candidate", "database"}:
        raise ValueError("Unknown catalog type")
    cells, sources = [], {}
    for row in result["cells"]:
        key = row["state"], row["grade"], row["subject"]
        source = REFERENCE.get(key)
        evidence = row.get("publication", {})
        if source and source not in sources:
            pub = PUBLICATIONS[source]
            sources[source] = {"edition": pub.edition, "url": pub.info_url or pub.url}
        cell = {"state": key[0], "grade": key[1], "subject": key[2], "source": source,
                "expected": evidence.get("expected", 0), "status": "not_checked"}
        if source and evidence.get("source_review"):
            held = PUBLICATIONS[source].codes[key[1]].intersection(evidence["source_review"])
            if held:
                cell["source_review"] = sorted(held)
        if source and evidence.get("source_disagreements"):
            # Only approved publication identifiers may appear in this offline file.
            held = PUBLICATIONS[source].codes[key[1]].intersection(evidence["source_disagreements"])
            if held:
                cell["agency_disputes"] = sorted(held)
        if evidence.get("transition"):
            cell["transition"] = PUBLICATIONS[source].transition
            cell["guidance"] = PUBLICATIONS[source].guidance
        if mode != "none":
            cell.update(status=row["status"], count=row["count"], matched=evidence.get("matched", 0),
                        conflicts=len(row.get("conflicting_codes", ())), resolved=len(row.get("source_matches", ())),
                        wording=evidence.get("matching_wording", 0), missing=len(evidence.get("missing", ())),
                        unexpected=len(evidence.get("unexpected", ())), changed=len(evidence.get("different_wording", ())))
            for field in ("uncoded_markers", "other_subject_rows", "other_grade_rows", "other_course_rows",
                          "attached_parts", "outlined_objectives",
                          "alternate_ladders", "alternate_ladder_keys",
                          "wisconsin_math_placeholders", "wisconsin_math_parent_links",
                          "legacy_labels", "legacy_label_keys"):
                if row.get(field):
                    cell[field] = row[field]
            # A missing or national list has no local text to hash. The
            # comparison still knows that every state identifier is missing.
            if (source and evidence.get("id") == source
                    and ("different_wording" in evidence or len(evidence.get("missing", ())) == cell["expected"])
                    and row["status"] in {"verified", "spot_checked", "unverified", "ambiguous", "national_fallback", "unavailable"}):
                cell["codes"] = _published_codes(PUBLICATIONS[source].codes[key[1]], evidence, row)
        cells.append(cell)
    data = {"catalog": mode, "states": {**STATE_NAMES, "DC": "District of Columbia"},
            "grades": GRADES, "subjects": SUBJECTS, "cells": cells, "sources": sources}
    # A closing script tag is parsed even within a JSON string.
    payload = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    template = Path(__file__).with_name("standards_review.html").read_text(encoding="utf-8")
    return template.replace("__REPORT__", payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Audit K–12 public catalog availability. No database writes or model calls.")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--database", action="store_true", help="read the configured database in a read-only transaction")
    inputs.add_argument("--fixture", type=Path, help="public catalog JSON rows for local verification")
    parser.add_argument("--candidate", help="inspect only this inactive state framework UUID with --database")
    parser.add_argument("--reviews", type=Path, help="preview proposed edition receipts without installing them")
    views = parser.add_mutually_exclusive_group()
    views.add_argument("--publications", action="store_true",
                       help="show grade-level comparisons to pinned official publications only")
    views.add_argument("--source-gaps", action="store_true",
                       help="group grades missing an official reference, optionally comparing a supplied catalog")
    views.add_argument("--html", type=Path, help="create an offline review page, optionally comparing a supplied catalog")
    parser.add_argument("--summary", action="store_true", help="print summary totals only")
    parser.add_argument("--require-verified", action="store_true", help="require per-list verification for every core cell (stricter than activation)")
    args = parser.parse_args(argv)
    if args.candidate and not args.database:
        parser.error("--candidate requires --database")
    if args.html:
        if args.summary or args.reviews:
            parser.error("--html cannot be combined with --summary or --reviews")
        if args.html.suffix.lower() != ".html" or args.html.exists():
            parser.error("Choose a new .html path for the report.")
    catalog_inspected = args.database or args.fixture is not None
    if not catalog_inspected:
        if not (args.source_gaps or args.html) or args.reviews or args.require_verified:
            parser.error("Supply --database or --fixture for a catalog audit, or use --source-gaps or --html alone.")
        result = inventory((), receipts={})
    else:
        rows = catalog(args.candidate) if args.database else sorted(json.loads(args.fixture.read_text(encoding="utf-8")),
            key=lambda r: (r["tier"], r.get("state_code") or "", r.get("subject") or "", r["code"], r["standard_id"]))
        receipts = read_reviews(args.reviews) if args.reviews else None
        result = inventory(rows, receipts)
    if args.candidate and not any(r["count"] for r in result["cells"]):
        parser.error("No usable core standards found for that inactive framework.")
    failed = int(args.require_verified and result["summary"].get("verified", 0) != result["total"])
    if args.html:
        mode = "candidate" if args.candidate else "database" if args.database else "fixture" if args.fixture else "none"
        page = review_html(result, mode)
        with args.html.open("x", encoding="utf-8") as out:
            out.write(page)
        return failed
    if args.source_gaps:
        report = source_gap_report(result, catalog_inspected=catalog_inspected)
    else:
        report = publication_report(result) if args.publications else result
    if result.get("excluded_state_rows"):
        report["excluded_state_rows"] = result["excluded_state_rows"]
    if args.summary:
        report = {k: v for k, v in report.items() if k not in {"cells", "gaps", "other_subjects_or_course_labels"}}
    print(json.dumps(report, sort_keys=True))
    return failed


if __name__ == "__main__":
    sys.exit(main())
