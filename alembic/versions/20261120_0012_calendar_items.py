"""Teacher calendar (Phase 50): calendar_items.

Revision ID: 0012_calendar_items
Revises: 0011_chat_first_phase4
Create Date: 2026-11-20

`calendar_items` holds what a teacher puts on their own calendar: notes,
reminders, meetings and events, any number per day. Rows belong to the teacher,
not to a class.

`school_calendar` allowed one note per date. Those notes move into
`calendar_items` as notes and the old column is cleared, so running this twice
copies nothing twice. `school_calendar` is created by
scripts/migrate_school_calendar.py at boot, so the move is skipped where the
table does not exist yet.

Additive and idempotent. scripts/init.sql carries the same table for fresh
databases, where this revision then no-ops.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0012_calendar_items"
down_revision: Union[str, Sequence[str], None] = "0011_chat_first_phase4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS calendar_items (
            item_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers ON DELETE CASCADE,
            item_date DATE NOT NULL,
            kind VARCHAR NOT NULL DEFAULT 'note',
            title TEXT NOT NULL,
            details TEXT,
            start_time TIME,
            end_time TIME,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_calendar_items_teacher_date "
        "ON calendar_items(teacher_id, item_date)"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF to_regclass('public.school_calendar') IS NOT NULL THEN
                INSERT INTO calendar_items (teacher_id, item_date, kind, title)
                SELECT sc.teacher_id, sc.date, 'note', sc.notes
                FROM school_calendar sc
                JOIN teachers t ON t.teacher_id = sc.teacher_id
                WHERE sc.notes IS NOT NULL AND btrim(sc.notes) <> '';
                UPDATE school_calendar SET notes = NULL WHERE notes IS NOT NULL;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS calendar_items")
