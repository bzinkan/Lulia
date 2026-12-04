"""Who turned a Classroom assignment in, as Lulia last saw it (Phase 159).

`classroom_turn_ins` keeps, for each student of a class and a sheet graded from Google Classroom, whether the
student had turned it in the last time Lulia asked Classroom (when the teacher opened the assignment's copies, or
one student's copy from the gradebook). The gradebook reads it: a student who turned it in but whose copy Lulia
has not graded yet is not missing. Only Lulia's own student id is kept: no name, no Google id, no file.
"""
from alembic import op

revision = "0064_classroom_turn_ins"
down_revision = "0063_class_game_kind"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS classroom_turn_ins (
            assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            turned_in BOOLEAN NOT NULL,
            seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (assignment_id, class_id, student_id)
        )""")
    op.execute("CREATE INDEX IF NOT EXISTS idx_classroom_turn_ins_class ON classroom_turn_ins (class_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS classroom_turn_ins")
