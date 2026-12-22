"""Activate reviewed state lists. Read-only unless --apply is passed."""
from __future__ import annotations

import argparse
from contextlib import closing
from uuid import UUID

from scripts.audit_standards import catalog_rows, inventory
from src.lms_agents.tools.standards_match import STATE_NAMES
from src.lms_agents.tools.standards_recovery import public_grade, social_copy
from src.lms_agents.tools.standards_switch import grade_mask


def check_candidate(report, state, candidate):
    if state not in STATE_NAMES:
        raise ValueError("Unknown jurisdiction.")
    if report.get("excluded_state_rows"):
        raise ValueError("Expected one public jurisdiction.")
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


def _switch_plan(conn, state, candidate, original, *, keep_unreviewed):
    """Calculate visibility from exact DB rows, including banded and recovered imports."""
    from src.lms_agents.tools.standards_coverage import reviews
    from src.lms_agents.tools.standards_batches import matches_readback

    candidate_rows = list(catalog_rows(conn, candidate))
    receipts = reviews()
    batch = receipts.get("state_batches", {}).get(state)
    if batch is not None and not matches_readback(state, batch, candidate_rows):
        raise ValueError(f"{state} batch spot check failed or the staged rows changed.")
    if any(not r["embedded"] or r["catalog_grades"] is not None for r in candidate_rows):
        raise ValueError("Require complete embeddings and an unused candidate.")
    report = inventory(candidate_rows, receipts=receipts)
    if keep_unreviewed:
        # This is an explicit, partial switch only. Never mistake a failed
        # state sample for a request to install a smaller set of lists.
        if not batch:
            raise ValueError("A partial switch requires a passing state batch.")
        report["cells"] = [r for r in report["cells"] if r["status"] in {"verified", "spot_checked"}]
    count = check_candidate(report, state, candidate)
    released = {}
    for cell in report["cells"]:
        if cell.get("raw"):
            subject = cell["subject"]
            released[subject] = released.get(subject, 0) | grade_mask(cell["grade"])

    updates = []
    for row in candidate_rows:
        grades = grade_mask(row["grade_level"])
        if not grades:
            raise ValueError("Unexpected candidate grade.")
        keep = grades & released.get(row["subject"], 0)
        if keep != grades:
            updates.append((row["standard_id"], keep))
    for row in catalog_rows(conn, None, current=original):
        if row["catalog_grades"] is not None or row["state_code"] != state or row["tier"] != "state":
            raise ValueError("Expected an unchanged imported public framework.")
        # An old label may actually be a Social Studies objective stored under
        # Science. Its eligibility follows the recovered list, never the label.
        effective = public_grade(social_copy(row) or row)
        grades = grade_mask(effective["grade_level"])
        keep = grades & ~released.get(effective["subject"], 0)
        if keep != grades:
            updates.append((row["standard_id"], keep))
    return count, updates


def _apply_switch(cur, state, candidate, original, updates):
    from psycopg2.extras import execute_values

    cur.execute("""UPDATE standards_frameworks SET is_active=FALSE, superseded_by=%s::uuid
                    WHERE framework_id=%s::uuid AND state_code=%s AND is_active
                      AND uploaded_by IS NULL AND tier='state' AND superseded_by IS NULL""",
                (candidate, original, state))
    if cur.rowcount != 1:
        raise ValueError("The active public import changed during review.")
    # Leave both trees available by identity. Hide superseded placements only
    # from new work. Never modify course selections, assignments or taught marks.
    for start in range(0, len(updates), 1000):
        chunk = updates[start:start + 1000]
        execute_values(cur, """UPDATE standards s SET catalog_grades = v.grades
                            FROM (VALUES %s) AS v(id, grades)
                            WHERE s.standard_id = v.id::uuid AND s.catalog_grades IS NULL""",
                       chunk, page_size=len(chunk))
        if cur.rowcount != len(chunk):
            raise ValueError("Catalog rows changed during the switch.")


def review(conn, candidate, *, apply=False, replace=None, keep_unreviewed=False):
    if keep_unreviewed and not replace:
        raise ValueError("A partial switch requires an explicit current framework.")

    with conn.cursor() as cur:
        if apply:
            # Prevent another activation or an import from changing the exact rows checked below.
            cur.execute("SET LOCAL lock_timeout = '5s'")
            cur.execute("LOCK TABLE standards_frameworks IN SHARE ROW EXCLUSIVE MODE")
            cur.execute("LOCK TABLE standards IN SHARE ROW EXCLUSIVE MODE")
        else:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cur.execute("""SELECT state_code FROM standards_frameworks
                        WHERE framework_id=%s::uuid AND tier='state' AND NOT is_active
                          AND superseded_by IS NULL AND uploaded_by IS NULL""",
                    (candidate,))
        target = cur.fetchone()
        if not target:
            raise ValueError("Expected an inactive public state edition.")
        state = target[0]
        cur.execute("""SELECT framework_id::text, superseded_by, uploaded_by, name FROM standards_frameworks
                        WHERE tier='state' AND state_code=%s AND is_active""", (state,))
        if replace:
            active = cur.fetchall()
            if (len(active) != 1 or active[0][:3] != (replace, None, None)
                    or active[0][3].startswith(f"{state} published standards (")):
                raise ValueError("Expected the state's single active public import with the specified ID.")
            count, updates = _switch_plan(conn, state, candidate, replace, keep_unreviewed=keep_unreviewed)
            if apply:
                _apply_switch(cur, state, candidate, replace, updates)
        else:
            if cur.fetchone():
                raise ValueError("An active edition already exists. Use --replace with its exact framework ID.")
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
    parser.add_argument("--replace", type=UUID, help="current imported public framework ID (including Ohio)")
    parser.add_argument("--keep-unreviewed", action="store_true",
                        help="on a passing state batch keep imported copies for unapproved lists")
    parser.add_argument("--apply", action="store_true", help="apply this activation in one transaction")
    args = parser.parse_args(argv)
    with closing(get_connection()) as conn:
        try:
            state, cells = review(conn, str(args.candidate), apply=args.apply,
                                  replace=str(args.replace) if args.replace else None,
                                  keep_unreviewed=args.keep_unreviewed)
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
