"""Lulia Scan stage 1: roster, sheet codes, scan batches, scan devices.

Revision ID: 0013_lulia_scan
Revises: 0011_chat_first_phase4
Create Date: 2026-11-21

Stage 1 of docs/LULIA_SCAN_PLAN.md. A printed sheet carries a code that says
which assignment (and, on a personal copy, which student) it is, so a scanned
stack can grade itself.

NOTE: `0012_calendar_items` (the week calendar, pull request 17) also revises
0011. Whichever of the two lands second must point its `down_revision` at the
other, or Alembic will see two heads.

Additive and idempotent. scripts/init.sql carries the same objects for fresh
databases, where this revision then no-ops.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0013_lulia_scan"
down_revision: Union[str, Sequence[str], None] = "0011_chat_first_phase4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS students (
        student_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
        class_number INTEGER NOT NULL,
        display_name VARCHAR,
        active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMP DEFAULT NOW(),
        UNIQUE (class_id, class_number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sheet_codes (
        code VARCHAR(16) PRIMARY KEY,
        teacher_id UUID NOT NULL,
        assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
        version INTEGER NOT NULL DEFAULT 1,
        class_id UUID,
        student_id UUID REFERENCES students(student_id) ON DELETE SET NULL,
        pages INTEGER,
        meta JSONB NOT NULL DEFAULT '{}',
        created_at TIMESTAMP DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_sheet_codes_assignment ON sheet_codes(assignment_id, version)",
    """
    CREATE TABLE IF NOT EXISTS scan_devices (
        device_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        teacher_id UUID NOT NULL,
        name VARCHAR,
        pairing_code VARCHAR(12),
        pairing_expires TIMESTAMP,
        token_hash VARCHAR(64),
        paired_at TIMESTAMP,
        last_seen_at TIMESTAMP,
        revoked BOOLEAN NOT NULL DEFAULT false,
        created_at TIMESTAMP DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_scan_devices_token ON scan_devices(token_hash)",
    """
    CREATE TABLE IF NOT EXISTS scan_batches (
        batch_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        teacher_id UUID NOT NULL,
        class_id UUID,
        assignment_id UUID,
        device_id UUID,
        source VARCHAR NOT NULL DEFAULT 'upload',
        status VARCHAR NOT NULL DEFAULT 'open',
        summary JSONB NOT NULL DEFAULT '{}',
        created_at TIMESTAMP DEFAULT NOW(),
        completed_at TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_scan_batches_teacher ON scan_batches(teacher_id, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS scan_files (
        file_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        batch_id UUID NOT NULL REFERENCES scan_batches(batch_id) ON DELETE CASCADE,
        seq INTEGER NOT NULL DEFAULT 0,
        storage_key VARCHAR NOT NULL,
        filename VARCHAR,
        content_type VARCHAR,
        created_at TIMESTAMP DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS scan_pages (
        page_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        batch_id UUID NOT NULL REFERENCES scan_batches(batch_id) ON DELETE CASCADE,
        seq INTEGER NOT NULL DEFAULT 0,
        code VARCHAR(16),
        page_number INTEGER,
        page_count INTEGER,
        assignment_id UUID,
        student_id UUID,
        class_number INTEGER,
        status VARCHAR NOT NULL DEFAULT 'matched',
        note VARCHAR,
        storage_key VARCHAR,
        submission_id UUID,
        created_at TIMESTAMP DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_scan_pages_batch ON scan_pages(batch_id, seq)",
)


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    for table in ("scan_pages", "scan_files", "scan_batches", "scan_devices", "sheet_codes", "students"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
