"""Chat-first Phase 0: full content on assignments, llm_usage, chat_sessions.

Revision ID: 0009_chat_first_phase0
Revises: 0008_standards_match_indexes
Create Date: 2026-11-07

Phase 0 of docs/CHAT_FIRST_PLAN.md. `assignments` gains the columns a stored
artifact needs to be re-rendered or refined without regenerating: the whole
Content Agent JSON (`content_json`), the submitted work order (`work_order`,
which carries the teacher's topic), the pedagogy pack that shaped it
(`pack_id`), which renderer produced the HTML (`renderer`) and a `version`
that refines bump. `llm_usage` holds one row per Claude call (tokens, cache
hits, cost, latency) so cost per artifact is a query. `chat_sessions` is the
table routers/chat.py has always assumed but nothing created.

Additive and idempotent. scripts/init.sql carries the same objects for fresh
databases, where this revision then no-ops.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0009_chat_first_phase0"
down_revision: Union[str, Sequence[str], None] = "0008_standards_match_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE assignments ADD COLUMN IF NOT EXISTS content_json JSONB")
    op.execute("ALTER TABLE assignments ADD COLUMN IF NOT EXISTS work_order JSONB")
    op.execute("ALTER TABLE assignments ADD COLUMN IF NOT EXISTS pack_id VARCHAR")
    op.execute("ALTER TABLE assignments ADD COLUMN IF NOT EXISTS renderer VARCHAR")
    op.execute("ALTER TABLE assignments ADD COLUMN IF NOT EXISTS version INT NOT NULL DEFAULT 1")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS llm_usage (
            usage_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            assignment_id UUID,
            thread_id UUID,
            teacher_id UUID,
            work_order_id VARCHAR,
            agent VARCHAR,
            model VARCHAR NOT NULL,
            input_tokens INT NOT NULL DEFAULT 0,
            output_tokens INT NOT NULL DEFAULT 0,
            cache_read_tokens INT NOT NULL DEFAULT 0,
            cache_write_tokens INT NOT NULL DEFAULT 0,
            cost_usd NUMERIC(10, 6) NOT NULL DEFAULT 0,
            ms INT,
            created_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_llm_usage_assignment ON llm_usage(assignment_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_llm_usage_teacher_created ON llm_usage(teacher_id, created_at DESC)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_sessions (
            session_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID REFERENCES teachers(teacher_id),
            messages JSONB NOT NULL DEFAULT '[]',
            context JSONB NOT NULL DEFAULT '{}',
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_chat_sessions_teacher ON chat_sessions(teacher_id, updated_at DESC)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_chat_sessions_teacher")
    op.execute("DROP TABLE IF EXISTS chat_sessions")
    op.execute("DROP INDEX IF EXISTS idx_llm_usage_teacher_created")
    op.execute("DROP INDEX IF EXISTS idx_llm_usage_assignment")
    op.execute("DROP TABLE IF EXISTS llm_usage")
    for col in ("version", "renderer", "pack_id", "work_order", "content_json"):
        op.execute(f"ALTER TABLE assignments DROP COLUMN IF EXISTS {col}")
