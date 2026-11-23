"""Who may use Lulia: account status, Google identity, sign-up requests.

Revision ID: 0020_signups_and_access
Revises: 0019_fresh_database_parity
Create Date: 2026-11-22

Phase 59. `teachers.account_status` replaces the old trick of writing 'suspended' into
`auth_provider`, which nothing ever checked. `google_sub` is Google's permanent id for a
person, so a changed email can never move an account. `signup_requests` holds people who
asked to join and have no account yet; a teacher row is only made once they are allowed
in. `platform_settings` holds the switch that opens sign-ups to everyone.

Additive. scripts/init.sql carries the same objects for fresh databases.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0020_signups_and_access"
down_revision: Union[str, Sequence[str], None] = "0019_fresh_database_parity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS account_status VARCHAR NOT NULL DEFAULT 'active'",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS suspended_at TIMESTAMPTZ",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS suspended_reason TEXT",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS google_sub VARCHAR",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS google_hd VARCHAR",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS last_active_at TIMESTAMPTZ",
    """UPDATE teachers
          SET account_status = 'suspended', suspended_at = COALESCE(suspended_at, NOW()), auth_provider = 'email'
        WHERE auth_provider = 'suspended'""",
    """DO $$
       BEGIN
           IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'teachers_account_status_check') THEN
               ALTER TABLE teachers ADD CONSTRAINT teachers_account_status_check
                   CHECK (account_status IN ('active', 'suspended'));
           END IF;
       END $$""",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_teachers_google_sub ON teachers (google_sub) WHERE google_sub IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS idx_teachers_last_active ON teachers (last_active_at DESC)",
    """CREATE TABLE IF NOT EXISTS signup_requests (
           request_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
           email VARCHAR NOT NULL UNIQUE,
           name VARCHAR,
           google_sub VARCHAR,
           status VARCHAR NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'declined')),
           source VARCHAR NOT NULL DEFAULT 'google' CHECK (source IN ('google', 'invite')),
           note TEXT,
           attempts INT NOT NULL DEFAULT 1,
           requested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
           last_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
           decided_at TIMESTAMPTZ,
           decided_by VARCHAR,
           teacher_id UUID REFERENCES teachers(teacher_id) ON DELETE SET NULL
       )""",
    "CREATE INDEX IF NOT EXISTS idx_signup_requests_status ON signup_requests (status, requested_at DESC)",
    """CREATE TABLE IF NOT EXISTS platform_settings (
           key VARCHAR PRIMARY KEY,
           value JSONB NOT NULL,
           updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
           updated_by VARCHAR
       )""",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS platform_settings")
    op.execute("DROP TABLE IF EXISTS signup_requests")
    op.execute("DROP INDEX IF EXISTS idx_teachers_last_active")
    op.execute("DROP INDEX IF EXISTS idx_teachers_google_sub")
    op.execute("ALTER TABLE teachers DROP CONSTRAINT IF EXISTS teachers_account_status_check")
    op.execute("UPDATE teachers SET auth_provider = 'suspended' WHERE account_status = 'suspended'")
    for column in ("last_active_at", "google_hd", "google_sub", "suspended_reason", "suspended_at", "account_status"):
        op.execute(f"ALTER TABLE teachers DROP COLUMN IF EXISTS {column}")
