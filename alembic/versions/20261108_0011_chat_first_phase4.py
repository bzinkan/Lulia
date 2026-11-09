"""Chat-first Phase 4: assignment_events.

Revision ID: 0011_chat_first_phase4
Revises: 0010_chat_first_phase2
Create Date: 2026-11-08

Phase 4 of docs/CHAT_FIRST_PLAN.md. `assignment_events` records what happened to
a sheet after it existed (shelf copy taken, PDF or PowerPoint built, filed under
a class, problem reported, answer key checked) so the Create metrics can answer
time to first print, shelf-hit rate and 7-day return from real rows.

Additive and idempotent. scripts/init.sql carries the same objects for fresh
databases, where this revision then no-ops.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0011_chat_first_phase4"
down_revision: Union[str, Sequence[str], None] = "0010_chat_first_phase2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS assignment_events (
            event_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            assignment_id UUID,
            teacher_id UUID,
            kind VARCHAR NOT NULL,
            meta JSONB NOT NULL DEFAULT '{}',
            created_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_assignment_events_teacher "
        "ON assignment_events(teacher_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_assignment_events_assignment "
        "ON assignment_events(assignment_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS assignment_events")
