"""Comparable teacher-reviewed observations for individual and class practice goals."""
from alembic import op

revision = "0034_growth_followup"
down_revision = "0033_site_work_results"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE student_practice_plans ADD COLUMN baseline JSONB;
        CREATE TABLE student_practice_checks (
            plan_id UUID NOT NULL REFERENCES student_practice_plans(id) ON DELETE CASCADE,
            date_from DATE NOT NULL,
            date_to DATE NOT NULL CHECK (date_to >= date_from),
            score DOUBLE PRECISION NOT NULL CHECK (score BETWEEN 0 AND 100),
            PRIMARY KEY (plan_id, date_to)
        );
        ALTER TABLE class_growth_reports ADD COLUMN baseline_report_id UUID
            REFERENCES class_growth_reports(id) ON DELETE SET NULL;
        ALTER TABLE class_growth_members ADD COLUMN followup_score SMALLINT
            CHECK (followup_score IS NULL OR (followup_score BETWEEN 0 AND 100 AND status='reviewed'));
    """)


def downgrade():
    op.execute("""
        ALTER TABLE class_growth_members DROP COLUMN followup_score;
        ALTER TABLE class_growth_reports DROP COLUMN baseline_report_id;
        DROP TABLE student_practice_checks;
        ALTER TABLE student_practice_plans DROP COLUMN baseline;
    """)
