"""
Migration — prebuilt worksheet library (docs/WORKSHEET_LIBRARY_PLAN.md, Phase 0).

Worksheets share the ``prebuilt_activities`` table with interactive activities.
This adds the two columns they need (standard_description, use_count), a trigram
index for teacher-language search,
and the ``worksheet_library`` feature flag (off by default; ship dark).

Non-destructive, idempotent.

Run:
    docker compose exec api python scripts/migrate_prebuilt_worksheets.py
    docker compose exec api python scripts/migrate_prebuilt_worksheets.py --enable   # turn the flag on
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if Path("/app").exists():
    sys.path.insert(0, "/app")

from src.lms_agents.tools.db import get_connection

FLAG_KEY = "worksheet_library"


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the DB for the prebuilt worksheet library.")
    parser.add_argument("--enable", action="store_true", help="set the worksheet_library flag's default to enabled")
    parser.add_argument("--disable", action="store_true", help="set the worksheet_library flag's default to disabled")
    args = parser.parse_args()

    try:
        from scripts.migrate_prebuilt_activities import main as ensure_activities_table  # type: ignore
        ensure_activities_table()
    except Exception as exc:  # the table normally exists already (init.sql)
        print(f"prebuilt_activities table check skipped: {exc}")

    conn = get_connection()
    cur = conn.cursor()
    try:
        try:
            cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
            conn.commit()
            print("pg_trgm: ready")
        except Exception as exc:
            conn.rollback()
            print(f"pg_trgm not available ({exc}); search falls back to ILIKE")

        cur.execute("ALTER TABLE prebuilt_activities ADD COLUMN IF NOT EXISTS standard_description TEXT;")
        conn.commit()
        print("prebuilt_activities.standard_description: ready")

        # Phase 1 "Use" bumps this; the seed upsert never touches it, so counts survive re-seeds.
        cur.execute("ALTER TABLE prebuilt_activities ADD COLUMN IF NOT EXISTS use_count INT NOT NULL DEFAULT 0;")
        conn.commit()
        print("prebuilt_activities.use_count: ready")

        try:
            cur.execute(
                """CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_search_trgm
                   ON prebuilt_activities USING GIN (
                       (COALESCE(lesson_title, '') || ' ' || COALESCE(unit_title, '') || ' '
                        || COALESCE(standard_description, '')) gin_trgm_ops
                   );"""
            )
            conn.commit()
            print("idx_prebuilt_activities_search_trgm: ready")
        except Exception as exc:
            conn.rollback()
            print(f"trigram index skipped ({exc})")

        cur.execute(
            """INSERT INTO feature_flags (key, name, description, default_enabled)
               VALUES (%s, %s, %s, false)
               ON CONFLICT (key) DO NOTHING""",
            (
                FLAG_KEY,
                "Worksheet Library",
                "Browse, preview, download and use the prebuilt worksheet library (s3://lulia-worksheets).",
            ),
        )
        if args.enable or args.disable:
            cur.execute(
                "UPDATE feature_flags SET default_enabled = %s, updated_at = NOW() WHERE key = %s",
                (bool(args.enable), FLAG_KEY),
            )
        conn.commit()
        cur.execute("SELECT default_enabled FROM feature_flags WHERE key = %s", (FLAG_KEY,))
        row = cur.fetchone()
        print(f"feature flag {FLAG_KEY}: default_enabled={row[0] if row else None}")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
