"""Feedback on student writing in Google Docs: what the teacher looks for, and each draft with what was sent."""
from alembic import op

revision = "0086_writing_feedback"
down_revision = "0085_join_standards_usage"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        INSERT INTO public.feature_flags (key,name,description,default_enabled,rollout_percentage)
        VALUES ('writing_feedback','Feedback on student writing',
                'Pilot: turned on for one teacher at a time on their page in the console.',false,0)
        ON CONFLICT (key) DO NOTHING;
        CREATE TABLE public.writing_setups (
            setup_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            teacher_id uuid NOT NULL REFERENCES public.teachers ON DELETE CASCADE,
            class_id uuid NOT NULL REFERENCES public.classes ON DELETE CASCADE,
            course_id text NOT NULL,
            coursework_id text NOT NULL,
            settings jsonb NOT NULL,
            given jsonb NOT NULL DEFAULT '[]',
            notice_at timestamptz,
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (teacher_id,class_id,course_id,coursework_id)
        );
        CREATE TABLE public.writing_feedback (
            feedback_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            teacher_id uuid NOT NULL REFERENCES public.teachers ON DELETE CASCADE,
            class_id uuid NOT NULL REFERENCES public.classes ON DELETE CASCADE,
            setup_id uuid NOT NULL REFERENCES public.writing_setups ON DELETE CASCADE,
            google_submission_id text NOT NULL,
            student_id uuid REFERENCES public.students ON DELETE SET NULL,
            file_id text NOT NULL,
            file_modified text,
            band text NOT NULL,
            state text NOT NULL DEFAULT 'drafting' CHECK (state IN
                ('drafting','drafted','read_yourself','sending','sent','taken_back','replaced')),
            busy_until timestamptz,
            comments jsonb NOT NULL DEFAULT '[]',
            passages jsonb NOT NULL DEFAULT '[]',
            drafted_count smallint NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT now(),
            drafted_at timestamptz,
            opened_at timestamptz,
            sent_at timestamptz,
            forgotten_at timestamptz
        );
        CREATE INDEX writing_feedback_copy ON public.writing_feedback (setup_id,google_submission_id,created_at DESC);
        CREATE INDEX writing_feedback_day ON public.writing_feedback (teacher_id,created_at);
        CREATE INDEX writing_feedback_kept ON public.writing_feedback (created_at) WHERE forgotten_at IS NULL;
        CREATE UNIQUE INDEX writing_feedback_one_drafting ON public.writing_feedback (setup_id,google_submission_id)
            WHERE state='drafting';
        CREATE UNIQUE INDEX writing_feedback_one_open ON public.writing_feedback (setup_id,google_submission_id)
            WHERE state IN ('drafted','read_yourself','sending','taken_back');
        ALTER TABLE public.writing_setups ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.writing_feedback ENABLE ROW LEVEL SECURITY;
        CREATE POLICY owner ON public.writing_setups FOR ALL USING (
            teacher_id=security.teacher() AND EXISTS (SELECT 1 FROM public.classes c
                WHERE c.class_id=writing_setups.class_id AND c.teacher_id=security.teacher()));
        CREATE POLICY owner ON public.writing_feedback FOR ALL USING (
            teacher_id=security.teacher() AND EXISTS (SELECT 1 FROM public.writing_setups s
                WHERE s.setup_id=writing_feedback.setup_id AND s.class_id=writing_feedback.class_id
                  AND s.teacher_id=security.teacher()));
        -- The nightly job empties what students wrote and can read none of it. The comments stay, without the
        -- student's words they quote. Two weeks run from sending, or from the draft when it was never sent.
        CREATE FUNCTION security.forget_student_writing() RETURNS integer
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog AS $$
            WITH gone AS (
                UPDATE public.writing_feedback f SET passages='[]', forgotten_at=now(),
                       comments=coalesce((SELECT jsonb_agg(c - 'quote' - 'near' - 'k' - 'p' ORDER BY n)
                                            FROM jsonb_array_elements(f.comments) WITH ORDINALITY AS e(c,n)), '[]')
                 WHERE current_setting('lulia.actor',true)='writing_cleanup' AND f.forgotten_at IS NULL
                   AND coalesce(f.sent_at,f.drafted_at,f.created_at) < now()-interval '14 days'
                RETURNING 1)
            SELECT count(*)::integer FROM gone
        $$;
        REVOKE ALL ON FUNCTION security.forget_student_writing() FROM PUBLIC;
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lulia_runtime') THEN
                GRANT SELECT,INSERT,UPDATE,DELETE ON public.writing_setups, public.writing_feedback TO lulia_runtime;
                GRANT EXECUTE ON FUNCTION security.forget_student_writing() TO lulia_runtime;
            END IF;
        END $$;
    """)


def downgrade():
    op.execute("""
        DROP FUNCTION security.forget_student_writing();
        DROP TABLE public.writing_feedback;
        DROP TABLE public.writing_setups;
        DELETE FROM public.teacher_feature_overrides WHERE flag_key='writing_feedback';
        DELETE FROM public.feature_flags WHERE key='writing_feedback';
    """)
