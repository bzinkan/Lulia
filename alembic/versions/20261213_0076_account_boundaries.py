"""Deny private rows without a transaction-scoped principal.

The schema owner runs migrations and offline repairs. The non-owning API role
cannot disable these policies. STABLE helpers read transaction-local settings.
"""
from alembic import op
from sqlalchemy import text

revision = "0076_account_boundaries"
down_revision = "0075_billing_isolation"
branch_labels = None
depends_on = None

# Deliberately enumerated. A schema addition must be reviewed before the API
# receives grants. No unclassified table gets blanket runtime privileges.
PUBLIC = set("""announcements feature_flags hotspot_diagrams lulings openstax_catalog
platform_settings prebuilt_activities standards standards_crosswalks standards_frameworks""".split())
INTERNAL = {"events", "processed_webhooks", "admin_audit_log"}
EXCLUDED = {"alembic_version", "schema_migrations"}
OWNED = set("""accommodation_profiles announcement_dismissals assignment_events assignments
browser_pilot_tasks calendar_items chat_sessions class_games class_growth_reports
class_lesson_days class_lesson_standards class_lesson_textbook class_textbook_lessons
class_textbook_pages class_textbook_standards class_week_recaps class_year_plans
classes classroom_papers content_flags content_quality_scores create_threads credit_accounts
credit_transactions_v2 custom_templates game_sessions_v2 generation_history
google_classroom_draft_receipts google_exports google_integration_connections
google_integration_oauth_attempts google_integration_recommendations google_integration_refresh
google_integration_sources grade_spreads gradebook_columns gradebook_comments gradebook_marks
gradebook_settings gradebook_terms humanities_private_sources interactive_activities
invoices knowledge_sources lesson_plan_templates lesson_plans llm_usage lulia_items lulia_usage
misconception_events password_resets practice_memory_events practice_memory_preferences
reteach_recommendations scan_batches scan_devices school_calendar school_gradebook_classes
school_gradebook_sends share_links sheet_codes short_clips signup_requests site_work_results
standard_activity_log student_accommodations student_practice_plans subscription_history
support_tickets system_errors teacher_courses teacher_dna_summaries teacher_feature_overrides
teacher_images teacher_themes teachers tts_usage videos""".split())
CLASS = set("""analytics_snapshots class_intelligence class_pacing_maps class_point_awards
class_standards_taught class_summary_readings classroom_turn_ins curriculum_calendar
school_gradebook_rows standard_mastery_history students submissions""".split())
# Rows without their own teacher column follow a parent protected by a policy.
PARENT = {
    "assignment_reuses": ("assignments", "assignment_id"),
    "class_growth_members": ("class_growth_reports", "id", "report_id"),
    "course_standard_selections": ("teacher_courses", "course_id"),
    "credit_transactions": ("credit_accounts", "account_id"),
    "grades": ("submissions", "submission_id"),
    "grading_results": ("assignments", "assignment_id"),
    "interactive_submissions": ("interactive_activities", "activity_id"),
    "student_responses": ("interactive_activities", "activity_id"),
    "knowledge_chunks": ("knowledge_sources", "source_id"),
    "scan_files": ("scan_batches", "batch_id"),
    "scan_pages": ("scan_batches", "batch_id"),
    "student_mastery": ("students", "student_id"),
    "student_practice_checks": ("student_practice_plans", "id", "plan_id"),
    "ticket_replies": ("support_tickets", "ticket_id"),
    "video_standards": ("videos", "video_id"),
    **{table: ("browser_pilot_tasks", "task_id") for table in (
        "browser_pilot_materials", "browser_site_plans", "browser_site_runs",
        "browser_task_timing", "optionc_grade_runs")},
    **{table: ("game_sessions_v2", "session_id") for table in ("game_players", "game_results")},
}

ACTOR = "current_setting('lulia.actor', true)"
USER = "security.teacher()"
RESOURCE = "current_setting('lulia.resource', true)"
SYSTEM = "'00000000-0000-0000-0000-000000000000'::uuid"


def _class(table):
    return (f"EXISTS (SELECT 1 FROM public.classes c WHERE c.class_id={table}.class_id "
            f"AND c.teacher_id={USER})")


