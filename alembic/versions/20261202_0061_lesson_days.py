"""Lessons given more or fewer days when planning ahead (Phase 144).

`class_lesson_days` keeps, for each lesson of a class's plan, how many days the teacher added (or took away) against its
calendar. It is a change in days, never a date: the weeks ahead are worked out from the calendar, the check-ins and these
changes each time (`tools/plan_ahead.apply_lengths`), so a Drive re-sync keeps them. The lesson's unit and title are kept
beside its id only so it is found again when a re-sync gives it a new one. No student data.
"""
from alembic import op

revision = "0061_lesson_days"
down_revision = "0060_paper_comments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_lesson_days (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            lesson_id TEXT NOT NULL,
            unit TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            change INTEGER NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (class_id, lesson_id)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_lesson_days")
