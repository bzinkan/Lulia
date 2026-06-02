"""Enforce one share-use reward per (content, adopter) at the DB layer.

Revision ID: 0005_share_reward_unique
Revises: 0004_assignment_visibility
Create Date: 2026-06-01

reward_share_use() (tools/credit_manager.py) dedupes share-use credit rewards via
reference_id = '{source_assignment_id}:{using_teacher_id}', so a creator earns at
most one credit per (content, adopter) pair. A SELECT ... FOR UPDATE on the
creator row already serializes this in app code; this PARTIAL UNIQUE index makes
the guarantee DB-enforced (correct regardless of transaction isolation or future
refactors) — a concurrent insert that races past the in-app dedupe SELECT hits a
unique violation instead of double-crediting.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0005_share_reward_unique"
down_revision: Union[str, Sequence[str], None] = "0004_assignment_visibility"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_share_reward_ref "
        "ON credit_transactions_v2 (reference_id) WHERE type = 'share_reward'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_share_reward_ref")
