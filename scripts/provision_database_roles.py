"""One-time, offline PostgreSQL role split, before migration 0076.

Use only on dedicated Lulia databases with writers stopped and a verified
snapshot. Reads secrets from the environment. No plaintext SQL passwords.
The default mode validates prerequisites without changing the database.
"""
import argparse
from contextlib import closing
import os

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import encrypt_password


ROLES = {"lulia_runtime": "RUNTIME_DB_PASSWORD", "lulia_migrate": "MIGRATION_DB_PASSWORD",
         "lulia_jobs": "JOB_DB_PASSWORD"}
KINDS = {"r": "TABLE", "p": "TABLE", "v": "VIEW", "m": "MATERIALIZED VIEW", "S": "SEQUENCE"}


def _inventory(cur):
    # Transfer application relations only. Never REASSIGN OWNED cluster-wide
    # objects, installed extensions or an unrelated user's database objects.
    cur.execute("""SELECT c.relkind, c.relname, c.relowner=current_user::regrole
                   FROM pg_class c WHERE c.relnamespace='public'::regnamespace
                     AND c.relkind IN ('r','p','v','m','S')
                     AND NOT EXISTS (SELECT 1 FROM pg_depend d
                         WHERE d.classid='pg_class'::regclass AND d.objid=c.oid
                             AND d.deptype='e')
                   ORDER BY c.relkind='S', c.relname""")
    rows = cur.fetchall()
    if any(not owned for _, _, owned in rows):
        raise RuntimeError("Review unexpected database object owners before proceeding")
    return rows


def _secure(cur, name, owner, inventory):
    db, role = sql.Identifier(name), sql.Identifier(owner)
    cur.execute(sql.SQL("REVOKE CONNECT, CREATE, TEMPORARY ON DATABASE {} FROM PUBLIC").format(db))
    cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    cur.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(role))
    cur.execute(sql.SQL("GRANT CONNECT, CREATE, TEMPORARY ON DATABASE {} TO {}").format(db, role))
    for kind, relation, _ in inventory:
        cur.execute(sql.SQL("ALTER {} public.{} OWNER TO {}").format(
            sql.SQL(KINDS[kind]), sql.Identifier(relation), role))


def provision(connect, passwords, *, apply=False):
    if set(passwords) != set(ROLES) or len(set(passwords.values())) != 3 or any(
            len(value) < 32 or value == connect.get("password") for value in passwords.values()):
        raise RuntimeError("Three strong independent role passwords required")
    with closing(psycopg2.connect(**connect, dbname="lulia")) as app, app.cursor() as cur:
        cur.execute("SELECT rolname FROM pg_roles WHERE rolname=ANY(%s)", (list(ROLES),))
        if cur.fetchall():
            raise RuntimeError("Roles already present. Stop and reconcile before retrying")
        cur.execute("SELECT to_regclass('public.teachers'), to_regclass('public.assignments'), "
                    "to_regnamespace('security')")
        teachers, assignments, security = cur.fetchone()
        if not teachers or not assignments or security:
            raise RuntimeError("Require the restored Lulia schema before migration 0076")
        app_rows = _inventory(cur)
        cur.execute("SELECT 1 FROM pg_database WHERE datname='inngest'")
        has_jobs = cur.fetchone()
        if not has_jobs and apply:
            app.commit()
            app.autocommit = True
            cur.execute("CREATE DATABASE inngest")
            app.autocommit = False
        if not has_jobs and not apply:
            return len(app_rows), 0
        with closing(psycopg2.connect(**connect, dbname="inngest")) as jobs, jobs.cursor() as job:
            job_rows = _inventory(job)
            if not apply:
                return len(app_rows), len(job_rows)
            for role, value in passwords.items():
                verifier = encrypt_password(value, role, app, algorithm="scram-sha-256")
                # PostgreSQL roles default to non-superuser and no BYPASSRLS.
                cur.execute(sql.SQL("CREATE ROLE {} LOGIN NOINHERIT NOCREATEDB NOCREATEROLE "
                                    "PASSWORD %s").format(sql.Identifier(role)), (verifier,))
            cur.execute("GRANT lulia_migrate, lulia_jobs TO CURRENT_USER")
            _secure(cur, "lulia", "lulia_migrate", app_rows)
            cur.execute("GRANT CONNECT ON DATABASE lulia TO lulia_runtime")
            # Roles become visible to the job database only after commit.
            app.commit()
            _secure(job, "inngest", "lulia_jobs", job_rows)
            jobs.commit()
            return len(app_rows), len(job_rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    connect = dict(host=os.environ["DB_HOST"], port=os.getenv("DB_PORT", "5432"),
                   user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"], sslmode="require")
    passwords = {role: os.environ[name] for role, name in ROLES.items()}
    try:
        counts = provision(connect, passwords, apply=args.apply)
    except psycopg2.Error as exc:
        # Diagnostics can contain statements and SCRAM verifiers.
        raise SystemExit(f"Database provisioning stopped ({exc.pgcode}). Check both databases before retrying.") from None
    print("Applied" if args.apply else "Preflight only", "application objects", counts[0], "job objects", counts[1])


if __name__ == "__main__":
    main()
