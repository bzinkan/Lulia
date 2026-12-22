"""Shared reference data for a new production database.

The bundle holds what every teacher shares: standards for the chosen states plus the
national set, the open textbooks, published prebuilt activities and feature flags. It
never holds a teacher, class,
student, sheet, grade or upload. Loading only adds rows, so it is safe to run again,
for example to add a state later.

    # on the dev machine, inside the api container
    python scripts/prod_seed.py export --out /tmp/seed --states OH

    # standards-only bundle, current active imports and national fallback
    python scripts/prod_seed.py export --out /tmp/all-states --states all
    # append --candidate <UUID> for each explicitly chosen inactive staged edition

    # in production, as a one-off task (infra/scripts/run_seed.py starts it)
    python scripts/prod_seed.py load --bucket lulia-backups --prefix seed/2026-11-22
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts import standards_seed
from scripts.standards_seed import SeedError

log = logging.getLogger("prod_seed")

BUNDLE_VERSION = 1
SYSTEM_TEACHER = "00000000-0000-0000-0000-000000000000"   # owns the shared textbooks; has no password
SHARED_LANES = ("openstax", "oer_textbook", "loc")

_FRAMEWORKS = ("(uploaded_by IS NULL AND is_active AND "
               "(tier = 'national' OR (tier = 'state' AND state_code = ANY(%(states)s))))")
_SOURCES = "(teacher_id = %(system)s::uuid AND class_id IS NULL AND upload_lane = ANY(%(lanes)s))"

# Parents before children. Nothing outside this list can be exported or loaded.
TABLES: dict[str, str] = {
    "standards_frameworks": _FRAMEWORKS,
    "standards": f"framework_id IN (SELECT framework_id FROM standards_frameworks WHERE {_FRAMEWORKS})",
    "feature_flags": "TRUE",
    "openstax_catalog": "TRUE",
    "prebuilt_activities": "status = 'published'",
    "knowledge_sources": _SOURCES,
    "knowledge_chunks": f"source_id IN (SELECT source_id FROM knowledge_sources WHERE {_SOURCES})",
}

# Built after a bulk load into an empty table, which is many times faster.
VECTOR_INDEXES = {
    "standards": "idx_standards_embedding",
    "knowledge_chunks": "knowledge_chunks_embedding_idx",
}

_IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]{0,62}")


def parse_states(raw: str) -> list[str]:
    if raw.strip().lower() == "all":
        return standards_seed.jurisdictions()
    states = sorted({part.strip().upper() for part in raw.split(",") if part.strip()})
    if not states or any(not re.fullmatch(r"[A-Z]{2}", s) for s in states):
        raise SeedError("--states takes two-letter codes, such as OH or OH,KY")
    return states


def validate_manifest(manifest: dict) -> None:
    """Refuse anything that is not exactly the shared tables, in order, with plain column names."""
    if manifest.get("version") == standards_seed.VERSION:
        standards_seed.validate_catalog(manifest)
        for entry in manifest["tables"]:
            if not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256"))):
                raise SeedError(f"Bad checksum for {entry['table']}")
        return
    if "profile" in manifest or manifest.get("version") != BUNDLE_VERSION:
        raise SeedError(f"Unknown bundle version: {manifest.get('version')}")
    entries = manifest.get("tables") or []
    names = [entry.get("table") for entry in entries]
    if names != list(TABLES):
        raise SeedError(f"The bundle's tables are not the shared set: {names}")
    for entry in entries:
        columns = entry.get("columns") or []
        if not columns or any(not _IDENTIFIER.fullmatch(str(c)) for c in columns):
            raise SeedError(f"Bad column list for {entry['table']}")
        if not re.fullmatch(r"[a-z_]+\.csv\.gz", str(entry.get("file"))):
            raise SeedError(f"Bad file name for {entry['table']}")
        if not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256"))):
            raise SeedError(f"Bad checksum for {entry['table']}")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _quoted(columns: list[str]) -> str:
    return ", ".join(f'"{c}"' for c in columns)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def export_bundle(conn, out_dir: Path, states: list[str], *, standards_only=False, candidates=()) -> dict:
    if standards_only or candidates or states == standards_seed.jurisdictions():
        return standards_seed.export_catalog(conn, out_dir, states, candidates, sha256_of)
    out_dir.mkdir(parents=True, exist_ok=True)
    params = {"states": states, "lanes": list(SHARED_LANES), "system": SYSTEM_TEACHER}
    cur = conn.cursor()
    cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")  # one view of every table
    standards_seed.require_pre_switch(cur, states)
    entries = []
    for table, where in TABLES.items():
        cur.execute(
            """SELECT column_name FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = %s AND is_generated = 'NEVER'
               ORDER BY ordinal_position""",
            (table,),
        )
        columns = [row[0] for row in cur.fetchall()]
        filter_sql = cur.mogrify(where, params).decode()
        cur.execute(f'SELECT count(*) FROM "{table}" WHERE {filter_sql}')
        rows = int(cur.fetchone()[0])
        path = out_dir / f"{table}.csv.gz"
        with gzip.open(path, "wb", compresslevel=6) as handle:
            cur.copy_expert(
                f'COPY (SELECT {_quoted(columns)} FROM "{table}" WHERE {filter_sql}) TO STDOUT WITH (FORMAT csv)',
                handle,
            )
        entries.append({"table": table, "file": path.name, "columns": columns, "rows": rows,
                        "sha256": sha256_of(path)})
        log.info("%s: %s rows, %.1f MB", table, f"{rows:,}", path.stat().st_size / 1_048_576)
    conn.rollback()
    if not any(e["table"] == "standards" and e["rows"] for e in entries):
        raise SeedError("No standards matched those states.")
    manifest = {"version": BUNDLE_VERSION, "created": date.today().isoformat(), "states": states, "tables": entries}
    validate_manifest(manifest)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
def fetch_bundle(bucket: str, prefix: str, work_dir: Path) -> Path:
    import boto3

    s3 = boto3.client("s3")
    prefix = prefix.strip("/")
    s3.download_file(bucket, f"{prefix}/manifest.json", str(work_dir / "manifest.json"))
    manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
    validate_manifest(manifest)
    for entry in manifest["tables"]:
        s3.download_file(bucket, f"{prefix}/{entry['file']}", str(work_dir / entry["file"]))
    return work_dir


def ensure_schema(conn) -> bool:
    """Create Lulia's tables on a blank database. Returns True if it did."""
    cur = conn.cursor()
    cur.execute("SELECT to_regclass('public.teachers') IS NOT NULL")
    if cur.fetchone()[0]:
        conn.rollback()
        return False
    log.info("blank database: creating the schema")
    cur.execute((PROJECT_ROOT / "scripts" / "init.sql").read_text(encoding="utf-8"))
    conn.commit()
    from scripts.run_release_migrations import run as run_migrations

    run_migrations()
    return True


