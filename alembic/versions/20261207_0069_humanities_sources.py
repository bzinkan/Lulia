"""Private teacher excerpts for source-based activities."""
from alembic import op

revision = "0069_humanities_sources"
down_revision = "0068_assignment_reuses"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""INSERT INTO feature_flags (key,name,description,default_enabled,rollout_percentage)
                  VALUES ('humanities_sources_pilot','Humanities source activities',
                          'Pilot of source-based humanities assignments.',false,0)
                  ON CONFLICT (key) DO NOTHING""")
    op.execute("""CREATE TABLE humanities_private_sources (
        source_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
        title TEXT NOT NULL, attribution TEXT NOT NULL DEFAULT '', text TEXT NOT NULL,
        unit TEXT NOT NULL CHECK (unit IN ('line','paragraph')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.create_index("humanities_sources_teacher", "humanities_private_sources", ["teacher_id"])


def downgrade():
    op.execute("DELETE FROM teacher_feature_overrides WHERE flag_key='humanities_sources_pilot'")
    op.execute("DELETE FROM feature_flags WHERE key='humanities_sources_pilot'")
    op.drop_table("humanities_private_sources")
