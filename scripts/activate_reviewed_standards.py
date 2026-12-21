"""Add a first reviewed state edition. No replacements. Read-only unless --apply is passed."""
from __future__ import annotations

import argparse
from contextlib import closing
from uuid import UUID

from scripts.audit_standards import catalog_rows, inventory
from src.lms_agents.tools.standards_match import STATE_NAMES


def check_candidate(report, state, candidate):
    if state not in STATE_NAMES:
        raise ValueError("Unknown jurisdiction.")
    if report["other_subjects_or_course_labels"]:
        raise ValueError("Separate course and elective rows for their own review before activating this core edition.")
    if state in report.get("blocked_batches", ()):
        raise ValueError(f"{state} batch spot check failed or the staged rows changed.")
    loaded = [row for row in report["cells"] if row.get("raw")]
    if not loaded:
        raise ValueError("No loaded core standards.")
    for row in loaded:
        if (row["state"] != state or row["status"] not in {"verified", "spot_checked"}
                or row.get("frameworks") != [candidate] or row["missing_embeddings"]):
            raise ValueError(f"{row['key']} needs a verified or spot-checked, unambiguous edition with complete embeddings.")
    return len(loaded)


def review(conn, candidate, *, apply=False):
    with conn.cursor() as cur:
        if apply:
            # Prevent another activation or an import from changing the exact rows checked below.
            cur.execute("SET LOCAL lock_timeout = '5s'")
            cur.execute("LOCK TABLE standards_frameworks IN SHARE ROW EXCLUSIVE MODE")
            cur.execute("LOCK TABLE standards IN SHARE MODE")
        else:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cur.execute("""SELECT state_code FROM standards_frameworks
                        WHERE framework_id=%s::uuid AND tier='state' AND NOT is_active AND uploaded_by IS NULL""",
                    (candidate,))
        target = cur.fetchone()
        if not target:
            raise ValueError("Expected an inactive public state edition.")
        state = target[0]
        cur.execute("""SELECT 1 FROM standards_frameworks WHERE tier='state' AND state_code=%s AND is_active LIMIT 1""",
                    (state,))
        if cur.fetchone():
            raise ValueError("An active edition already exists. Preserve current selections and review a migration.")
        count = check_candidate(inventory(catalog_rows(conn, candidate)), state, candidate)
        if apply:
            cur.execute("""UPDATE standards_frameworks SET is_active=TRUE
                            WHERE framework_id=%s::uuid AND tier='state' AND NOT is_active AND state_code=%s""",
                        (candidate, state))
            if cur.rowcount != 1:
                raise ValueError("The candidate changed during review.")
        return state, count


def main(argv=None):
    from src.lms_agents.tools.db import get_connection

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=UUID, required=True)
    parser.add_argument("--apply", action="store_true", help="activate the reviewed first edition in one transaction")
    args = parser.parse_args(argv)
    with closing(get_connection()) as conn:
        try:
            state, cells = review(conn, str(args.candidate), apply=args.apply)
            if args.apply:
                conn.commit()
            else:
                conn.rollback()
        except Exception:
            conn.rollback()
            raise
    print("Activated" if args.apply else "Ready for activation", state, args.candidate, cells, "reviewed cells")


if __name__ == "__main__":
    main()
