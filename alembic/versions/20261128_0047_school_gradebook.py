"""Grades into the school's own gradebook (Phase 101).

`school_gradebook_classes` holds which gradebook a class's school uses, `school_gradebook_rows`
the school's student list as the teacher pasted it (its order, its spelling, its student number)
with the Lulia student each line is, and `school_gradebook_sends` what each send of a column
carried, so the next send can say what has changed since.

Numbered 0047 because the browser-agent branch already holds 0043 to 0046 on another line from 0042.
"""
from alembic import op

revision = "0047_school_gradebook"
down_revision = "0042_week_google_exports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS school_gradebook_classes (
            class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            system VARCHAR(32) NOT NULL DEFAULT 'other',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS school_gradebook_rows (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            school_name VARCHAR(120) NOT NULL,
            school_id VARCHAR(32),
            student_id UUID REFERENCES students(student_id) ON DELETE SET NULL,
            PRIMARY KEY (class_id, position)
        )""")
    op.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_school_gradebook_rows_student
                  ON school_gradebook_rows (class_id, student_id) WHERE student_id IS NOT NULL""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS school_gradebook_sends (
            send_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            column_key VARCHAR(80) NOT NULL,
            system VARCHAR(32) NOT NULL,
            route VARCHAR(10) NOT NULL CHECK (route IN ('file', 'copy')),
            scores JSONB NOT NULL DEFAULT '{}'::jsonb,
            sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_school_gradebook_sends_column
                  ON school_gradebook_sends (class_id, column_key, sent_at DESC)""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS school_gradebook_sends")
    op.execute("DROP TABLE IF EXISTS school_gradebook_rows")
    op.execute("DROP TABLE IF EXISTS school_gradebook_classes")