def ensure_system_teacher(conn) -> None:
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO teachers (teacher_id, email, name, credits_purchased, clip_previews_used_this_month)
           VALUES (%s::uuid, 'system@lulia.invalid', 'System OER', 0, 0)
           ON CONFLICT DO NOTHING""",
        (SYSTEM_TEACHER,),
    )
    cur.execute("SELECT password_hash FROM teachers WHERE teacher_id = %s::uuid", (SYSTEM_TEACHER,))
    row = cur.fetchone()
    if not row or row[0]:
        raise SeedError("The system teacher must exist and must have no password.")
    conn.commit()


def _table_is_empty(cur, table: str) -> bool:
    cur.execute(f'SELECT NOT EXISTS (SELECT 1 FROM "{table}")')
    return bool(cur.fetchone()[0])


def load_table(conn, entry: dict, path: Path) -> int:
    table, columns = entry["table"], entry["columns"]
    if sha256_of(path) != entry["sha256"]:
        raise SeedError(f"{entry['file']} does not match its checksum.")
    cur = conn.cursor()
    cur.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s",
        (table,),
    )
    missing = set(columns) - {row[0] for row in cur.fetchall()}
    if missing:
        raise SeedError(f"{table} has no column {sorted(missing)}. Run the release migrations first.")

    index = VECTOR_INDEXES.get(table)
    if index and _table_is_empty(cur, table):
        cur.execute(f'DROP INDEX IF EXISTS "{index}"')

    cur.execute(f'CREATE TEMP TABLE _seed (LIKE "{table}" INCLUDING DEFAULTS) ON COMMIT DROP')
    with gzip.open(path, "rb") as handle:
        cur.copy_expert(f"COPY _seed ({_quoted(columns)}) FROM STDIN WITH (FORMAT csv)", handle)
    if table == "knowledge_sources":
        cur.execute("SELECT count(*) FROM _seed WHERE teacher_id <> %s::uuid OR class_id IS NOT NULL", (SYSTEM_TEACHER,))
        if cur.fetchone()[0]:
            raise SeedError("The bundle holds a source that belongs to a teacher or a class.")
    cur.execute("SELECT count(*) FROM _seed")
    if int(cur.fetchone()[0]) != int(entry["rows"]):
        raise SeedError(f"{table}: the file does not hold the {entry['rows']} rows it should.")
    cur.execute(
        f'INSERT INTO "{table}" ({_quoted(columns)}) SELECT {_quoted(columns)} FROM _seed ON CONFLICT DO NOTHING'
    )
    added = cur.rowcount
    conn.commit()
    return added


def build_indexes(conn) -> None:
    cur = conn.cursor()
    # One worker: slower, but it fits a small database server and needs no shared-memory segment.
    cur.execute("SET maintenance_work_mem = '512MB'")
    cur.execute("SET max_parallel_maintenance_workers = 0")
    for table, index in VECTOR_INDEXES.items():
        log.info("building the search index on %s", table)
        cur.execute(f'CREATE INDEX IF NOT EXISTS "{index}" ON "{table}" USING hnsw (embedding vector_cosine_ops)')
        conn.commit()
    conn.autocommit = True
    try:
        for table in TABLES:
            cur.execute(f'ANALYZE "{table}"')
    finally:
        conn.autocommit = False


def load_bundle(conn, bundle: Path) -> dict:
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    validate_manifest(manifest)
    for entry in manifest["tables"]:              # check every file before changing anything
        if sha256_of(bundle / entry["file"]) != entry["sha256"]:
            raise SeedError(f"{entry['file']} does not match its checksum.")
    if manifest.get("profile") == standards_seed.PROFILE:
        return standards_seed.load_catalog(conn, bundle, manifest)
    ensure_schema(conn)
    with conn.cursor() as cur:
        standards_seed.require_pre_switch(cur, manifest["states"])
    ensure_system_teacher(conn)
    added = {}
    for entry in manifest["tables"]:
        added[entry["table"]] = load_table(conn, entry, bundle / entry["file"])
        log.info("%s: %s of %s rows added", entry["table"], f"{added[entry['table']]:,}", f"{entry['rows']:,}")
    build_indexes(conn)
    return added


def seed_activities() -> None:
    subprocess.run([sys.executable, "scripts/seed_prebuilt_activities.py", "--status", "published"],
                   cwd=str(PROJECT_ROOT), check=True, timeout=900)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    export_cmd = commands.add_parser("export")
    export_cmd.add_argument("--out", required=True)
    export_cmd.add_argument("--states", required=True, help="OH, OH,KY, or all for the 51-jurisdiction catalog")
    export_cmd.add_argument("--standards-only", action="store_true", help="exclude all unrelated shared data")
    export_cmd.add_argument("--candidate", action="append", default=[],
                            help="include a staged inactive framework by UUID without activating it")
    load_cmd = commands.add_parser("load")
    load_cmd.add_argument("--bucket")
    load_cmd.add_argument("--prefix")
    load_cmd.add_argument("--dir", help="a local bundle, for testing")
    args = parser.parse_args()

    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        # The app's 30-second query limit is for web requests; a bulk copy takes longer.
        conn.cursor().execute("SET statement_timeout = 0")
        conn.commit()
        if args.command == "export":
            manifest = export_bundle(conn, Path(args.out), parse_states(args.states),
                                     standards_only=args.standards_only, candidates=args.candidate)
            if manifest.get("profile") == standards_seed.PROFILE:
                log.info("Standards bundle: %s bytes, %s frameworks, %s rows",
                         (Path(args.out) / "manifest.json").stat().st_size
                         + sum(entry["bytes"] for entry in manifest["tables"]),
                         manifest["tables"][0]["rows"], manifest["tables"][1]["rows"])
            log.info("bundle written for %s", ", ".join(manifest["states"]))
            return 0
        if args.dir:
            added = load_bundle(conn, Path(args.dir))
        else:
            if not args.bucket or not args.prefix:
                parser.error("load needs --bucket and --prefix, or --dir")
            with tempfile.TemporaryDirectory() as work:
                added = load_bundle(conn, fetch_bundle(args.bucket, args.prefix, Path(work)))
        if "prebuilt_activities" in added:
            seed_activities()
        else:
            log.info("Public standards load: %s", added)
        log.info("seed finished")
        return 0
    except Exception as exc:  # noqa: BLE001 - the task must report failure
        conn.rollback()
        log.error("seed failed: %s", exc)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
