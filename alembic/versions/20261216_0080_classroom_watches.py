"""Optional Classroom turn-in checks. Only the owner can see submission status."""
from alembic import op

revision = "0080_classroom_watches"
down_revision = "0079_class_game_formats"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE public.classes ADD COLUMN classroom_watch_enabled boolean NOT NULL DEFAULT false;
        CREATE TABLE public.classroom_watches (
            watch_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            teacher_id uuid NOT NULL,
            class_id uuid NOT NULL,
            provider text NOT NULL DEFAULT 'classroom' CHECK (provider='classroom'),
            course_id text NOT NULL,
            coursework_id text NOT NULL,
            assignment_id uuid NOT NULL REFERENCES public.assignments ON DELETE CASCADE,
            title text NOT NULL,
            since_at timestamptz,
            until_at timestamptz,
            attempted_at timestamptz,
            last_checked timestamptz,
            failed boolean NOT NULL DEFAULT false,
            version uuid NOT NULL DEFAULT gen_random_uuid(),
            snapshot jsonb NOT NULL DEFAULT '{}',
            UNIQUE (teacher_id,class_id,course_id,coursework_id),
            FOREIGN KEY (teacher_id,provider,class_id,course_id)
                REFERENCES public.google_integration_sources (teacher_id,provider,class_id,external_id)
                ON DELETE CASCADE
        );
        CREATE INDEX classroom_watches_due ON public.classroom_watches (attempted_at,until_at)
            WHERE until_at IS NOT NULL;
        ALTER TABLE public.classroom_watches ENABLE ROW LEVEL SECURITY;
        CREATE POLICY owner ON public.classroom_watches FOR ALL USING (
            teacher_id=security.teacher()
            AND EXISTS (SELECT 1 FROM public.classes c
                WHERE c.class_id=classroom_watches.class_id AND c.teacher_id=security.teacher())
            AND EXISTS (SELECT 1 FROM public.assignments a
                WHERE a.assignment_id=classroom_watches.assignment_id AND a.teacher_id=security.teacher())
        );
        -- As in 0078, the scheduling actor can discover only who is due.
        CREATE FUNCTION security.classroom_watch_teachers() RETURNS TABLE(teacher_id uuid)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT w.teacher_id FROM public.classroom_watches w
              JOIN public.classes c ON c.class_id=w.class_id AND c.teacher_id=w.teacher_id
              JOIN public.teachers t ON t.teacher_id=c.teacher_id
              JOIN public.google_integration_connections g ON g.teacher_id=w.teacher_id AND g.provider=w.provider
             WHERE current_setting('lulia.actor',true)='google_refresh'
               AND t.account_status='active' AND g.status='connected'
               AND c.classroom_watch_enabled AND c.archived_at IS NULL AND w.until_at>now()
               AND (w.attempted_at IS NULL OR w.attempted_at<=now()-interval '1 hour')
             GROUP BY w.teacher_id ORDER BY min(coalesce(w.attempted_at,w.since_at)), w.teacher_id
        $$;
        REVOKE ALL ON FUNCTION security.classroom_watch_teachers() FROM PUBLIC;
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lulia_runtime') THEN
                GRANT SELECT,INSERT,UPDATE,DELETE ON public.classroom_watches TO lulia_runtime;
                GRANT EXECUTE ON FUNCTION security.classroom_watch_teachers() TO lulia_runtime;
            END IF;
        END $$;
    """)


def downgrade():
    op.execute("""
        DROP FUNCTION security.classroom_watch_teachers();
        DROP TABLE public.classroom_watches;
        ALTER TABLE public.classes DROP COLUMN classroom_watch_enabled;
    """)
