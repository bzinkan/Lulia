"""The discipline a Science lesson is filed under in HMH.

HMH Into Science numbers its units within each discipline, so Unit 1 Lesson 2 is several lessons. The bookmark has always
read the discipline ("Discipline 1: Life Science"); this keeps it on the lesson, so a class's lessons can be listed under it.
Lessons read before this have none until the bookmark reads their page again.
"""
from alembic import op

revision = "0054_textbook_discipline"
down_revision = "0053_lesson_textbook"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE class_textbook_lessons ADD COLUMN IF NOT EXISTS group_name TEXT NOT NULL DEFAULT ''")


def downgrade() -> None:
    op.execute("ALTER TABLE class_textbook_lessons DROP COLUMN IF EXISTS group_name")
