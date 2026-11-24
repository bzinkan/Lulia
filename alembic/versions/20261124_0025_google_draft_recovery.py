"""Record enough metadata to safely review uncertain Classroom drafts."""
from alembic import op

revision = "0025_google_draft_recovery"
down_revision = "0024_google_integration_sync"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE google_classroom_draft_receipts
            ADD COLUMN attempt_id UUID NOT NULL DEFAULT uuid_generate_v4(),
            ADD COLUMN title TEXT,
            ADD COLUMN material JSONB,
            ADD COLUMN updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE google_classroom_draft_receipts
            DROP COLUMN updated_at,
            DROP COLUMN material,
            DROP COLUMN title,
            DROP COLUMN attempt_id
    """)
