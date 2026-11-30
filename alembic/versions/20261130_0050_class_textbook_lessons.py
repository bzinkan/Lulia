"""A class's textbook lessons, read by the teacher's bookmark from HMH Ed (Phase 106).

One row a lesson: its module or unit and number, title, HMH link, and once the teacher has clicked the
bookmark on the lesson's own page, its I Can objective and the standards HMH aligns it to, split into the
class's grade (target) and others (review) as the class's standards catalog writes them. Codes the catalog
does not know are kept apart and never used. No student data, no lesson text.
"""
from alembic import op

revision = "0050_class_textbook_lessons"
down_revision = "0049_ixl_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_textbook_lessons (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            publisher TEXT NOT NULL,
            program_id TEXT NOT NULL,
            program_name TEXT NOT NULL,
            lesson_ref TEXT NOT NULL,
            unit_label TEXT NOT NULL DEFAULT '',
            unit_name TEXT NOT NULL DEFAULT '',
            unit_number INT,
            lesson_label TEXT NOT NULL DEFAULT '',
            lesson_number INT,
            title TEXT NOT NULL,
            hmh_url TEXT NOT NULL,
            i_can TEXT,
            target_standards JSONB NOT NULL DEFAULT '[]'::jsonb,
            review_standards JSONB NOT NULL DEFAULT '[]'::jsonb,
            unknown_standards JSONB NOT NULL DEFAULT '[]'::jsonb,
            standards_read_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (class_id, publisher, lesson_ref)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_textbook_lessons")
