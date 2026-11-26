"""Remember the result of a teacher-commanded teaching-site session."""
from alembic import op

revision = "0033_site_work_results"
down_revision = "0032_class_growth_reports"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE site_work_results (
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            run_id UUID NOT NULL,
            host VARCHAR(253) NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('verified','uncertain','stopped','blocked','complete')),
            summary VARCHAR(350) NOT NULL,
            recommendation VARCHAR(350),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (teacher_id,class_id,run_id)
        );
        CREATE INDEX site_work_results_by_class ON site_work_results(teacher_id,class_id,created_at DESC);
    """)


def downgrade():
    op.execute("DROP TABLE site_work_results")
