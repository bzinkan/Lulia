"""Track teacher-applied group marks and the revisions that Undo may restore."""

from alembic import op

revision = "0074_grade_spreads"
down_revision = "0073_class_summary_readings"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE IF NOT EXISTS grade_spreads (
    spread_id UUID PRIMARY KEY,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    anchor_grade_id UUID NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('paper', 'group')),
    preview TEXT NOT NULL,
    points DECIMAL NOT NULL,
    changes JSONB NOT NULL,
    result JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    undo_result JSONB
);
CREATE INDEX IF NOT EXISTS idx_grade_spreads_scope ON grade_spreads(assignment_id, class_id) WHERE undo_result IS NULL;

ALTER TABLE grades ADD COLUMN IF NOT EXISTS mark_revision UUID NOT NULL DEFAULT gen_random_uuid();

CREATE OR REPLACE FUNCTION revise_grade_mark() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.mark_revision := gen_random_uuid();
    RETURN NEW;
END
$$;

CREATE OR REPLACE TRIGGER grades_mark_revision
BEFORE UPDATE OF points_earned, points_possible, student_response, correct_answer, decided_by, needs_review,
                 teacher_override, ai_points, reason, feedback, read_confidence, criterion_scores
ON grades FOR EACH ROW EXECUTE FUNCTION revise_grade_mark();
""")
    # Older typed copies only stored slide-reader notes in the grade's reason.
    op.execute("""
        WITH notes_by_paper AS (
            SELECT s.submission_id, jsonb_object_agg(g.question_number, to_jsonb(ARRAY[g.reason])) AS notes
              FROM submissions s JOIN grades g ON g.submission_id = s.submission_id
             WHERE s.submission_method = 'classroom_slides' AND g.question_number IS NOT NULL
               AND g.reason ~ 'picture or drawing|outside the answer box|slide is not in|slide more than once|box.s own words|fraction is missing|both contain a final answer'
             GROUP BY s.submission_id
        )
        UPDATE submissions s SET ocr_responses = COALESCE(s.ocr_responses, '{}'::jsonb)
            || jsonb_build_object('notes', notes_by_paper.notes)
          FROM notes_by_paper
         WHERE s.submission_id = notes_by_paper.submission_id
           AND NOT COALESCE(s.ocr_responses ? 'notes', false)
    """)


def downgrade():
    op.execute("DROP TRIGGER grades_mark_revision ON grades")
    op.execute("DROP FUNCTION revise_grade_mark()")
    op.drop_column("grades", "mark_revision")
    op.drop_table("grade_spreads")
