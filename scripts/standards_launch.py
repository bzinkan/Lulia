"""Generate the nationwide launch scoreboard and a lossless grade/code comparison.

Run against the exact same ordered audit export as capture_standards_baseline.
No database writes, remote calls or teacher content. The report is not approval.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from scripts import audit_standards as audit
from scripts.capture_standards_baseline import public_rows
from src.lms_agents.tools.standards_match import STATE_NAMES, code_key
from src.lms_agents.tools.standards_sources import REFERENCE

EXCEPTIONS = Path(__file__).resolve().parents[1] / "src/lms_agents/config/standards_exceptions"
FIELDS = ("verified", "spot_checked", "unchecked", "national_fallback", "nothing",
          "usable_state_codes", "usable_national_codes", "held_conflicts", "held_source",
          "thin_state_lists", "fully_held_lists", "indexed", "no_grade_list", "unresolved",
          "codes_dropped", "codes_added")
BUCKETS = FIELDS[:5]


def exceptions(directory=EXCEPTIONS):
    """A download error is never a curriculum exception. Only explicit agency decisions belong here."""
    result = {}
    for file in sorted(directory.glob("*.json")):
        for row in json.loads(file.read_text("utf8")):
            state, subject, grades = row["state"], row["subject"], row["grades"]
            reason, link = row["reason"].strip(), urlsplit(row["agency_url"])
            if (state not in STATE_NAMES or state != file.stem or subject not in audit.SUBJECTS
                    or not isinstance(grades, list) or not grades or not reason
                    or link.scheme != "https" or not link.hostname or link.username or link.password):
                raise ValueError(f"Invalid agency explanation in {file.name}")
            for grade in grades:
                key = state, grade, subject
                if grade not in audit.GRADES or key in REFERENCE or key in result:
                    raise ValueError(f"Duplicate, indexed or invalid exception {key}")
                result[key] = row
    return result


def source_rows(notes):
    for state in sorted(STATE_NAMES):
        for grade in audit.GRADES:
            for subject in audit.SUBJECTS:
                key = state, grade, subject
                name = REFERENCE.get(key)
                note = notes.get(key, {})
                status = "indexed" if name else "no_grade_list" if note else "unresolved"
                yield {"state": state, "grade": grade, "subject": subject, "source": status,
                       "document": name or "", "agency_url": audit.PUBLICATIONS[name].url if name else note.get("agency_url", ""),
                       "reason": note.get("reason", "")}


def evaluate(row, previous, thin_limit):
    """Count literal codes on the shelf separately from codes available for planning."""
    shown = set(row.get("reader_codes", ()))
    conflicts = set(row.get("conflicting_codes", ()))
    blocks = set(row.get("disputed_keys", ())) | conflicts
    held = {code for code in shown if code_key(code) in blocks}
    disputed = {code for code in held if code_key(code) in conflicts}
    usable = shown - held
    state_copy = row["catalog"] == "state"
    if not shown:
        bucket = "nothing"
    elif row["catalog"] == "national":
        bucket = "national_fallback"
    elif state_copy:
        bucket = row["status"] if row["status"] in ("verified", "spot_checked") else "unchecked"
    else:
        raise ValueError("Unexpected public tier")
    before = set(previous["codes"])
    thin = bool(state_copy and shown and len(usable) < thin_limit)
    values = {"bucket": bucket, "usable_state_codes": len(usable) if state_copy else 0,
              "usable_national_codes": len(usable) if not state_copy else 0,
              "held_conflicts": len(disputed), "held_source": len(held - disputed),
              "thin_state_lists": int(thin), "fully_held_lists": int(bool(shown) and not usable),
              "codes_dropped": len(before - usable), "codes_added": len(usable - before)}
    differences = []
    equivalent = {code_key(c) for c in usable}
    for code in sorted(before - usable):
        why = ("conflict" if code in disputed else "source hold" if code in held
               else "catalog changed" if previous["catalog"] != row["catalog"] else "alternate spelling" if code_key(code) in equivalent else "reader change")
        differences.append({"code": code, "direction": "dropped", "reason": why,
                            "still_shown": code in shown})
    for code in sorted(usable - before):
        differences.append({"code": code, "direction": "added", "reason": "catalog changed"
                            if previous["catalog"] != row["catalog"] else "reader change", "still_shown": True})
    return values, differences


def compare(result, before, sources, thin_limit=5):
    cells = {r["key"]: r for r in result["cells"]}
    expected = {f"{s}/{g}/{t}" for s in STATE_NAMES for g in audit.GRADES for t in audit.SUBJECTS}
    if (set(cells) != expected or set(before) != expected or len(result["cells"]) != len(expected)
            or thin_limit < 1 or result.get("excluded_state_rows")):
        raise ValueError("Require a complete, unambiguous 51-jurisdiction inventory and baseline")
    totals, detail, changes = [], [], []
    by_state = {state: Counter() for state in STATE_NAMES}
    for source in sources:
        state, grade, subject = source["state"], source["grade"], source["subject"]
        key = f"{state}/{grade}/{subject}"
        row, prior = cells[key], before[key]
        if row.get("count") and not row.get("reader_codes"):
            raise ValueError(f"Missing code inventory for {key}")
        values, differences = evaluate(row, prior, thin_limit)
        summary = by_state[state]
        summary[values["bucket"]] += 1
        summary[source["source"]] += 1
        summary.update({k: v for k, v in values.items() if k != "bucket"})
        detail.append({**source, "status": row["status"], "before": prior["catalog"], "after": row["catalog"],
                       "before_codes": len(prior["codes"]), "shown": len(row.get("reader_codes", ())), **values})
        for change in differences:
            changes.append({"state": state, "grade": grade, "subject": subject, **change,
                            "before": prior["catalog"], "after": row["catalog"]})
    for state, summary in sorted(by_state.items()):
        if sum(summary[c] for c in BUCKETS) != 52:
            raise ValueError(f"Incomplete coverage for {state}")
        totals.append({"state": state, "name": STATE_NAMES[state], **{f: summary[f] for f in FIELDS}})
    return totals, detail, changes


def write_csv(path, rows, fields=None):
    def safe(value):
        return "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fields or list(rows[0]))
        writer.writeheader()
        writer.writerows({key: safe(x) for key, x in row.items()} for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--catalog", type=Path, help="Public, ordered audit export in gzip JSON lines")
    parser.add_argument("--before", type=Path, help="Code lists captured with the pre-launch reader")
    parser.add_argument("--thin-below", type=int, default=5, help="Flag short state lists. Does not change eligibility.")
    args = parser.parse_args()
    if bool(args.catalog) != bool(args.before) or args.thin_below < 1:
        parser.error("Supply both --catalog and --before, or neither. The thin threshold must be positive.")
    directory = args.destination
    directory.mkdir(exist_ok=True, parents=True)
    sources = list(source_rows(exceptions()))
    counts = Counter(x["source"] for x in sources)
    print("Publication coverage", dict(counts))
    if args.catalog:
        before = json.loads(args.before.read_text("utf8"))
        digest = hashlib.sha256()
        result = audit.inventory(public_rows(args.catalog, digest), include_codes=True)
        if before.get("reader") != "c90bbfeb" or digest.hexdigest() != before.get("rows"):
            parser.error("Both readers must use the same public rows and expected baseline")
        totals, detail, changes = compare(result, before["cells"], sources, args.thin_below)
        write_csv(directory / "scoreboard.csv", totals)
        write_csv(directory / "grade-lists.csv", detail)
        write_csv(directory / "code-changes.csv", changes,
                  ["state", "grade", "subject", "code", "direction", "reason", "still_shown", "before", "after"])
        summary = {k: sum(v[k] for v in totals) for k in FIELDS}
        summary.update(rows_sha256=digest.hexdigest(), baseline=before["reader"], thin_below=args.thin_below,
                       blocked_batches=result.get("blocked_batches", []))
        (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
        print(summary)
    write_csv(directory / "collection.csv", sources)


if __name__ == "__main__":
    main()
