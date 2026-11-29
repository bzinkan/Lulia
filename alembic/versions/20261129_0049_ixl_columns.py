"""IXL skills in the gradebook (Phase 104).

A column that came from IXL keeps where it came from in `gradebook_columns.source` (the provider, IXL's
permanent skill ID, the skill's code and name, the dates read), so the same skill read again fills the same
column. A cell Lulia filled from IXL keeps what it was worked out from in `gradebook_marks.detail`
(SmartScore, questions, seconds); a cell the teacher typed has none, and a later reading leaves it alone.
`gradebook_settings.ixl_rule` is the class's way of grading IXL (a SmartScore goal, a questions goal, points).
"""
from alembic import op

revision = "0049_ixl_columns"
down_revision = "0048_gradebook_comments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE gradebook_columns ADD COLUMN IF NOT EXISTS source JSONB")
    op.execute("ALTER TABLE gradebook_marks ADD COLUMN IF NOT EXISTS detail JSONB")
    op.execute("ALTER TABLE gradebook_settings ADD COLUMN IF NOT EXISTS ixl_rule JSONB")
    op.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_gradebook_columns_ixl_skill
                  ON gradebook_columns (class_id, (source->>'skill')) WHERE source->>'provider' = 'ixl'""")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_gradebook_columns_ixl_skill")
    op.execute("ALTER TABLE gradebook_settings DROP COLUMN IF EXISTS ixl_rule")
    op.execute("ALTER TABLE gradebook_marks DROP COLUMN IF EXISTS detail")
    op.execute("ALTER TABLE gradebook_columns DROP COLUMN IF EXISTS source")
