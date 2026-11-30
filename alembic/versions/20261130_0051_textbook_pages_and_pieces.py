"""A textbook's page numbers and each lesson's HMH pieces (Phase 108).

`class_textbook_pages` keeps the student book's page numbers for each lesson, read by the teacher's bookmark
from the Student eBook's own contents pages (never its lessons). `class_textbook_lessons.pieces` keeps the
names of a lesson's HMH pieces with HMH's own label for each (Practice and Homework Journal, Exit Ticket,
Interactive Lesson, ...), so Lulia can suggest the printed or the online ones as the class's teacher uses HMH.
No student data, no lesson text.
"""
from alembic import op

revision = "0051_textbook_pages_and_pieces"
down_revision = "0050_class_textbook_lessons"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE class_textbook_lessons ADD COLUMN IF NOT EXISTS pieces JSONB NOT NULL DEFAULT '[]'::jsonb")
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_textbook_pages (
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            book_id TEXT NOT NULL,
            book_title TEXT NOT NULL,
            unit_number INT NOT NULL,
            unit_name TEXT NOT NULL DEFAULT '',
            lesson_number INT NOT NULL,
            title TEXT NOT NULL,
            first_page INT NOT NULL,
            last_page INT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (class_id, book_id, unit_number, lesson_number)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_textbook_pages")
    op.execute("ALTER TABLE class_textbook_lessons DROP COLUMN IF EXISTS pieces")
