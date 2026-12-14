"""Rehearse the one-time role split only on an empty, isolated CI stack."""
from contextlib import closing
import os
import secrets
import subprocess
import sys

import psycopg2

from scripts import alembic_stamp_baseline, provision_database_roles, run_migrations
from src.lms_agents.tools import db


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
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0075_billing_isolation"], check=True)
    db.close_pool()
    passwords = {role: secrets.token_hex(24) for role in provision_database_roles.ROLES}
    provision_database_roles.provision(connect, passwords)
    provision_database_roles.provision(connect, passwords, apply=True)
    os.environ.update(DB_USER="lulia_migrate", DB_PASSWORD=passwords["lulia_migrate"])
    subprocess.run([sys.executable, "-m", "scripts.run_release_migrations"], check=True)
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
