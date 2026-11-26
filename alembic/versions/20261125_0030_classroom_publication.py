"""Bind teacher confirmation to the currently reviewed Google Classroom draft."""
from alembic import op

revision = "0030_classroom_publication"
down_revision = "0029_classroom_courses_per_class"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""ALTER TABLE google_classroom_draft_receipts
                  ADD COLUMN preview_id UUID,
                  ADD COLUMN preview_digest TEXT,
                  ADD COLUMN publishing_at TIMESTAMPTZ,
                  ADD COLUMN published_at TIMESTAMPTZ""")


def downgrade():
    op.execute("""ALTER TABLE google_classroom_draft_receipts
                  DROP COLUMN published_at, DROP COLUMN publishing_at,
                  DROP COLUMN preview_digest, DROP COLUMN preview_id""")
