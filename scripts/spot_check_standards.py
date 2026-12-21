"""Print a pending state spot-check record. Read only. Never approve or import a list."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from uuid import UUID

from scripts.audit_standards import catalog_rows, inventory
from scripts.stage_standards_editions import prepare
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_batches import review_template
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


def pending_record(batch, candidate, rows):
    """Require the same records as a fresh parse of all pinned publications for this state."""
    rows = list(rows)
    title = batch.title

    def values(items):
        return Counter((r["subject"], r["grade_level"], r["code"], r["description"]) for r in items)

    if (not rows or values(rows) != values(batch.rows)
            or len({str(UUID(r["standard_id"])) for r in rows}) != len(rows)
            or any(r.get("tier") != "state" or r.get("state_code") != batch.state
                   or r.get("framework_name") != title or r.get("framework_id") != candidate
                   or r.get("uploaded_by") is not None or r.get("domain") is not None
                   or r.get("parent_id") is not None or r.get("is_active") for r in rows)):
        raise ValueError("Expected the original inactive framework and all rows staged from these agency files.")
    # Include the official URL and edition in each digest without assigning a reviewer.
    sources = {f"{batch.state}/{g}/{t}": {"source_url": PUBLICATIONS[name].url,
                                        "edition": PUBLICATIONS[name].edition}
               for (t, g), (name, _) in batch.expected.items()}
    report = inventory(sorted(rows, key=lambda x: x["subject"]), receipts=sources)
    lists = {}
    for cell in report["cells"]:
        if not cell.get("raw"):
            continue
        source = cell.get("publication") or {}
        if (cell["key"] not in sources or cell["status"] != "unverified" or cell.get("source_matches")
                or cell["raw"] != cell["count"] or cell.get("conflicting_codes")
                or cell["count"] != source.get("expected") or cell["count"] != source.get("matching_wording")
                or source.get("unexpected") or source.get("missing") or source.get("different_wording")):
            raise ValueError(f"{cell['key']}: candidate differs from the pinned publication.")
        lists[cell["key"]] = cell["digest"]
    if report["other_subjects_or_course_labels"] or report.get("excluded_state_rows"):
        raise ValueError("Unsupported course, subject or jurisdiction.")
    return review_template(batch.state, title, candidate, rows, lists)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="the original, pinned local agency files")
    parser.add_argument("--state", required=True, choices=sorted({sc for sc, _, _ in REFERENCE}))
    parser.add_argument("--candidate", required=True, type=UUID, help="the staged inactive public framework UUID")
    args = parser.parse_args(argv)
    try:
        batch = prepare(args.directory, args.state)
        candidate = str(args.candidate)
        with closing(get_connection()) as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            record = pending_record(batch, candidate, catalog_rows(conn, candidate))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({"state_batches": {args.state: record}}, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
