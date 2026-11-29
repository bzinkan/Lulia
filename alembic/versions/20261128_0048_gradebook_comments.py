"""Report comments in the gradebook (Phase 102).

`gradebook_comments` holds the comment a teacher keeps for a student and term (a NULL term is the
whole year), and whether it began as Lulia's suggestion. `gradebook_settings.suggest_comments` lets a
class turn the suggestions off.
"""
from alembic import op

revision = "0048_gradebook_comments"
down_revision = "0047_school_gradebook"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE gradebook_settings ADD COLUMN IF NOT EXISTS suggest_comments BOOLEAN NOT NULL DEFAULT true")
    op.execute("""
        CREATE TABLE IF NOT EXISTS gradebook_comments (
            comment_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            term_id UUID REFERENCES gradebook_terms(term_id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            suggested BOOLEAN NOT NULL DEFAULT false,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
    op.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_gradebook_comments_student_term
                  ON gradebook_comments (class_id, student_id, COALESCE(term_id, '00000000-0000-0000-0000-000000000000'::uuid))""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS gradebook_comments")
    op.execute("ALTER TABLE gradebook_settings DROP COLUMN IF EXISTS suggest_comments")
