"""Explicit per-class consent for direct Google Forms submission checks."""
from alembic import op

revision = "0081_form_watches"
down_revision = "0080_classroom_watches"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE public.classes ADD COLUMN forms_watch_enabled boolean NOT NULL DEFAULT false;
        ALTER TABLE public.classroom_watches ADD COLUMN form_id text;
    """)


def downgrade():
    op.execute("""
        UPDATE public.classroom_watches SET snapshot='{}',version=gen_random_uuid(),
            attempted_at=NULL,last_checked=NULL,failed=false WHERE form_id IS NOT NULL;
        ALTER TABLE public.classroom_watches DROP COLUMN form_id;
        ALTER TABLE public.classes DROP COLUMN forms_watch_enabled;
    """)
