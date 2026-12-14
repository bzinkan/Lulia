"""Claim a Google handoff once without exposing the account directory or tokens."""
from alembic import op

revision = "0078_google_handoff"
down_revision = "0077_community_worksheets"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE public.google_integration_oauth_attempts ADD COLUMN session_digest text;

        -- No dashboard headers are available on browser navigations. Only the
        -- exact expiring capability can advance its one pending attempt.
        CREATE FUNCTION security.google_begin(
            p_provider text, p_handoff text, p_session text, p_state text, p_browser text,
            p_verifier text, p_nonce text, p_seconds integer
        ) RETURNS TABLE(write_requested boolean, roster_requested boolean)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            UPDATE public.google_integration_oauth_attempts AS a
               SET handoff_digest=NULL, state_digest=p_state, browser_digest=p_browser,
                   encrypted_verifier=p_verifier, nonce=p_nonce,
                   expires_at=now() + p_seconds * interval '1 second'
              FROM public.teachers AS t
             WHERE a.teacher_id=t.teacher_id AND t.account_status='active'
               AND a.provider=p_provider AND a.handoff_digest=p_handoff
               AND a.session_digest IS NOT DISTINCT FROM p_session
               AND a.consumed_at IS NULL AND a.expires_at>now()
               AND p_seconds BETWEEN 1 AND 600
            RETURNING a.write_requested, a.roster_requested
        $$;
        CREATE FUNCTION security.google_consume(p_provider text, p_state text, p_browser text)
        RETURNS TABLE(teacher_id uuid, provider text, state_digest text, origin text,
                      write_requested boolean, roster_requested boolean,
                      encrypted_verifier text, nonce text, session_digest text)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            UPDATE public.google_integration_oauth_attempts AS a
               SET consumed_at=now()
              FROM public.teachers AS t
             WHERE a.teacher_id=t.teacher_id AND t.account_status='active'
               AND a.provider=p_provider AND a.state_digest=p_state AND a.browser_digest=p_browser
               AND a.handoff_digest IS NULL AND a.consumed_at IS NULL AND a.expires_at>now()
            RETURNING a.teacher_id, a.provider, a.state_digest, a.origin, a.write_requested,
                      a.roster_requested, a.encrypted_verifier, a.nonce, a.session_digest
        $$;

        -- Discovery only needs schedule fields. Remove access to entire rows,
        -- including encrypted credentials, even for the scheduler actor.
        DROP POLICY IF EXISTS google_refresh ON public.google_integration_connections;
        DROP POLICY IF EXISTS google_refresh ON public.google_integration_refresh;
        DROP POLICY IF EXISTS google_refresh ON public.teachers;
        CREATE FUNCTION security.google_schedules()
        RETURNS TABLE(teacher_id uuid, provider text, timezone text, daily_date date)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT c.teacher_id, c.provider, c.timezone, r.daily_date
              FROM public.google_integration_connections c
              JOIN public.teachers t ON t.teacher_id=c.teacher_id
              LEFT JOIN public.google_integration_refresh r
                ON r.teacher_id=c.teacher_id AND r.provider=c.provider
             WHERE current_setting('lulia.actor', true)='google_refresh'
               AND t.account_status='active' AND c.daily_enabled AND c.status='connected'
        $$;

        REVOKE ALL ON FUNCTION security.google_begin(text,text,text,text,text,text,text,integer),
            security.google_consume(text,text,text), security.google_schedules() FROM PUBLIC;
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lulia_runtime') THEN
                GRANT EXECUTE ON FUNCTION security.google_begin(text,text,text,text,text,text,text,integer),
                    security.google_consume(text,text,text), security.google_schedules() TO lulia_runtime;
            END IF;
        END $$;
    """)


def downgrade():
    raise RuntimeError("Do not restore cross-account access to Google credentials.")
