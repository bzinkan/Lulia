"""Make public student editions independent of private assignment rows.

Only explicitly reviewed publications or the offline repair create editions.
Removing the public flag or deleting a worksheet withdraws it immediately.
"""
from alembic import op


revision = "0077_community_worksheets"
down_revision = "0076_account_boundaries"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        DROP POLICY community ON public.assignments;
        DROP FUNCTION security.bump_public_use(uuid);

        CREATE TABLE public.community_worksheets (
            assignment_id uuid PRIMARY KEY REFERENCES public.assignments(assignment_id) ON DELETE CASCADE,
            edition uuid NOT NULL DEFAULT gen_random_uuid(),
            title text NOT NULL,
            grade_level text,
            subject text,
            standard_codes text[] NOT NULL DEFAULT '{}',
            material jsonb NOT NULL CHECK (
                jsonb_typeof(material) = 'object'
                AND (material - ARRAY['questions','instructions','directions','sources','passage']) = '{}'::jsonb
                AND material ? 'questions' AND jsonb_typeof(material->'questions') = 'array'
            ),
            use_count integer NOT NULL DEFAULT 0,
            shared_at timestamp NOT NULL DEFAULT now()
        );
        ALTER TABLE public.community_worksheets ENABLE ROW LEVEL SECURITY;
        CREATE POLICY published ON public.community_worksheets FOR SELECT
            USING (security.teacher() IS NOT NULL);
        CREATE POLICY publish ON public.community_worksheets FOR INSERT WITH CHECK (
            EXISTS (SELECT 1 FROM public.assignments a WHERE a.assignment_id=community_worksheets.assignment_id
                    AND a.teacher_id=security.teacher() AND a.visibility='public' AND a.status='complete')
        );
        CREATE POLICY withdraw ON public.community_worksheets FOR DELETE USING (
            EXISTS (SELECT 1 FROM public.assignments a WHERE a.assignment_id=community_worksheets.assignment_id
                    AND a.teacher_id=security.teacher())
        );

        CREATE FUNCTION security.sync_publication() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            IF NEW.visibility IS DISTINCT FROM 'public' OR NEW.status IS DISTINCT FROM 'complete'
                OR OLD.teacher_id IS DISTINCT FROM NEW.teacher_id THEN
                DELETE FROM public.community_worksheets WHERE assignment_id=OLD.assignment_id;
            ELSIF OLD.use_count IS DISTINCT FROM NEW.use_count THEN
                UPDATE public.community_worksheets SET use_count=NEW.use_count
                WHERE assignment_id=NEW.assignment_id;
            END IF;
            RETURN NULL;
        END $$;
        REVOKE ALL ON FUNCTION security.sync_publication() FROM PUBLIC;
        CREATE TRIGGER sync_publication AFTER UPDATE OF visibility, status, teacher_id, use_count
            ON public.assignments FOR EACH ROW EXECUTE FUNCTION security.sync_publication();

        -- Serialize with a withdrawal or republication, then check the exact edition.
        -- The API uses the author only for the creator's credit transaction.
        CREATE FUNCTION security.adopt_worksheet(item uuid, published_edition uuid)
        RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE author uuid;
        BEGIN
            IF security.teacher() IS NULL THEN RETURN NULL; END IF;
            SELECT teacher_id INTO author FROM public.assignments
             WHERE assignment_id=item AND visibility='public' AND status='complete'
               AND teacher_id <> security.teacher() FOR UPDATE;
            IF author IS NULL OR NOT EXISTS (
                SELECT 1 FROM public.community_worksheets
                 WHERE assignment_id=item AND edition=published_edition
            ) THEN RETURN NULL; END IF;
            UPDATE public.assignments SET use_count=use_count+1 WHERE assignment_id=item;
            RETURN author;
        END $$;
        REVOKE ALL ON FUNCTION security.adopt_worksheet(uuid, uuid) FROM PUBLIC;
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lulia_runtime') THEN
                GRANT SELECT, INSERT, DELETE ON public.community_worksheets TO lulia_runtime;
                GRANT EXECUTE ON FUNCTION security.adopt_worksheet(uuid, uuid) TO lulia_runtime;
            END IF;
        END $$;
    """)


def downgrade():
    raise RuntimeError("Do not restore cross-account reads. Deploy a policy-compatible application.")
