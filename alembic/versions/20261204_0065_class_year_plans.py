"""The rest of a class's year (Phase 164).

`class_year_plans` keeps, for a class, the two dates the teacher gives (finish the tested units by, the last day of
school), the review's days, whether the teacher let the year run past the finish date, where its units came from, and
the units Lulia planned: their names, standard codes and days, in order, and which have had their lessons written
(those are in the class's pacing map). No date of a unit is stored: `tools/year_plan.py` works them out each time. No
student data.
"""
from alembic import op

revision = "0065_class_year_plans"
down_revision = "0064_classroom_turn_ins"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_year_plans (
            class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            finish_date DATE,
            last_day DATE,
            review_days INTEGER NOT NULL DEFAULT 5,
            late_ok BOOLEAN NOT NULL DEFAULT FALSE,
            source VARCHAR(20),
            units JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_year_plans")
