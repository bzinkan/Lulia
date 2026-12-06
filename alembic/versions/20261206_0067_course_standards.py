"""Keep a teacher's selected state standards together for every period of a course."""
from alembic import op

revision = "0067_course_standards"
down_revision = "0066_high_school_studio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE course_standard_selections (
            course_id UUID NOT NULL REFERENCES teacher_courses(course_id) ON DELETE CASCADE,
            state_code TEXT NOT NULL,
            standard_ids UUID[] NOT NULL,
            PRIMARY KEY (course_id, state_code)
        )
    """)


def downgrade() -> None:
    op.drop_table("course_standard_selections")
