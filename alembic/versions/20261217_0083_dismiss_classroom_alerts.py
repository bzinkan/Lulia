"""Remember a dismissed Slides permission notice for this class and Google connection."""
from alembic import op

revision = "0083_dismiss_classroom_alerts"
down_revision = "0082_automatic_slides"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE public.classes ADD COLUMN slides_notice_dismissed_for uuid")


def downgrade():
    op.execute("ALTER TABLE public.classes DROP COLUMN slides_notice_dismissed_for")
