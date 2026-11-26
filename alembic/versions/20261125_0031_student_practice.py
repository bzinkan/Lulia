"""Teacher-saved individual practice plans and optional class-scoped tool use."""
from alembic import op

revision = "0031_student_practice"
down_revision = "0030_classroom_publication"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE student_practice_plans (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            operation_id UUID NOT NULL,
            provider TEXT NOT NULL CHECK (provider IN ('ixl','quill')),
            skill TEXT NOT NULL,
            practice_ref VARCHAR(120) NOT NULL,
            evidence_kind TEXT NOT NULL CHECK (evidence_kind IN ('export','diagnostic')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            teacher_confirmed_at TIMESTAMPTZ,
            UNIQUE (teacher_id,class_id,operation_id)
        );
        CREATE INDEX student_practice_by_class ON student_practice_plans(teacher_id,class_id,created_at DESC);
        CREATE TABLE practice_memory_preferences (
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            PRIMARY KEY (teacher_id,class_id)
        );
        CREATE TABLE practice_memory_events (
            teacher_id UUID NOT NULL,
            class_id UUID NOT NULL,
            event_id UUID NOT NULL,
            provider TEXT NOT NULL,
            kind TEXT NOT NULL,
            host VARCHAR(253),
            CHECK ((provider='site' AND kind='practice_verified' AND host IS NOT NULL)
                OR (provider IN ('ixl','quill') AND kind IN ('report_reviewed','material_created','student_plan_reviewed')
                    AND host IS NULL)),
            day DATE NOT NULL,
            PRIMARY KEY (teacher_id,class_id,event_id),
            FOREIGN KEY (teacher_id,class_id) REFERENCES practice_memory_preferences ON DELETE CASCADE
        );
        CREATE INDEX practice_memory_by_day ON practice_memory_events(teacher_id,class_id,day);
    """)


def downgrade():
    op.execute("DROP TABLE practice_memory_events, practice_memory_preferences, student_practice_plans")
