"""Chat-first Phase 2: create_threads and assignments.stage.

Revision ID: 0010_chat_first_phase2
Revises: 0009_chat_first_phase0
Create Date: 2026-11-08

Phase 2 of docs/CHAT_FIRST_PLAN.md. `create_threads` holds a teacher's Create
conversations (messages, the context the orchestrator derived, and the
artifacts each thread produced) so a teacher can come back to Tuesday's sheet.
`assignments.stage` is written by the durable generation steps (brief,
writing, checking, rendering) so the Create page can show progress instead of
a spinner; it is NULL once the row is complete or failed.

Additive and idempotent. scripts/init.sql carries the same objects for fresh
databases, where this revision then no-ops.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0010_chat_first_phase2"
down_revision: Union[str, Sequence[str], None] = "0009_chat_first_phase0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE assignments ADD COLUMN IF NOT EXISTS stage VARCHAR")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS create_threads (
            thread_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID REFERENCES classes(class_id) ON DELETE SET NULL,
            title VARCHAR,
            messages JSONB NOT NULL DEFAULT '[]',
            context JSONB NOT NULL DEFAULT '{}',
            artifact_ids UUID[] NOT NULL DEFAULT '{}',
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_create_threads_teacher "
        "ON create_threads(teacher_id, updated_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS create_threads")
    op.execute("ALTER TABLE assignments DROP COLUMN IF EXISTS stage")
