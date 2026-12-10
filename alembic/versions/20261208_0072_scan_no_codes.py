"""A stack the teacher says is not Lulia sheets is not searched for damaged codes.

``scan_batches.no_codes`` is the teacher's word that a scanned stack is a publisher's worksheet or one of their
own. While it is true, a page with no code is known in a moment: a whole Lulia code is still read, but the slow
searches for a damaged code and for Lulia's corner marks are left out. Empty means the teacher has not said so,
which is what every stack before this was, and what an earlier API writes.
"""
from alembic import op

revision = "0072_scan_no_codes"
down_revision = "0071_plain_scans"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE scan_batches ADD COLUMN IF NOT EXISTS no_codes BOOLEAN")


def downgrade():
    op.drop_column("scan_batches", "no_codes")
