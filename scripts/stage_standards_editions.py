"""Prepare one jurisdiction's indexed publications for review. No activation or model calls."""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from psycopg2.extras import execute_values

from scripts.audit_standards import GRADES, catalog_rows, inventory
from scripts.check_standards_sources import checked_statements
from scripts.import_standards import upsert_framework
from scripts.preview_standards_editions import catalog_rows as publication_rows, preview
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


@dataclass
class Batch:
    state: str
    publications: list[dict]
    rows: list[dict]

    @property
    def expected(self):
        return {(p["subject"], grade): (p["id"], count)
                for p in self.publications for grade, count in p["grades"].items()}

    @property
    def title(self):
        # A reader can add courses or fix wrapped text without the agency changing
        # the PDF. Distinguish those revisions while ignoring file and row order.
        sources = sorted((p["id"], p["sha256"], p.get("companion_sha256", ""), p["edition"],
                          sorted(p["grades"].items())) for p in self.publications)
        records = sorted((r["subject"], r["grade_level"], r["code"], r["description"]) for r in self.rows)
        key = hashlib.sha256(json.dumps([sources, records]).encode()).hexdigest()[:16]
        return f"{self.state} published standards ({key})"


def prepare(directory, state):
    """Require every current reference for this state before opening the database."""
    names = sorted({name for (sc, _, _), name in REFERENCE.items() if sc == state})
    if not names:
        raise ValueError(f"{state} has no indexed publications.")
    publications, rows = [], []
    for name in names:
        pub = PUBLICATIONS[name]
        statements = checked_statements(name, directory / f"{name}.{pub.suffix}")
        items = list(publication_rows(name, statements))
        publications.append(preview(name, items))
        rows.extend(items)
    return Batch(state, publications, rows)


def check_readback(conn, batch, candidate):
    """Re-run the normal public catalog audit in this transaction before allowing a commit."""
    rows = list(catalog_rows(conn, candidate))
    report = inventory(rows, receipts={})
    observed = {}
    for cell in report["cells"]:
        if not cell.get("raw"):
            continue
        pub = cell.get("publication") or {}
        if (cell["state"] != batch.state or cell["frameworks"] != [candidate]
                or cell["status"] != "unverified" or cell.get("source_matches")
                or cell["raw"] != cell["count"] or cell["missing_embeddings"] != cell["count"]
                or pub.get("matching_wording") != cell["count"]):
            raise ValueError(f"{cell['key']}: candidate readback differs from publication.")
        observed[cell["subject"], cell["grade"]] = (pub["id"], cell["count"])
    if (not observed or observed != batch.expected or len(rows) != len(batch.rows)
            or report["other_subjects_or_course_labels"] or report.get("excluded_state_rows")):
        raise ValueError("Incomplete candidate readback. Check grade and subject coverage.")


def insert_candidate(conn, batch):
    """Insert a new inactive public edition. Caller owns the transaction."""
    grades = [grade for grade in GRADES if any(grade in p["grades"] for p in batch.publications)]
    subjects = sorted({p["subject"] for p in batch.publications})
    with conn.cursor() as cur:
        cur.execute("SET LOCAL lock_timeout = '5s'")
        candidate = upsert_framework(cur, batch.title, "state", batch.state, "State education agency",
                                     subjects, ", ".join(grades), 2)
        execute_values(cur, """INSERT INTO standards
            (standard_id, framework_id, code, description, grade_level, subject) VALUES %s""", [
                (str(uuid4()), candidate, r["code"], r["description"], r["grade_level"], r["subject"])
                for r in batch.rows
            ], page_size=500)
    check_readback(conn, batch, candidate)
    return candidate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing local agency files named by ID")
    parser.add_argument("--state", required=True, choices=sorted({sc for sc, _, _ in REFERENCE}))
    parser.add_argument("--stage-inactive", action="store_true",
                        help="insert an inactive public candidate in the configured staging database")
    args = parser.parse_args(argv)
    try:
        batch = prepare(args.directory, args.state)
        result = {"state": batch.state, "title": batch.title, "status": "preview",
                  "grade_lists": len(batch.expected), "records": len(batch.rows), "publications": batch.publications}
        if args.stage_inactive:
            with closing(get_connection()) as conn:
                try:
                    candidate = insert_candidate(conn, batch)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
            result.update(status="inactive", candidate=candidate)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
