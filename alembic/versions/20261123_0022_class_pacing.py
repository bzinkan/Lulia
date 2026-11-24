"""Class-owned lesson pacing with optimistic revisions and a private pilot flag."""
from alembic import op

revision = "0022_class_pacing"
down_revision = "0021_standards_taught"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """CREATE TABLE IF NOT EXISTS class_pacing_maps (
               class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
               revision INT NOT NULL CHECK (revision > 0),
               map_data JSONB NOT NULL
           )"""
    )
    op.execute(
        """INSERT INTO feature_flags (key, name, description, default_enabled)
           VALUES ('class_pacing', 'Class pacing', 'Plan next week from a class lesson sequence.', false)
           ON CONFLICT (key) DO NOTHING"""
    )


def downgrade() -> None:
    op.execute("DELETE FROM teacher_feature_overrides WHERE flag_key = 'class_pacing'")
    op.execute("DELETE FROM feature_flags WHERE key = 'class_pacing'")
    op.execute("DROP TABLE IF EXISTS class_pacing_maps")
