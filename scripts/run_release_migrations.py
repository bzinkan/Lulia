"""Apply database migrations as one release step, before new code goes live.

The deploy pipeline runs this as a one-off ECS task from the candidate image, after a
database snapshot. It exits non-zero on any failure, which stops the release before a
single service changes. Production API processes never migrate on boot.

    python scripts/run_release_migrations.py
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

log = logging.getLogger("release_migrations")

LOCK_ID = 7_401_526_018          # any fixed number: only one release may migrate at a time
LOCK_WAIT_SECONDS = 120
ALEMBIC_TIMEOUT_SECONDS = 3300


class MigrationFailed(RuntimeError):
    """The release must stop here."""


def _take_lock(cur, wait_seconds: int = LOCK_WAIT_SECONDS, sleep=time.sleep) -> None:
    deadline = time.monotonic() + wait_seconds
    while True:
        cur.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_ID,))
        row = cur.fetchone()
        if row[0]:
            return
        if time.monotonic() >= deadline:
            raise MigrationFailed("Another release is already migrating this database.")
        sleep(3)


def _require_restored_schema(cur) -> None:
    """A blank database needs a restore first. Stamping it would mark tables as made that are not."""
    cur.execute("SELECT to_regclass('public.teachers') IS NOT NULL")
    if not cur.fetchone()[0]:
        raise MigrationFailed("This database has no Lulia tables. Restore the seed before migrating.")


def _ensure_job_database(cur) -> None:
    """The job runner keeps its history in its own database on the same server."""
    name = (os.environ.get("INNGEST_DB_NAME") or "").strip()
    if not name:
        return
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name):
        raise MigrationFailed("INNGEST_DB_NAME is not a safe database name.")
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
    if not cur.fetchone():
        cur.execute(f'CREATE DATABASE "{name}"')
        log.info("created database %s", name)


def _run_legacy() -> None:
    from scripts.run_migrations import run_pending

    result = run_pending()
    log.info("legacy migrations: %s applied, %s already applied, %s failed",
             len(result["ran"]), len(result["skipped"]), len(result["failed"]))
    if result["failed"]:
        names = ", ".join(name for name, _ in result["failed"])
        raise MigrationFailed(f"Legacy migration failed: {names}")


def _run_alembic() -> None:
    from scripts.alembic_stamp_baseline import stamp_baseline_if_needed

    stamped = stamp_baseline_if_needed()
    if stamped.get("action") == "error":
        raise MigrationFailed(f"Could not stamp the Alembic baseline: {stamped}")
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(PROJECT_ROOT), capture_output=True, text=True, timeout=ALEMBIC_TIMEOUT_SECONDS,
    )
    if upgrade.returncode != 0:
        detail = (upgrade.stderr or upgrade.stdout).strip()[-1500:]
        raise MigrationFailed(f"Alembic upgrade failed: {detail}")
    log.info("alembic upgrade head: ok")


def run() -> None:
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    cur = conn.cursor()
    conn.autocommit = True
    try:
        _take_lock(cur)
        try:
            _require_restored_schema(cur)
            _ensure_job_database(cur)
            _run_legacy()
            _run_alembic()
        finally:
            cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
            cur.fetchone()
    finally:
        cur.close()
        conn.autocommit = False
        conn.close()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run()
    except Exception as exc:  # noqa: BLE001 - any failure must stop the release
        log.error("migration step failed: %s", exc)
        return 1
    log.info("migration step finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
