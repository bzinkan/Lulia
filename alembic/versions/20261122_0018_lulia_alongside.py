"""Lulia alongside the teacher: the Waiting list, the teacher's timezone, prepared drafts.

Revision ID: 0018_lulia_alongside
Revises: 0017_approve_grades
Create Date: 2026-11-22

Phase 57. `lulia_items` is the Waiting for you list: what the watchers found, what the
teacher did with it, and a key that stops the same thing being raised twice.
`lulia_usage` holds the per-teacher limits (ask box calls a day, prepared drafts a
week) as counters a single UPDATE can take from. `assignments.prepared_at` / `kept_at`
mark a draft Lulia prepared without being asked, which counts for nothing until kept.

Additive. scripts/init.sql carries the same objects for fresh databases.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0018_lulia_alongside"
down_revision: Union[str, Sequence[str], None] = "0017_approve_grades"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS timezone VARCHAR",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS lulia_checked_at TIMESTAMPTZ",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS lulia_prepare_drafts BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE assignments ADD COLUMN IF NOT EXISTS prepared_at TIMESTAMPTZ",
    "ALTER TABLE assignments ADD COLUMN IF NOT EXISTS kept_at TIMESTAMPTZ",
    """CREATE TABLE IF NOT EXISTS lulia_items (
        item_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
        class_id UUID REFERENCES classes(class_id) ON DELETE CASCADE,
        kind VARCHAR NOT NULL,
        repeat_key VARCHAR NOT NULL,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        note_line TEXT,
        action JSONB NOT NULL DEFAULT '{}',
        facts JSONB NOT NULL DEFAULT '{}',
        rank INTEGER NOT NULL DEFAULT 100,
        status VARCHAR NOT NULL DEFAULT 'open',
        snooze_until DATE,
        draft_assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE SET NULL,
        draft_thread_id UUID,
        draft_by VARCHAR,
        draft_claimed_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (teacher_id, repeat_key)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_lulia_items_list ON lulia_items(teacher_id, status, rank)",
    """CREATE TABLE IF NOT EXISTS lulia_usage (
        teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
        period DATE NOT NULL,
        kind VARCHAR NOT NULL,
        used INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (teacher_id, period, kind)
    )""",
)


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS lulia_usage")
    op.execute("DROP TABLE IF EXISTS lulia_items")
    op.execute("ALTER TABLE assignments DROP COLUMN IF EXISTS kept_at")
    op.execute("ALTER TABLE assignments DROP COLUMN IF EXISTS prepared_at")
    op.execute("ALTER TABLE teachers DROP COLUMN IF EXISTS lulia_prepare_drafts")
    op.execute("ALTER TABLE teachers DROP COLUMN IF EXISTS lulia_checked_at")
    op.execute("ALTER TABLE teachers DROP COLUMN IF EXISTS timezone")
