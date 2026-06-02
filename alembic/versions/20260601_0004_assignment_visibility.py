"""Add visibility/sharing columns to assignments (community library).

Revision ID: 0004_assignment_visibility
Revises: 0003_credit_txns_v2
Create Date: 2026-06-01

Lets a teacher share an AI-generated assignment to the community (free-share,
Plan A). Mirrors the videos `scope` pattern but on assignments:
  - visibility: 'private' (default) | 'class' | 'public'
  - shared_at:  when it was made public
  - use_count:  popularity + the future credit-reward signal
  - source_assignment_id: provenance when a teacher copies a community item
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0004_assignment_visibility"
down_revision: Union[str, Sequence[str], None] = "0003_credit_txns_v2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE assignments
            ADD COLUMN IF NOT EXISTS visibility VARCHAR NOT NULL DEFAULT 'private',
            ADD COLUMN IF NOT EXISTS shared_at TIMESTAMP,
            ADD COLUMN IF NOT EXISTS use_count INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS source_assignment_id UUID
        """
    )
    # Partial index for the community browse (only public, complete rows).
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_assignments_public "
        "ON assignments (visibility, created_at DESC) WHERE visibility = 'public'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_assignments_public")
    op.execute(
        """
        ALTER TABLE assignments
            DROP COLUMN IF EXISTS visibility,
            DROP COLUMN IF EXISTS shared_at,
            DROP COLUMN IF EXISTS use_count,
            DROP COLUMN IF EXISTS source_assignment_id
        """
    )
