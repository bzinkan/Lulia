"""Which textbook lesson a calendar lesson is (Phase 115).

`class_lesson_textbook` holds, for a class, the HMH lessons of one pacing lesson by the lesson's own words
(`tools/lesson_standards.lesson_key`), so a Drive re-sync keeps them. `source` is `suggested` for Lulia's suggestion,
which puts nothing on a day, or `teacher` for what the teacher accepted or chose (an empty list means none of HMH's).
`listed` is how many HMH lessons the class had when it was suggested, so a longer list is looked at again. No student
data: a lesson's unit and title are kept beside the keys only so a person can read the row.
"""
from alembic import op

revision = "0053_lesson_textbook"
down_revision = "0052_lesson_standards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_lesson_textbook (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            lesson_key TEXT NOT NULL,
            unit_name TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            hmh_keys JSONB NOT NULL DEFAULT '[]'::jsonb,
            source TEXT NOT NULL CHECK (source IN ('suggested', 'teacher')),
            listed INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (class_id, lesson_key)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_lesson_textbook")
