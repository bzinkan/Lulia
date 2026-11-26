"""Reviewed class growth reports from IXL exports and optional MAP Growth evidence."""
from alembic import op

revision = "0032_class_growth_reports"
down_revision = "0031_student_practice"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE class_growth_reports (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            operation_id UUID NOT NULL,
            request_hash TEXT NOT NULL,
            subject VARCHAR(80) NOT NULL,
            grade VARCHAR(32) NOT NULL,
            date_from DATE NOT NULL,
            date_to DATE NOT NULL CHECK (date_to >= date_from),
            target SMALLINT NOT NULL CHECK (target BETWEEN 0 AND 100),
            map_term VARCHAR(80),
            map_subject VARCHAR(80),
            map_test VARCHAR(180),
            skills JSONB NOT NULL,
            student_count INTEGER NOT NULL,
            reviewed_count INTEGER NOT NULL CHECK (reviewed_count BETWEEN 1 AND student_count),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (teacher_id, class_id, operation_id)
        );
        CREATE INDEX class_growth_reports_by_class ON class_growth_reports(teacher_id,class_id,created_at DESC);
        CREATE TABLE class_growth_members (
            report_id UUID NOT NULL REFERENCES class_growth_reports(id) ON DELETE CASCADE,
            student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            status TEXT NOT NULL CHECK (status IN ('reviewed','unmatched','unscored')),
            skill VARCHAR(180),
            score SMALLINT CHECK (score BETWEEN 0 AND 100),
            goal VARCHAR(350),
            rit SMALLINT CHECK (rit BETWEEN 1 AND 400),
            map_date DATE CHECK (map_date IS NULL OR rit IS NOT NULL),
            CHECK ((status='reviewed' AND skill IS NOT NULL AND score IS NOT NULL)
                OR (status<>'reviewed' AND skill IS NULL AND score IS NULL AND goal IS NULL)),
            PRIMARY KEY (report_id,student_id)
        );
        CREATE INDEX class_growth_members_by_student ON class_growth_members(student_id,report_id);
    """)


def downgrade():
    op.execute("DROP TABLE class_growth_members, class_growth_reports")
