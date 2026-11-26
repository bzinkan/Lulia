"""Verified grade-entry results and teacher-reported class points."""
from alembic import op

revision = "0040_teacher_site_tasks"
down_revision = "0039_video_material_timing"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        INSERT INTO feature_flags (key,name,description,default_enabled) VALUES
          ('optionc_grade_entry','OptionC grade entry','Verified NextGen pilot for assignment grade entry.',false)
          ON CONFLICT (key) DO NOTHING;
        CREATE TABLE class_point_awards (
            class_id UUID NOT NULL REFERENCES classes ON DELETE CASCADE,
            assignment_id UUID NOT NULL REFERENCES assignments ON DELETE CASCADE,
            student_id UUID NOT NULL REFERENCES students ON DELETE CASCADE,
            skill TEXT NOT NULL,
            task_id UUID NOT NULL REFERENCES browser_pilot_tasks ON DELETE CASCADE,
            confirmed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (class_id,assignment_id,student_id,skill)
        );
        CREATE TABLE optionc_grade_runs (
            task_id UUID PRIMARY KEY REFERENCES browser_pilot_tasks ON DELETE CASCADE,
            assignment_id UUID NOT NULL REFERENCES assignments ON DELETE CASCADE,
            destination_key TEXT NOT NULL,
            outcome TEXT NOT NULL,
            rows JSONB NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
    """)


def downgrade():
    op.execute("""
        DROP TABLE optionc_grade_runs;
        DROP TABLE class_point_awards;
        DELETE FROM teacher_feature_overrides WHERE flag_key='optionc_grade_entry';
        DELETE FROM feature_flags WHERE key='optionc_grade_entry';
    """)
