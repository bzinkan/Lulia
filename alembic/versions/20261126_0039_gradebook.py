"""The gradebook (Phase 89).

`gradebook_settings` holds a class's weights and counting rules, `gradebook_terms`
a teacher's quarters, `gradebook_columns` a sheet column's settings or a column the
teacher added, and `gradebook_marks` what the teacher typed: a score, excused or
missing. Scanned papers and their grades stay where they are.
"""
from alembic import op

revision = "0039_gradebook"
down_revision = "0038_teacher_practice_sites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS gradebook_settings (
            class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            weighted BOOLEAN NOT NULL DEFAULT false,
            weights JSONB NOT NULL DEFAULT '{}'::jsonb,
            exit_tickets_count BOOLEAN NOT NULL DEFAULT false,
            missing_counts_zero BOOLEAN NOT NULL DEFAULT false,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS gradebook_terms (
            term_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            name VARCHAR(40) NOT NULL,
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            CHECK (end_date >= start_date)
        )""")
    op.execute("CREATE INDEX IF NOT EXISTS idx_gradebook_terms_teacher ON gradebook_terms (teacher_id, start_date)")
    op.execute("""
        CREATE TABLE IF NOT EXISTS gradebook_columns (
            column_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            title VARCHAR(120),
            category VARCHAR(20),
            points_possible DECIMAL,
            due_date DATE,
            hidden BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (class_id, assignment_id)
        )""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS gradebook_marks (
            mark_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            column_id UUID NOT NULL REFERENCES gradebook_columns(column_id) ON DELETE CASCADE,
            student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            status VARCHAR(10) NOT NULL CHECK (status IN ('score', 'excused', 'missing')),
            points DECIMAL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (column_id, student_id)
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS gradebook_marks")
    op.execute("DROP TABLE IF EXISTS gradebook_columns")
    op.execute("DROP TABLE IF EXISTS gradebook_terms")
    op.execute("DROP TABLE IF EXISTS gradebook_settings")
