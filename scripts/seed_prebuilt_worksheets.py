"""Seed the prebuilt worksheet catalog into Postgres.

Reads data/prebuilt_worksheets/catalog.json (built by Worksheets/build_catalog.py)
and upserts one prebuilt_activities row per worksheet / unit test.

Examples:
  python scripts/seed_prebuilt_worksheets.py --dry-run
  python scripts/seed_prebuilt_worksheets.py --status published
  python scripts/seed_prebuilt_worksheets.py --grade 3 --subject Science
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if Path("/app").exists():
    sys.path.insert(0, "/app")

from psycopg2.extras import Json

from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.prebuilt_activity_schema import STATUS_VALUES
from src.lms_agents.tools.worksheet_catalog_schema import catalog_stats, load_catalog, seed_rows

CATALOG_PATH = ROOT / "data" / "prebuilt_worksheets" / "catalog.json"

UPSERT_SQL = """
INSERT INTO prebuilt_activities (
    activity_id, grade_level, grade_band, subject, course,
    unit_number, unit_title, lesson_number, lesson_title,
    activity_type, standards, standard_description, visual_surface, content, checks,
    reflection_prompt, tags, difficulty, estimated_minutes,
    status, source, version
) VALUES (
    %(activity_id)s, %(grade_level)s, %(grade_band)s, %(subject)s, %(course)s,
    %(unit_number)s, %(unit_title)s, %(lesson_number)s, %(lesson_title)s,
    %(activity_type)s, %(standards)s, %(standard_description)s, %(visual_surface)s, %(content)s, %(checks)s,
    %(reflection_prompt)s, %(tags)s, %(difficulty)s, %(estimated_minutes)s,
    %(status)s, %(source)s, %(version)s
)
ON CONFLICT (activity_id) DO UPDATE SET
    grade_level = EXCLUDED.grade_level,
    grade_band = EXCLUDED.grade_band,
    subject = EXCLUDED.subject,
    course = EXCLUDED.course,
    unit_number = EXCLUDED.unit_number,
    unit_title = EXCLUDED.unit_title,
    lesson_number = EXCLUDED.lesson_number,
    lesson_title = EXCLUDED.lesson_title,
    activity_type = EXCLUDED.activity_type,
    standards = EXCLUDED.standards,
    standard_description = EXCLUDED.standard_description,
    content = EXCLUDED.content,
    tags = EXCLUDED.tags,
    difficulty = EXCLUDED.difficulty,
    estimated_minutes = EXCLUDED.estimated_minutes,
    status = EXCLUDED.status,
    source = EXCLUDED.source,
    version = EXCLUDED.version,
    updated_at = NOW()
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed prebuilt worksheets from catalog.json.")
    parser.add_argument("--dry-run", action="store_true", help="Validate the catalog without writing to the DB.")
    parser.add_argument("--catalog", type=Path, default=CATALOG_PATH)
    parser.add_argument("--grade", help="Only seed one grade level, e.g. K or 3.")
    parser.add_argument("--subject", help="Only seed one subject, case-insensitive.")
    parser.add_argument(
        "--status",
        default=None,
        choices=sorted(STATUS_VALUES),
        help="Override the status of rows the catalog marks published (e.g. draft to seed hidden).",
    )
    return parser.parse_args()


def json_params(row: dict) -> dict:
    out = dict(row)
    out["standards"] = Json(out.get("standards") or [])
    out["content"] = Json(out.get("content") or {})
    out["visual_surface"] = Json({})
    out["checks"] = Json([])
    out["reflection_prompt"] = Json({})
    out["tags"] = out.get("tags") or []
    return out


def main() -> None:
    args = parse_args()
    catalog = load_catalog(args.catalog)
    rows = seed_rows(catalog, default_status=args.status)
    if args.grade:
        rows = [r for r in rows if r["grade_level"].lower() == args.grade.lower()]
    if args.subject:
        rows = [r for r in rows if r["subject"].lower() == args.subject.lower()]

    stats = catalog_stats(catalog)
    print(
        f"[OK] catalog valid: {stats['items']} items, {stats['standards']} standards, "
        f"teacher html {stats['teacher_html']}, student html {stats['student_html']}, "
        f"student pdf {stats['student_pdf']}, docx {stats['docx']}, source json {stats['source_json']}"
    )
    if args.dry_run:
        print(f"[OK] {len(rows)} rows ready (dry run, nothing written)")
        return

    conn = get_connection()
    cur = conn.cursor()
    try:
        for row in rows:
            cur.execute(UPSERT_SQL, json_params(row))
        conn.commit()
    finally:
        cur.close()
        conn.close()
    print(f"[OK] Upserted {len(rows)} prebuilt worksheets")


if __name__ == "__main__":
    main()
