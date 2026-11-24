"""Separate, default-off Google Drive and Classroom authorizations."""

from alembic import op

revision = "0023_google_connections"
down_revision = "0022_class_pacing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """CREATE TABLE IF NOT EXISTS google_integration_connections (
               teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
               provider TEXT NOT NULL CHECK (provider IN ('drive', 'classroom')),
               google_subject TEXT NOT NULL,
               email TEXT NOT NULL,
               encrypted_tokens TEXT NOT NULL,
               granted_scopes TEXT[] NOT NULL,
               revision UUID NOT NULL,
               daily_enabled BOOLEAN NOT NULL DEFAULT false,
               timezone TEXT NOT NULL DEFAULT 'UTC',
               status TEXT NOT NULL DEFAULT 'connected' CHECK (status IN ('connected', 'reconnect')),
               last_success_at TIMESTAMPTZ,
               created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
               updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
               PRIMARY KEY (teacher_id, provider)
           )"""
    )
    op.execute(
        """CREATE TABLE IF NOT EXISTS google_integration_oauth_attempts (
               teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
               provider TEXT NOT NULL CHECK (provider IN ('drive', 'classroom')),
               origin TEXT NOT NULL,
               write_requested BOOLEAN NOT NULL DEFAULT false,
               handoff_digest TEXT UNIQUE,
               state_digest TEXT UNIQUE,
               browser_digest TEXT,
               encrypted_verifier TEXT,
               nonce TEXT,
               expires_at TIMESTAMPTZ NOT NULL,
               consumed_at TIMESTAMPTZ,
               PRIMARY KEY (teacher_id, provider)
           )"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS google_integration_oauth_attempts")
    op.execute("DROP TABLE IF EXISTS google_integration_connections")
