"""The practice sites a teacher added for Next Week (Phase 82).

`teachers.practice_sites` holds the teacher's own list, e.g. [{"id": "ixl"},
{"id": "own:reflex", "name": "Reflex"}]. Nothing is on it until the teacher adds a site.
"""
from alembic import op

revision = "0038_teacher_practice_sites"
down_revision = "0037_drive_reread_unit_guides"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE teachers ADD COLUMN IF NOT EXISTS practice_sites JSONB NOT NULL DEFAULT '[]'::jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE teachers DROP COLUMN IF EXISTS practice_sites")
