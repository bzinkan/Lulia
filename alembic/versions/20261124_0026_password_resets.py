"""Email and password sign-in in production: reset links and ended sessions.

Revision ID: 0026_password_resets
Revises: 0025_google_draft_recovery
Create Date: 2026-11-24

Phase 65. `password_resets` holds one row per emailed reset link. Only a SHA-256 of the
link's token is stored, so a copy of the database cannot be used to reset a password.
`teachers.sessions_valid_after` ends every session token issued before a password change
or reset. `teachers.email_verified_at` records that the person proved they read the
address, through Google or a reset link; an unproven password is removed when Google
later signs in with the same address.

Additive. scripts/init.sql carries the same objects for fresh databases.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0026_password_resets"
down_revision: Union[str, Sequence[str], None] = "0025_google_draft_recovery"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS sessions_valid_after TIMESTAMPTZ",
    "ALTER TABLE teachers ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMPTZ",
    # Google proved these addresses when the person signed in.
    """UPDATE teachers SET email_verified_at = COALESCE(last_active_at, NOW())
        WHERE google_sub IS NOT NULL AND email_verified_at IS NULL""",
    """CREATE TABLE IF NOT EXISTS password_resets (
           token_hash VARCHAR(64) PRIMARY KEY,
           teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
           created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
           expires_at TIMESTAMPTZ NOT NULL,
           used_at TIMESTAMPTZ
       )""",
    "CREATE INDEX IF NOT EXISTS idx_password_resets_teacher ON password_resets (teacher_id, created_at DESC)",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS password_resets")
    for column in ("password_changed_at", "sessions_valid_after", "email_verified_at"):
        op.execute(f"ALTER TABLE teachers DROP COLUMN IF EXISTS {column}")
