"""Standards kept for a calendar lesson that names none (Phase 109).

`class_lesson_standards` holds, for a class, the standards of one pacing lesson by the lesson's own words
(`tools/lesson_standards.lesson_key`), so a Drive re-sync keeps them. `source` is `lulia` for a match (an empty list
means none fit) or `teacher` for the teacher's own choice, which nothing replaces. No student data: a lesson's unit
and title are kept beside the codes only so a person can read the row.
"""
from alembic import op

revision = "0052_lesson_standards"
down_revision = "0051_textbook_pages_and_pieces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_lesson_standards (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            lesson_key TEXT NOT NULL,
            unit_name TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            codes JSONB NOT NULL DEFAULT '[]'::jsonb,
            source TEXT NOT NULL CHECK (source IN ('lulia', 'teacher')),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (class_id, lesson_key)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_lesson_standards")
