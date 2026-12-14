"""Rehearse the one-time role split only on an empty, isolated CI stack."""
from contextlib import closing
import os
import secrets
import subprocess
import sys

import psycopg2

from scripts import alembic_stamp_baseline, provision_database_roles, run_migrations
from scripts import production_security_audit as audit
from src.lms_agents.tools import db


def _review_before(connect):
    """First prove an ownership anomaly trips the real report, then repair the fixture."""
    with closing(psycopg2.connect(**connect, dbname="lulia")) as owner:
        with owner, owner.cursor() as cur:
            cur.execute("""INSERT INTO teachers (email, name, stripe_subscription_id)
                           VALUES ('ci-review@lulia.example', 'CI review', 'sub_ci_review')""")
        bad = audit.collect("pre", connect)
        assert audit.failed(bad) and bad["billing"]["subscription_without_customer"] == 1
        with owner, owner.cursor() as cur:
            cur.execute("""UPDATE teachers SET stripe_customer_id='cus_ci_review'
                           WHERE email='ci-review@lulia.example'""")
            cur.execute("""INSERT INTO classes (teacher_id,name,subject,grade_level,school_year)
                           SELECT teacher_id,'Math','Math','5','2026-27' FROM teachers
                           WHERE email IN ('ci-review@lulia.example','ci-seed@lulia.example')""")
            cur.execute("""INSERT INTO invoices (invoice_id,teacher_id,status)
                           SELECT 'in_ci_' || teacher_id::text,teacher_id,'paid' FROM teachers
                           WHERE email IN ('ci-review@lulia.example','ci-seed@lulia.example')""")
    clean = audit.collect("pre", connect)
    assert not audit.failed(clean) and len(clean["billing"]) == 14 and clean["teacher_count"] >= 2
    return clean["teacher_count"]


def _review_after(connect, passwords, expected):
    migrate = dict(connect, user="lulia_migrate", password=passwords["lulia_migrate"])
    report = audit.collect("post", migrate, passwords["lulia_runtime"])
    assert not audit.failed(report) and len(report["billing"]) == 14
    assert report["principals_checked"] == report["teacher_count"] == expected
    assert report["visibility_failures"] == 0
    runtime = dict(connect, user="lulia_runtime", password=passwords["lulia_runtime"])
    with closing(psycopg2.connect(**runtime, dbname="lulia")) as conn:
        conn.autocommit = True
        try:
            audit.billing_review(conn)
        except psycopg2.errors.RaiseException as exc:
            if "filtered visibility" not in str(exc):
                raise
        else:
            raise AssertionError("Restricted role produced a global billing report")
    print("Pre/post billing checks, restricted visibility and filtered audit rejection passed")


def run():
    if (os.getenv("ENVIRONMENT"), os.getenv("LULIA_CLEAN_DB"), os.getenv("DB_HOST"),
            os.getenv("LULIA_ROLE_REHEARSAL")) != ("test", "1", "db", "empty-disposable-compose"):
        raise RuntimeError("This rehearsal requires a separate clean CI database")
    connect = db._db_kwargs()
    connect.pop("dbname")
    with closing(psycopg2.connect(**connect, dbname="lulia")) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT count(*)=1 AND bool_and(email='ci-seed@lulia.example') FROM teachers")
        assert cur.fetchone()[0], "Refusing to operate on a populated database"
        cur.execute("ALTER ROLE lulia_runtime RENAME TO ci_unused_role")
    assert not run_migrations.run_pending()["failed"]
    alembic_stamp_baseline.stamp_baseline_if_needed()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0074_grade_spreads"], check=True)
    db.close_pool()
    teachers = _review_before(connect)
    passwords = {role: secrets.token_hex(24) for role in provision_database_roles.ROLES}
    provision_database_roles.provision(connect, passwords)
    provision_database_roles.provision(connect, passwords, apply=True)
    os.environ.update(DB_USER="lulia_migrate", DB_PASSWORD=passwords["lulia_migrate"])
    subprocess.run([sys.executable, "-m", "scripts.run_release_migrations"], check=True)
    _review_after(connect, passwords, teachers)
    os.environ.update(DB_USER="lulia_runtime", DB_PASSWORD=passwords["lulia_runtime"], DB_TENANT_POLICIES="1")
    db.check_database()
    for role, secret in passwords.items():
        params = dict(connect, user=role, password=secret)
        allowed, denied = ("inngest", "lulia") if role == "lulia_jobs" else ("lulia", "inngest")
        with closing(psycopg2.connect(**params, dbname=allowed)) as conn, conn.cursor() as cur:
            if role == "lulia_jobs":
                cur.execute("CREATE TABLE public.ci_rehearsal(id int)")
            elif role == "lulia_runtime":
                cur.execute("SELECT count(*) FROM teachers")
                assert cur.fetchone() == (0,)
        try:
            psycopg2.connect(**params, dbname=denied).close()
        except psycopg2.OperationalError as exc:
            if "permission denied for database" not in str(exc):
                raise
        else:
            raise AssertionError("Unexpected cross-database access")
    print("Migration, restricted runtime and job role checks passed")


if __name__ == "__main__":
    run()
