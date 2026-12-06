"""File the same finished material in more than one class."""
from alembic import op

revision = "0068_assignment_reuses"
down_revision = "0067_course_standards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE assignment_reuses (
            assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            assigned_date DATE,
            PRIMARY KEY (assignment_id, class_id)
        );
        CREATE INDEX assignment_reuses_class_day ON assignment_reuses(class_id, assigned_date);
        CREATE VIEW assignment_class_uses AS
            SELECT assignment_id, class_id, assigned_date FROM assignments
            UNION ALL
            SELECT r.assignment_id, r.class_id, r.assigned_date FROM assignment_reuses r
            JOIN assignments a USING (assignment_id)
            WHERE a.class_id IS DISTINCT FROM r.class_id;
    """)


def downgrade() -> None:
    op.execute("DROP VIEW assignment_class_uses")
    op.drop_table("assignment_reuses")
