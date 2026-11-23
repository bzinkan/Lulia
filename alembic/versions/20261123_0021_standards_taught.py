"""Which standards a teacher has marked as taught, per class.

Revision ID: 0021_standards_taught
Revises: 0020_signups_and_access
Create Date: 2026-11-23

Phase 61. A curriculum's progress used to count a standard as covered as soon as a sheet
was made for it. Progress and the class's position now follow this table, which only the
teacher's own tap writes. Nothing is backfilled, because a sheet made is not a lesson taught.

Additive. scripts/init.sql carries the same table for fresh databases.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0021_standards_taught"
down_revision: Union[str, Sequence[str], None] = "0020_signups_and_access"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """CREATE TABLE IF NOT EXISTS class_standards_taught (
               class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
               standard_code VARCHAR NOT NULL,
               taught_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
               taught_by UUID REFERENCES teachers(teacher_id) ON DELETE SET NULL,
               PRIMARY KEY (class_id, standard_code)
           )"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_standards_taught")
