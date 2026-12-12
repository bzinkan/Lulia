"""Cache short readings of shared answers on a sheet in a class."""

from alembic import op

revision = "0073_class_summary_readings"
down_revision = "0072_scan_no_codes"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE IF NOT EXISTS class_summary_readings (
    assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    class_id UUID REFERENCES classes(class_id) ON DELETE CASCADE,
    labels JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (assignment_id, class_id)
);""")


def downgrade():
    op.drop_table("class_summary_readings")
