"""
Migration — add school_name to teachers.

The onboarding "about_you" step (routers/onboarding.py) writes
teachers.school_name, but that column only ever existed on
lesson_plan_templates — so the step failed on any real DB. This adds the
column to teachers.

Non-destructive, idempotent (ADD COLUMN IF NOT EXISTS).

Run:
    docker compose exec api python scripts/migrate_teacher_school_name.py
"""
import sys

sys.path.insert(0, "/app")

from src.lms_agents.tools.db import get_connection


def main() -> None:
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("ALTER TABLE teachers ADD COLUMN IF NOT EXISTS school_name VARCHAR;")
        conn.commit()
        print("teachers: school_name column ready")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
