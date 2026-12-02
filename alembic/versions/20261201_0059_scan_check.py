"""A scanned stack is checked before it is graded (Phase 133).

`scan_files.reading` keeps what was read off each page of a file (its code and where the page lies), so a file added
later does not make the others be read again. `scan_batches.checked` is the report the teacher sees before anything is
graded, emptied once it is; `sides` is how the second pass of a one-sided scanner came out. `scan_pages` says which
file and page of it a page was.
"""
from alembic import op

revision = "0059_scan_check"
down_revision = "0058_textbook_standards"
branch_labels = None
depends_on = None

STATEMENTS = (
    "ALTER TABLE scan_files ADD COLUMN IF NOT EXISTS reading JSONB",
    "ALTER TABLE scan_batches ADD COLUMN IF NOT EXISTS checked JSONB",
    "ALTER TABLE scan_batches ADD COLUMN IF NOT EXISTS sides VARCHAR",
    "ALTER TABLE scan_pages ADD COLUMN IF NOT EXISTS file_id UUID",
    "ALTER TABLE scan_pages ADD COLUMN IF NOT EXISTS file_page INTEGER",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("ALTER TABLE scan_pages DROP COLUMN IF EXISTS file_page")
    op.execute("ALTER TABLE scan_pages DROP COLUMN IF EXISTS file_id")
    op.execute("ALTER TABLE scan_batches DROP COLUMN IF EXISTS sides")
    op.execute("ALTER TABLE scan_batches DROP COLUMN IF EXISTS checked")
    op.execute("ALTER TABLE scan_files DROP COLUMN IF EXISTS reading")
