"""Read-only cutover review. Log aggregate counts only, never account data."""
from contextlib import closing
import json
import os
from pathlib import Path

import psycopg2
from psycopg2 import sql

from src.lms_agents.tools.db import verify_runtime_role


BILLING_CHECKS = {
    "duplicate_customer_ids", "duplicate_subscription_ids", "subscription_without_customer",
    "subscription_history_owner_mismatch", "subscription_history_multiple_owners", "invoices_missing_owner",
    "ledger_missing_owner", "negative_wallet_balance", "ledger_invalid_amount_or_balance",
    "duplicate_stripe_payment_intents", "assignment_debit_owner_mismatch", "duplicate_assignment_debits",
    "duplicate_refunds", "refund_unmatched_or_wrong_owner_or_amount",
}


def billing_review(conn):
    # Preserve the reviewed explicit transaction and visibility checks. Stop
    # before its final ROLLBACK so libpq returns the result set.
    statement, end, tail = Path(__file__).with_name("review_billing_isolation.sql").read_text(
        encoding="utf-8").rpartition("ROLLBACK;")
    if not end or tail.strip() or "REPEATABLE READ READ ONLY" not in statement:
        raise ValueError("Unexpected audit format")
    with conn.cursor() as cur:
        try:
            cur.execute(statement)
            rows = cur.fetchall()
            results = dict(rows)
            if (len(rows) != len(BILLING_CHECKS) or results.keys() != BILLING_CHECKS
                    or not all(type(v) is int and v >= 0 for v in results.values())):
                raise ValueError("Incomplete billing checks")
            return results
        finally:
            cur.execute("ROLLBACK")


def ownership_inventory(cur):
    # Refuse to accept a filtered owner inventory or unexpected schema.
    cur.execute("SET LOCAL row_security=off")
    cur.execute("SELECT teacher_id::text FROM teachers ORDER BY teacher_id")
    teachers = [row[0] for row in cur]
    cur.execute("""SELECT count(*) FROM teachers WHERE stripe_customer_id IS NOT NULL
                   OR stripe_subscription_id IS NOT NULL""")
    mapped = cur.fetchone()[0]
    cur.execute("""SELECT count(*) FROM assignments a LEFT JOIN classes c ON a.class_id=c.class_id
                   WHERE a.class_id IS NOT NULL AND a.teacher_id IS DISTINCT FROM c.teacher_id""")
    mixed = cur.fetchone()[0]
    cur.execute("""SELECT count(*) FROM knowledge_sources s LEFT JOIN classes c ON s.class_id=c.class_id
                   WHERE s.class_id IS NOT NULL AND s.teacher_id IS DISTINCT FROM c.teacher_id""")
    sources = cur.fetchone()[0]
    cur.execute("""SELECT count(*) FROM (SELECT file_paths->>'original_file' FROM assignments
                   WHERE file_paths->>'original_file' IS NOT NULL AND source_assignment_id IS NULL
                   GROUP BY 1 HAVING count(DISTINCT teacher_id)>1) AS mixed""")
    shared = cur.fetchone()[0]
    cur.execute("""SELECT count(*) FROM assignments WHERE status='generating'""")
    pending = cur.fetchone()[0]
    return teachers, {"teacher_count": len(teachers), "provider_mappings": mapped,
                      "mixed_assignment_classes": mixed, "mixed_source_classes": sources,
                      "ambiguous_uploads": shared, "in_progress_materials": pending}