def _private(table, columns):
    if table in OWNED:
        expr = f"teacher_id={USER}"
        if table != "classes" and "class_id" in columns:
            expr += f" AND (class_id IS NULL OR {_class(table)})"
        return expr
    if table in CLASS:
        return _class(table)
    if table == "game_sessions":
        return f"host_teacher_id={USER}"
    parent, key, *other = PARENT[table]
    fk = other[0] if other else key
    owner = f" AND p.teacher_id={USER}" if parent in OWNED else ""
    return f"EXISTS (SELECT 1 FROM public.{parent} p WHERE p.{key}={table}.{fk}{owner})"


def _policy(table, name, condition, *, read_only=False, check=None):
    # Names and SQL fragments are fixed in this migration, never request values.
    op.execute(f'CREATE POLICY "{name}" ON public.{table} FOR '
               + ("SELECT" if read_only else "ALL") + f' USING ({condition})'
               + ("" if read_only else f' WITH CHECK ({check or condition})'))


def upgrade():
    op.execute("""
        ALTER TABLE public.standards ADD COLUMN IF NOT EXISTS embedding VECTOR(1024);
        ALTER TABLE public.knowledge_chunks ADD COLUMN IF NOT EXISTS reading_level REAL,
            ADD COLUMN IF NOT EXISTS grade_bands TEXT[] DEFAULT '{}',
            ADD COLUMN IF NOT EXISTS alignment_scores JSONB DEFAULT '[]';
        CREATE TABLE IF NOT EXISTS public.openstax_catalog (
            id SERIAL PRIMARY KEY, repository_name TEXT NOT NULL, book_uuid TEXT NOT NULL,
            book_slug TEXT NOT NULL UNIQUE, style TEXT, license TEXT,
            last_synced_at TIMESTAMP DEFAULT NOW());
        CREATE SCHEMA IF NOT EXISTS security;
        REVOKE ALL ON SCHEMA security FROM PUBLIC;
        CREATE FUNCTION security.teacher() RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT CASE WHEN current_setting('lulia.actor',true)='teacher'
                THEN NULLIF(current_setting('lulia.teacher_id',true),'')::uuid END
        $$;
        CREATE FUNCTION security.customer_owner(customer text)
        RETURNS TABLE (teacher_id uuid) LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog AS $$
            SELECT t.teacher_id FROM public.teachers t WHERE t.stripe_customer_id=customer LIMIT 2
        $$;
        CREATE FUNCTION security.bump_public_use(item uuid)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            UPDATE public.assignments SET use_count=coalesce(use_count,0)+1
             WHERE assignment_id=item AND visibility='public' AND status='complete'
               AND security.teacher() IS NOT NULL;
            RETURN FOUND;
        END $$;
        CREATE FUNCTION security.pair_device(code text, digest text)
        RETURNS uuid LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
            UPDATE public.scan_devices SET token_hash=digest, pairing_code=NULL,
                   pairing_expires=NULL, paired_at=now()
              WHERE pairing_code=code AND pairing_expires>now() AND NOT revoked
                AND token_hash IS NULL RETURNING device_id
        $$;
        REVOKE ALL ON ALL FUNCTIONS IN SCHEMA security FROM PUBLIC;
    """)
    columns = {}
    for table, col in op.get_bind().execute(text(
            "SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='public'")):
        columns.setdefault(table, set()).add(col)
    private = OWNED | CLASS | set(PARENT) | {"game_sessions"}
    # Evaluate the view with the runtime user's row policies, never the owner's.
    op.execute("ALTER VIEW public.assignment_class_uses SET (security_invoker = true)")
    for table in sorted(private & columns.keys()):
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        _policy(table, "owner", _private(table, columns[table]))
        _policy(table, "administrator", f"{ACTOR}='admin'")
    for table in ("teachers", "password_resets", "signup_requests", "teacher_feature_overrides",
                  "credit_accounts"):
        _policy(table, "account_entry", f"{ACTOR}='identity'")
    # Privileged lifecycle jobs cannot act as other users in normal requests.
    for actor, tables in {
        "google_refresh": ["google_integration_connections", "google_integration_refresh"],
        "analytics": ["credit_transactions_v2", "game_results"],
        "planning": ["classes", "teachers", "class_week_recaps"],
    }.items():
        for table in tables:
            _policy(table, actor, f"{ACTOR}='{actor}'", read_only=True)
    _policy("scan_pages", "scan_cleanup", f"{ACTOR}='scan_cleanup'")
    for table in ("announcements", "feature_flags", "platform_settings", "prebuilt_activities"):
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        _policy(table, "catalog_read", "true", read_only=True)
        _policy(table, "catalog_edit", f"{ACTOR}='admin'")
    op.execute("ALTER TABLE public.admin_audit_log ENABLE ROW LEVEL SECURITY")
    _policy("admin_audit_log", "audit_read", f"{ACTOR}='admin'", read_only=True)
    op.execute("CREATE POLICY audit_append ON public.admin_audit_log FOR INSERT WITH CHECK (true)")
    _policy("scan_devices", "paired_device", f"{ACTOR}='device' AND token_hash={RESOURCE} AND NOT revoked")
    _policy("interactive_activities", "student_play",
            f"{ACTOR}='activity' AND activity_id::text={RESOURCE} AND status='live' "
            "AND (expires_at IS NULL OR expires_at>now())", read_only=True)
    for table in ("interactive_submissions", "student_responses"):
        op.execute(f"CREATE POLICY submit ON public.{table} FOR INSERT WITH CHECK "
                   f"({ACTOR}='activity' AND activity_id::text={RESOURCE} AND EXISTS "
                   f"(SELECT 1 FROM public.interactive_activities a WHERE a.activity_id={table}.activity_id))")
    _policy("assignments", "community", f"{USER} IS NOT NULL AND visibility='public' AND status='complete'", read_only=True)
    _policy("videos", "catalog", f"{USER} IS NOT NULL AND scope='public'", read_only=True)
    _policy("knowledge_sources", "public_books",
            f"teacher_id={SYSTEM} AND class_id IS NULL AND upload_lane IN "
            "('openstax','oer_textbook','libretexts','loc','teacher_reference')", read_only=True)
    _policy("knowledge_chunks", "public_books", "EXISTS (SELECT 1 FROM public.knowledge_sources s "
            f"WHERE s.source_id=knowledge_chunks.source_id AND s.teacher_id={SYSTEM})", read_only=True)
    for table in ("accommodation_profiles", "lesson_plan_templates", "teacher_themes"):
        _policy(table, "defaults", f"{USER} IS NOT NULL AND teacher_id IS NULL", read_only=True)
    # The bootstrap script creates the login with no table privileges. Only
    # classified tables receive explicit grants. Recheck coverage in CI.
    if op.get_bind().execute(text("SELECT 1 FROM pg_roles WHERE rolname='lulia_runtime'")).scalar():
        grant_runtime(op.get_bind(), set(columns))


def grant_runtime(conn, available):
    execute = lambda sql: conn.execute(text(sql))
    execute("GRANT USAGE ON SCHEMA public, security TO lulia_runtime")
    execute("GRANT SELECT ON public.assignment_class_uses TO lulia_runtime")
    execute("GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA security TO lulia_runtime")
    runtime = (OWNED | CLASS | set(PARENT) | {"game_sessions"}) & available
    execute("GRANT SELECT,INSERT ON public.admin_audit_log, public.processed_webhooks TO lulia_runtime")
    execute("GRANT SELECT ON public.events TO lulia_runtime")
    execute("GRANT INSERT, UPDATE, DELETE ON public.announcements, public.feature_flags, "
            "public.platform_settings, public.prebuilt_activities TO lulia_runtime")
    execute("GRANT SELECT, INSERT, UPDATE, DELETE ON " +
            ", ".join("public." + t for t in sorted(runtime)) + " TO lulia_runtime")
    execute("GRANT SELECT ON " + ", ".join("public." + t for t in sorted(PUBLIC & available)) + " TO lulia_runtime")
    execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO lulia_runtime")


def downgrade():
    raise RuntimeError("Do not remove isolation during rollback. Deploy a policy-compatible application.")
