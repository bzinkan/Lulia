"""Scope a reviewed state edition without discarding saved public references."""
from alembic import op

revision = "0084_state_list_switch"
down_revision = "0083_dismiss_classroom_alerts"
branch_labels = None
depends_on = None


def upgrade():
    # No rewrite of the existing catalog. NULL leaves pre-switch reads unchanged.
    op.execute("""
        ALTER TABLE public.standards ADD COLUMN catalog_grades smallint
            CHECK (catalog_grades BETWEEN 0 AND 8191);
        ALTER TABLE public.standards_frameworks ADD COLUMN superseded_by uuid
            REFERENCES public.standards_frameworks(framework_id)
            CHECK (superseded_by IS NULL OR
                   (tier = 'state' AND uploaded_by IS NULL AND superseded_by <> framework_id));
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM public.standards_frameworks WHERE superseded_by IS NOT NULL) THEN
                RAISE EXCEPTION 'Undo reviewed list switches before removing catalog routing';
            END IF;
        END $$;
        ALTER TABLE public.standards_frameworks DROP COLUMN superseded_by;
        ALTER TABLE public.standards DROP COLUMN catalog_grades;
    """)
