"""Teacher-owned Google source mappings, recommendation cache, and draft receipts."""
from alembic import op

revision = "0024_google_integration_sync"
down_revision = "0023_google_connections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE google_integration_sources (
            id UUID PRIMARY KEY,
            teacher_id UUID NOT NULL,
            provider TEXT NOT NULL,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            external_id TEXT NOT NULL,
            name TEXT NOT NULL,
            url TEXT NOT NULL,
            version TEXT,
            data JSONB NOT NULL DEFAULT '{}',
            last_success_at TIMESTAMPTZ,
            error TEXT,
            FOREIGN KEY (teacher_id, provider)
                REFERENCES google_integration_connections(teacher_id, provider) ON DELETE CASCADE,
            UNIQUE (teacher_id, provider, class_id, external_id)
        );
        CREATE UNIQUE INDEX google_integration_one_classroom_source
            ON google_integration_sources (teacher_id, class_id) WHERE provider = 'classroom';

        CREATE TABLE google_integration_recommendations (
            id UUID PRIMARY KEY,
            source_id UUID NOT NULL REFERENCES google_integration_sources(id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            provider TEXT NOT NULL,
            dedupe_key TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            detail TEXT NOT NULL,
            url TEXT NOT NULL,
            counts JSONB NOT NULL DEFAULT '{}',
            active BOOLEAN NOT NULL DEFAULT TRUE,
            dismissed_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (source_id, dedupe_key)
        );
        CREATE INDEX google_integration_recommendations_teacher
            ON google_integration_recommendations (teacher_id, class_id, created_at DESC)
            WHERE active AND dismissed_at IS NULL;

        CREATE TABLE google_integration_refresh (
            teacher_id UUID NOT NULL,
            provider TEXT NOT NULL,
            daily_date DATE,
            lease_id UUID,
            lease_until TIMESTAMPTZ,
            PRIMARY KEY (teacher_id, provider),
            FOREIGN KEY (teacher_id, provider)
                REFERENCES google_integration_connections (teacher_id, provider) ON DELETE CASCADE
        );

        CREATE TABLE google_classroom_draft_receipts (
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            google_subject TEXT NOT NULL,
            course_id TEXT NOT NULL,
            assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            version INT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('creating', 'created', 'uncertain')),
            google_draft_id TEXT,
            url TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (teacher_id, google_subject, course_id, assignment_id, version)
        );
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE google_classroom_draft_receipts;
        DROP TABLE google_integration_refresh;
        DROP TABLE google_integration_recommendations;
        DROP TABLE google_integration_sources;
    """)
