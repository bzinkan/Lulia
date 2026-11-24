"""Files Lulia saved into a teacher's Google Drive (Docs, Sheets, Slides, Forms).

One row per file: which sheet, slide deck or class it came from, which Google
account holds it, and its link. A Google Form's student link is kept too, so a
Classroom draft can attach it. The files belong to the teacher in Google; these
rows are only pointers, and nothing student-identifying is stored here.
"""
from alembic import op

revision = "0026_google_exports"
down_revision = "0025_google_draft_recovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS google_exports (
            export_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            class_id UUID REFERENCES classes(class_id) ON DELETE CASCADE,
            kind VARCHAR(16) NOT NULL CHECK (kind IN ('doc', 'slides', 'sheet', 'form')),
            variant VARCHAR(16) NOT NULL DEFAULT 'student',
            version INT,
            google_subject VARCHAR(255),
            google_file_id VARCHAR(255) NOT NULL,
            url TEXT NOT NULL,
            responder_url TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CHECK (assignment_id IS NOT NULL OR class_id IS NOT NULL)
        )
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_google_exports_assignment
            ON google_exports (teacher_id, assignment_id, kind, created_at DESC)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_google_exports_class
            ON google_exports (teacher_id, class_id, kind, created_at DESC)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS google_exports")
