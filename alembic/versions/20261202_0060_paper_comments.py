"""Comments for the student on a marked paper (Phase 137).

`grades.comment` is what the student will read: the teacher's own, or Lulia's draft when the teacher asked for one
(`comment_by`). `comment_basis` is the mark it was written for, so a comment that no longer fits the mark is noticed.
`gradebook_settings.paper_comments` is the class's switch; with it off nothing is shown and nothing is drafted.
`grades.feedback` is not used: it holds a copy of the teacher-only reason.
"""
from alembic import op

revision = "0060_paper_comments"
down_revision = "0059_scan_check"
branch_labels = None
depends_on = None

STATEMENTS = (
    "ALTER TABLE grades ADD COLUMN IF NOT EXISTS comment TEXT",
    "ALTER TABLE grades ADD COLUMN IF NOT EXISTS comment_by VARCHAR",
    "ALTER TABLE grades ADD COLUMN IF NOT EXISTS comment_basis VARCHAR",
    "ALTER TABLE gradebook_settings ADD COLUMN IF NOT EXISTS paper_comments BOOLEAN NOT NULL DEFAULT true",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("ALTER TABLE gradebook_settings DROP COLUMN IF EXISTS paper_comments")
    op.execute("ALTER TABLE grades DROP COLUMN IF EXISTS comment_basis")
    op.execute("ALTER TABLE grades DROP COLUMN IF EXISTS comment_by")
    op.execute("ALTER TABLE grades DROP COLUMN IF EXISTS comment")
