"""Standards matcher indexes: trigram index on standards.subject, btree on framework_id.

Revision ID: 0008_standards_match_indexes
Revises: 0007_launch_roadmap
Create Date: 2026-11-06

`GET /api/v1/standards/match` (Print & Go's live standards suggestions) now
scans the whole filtered pool so that its ranking is deterministic, instead of
taking the first 500 rows a parallel seq scan happened to return. `standards`
holds ~1.2M rows and had no index on `subject` or `framework_id`, so that scan
read the full heap on every keystroke (~550 ms warm). With these two indexes
the planner uses a bitmap scan over the subject's rows (~200 ms warm) and the
per-class pool (one state's frameworks + national) comes from the FK index.

Additive and idempotent. scripts/init.sql carries the same objects for fresh
databases, where this revision then no-ops. Building the GIN index on an
existing 1.2M-row table takes ~5 s. If pg_trgm cannot be installed the trigram
index is skipped (the matcher still works, just without the index).
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0008_standards_match_indexes"
down_revision: Union[str, Sequence[str], None] = "0007_launch_roadmap"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            BEGIN
                CREATE EXTENSION IF NOT EXISTS pg_trgm;
            EXCEPTION WHEN OTHERS THEN
                RAISE NOTICE 'pg_trgm unavailable; skipping idx_standards_subject_trgm';
            END;
            IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm') THEN
                CREATE INDEX IF NOT EXISTS idx_standards_subject_trgm
                    ON standards USING gin (subject gin_trgm_ops);
            END IF;
        END
        $$
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_standards_framework_id ON standards (framework_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_standards_framework_id")
    op.execute("DROP INDEX IF EXISTS idx_standards_subject_trgm")
