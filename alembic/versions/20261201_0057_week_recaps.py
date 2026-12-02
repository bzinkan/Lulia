"""How a class's week went, a lesson at a time (Phase 131).

`class_week_recaps` keeps what the teacher answered for each lesson of a week (`tools/week_recap.OUTCOMES`) and whether
the later lessons moved. The weeks after are worked out from the calendar and these answers each time, so the pacing
map's dates are never rewritten and an answer can be changed. No student data: a lesson's unit and title are kept beside
its id only so it is found again when a Drive re-sync gives it a new one.
"""
from alembic import op

revision = "0057_week_recaps"
down_revision = "0055_classroom_papers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_week_recaps (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            week_start DATE NOT NULL,
            answers JSONB NOT NULL DEFAULT '[]'::jsonb,
            move_later BOOLEAN NOT NULL DEFAULT TRUE,
            moved_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (class_id, week_start)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_week_recaps")
