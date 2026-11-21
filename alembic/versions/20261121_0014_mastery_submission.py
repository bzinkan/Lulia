"""Mastery rows remember the submission that wrote them.

Revision ID: 0014_mastery_submission
Revises: 0013_lulia_scan
Create Date: 2026-11-21

A re-scan replaces a student's earlier scanned copy (Lulia Scan). The grades go
with the submission, and so must the mastery rows it wrote, or a copy scanned
twice counts twice. Rows written before this revision keep a NULL here.

Additive and idempotent. scripts/init.sql carries the same column for fresh
databases, where this revision then no-ops.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0014_mastery_submission"
down_revision: Union[str, Sequence[str], None] = "0013_lulia_scan"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    "ALTER TABLE student_mastery ADD COLUMN IF NOT EXISTS submission_id UUID",
    "CREATE INDEX IF NOT EXISTS idx_student_mastery_submission ON student_mastery(submission_id)",
)


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_student_mastery_submission")
    op.execute("ALTER TABLE student_mastery DROP COLUMN IF EXISTS submission_id")
