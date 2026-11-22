"""A grade says why; a submission knows its class and who approved it.

Revision ID: 0015_grade_reasons
Revises: 0014_mastery_submission
Create Date: 2026-11-22

Phase 53. `grades` gains the reason for the teacher, who decided the mark
(rules, model, none, teacher), the score Lulia first gave and how sure the reader
was. `submissions` gains the models that graded it, its own class (a sheet can be
printed for two classes) and its approval, which the next stages fill in.

Additive and idempotent. scripts/init.sql carries the same columns for fresh
databases, where this revision then no-ops.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0015_grade_reasons"
down_revision: Union[str, Sequence[str], None] = "0014_mastery_submission"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    "ALTER TABLE grades ADD COLUMN IF NOT EXISTS reason TEXT",
    "ALTER TABLE grades ADD COLUMN IF NOT EXISTS decided_by VARCHAR",
    "ALTER TABLE grades ADD COLUMN IF NOT EXISTS ai_points DECIMAL",
    "ALTER TABLE grades ADD COLUMN IF NOT EXISTS read_confidence DECIMAL",
    "ALTER TABLE submissions ADD COLUMN IF NOT EXISTS grader JSONB",
    "ALTER TABLE submissions ADD COLUMN IF NOT EXISTS class_id UUID",
    "ALTER TABLE submissions ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP",
    "ALTER TABLE submissions ADD COLUMN IF NOT EXISTS approved_by UUID",
    "CREATE INDEX IF NOT EXISTS idx_submissions_class ON submissions(class_id)",
    "CREATE INDEX IF NOT EXISTS idx_grades_submission ON grades(submission_id)",
)


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_grades_submission")
    op.execute("DROP INDEX IF EXISTS idx_submissions_class")
    for table, column in (("submissions", "approved_by"), ("submissions", "approved_at"), ("submissions", "class_id"),
                          ("submissions", "grader"), ("grades", "read_confidence"), ("grades", "ai_points"),
                          ("grades", "decided_by"), ("grades", "reason")):
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS {column}")
