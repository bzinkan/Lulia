"""Columns the working database gained outside the migrations, so a new database has them too.

Revision ID: 0019_fresh_database_parity
Revises: 0018_lulia_alongside
Create Date: 2026-11-22

Phase 58. Comparing a database built from init.sql and the migrations with the working
one found 21 columns that only the working one had, added over time by scripts or by
hand. Production starts from a blank database, so it needs them. Types and defaults are
copied from the working database, and every statement does nothing where the column
already exists. The search index on standards is built by scripts/prod_seed.py after
the data is loaded.

Downgrade leaves the columns alone, because the working database held them before this
revision and they carry data.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0019_fresh_database_parity"
down_revision: Union[str, Sequence[str], None] = "0018_lulia_alongside"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("assignments", "is_shared", "BOOLEAN DEFAULT FALSE"),
    ("assignments", "original_assignment_id", "UUID"),
    ("assignments", "remix_count", "INTEGER DEFAULT 0"),
    ("assignments", "share_slug", "VARCHAR"),
    ("class_intelligence", "current_calendar_id", "UUID"),
    ("curriculum_calendar", "sort_order", "INTEGER"),
    ("curriculum_calendar", "unit_status", "VARCHAR(20) DEFAULT 'planned'"),
    ("game_players", "luling_id", "UUID"),
    ("interactive_submissions", "luling_id", "UUID"),
    ("invoices", "currency", "VARCHAR DEFAULT 'usd'"),
    ("knowledge_chunks", "alignment_scores", "JSONB DEFAULT '[]'::jsonb"),
    ("knowledge_chunks", "grade_bands", "TEXT[] DEFAULT '{}'::text[]"),
    ("knowledge_chunks", "reading_level", "REAL"),
    ("standards", "description_embedding", "VECTOR(1024)"),
    ("standards", "embedding", "VECTOR(1024)"),
    ("teachers", "custom_voice_id", "VARCHAR"),
    ("teachers", "trial_ends_at", "TIMESTAMP"),
    ("teachers", "years_teaching", "INTEGER"),
    ("tts_usage", "tts_provider", "VARCHAR DEFAULT 'polly'"),
    ("videos", "tts_provider", "VARCHAR DEFAULT 'polly'"),
    ("videos", "voice_was_cloned", "BOOLEAN DEFAULT FALSE"),
)

SHARE_SLUG_UNIQUE = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'assignments_share_slug_key') THEN
        ALTER TABLE assignments ADD CONSTRAINT assignments_share_slug_key UNIQUE (share_slug);
    END IF;
END $$
"""


def upgrade() -> None:
    for table, column, definition in COLUMNS:
        op.execute(f'ALTER TABLE "{table}" ADD COLUMN IF NOT EXISTS "{column}" {definition}')
    op.execute(SHARE_SLUG_UNIQUE)


def downgrade() -> None:
    """Nothing to undo: these columns predate this revision on the working database."""
