"""A Lulia class may hold several Classroom courses (Phase 68).

0024 allowed one Classroom course per Lulia class, so linking a second course
silently replaced the first. A teacher with two periods of one subject has two
Classroom courses and one Lulia class, and a homeroom course can serve several
Lulia classes, so the link is many to many. The pair stays unique through the
table's (teacher_id, provider, class_id, external_id) constraint.
"""
from alembic import op

revision = "0029_classroom_courses_per_class"
down_revision = "0028_drive_source_folders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS google_integration_one_classroom_source;")


def downgrade() -> None:
    op.execute("""
        DELETE FROM google_integration_sources s USING google_integration_sources t
            WHERE s.provider = 'classroom' AND t.provider = 'classroom'
              AND s.teacher_id = t.teacher_id AND s.class_id = t.class_id AND s.ctid > t.ctid;
        CREATE UNIQUE INDEX google_integration_one_classroom_source
            ON google_integration_sources (teacher_id, class_id) WHERE provider = 'classroom';
    """)
