"""Feedback from teachers: what kind a message is and which part of Lulia it is about."""
from alembic import op

revision = "0087_product_feedback"
down_revision = "0086_writing_feedback"
branch_labels = None
depends_on = None


def upgrade():
    # A feedback message is a support_tickets row (category 'feedback'), so the row policies of
    # 0076 already keep it to its teacher and the console. Only its details are new.
    op.execute("""
        ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS details jsonb NOT NULL DEFAULT '{}';
        CREATE INDEX IF NOT EXISTS idx_support_tickets_inbox
            ON public.support_tickets (category, status, updated_at DESC);
    """)


def downgrade():
    op.execute("""
        DROP INDEX IF EXISTS public.idx_support_tickets_inbox;
        ALTER TABLE public.support_tickets DROP COLUMN IF EXISTS details;
    """)
