"""Add class_id to generation_history (per-class no-repeat scoping).

Revision ID: 0002_genhist_class_id
Revises: 0001_billing_lifetime_cols
Create Date: 2026-05-31

The no-repeat dedup (query_history / build_exclusion_prompt) was scoped to
teacher_id only, so a teacher's 6th-grade Science generations suppressed new
5th-grade Math content. Add class_id so the exclusion list can scope per class
(the teacher's intended isolated environment). Nullable + a btree index for the
dedup lookup. Existing rows stay NULL (they age out of the 6-month window).
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0002_genhist_class_id"
down_revision: Union[str, Sequence[str], None] = "0001_billing_lifetime_cols"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE generation_history ADD COLUMN IF NOT EXISTS class_id UUID")
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_generation_history_class "
        "ON generation_history (class_id, created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_generation_history_class")
    op.execute("ALTER TABLE generation_history DROP COLUMN IF EXISTS class_id")