def check_visibility(cur, teachers):
    """For each principal, test actual PostgreSQL visibility without fetching private fields."""
    verify_runtime_role(cur)
    cur.execute("""SELECT c.relname, row_security_active(c.oid)
                   FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
                   WHERE c.relnamespace='public'::regnamespace AND c.relkind IN ('r','p')
                     AND a.attname='teacher_id' AND NOT a.attisdropped
                     AND has_table_privilege(c.oid, 'SELECT') ORDER BY 1""")
    policies = cur.fetchall()
    if any(not active for _, active in policies):
        raise RuntimeError("Runtime can read a teacher table without row security")
    tables = [name for name, _ in policies]
    if not {"teachers", "classes", "assignments", "credit_transactions_v2", "invoices",
            "subscription_history", "google_integration_connections", "videos", "knowledge_sources"}.issubset(tables):
        raise RuntimeError("Required ownership policy missing")
    checks = [sql.SQL("SELECT 1 FROM {} WHERE teacher_id IS NOT NULL AND "
                      "teacher_id IS DISTINCT FROM security.teacher()").format(sql.Identifier("public", name))
              for name in tables if name not in {"videos", "knowledge_sources"}]
    checks.extend([sql.SQL("""SELECT 1 FROM videos WHERE scope IS DISTINCT FROM 'public'
                            AND teacher_id IS DISTINCT FROM security.teacher()"""),
                   sql.SQL("""SELECT 1 FROM knowledge_sources
                            WHERE teacher_id IS DISTINCT FROM security.teacher()
                            AND NOT (teacher_id='00000000-0000-0000-0000-000000000000'
                            AND class_id IS NULL AND upload_lane IN
                            ('openstax','oer_textbook','libretexts','loc','teacher_reference'))"""),
                   sql.SQL("""SELECT 1 FROM students s LEFT JOIN classes c ON s.class_id=c.class_id
                              WHERE c.teacher_id IS DISTINCT FROM security.teacher()""")])
    probe = sql.SQL("SELECT EXISTS ({})").format(sql.SQL(" UNION ALL ").join(checks))
    failed = 0
    for teacher in [None, *teachers]:
        cur.execute("SELECT set_config('lulia.actor',%s,true),set_config('lulia.teacher_id',%s,true)",
                    ("teacher" if teacher else "", teacher or ""))
        cur.execute("SELECT count(*) FROM teachers WHERE teacher_id=security.teacher()")
        own = cur.fetchone()[0]
        cur.execute(probe)
        foreign = cur.fetchone()[0]
        failed += int(foreign or own != int(teacher is not None))
    return {"principals_checked": len(teachers), "tables_checked": len(checks),
            "visibility_failures": failed}


def collect(phase, connect, runtime_password=None):
    """Run the same read-only gates in the role rehearsal and operator tasks."""
    if phase not in {"pre", "post"}:
        raise ValueError("Choose the pre- or post-cutover audit")
    if phase == "post" and (connect["user"] != "lulia_migrate" or not runtime_password):
        raise ValueError("The post-cutover audit requires the migration and runtime roles")
    if phase == "pre" and connect["user"] in {"lulia_runtime", "lulia_migrate", "lulia_jobs"}:
        raise ValueError("The pre-cutover audit requires the original owner")
    options = dict(connect, dbname="lulia", connect_timeout=8,
                   options="-c default_transaction_read_only=on -c statement_timeout=60000")
    with closing(psycopg2.connect(**options)) as owner:
        owner.autocommit = True
        result = {"billing": billing_review(owner)}
        owner.autocommit = False
        owner.set_session(readonly=True, isolation_level="REPEATABLE READ")
        with owner.cursor() as cur:
            cur.execute("SELECT current_user, to_regnamespace('security') IS NOT NULL")
            if cur.fetchone() != (connect["user"], phase == "post"):
                raise RuntimeError("Audit phase does not match the database")
            teachers, inventory = ownership_inventory(cur)
            result.update(inventory)
        owner.rollback()
        if phase == "post":
            options.update(user="lulia_runtime", password=runtime_password)
            with closing(psycopg2.connect(**options)) as runtime, runtime.cursor() as cur:
                runtime.set_session(readonly=True, isolation_level="REPEATABLE READ")
                result.update(check_visibility(cur, teachers))
                runtime.rollback()
    return result


def failed(result):
    return int(any(result["billing"].values()) or any(result.get(k, 0) for k in
               ("mixed_assignment_classes", "mixed_source_classes", "ambiguous_uploads", "visibility_failures")))


def run():
    connect = dict(user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                   host=os.environ["DB_HOST"], port=int(os.environ.get("DB_PORT", 5432)), sslmode="require")
    phase = os.environ["ISOLATION_PHASE"]
    result = collect(phase, connect, os.getenv("RUNTIME_DB_PASSWORD"))
    print("ISOLATION_COUNTS " + json.dumps(result, sort_keys=True))
    return failed(result)


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except Exception as exc:
        raise SystemExit("Incomplete review. No assurance. " + type(exc).__name__) from None
