"""Read linked Drive files once more with the Phase 74 readers.

Pacing sheets with the teacher's own column names, a title row or dates, and
school calendars, were read before Lulia understood them. Clearing the version
makes the next check read each file again; the last good data and check time stay
until that read succeeds (as in 0028).
"""
from alembic import op

revision = "0031_drive_reread_pacing"
down_revision = "0030_classroom_roster_permission"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE google_integration_sources SET version = NULL WHERE provider = 'drive' AND version IS NOT NULL;")


def downgrade() -> None:
    pass
