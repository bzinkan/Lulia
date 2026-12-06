"""Persist the teacher's environment and group high-school classes into courses."""
from alembic import op

revision = "0066_high_school_studio"
down_revision = "0065_class_year_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE teachers ADD COLUMN workspace_environment TEXT
            CHECK (workspace_environment IN ('k8', 'high_school'));
        CREATE TABLE teacher_courses (
            course_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            subject TEXT NOT NULL,
            UNIQUE (teacher_id, course_id)
        );
        CREATE UNIQUE INDEX teacher_course_name ON teacher_courses (teacher_id, lower(name));
        ALTER TABLE classes ADD COLUMN course_id UUID,
            ADD CONSTRAINT classes_owned_course FOREIGN KEY (teacher_id, course_id)
                REFERENCES teacher_courses(teacher_id, course_id);
        CREATE UNIQUE INDEX studio_section_period ON classes (course_id, school_year, lower(btrim(period)))
            WHERE course_id IS NOT NULL AND archived_at IS NULL;
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE classes DROP COLUMN course_id;
        DROP TABLE teacher_courses;
        ALTER TABLE teachers DROP COLUMN workspace_environment;
    """)
