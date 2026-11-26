"""Remember when a teacher asks Google for Classroom class lists (Phase 73).

The class-list permission (classroom.rosters.readonly) is asked for only when a
teacher copies class lists, like the draft permission, so the connection attempt
records it beside write_requested.
"""
from alembic import op

revision = "0030_classroom_roster_permission"
down_revision = "0029_classroom_courses_per_class"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE google_integration_oauth_attempts
            ADD COLUMN IF NOT EXISTS roster_requested BOOLEAN NOT NULL DEFAULT FALSE;
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE google_integration_oauth_attempts DROP COLUMN IF EXISTS roster_requested;")
