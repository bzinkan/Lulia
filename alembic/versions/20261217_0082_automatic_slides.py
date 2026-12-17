"""Automatic checks for graded Slides, with consent tied to the teacher's Drive grant."""
from alembic import op

revision = "0082_automatic_slides"
down_revision = "0081_form_watches"
branch_labels = None
depends_on = None


def _discovery(automatic):
    # Preserve the existing scheduler grant. A scheduler still sees only due teacher IDs.
    enabled = "c.classroom_watch_enabled AND w.until_at>now()"
    due = "w.attempted_at IS NULL OR w.attempted_at<=now()-interval '1 hour'"
    if automatic:
        enabled += """ OR (w.slides_auto AND w.since_at IS NOT NULL AND EXISTS (
            SELECT 1 FROM public.google_integration_connections d WHERE d.teacher_id=w.teacher_id
              AND d.provider='drive' AND d.status='connected' AND d.google_subject=g.google_subject
              AND d.slides_consent_at IS NOT NULL))"""
        due += " OR w.slides_cursor>0"
    op.execute(f"""
        CREATE OR REPLACE FUNCTION security.classroom_watch_teachers() RETURNS TABLE(teacher_id uuid)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT w.teacher_id FROM public.classroom_watches w
              JOIN public.classes c ON c.class_id=w.class_id AND c.teacher_id=w.teacher_id
              JOIN public.teachers t ON t.teacher_id=c.teacher_id
              JOIN public.google_integration_connections g ON g.teacher_id=w.teacher_id AND g.provider=w.provider
             WHERE current_setting('lulia.actor',true)='google_refresh'
               AND t.account_status='active' AND g.status='connected' AND c.archived_at IS NULL
               AND ({enabled}) AND ({due})
             GROUP BY w.teacher_id ORDER BY min(coalesce(w.attempted_at,w.since_at)), w.teacher_id
        $$;
    """)


def upgrade():
    op.execute("""
        ALTER TABLE public.google_integration_connections ADD COLUMN slides_consent_at timestamptz;
        ALTER TABLE public.classroom_turn_ins ADD COLUMN slides_ready boolean NOT NULL DEFAULT false;
        ALTER TABLE public.classroom_watches
            ADD COLUMN slides_auto boolean NOT NULL DEFAULT false,
            ADD COLUMN slides_cursor integer NOT NULL DEFAULT 0 CHECK (slides_cursor>=0);
        CREATE INDEX classroom_slides_due ON public.classroom_watches (teacher_id,attempted_at)
            WHERE slides_auto AND since_at IS NOT NULL;

        -- Only linked assignments with a real graded Slides paper. Forms also use
        -- classroom_papers, including when the same worksheet has several exports.
        INSERT INTO public.classroom_watches AS w
            (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at,slides_auto)
        SELECT DISTINCT ON (p.teacher_id,p.class_id,p.course_id,p.coursework_id)
               p.teacher_id,p.class_id,p.course_id,p.coursework_id,p.assignment_id,
               coalesce(a.title,'Classroom assignment'),min(p.graded_at),true
          FROM public.classroom_papers p JOIN public.assignments a USING (teacher_id,assignment_id)
          JOIN public.google_integration_sources s ON s.teacher_id=p.teacher_id AND s.class_id=p.class_id
              AND s.provider='classroom' AND s.external_id=p.course_id
         WHERE p.submission_id IS NOT NULL AND p.graded_at IS NOT NULL
           AND (p.file_url LIKE 'https://docs.google.com/presentation/%%'
                OR (p.file_url IS NULL AND (a.output_template_id='own_slides'
                    AND coalesce(a.content_json->'own_slides'->>'kind','slides')<>'form'
                    OR EXISTS (SELECT 1 FROM public.google_exports x WHERE x.teacher_id=p.teacher_id
                        AND x.assignment_id=p.assignment_id AND x.kind='slides'))))
         GROUP BY p.teacher_id,p.class_id,p.course_id,p.coursework_id,p.assignment_id,a.title
         ORDER BY p.teacher_id,p.class_id,p.course_id,p.coursework_id,max(p.graded_at) DESC
        ON CONFLICT (teacher_id,class_id,course_id,coursework_id) DO UPDATE
            SET slides_auto=true, since_at=coalesce(w.since_at,excluded.since_at),
                version=gen_random_uuid()
          WHERE w.assignment_id=excluded.assignment_id AND w.form_id IS NULL;
    """)
    _discovery(True)


def downgrade():
    _discovery(False)
    op.execute("""
        DELETE FROM public.classroom_watches WHERE slides_auto AND until_at IS NULL;
        UPDATE public.classroom_watches SET snapshot='{}',version=gen_random_uuid(),attempted_at=NULL
            WHERE slides_auto;
        ALTER TABLE public.classroom_watches DROP COLUMN slides_auto, DROP COLUMN slides_cursor;
        ALTER TABLE public.classroom_turn_ins DROP COLUMN slides_ready;
        ALTER TABLE public.google_integration_connections DROP COLUMN slides_consent_at;
    """)
