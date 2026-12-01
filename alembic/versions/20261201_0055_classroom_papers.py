"""Student slides turned in on Google Classroom, graded in Lulia (Phase 126).

`classroom_papers` ties one turned-in copy to the paper Lulia graded from it: which Classroom submission it is, when
the file last changed, what was read (a fingerprint of the answers, so unchanged work is not graded again) and the
score last sent back. The student's file and answers are not kept here, and neither is Google's id for the student:
`person_key` is a one-way fingerprint of it, only to remember a student the teacher picked by hand.
"""
from alembic import op

revision = "0055_classroom_papers"
down_revision = "0054_textbook_discipline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS classroom_papers (
            paper_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            course_id TEXT NOT NULL,
            coursework_id TEXT NOT NULL,
            google_submission_id TEXT NOT NULL,
            person_key TEXT NOT NULL,
            file_url TEXT,
            file_modified TEXT,
            content_hash TEXT,
            note TEXT,
            submission_id UUID REFERENCES submissions(submission_id) ON DELETE SET NULL,
            graded_at TIMESTAMPTZ,
            grading_until TIMESTAMPTZ,
            sent_grade NUMERIC,
            sent_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (teacher_id, course_id, coursework_id, google_submission_id)
        )""")
    op.execute("CREATE INDEX IF NOT EXISTS idx_classroom_papers_submission ON classroom_papers (submission_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_classroom_papers_person ON classroom_papers (teacher_id, class_id, person_key)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS classroom_papers")
