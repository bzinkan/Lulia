"""Read linked Drive files once more, so unit guides are found (Phase 81).

A pacing sheet with one row a unit (unit number, name, lessons, days) had no
lesson column, so Phase 74 to 80 read it as nothing. Clearing the version makes
the next check read each file again; a file read since 0032 is read once more.
"""
from alembic import op

revision = "0033_drive_reread_unit_guides"
down_revision = "0032_drive_reread_calendars"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE google_integration_sources SET version = NULL WHERE provider = 'drive' AND version IS NOT NULL;")


def downgrade() -> None:
    pass
