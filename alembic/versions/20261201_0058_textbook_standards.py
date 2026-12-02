"""Which of the state's standards each HMH lesson of a class teaches (Phase 132).

Kept by HMH's own lesson id (or the student book's number for a lesson only its pages name): Lulia's match, asked once,
or the teacher's own choice, which nothing replaces. `codes` is [{"code": "7.ESS.1", "grade": "7"}]; an empty list is an
answer, "none of these". HMH's own codes stay on `class_textbook_lessons` and come before a match.
"""
from alembic import op

revision = "0058_textbook_standards"
down_revision = "0057_week_recaps"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_textbook_standards (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            lesson_key TEXT NOT NULL,
            codes JSONB NOT NULL DEFAULT '[]'::jsonb,
            source TEXT NOT NULL CHECK (source IN ('lulia', 'teacher')),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (class_id, lesson_key)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_textbook_standards")
