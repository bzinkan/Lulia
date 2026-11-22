"""Every paper knows its class, and a stuck stack can be noticed.

Revision ID: 0016_class_on_every_paper
Revises: 0015_grade_reasons
Create Date: 2026-11-22

Phase 54. One sheet can be printed for two classes, so a paper's class can no
longer be read from its assignment. Existing submissions are backfilled from the
student, then from the code the page carried, and only then from the sheet, because
an assignment can be re-filed after its papers were graded. `scan_batches.heartbeat_at`
shows that a batch is still being worked on.

Additive and idempotent. scripts/init.sql carries the same column and index.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0016_class_on_every_paper"
down_revision: Union[str, Sequence[str], None] = "0015_grade_reasons"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    "ALTER TABLE scan_batches ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMP",
    "CREATE INDEX IF NOT EXISTS idx_sheet_codes_class ON sheet_codes(class_id)",
    """UPDATE submissions s SET class_id = st.class_id
       FROM students st
       WHERE s.class_id IS NULL AND s.student_id = st.student_id""",
    """UPDATE submissions s SET class_id = c.class_id
       FROM scan_pages p JOIN sheet_codes c ON c.code = p.code
       WHERE s.class_id IS NULL AND p.submission_id = s.submission_id AND c.class_id IS NOT NULL""",
    """UPDATE submissions s SET class_id = a.class_id
       FROM assignments a
       WHERE s.class_id IS NULL AND a.assignment_id = s.assignment_id AND a.class_id IS NOT NULL""",
)


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_sheet_codes_class")
    op.execute("ALTER TABLE scan_batches DROP COLUMN IF EXISTS heartbeat_at")
