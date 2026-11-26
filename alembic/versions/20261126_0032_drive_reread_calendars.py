"""Read linked Drive files once more, so school calendars are found (Phase 79).

Phase 74 recognised a school calendar only by four dates written like "Sep 7"
or "9/7"; calendars written "September 7th" were read as lesson plans instead.
Clearing the version makes the next check read each file again with the wider
rule; a file found to be a calendar loses the lesson-plan passages kept from it.
"""
from alembic import op

revision = "0032_drive_reread_calendars"
down_revision = "0031_drive_reread_pacing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE google_integration_sources SET version = NULL WHERE provider = 'drive' AND version IS NOT NULL;")


def downgrade() -> None:
    pass
