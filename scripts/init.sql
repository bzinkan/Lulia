-- Lulia Database Initialization
-- Runs on first startup via Docker entrypoint

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ============================================
-- TEACHERS & CLASSES
-- ============================================
CREATE TABLE teachers (
    teacher_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR NOT NULL UNIQUE,
    name VARCHAR NOT NULL,
    auth_provider VARCHAR DEFAULT 'email',  -- 'email' or 'google'
    google_credentials_encrypted TEXT,
    subjects JSONB DEFAULT '[]',
    grade_levels JSONB DEFAULT '[]',
    state_code VARCHAR(2),
    dashboard_layout VARCHAR DEFAULT 'subject_grid',  -- 'subject_grid' or 'period_list'
    design_theme VARCHAR DEFAULT 'modern_clean',
    notification_prefs JSONB DEFAULT '{"email": true, "push": false, "badge": true}',
    auto_plan_enabled BOOLEAN DEFAULT false,
    auto_plan_days JSONB DEFAULT '["mon","tue","wed","thu","fri"]',
    freshness_window_months INT DEFAULT 6,
    -- Auth + onboarding (Phase: email/password signup + onboarding wizard)
    password_hash TEXT,
    onboarding_complete BOOLEAN DEFAULT false,
    -- Who may be here (Phase 59). google_sub is Google's permanent id for the person.
    account_status VARCHAR NOT NULL DEFAULT 'active' CONSTRAINT teachers_account_status_check
        CHECK (account_status IN ('active', 'suspended')),
    suspended_at TIMESTAMPTZ,
    suspended_reason TEXT,
    google_sub VARCHAR,
    google_hd VARCHAR,
    last_active_at TIMESTAMPTZ,
    -- Password sign-in (Phase 65): a proven address, and the moment older sessions ended.
    email_verified_at TIMESTAMPTZ,
    sessions_valid_after TIMESTAMPTZ,
    password_changed_at TIMESTAMPTZ,
    school_name VARCHAR,          -- captured in the onboarding "School info" step
    -- Billing / credits (Phase 15: Stripe). These were added to the app code in
    -- Phase 15 but never to the schema; consolidated here so fresh installs work.
    -- tier: 'free' | 'plus' | 'pro' | 'max' | 'custom'
    tier VARCHAR DEFAULT 'free',
    credit_balance INT NOT NULL DEFAULT 25,          -- monthly allotment, resets each cycle
    credits_purchased INT NOT NULL DEFAULT 0,        -- one-time packs, never expire
    clip_previews_used_this_month INT NOT NULL DEFAULT 0,
    subscription_status VARCHAR,                     -- 'active' | 'canceled' | 'past_due' | NULL
    stripe_customer_id VARCHAR,
    stripe_subscription_id VARCHAR,
    stripe_subscription_created BIGINT,
    stripe_credited_period_start BIGINT,
    tier_started_at TIMESTAMP,                       -- when the current tier began
    lifetime_credits_purchased INT NOT NULL DEFAULT 0,  -- cumulative purchased credits
    lifetime_revenue_cents INT NOT NULL DEFAULT 0,   -- cumulative revenue from this teacher
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE UNIQUE INDEX uq_teacher_stripe_customer ON teachers (stripe_customer_id) WHERE stripe_customer_id IS NOT NULL;
CREATE UNIQUE INDEX uq_teacher_stripe_subscription ON teachers (stripe_subscription_id) WHERE stripe_subscription_id IS NOT NULL;

CREATE TABLE classes (
    class_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers ON DELETE CASCADE,
    name VARCHAR NOT NULL,
    subject VARCHAR NOT NULL,
    grade_level VARCHAR NOT NULL,
    school_year VARCHAR NOT NULL,
    period VARCHAR,
    google_classroom_course_id VARCHAR,
    class_code VARCHAR UNIQUE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- THREE-TIER STANDARDS
-- ============================================
CREATE TABLE standards_frameworks (
    framework_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR NOT NULL,
    tier VARCHAR NOT NULL,  -- 'custom', 'state', 'national'
    state_code VARCHAR,
    authority VARCHAR,
    subjects_covered JSONB,
    grade_range VARCHAR,
    is_active BOOLEAN DEFAULT true,
    priority INT NOT NULL,  -- 1=custom, 2=state, 3=national
    uploaded_by UUID REFERENCES teachers,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE standards (
    standard_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    framework_id UUID REFERENCES standards_frameworks ON DELETE CASCADE,
    parent_id UUID REFERENCES standards,
    code VARCHAR NOT NULL,
    description TEXT NOT NULL,
    grade_level VARCHAR,
    subject VARCHAR,
    domain VARCHAR,
    cluster VARCHAR,
    cognitive_level VARCHAR
);

-- /standards/match filters 1.2M rows by subject (ILIKE) and, per class, by
-- framework; without these it is a full heap scan on every keystroke.
-- Mirrors alembic revision 0008_standards_match_indexes.
CREATE INDEX IF NOT EXISTS idx_standards_subject_trgm ON standards USING gin (subject gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_standards_framework_id ON standards (framework_id);

CREATE TABLE standards_crosswalks (
    crosswalk_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source_standard_id UUID REFERENCES standards,
    target_standard_id UUID REFERENCES standards,
    confidence FLOAT,
    mapping_type VARCHAR,
    auto_suggested BOOLEAN DEFAULT true,
    educator_approved BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- RAG KNOWLEDGE BASE
-- ============================================
CREATE TABLE knowledge_sources (
    source_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers ON DELETE CASCADE,
    name VARCHAR NOT NULL,
    file_type VARCHAR NOT NULL,
    original_path VARCHAR NOT NULL,
    subject VARCHAR,
    grade_level VARCHAR,
    unit VARCHAR,
    standards_covered JSONB DEFAULT '[]',
    upload_lane VARCHAR NOT NULL,  -- 'materials' or 'curriculum'
    chunk_count INT DEFAULT 0,
    processing_status VARCHAR DEFAULT 'pending',
    uploaded_at TIMESTAMP DEFAULT NOW(),
    processed_at TIMESTAMP
);

CREATE TABLE knowledge_chunks (
    chunk_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source_id UUID REFERENCES knowledge_sources ON DELETE CASCADE,
    chunk_number INT NOT NULL,
    content TEXT NOT NULL,
    embedding VECTOR(1024),  -- Bedrock Titan V2 = 1024 dimensions
    standards_tags JSONB DEFAULT '[]',
    topic VARCHAR,
    page_number INT,
    section_heading VARCHAR
);

-- HNSW index works on empty tables (ivfflat requires rows to build)
CREATE INDEX ON knowledge_chunks USING hnsw (embedding vector_cosine_ops);

-- ============================================
-- CURRICULUM CALENDAR
-- ============================================
CREATE TABLE curriculum_calendar (
    calendar_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID REFERENCES classes ON DELETE CASCADE,
    week_number INT,
    week_start_date DATE,
    unit_name VARCHAR,
    topic VARCHAR,
    standards_scheduled JSONB,
    pacing_notes TEXT,
    is_assessment_week BOOLEAN DEFAULT false,
    source_upload_id UUID
);

-- ============================================
-- LESSON PLANS
-- ============================================
CREATE TABLE lesson_plan_templates (
    template_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers,
    name VARCHAR NOT NULL,
    preset VARCHAR DEFAULT 'standard',
    enabled_fields JSONB NOT NULL,
    standard_citation_style VARCHAR DEFAULT 'per_procedure',
    document_scope VARCHAR DEFAULT 'both',
    output_formats JSONB DEFAULT '["pdf"]',
    custom_template_path VARCHAR,
    field_mappings JSONB,
    school_name VARCHAR,
    school_logo_path VARCHAR,
    admin_drive_folder_id VARCHAR,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE lesson_plans (
    plan_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID REFERENCES classes,
    teacher_id UUID REFERENCES teachers,
    duration_type VARCHAR NOT NULL,  -- 'day', 'custom', 'week', 'unit', 'semester', 'year'
    selected_days JSONB,  -- ['mon','tue','thu'] or null for full week
    week_number INT,
    week_start_date DATE,
    status VARCHAR DEFAULT 'draft',  -- draft, suggested, approved, generating, complete
    plan_data JSONB NOT NULL,
    template_id UUID REFERENCES lesson_plan_templates,
    approved_at TIMESTAMP,
    pdf_path VARCHAR,
    docx_path VARCHAR,
    gdoc_id VARCHAR,
    gdoc_url VARCHAR,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- ASSIGNMENTS
-- ============================================
CREATE TABLE assignments (
    assignment_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID REFERENCES classes,
    teacher_id UUID REFERENCES teachers,
    plan_id UUID REFERENCES lesson_plans,
    work_order_id VARCHAR,
    title VARCHAR NOT NULL,
    output_template_id VARCHAR NOT NULL,
    output_format VARCHAR NOT NULL,
    design_theme VARCHAR,
    standards_ids JSONB,
    standards_tier VARCHAR,
    questions JSONB,
    answer_key JSONB,
    rubric JSONB,
    qa_report JSONB,
    status VARCHAR DEFAULT 'generating',
    file_paths JSONB,
    google_classroom_id VARCHAR,
    day_of_week VARCHAR,
    assigned_date DATE,
    visibility VARCHAR NOT NULL DEFAULT 'private',  -- 'private' | 'class' | 'public' (community share)
    shared_at TIMESTAMP,                            -- when made public
    use_count INT NOT NULL DEFAULT 0,               -- community popularity + credit-reward signal
    source_assignment_id UUID,                      -- provenance when copied from a community item
    content_json JSONB,                             -- Phase 31: whole Content Agent output (re-render / refine source)
    work_order JSONB,                               -- Phase 31: submitted work order incl. the teacher's topic
    pack_id VARCHAR,                                -- Phase 31: pedagogy pack that shaped the brief
    renderer VARCHAR,                               -- Phase 31: 'python' | 'gemini'
    version INT NOT NULL DEFAULT 1,                 -- Phase 31: refines bump this
    stage VARCHAR,                                  -- Phase 33: brief|writing|checking|rendering while generating, NULL after
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- GENERATION HISTORY (NO REPEATS)
-- ============================================
CREATE TABLE generation_history (
    history_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers ON DELETE CASCADE,
    class_id UUID,                       -- per-class scoping for the no-repeat dedup
    assignment_id UUID REFERENCES assignments,
    standard_codes JSONB,
    output_template_id VARCHAR,
    content_fingerprint VARCHAR,
    content_summary TEXT,
    question_texts JSONB,
    scenario_context VARCHAR,
    vocabulary_used JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- INTERACTIVE ACTIVITIES & GAMES
-- ============================================
-- interactive_activities serves TWO subsystems that share this table:
--   1. Live games  (games.py, game_server.py, game_session_manager.py) →
--      activity_type, game_shell_id, game_pin, s3_path, cloudfront_url, questions
--   2. Interactive assessments (activities.py, interactive_generator.py,
--      gemini_interactive_generator.py) → interactive_template_id, content_json,
--      access_code, access_url, status, expires_at, class_id, etc.
-- These were historically two separate (conflicting) CREATE TABLE blocks in
-- this file; the second silently errored out so assessment columns never
-- existed on fresh installs. Merged here into one superset. Subsystem-specific
-- columns are nullable so each INSERT path only sets the columns it owns.
CREATE TABLE interactive_activities (
    activity_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers,
    assignment_id UUID REFERENCES assignments,
    class_id UUID,
    -- Live-game columns
    activity_type VARCHAR,           -- 'assessment' or 'live_game' (game path sets this)
    interaction_types JSONB,
    game_shell_id VARCHAR,
    questions JSONB,
    randomization_seed INT,
    access_method VARCHAR,
    s3_path VARCHAR,
    cloudfront_url VARCHAR,
    game_pin VARCHAR,
    is_active BOOLEAN DEFAULT true,
    -- Interactive-assessment columns
    interactive_template_id VARCHAR, -- assessment path sets this
    content_json JSONB,
    access_code VARCHAR(8) UNIQUE,
    access_url VARCHAR,
    max_attempts INTEGER DEFAULT 3,
    time_limit_seconds INTEGER,
    show_answers_after BOOLEAN DEFAULT true,
    status VARCHAR DEFAULT 'building',
    expires_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE student_responses (
    response_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    activity_id UUID REFERENCES interactive_activities,
    student_identifier VARCHAR NOT NULL,
    question_responses JSONB,
    total_score FLOAT,
    started_at TIMESTAMP,
    submitted_at TIMESTAMP
);

CREATE TABLE game_sessions (
    session_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    activity_id UUID REFERENCES interactive_activities,
    game_pin VARCHAR NOT NULL,
    host_teacher_id UUID REFERENCES teachers,
    status VARCHAR DEFAULT 'waiting',
    connected_players JSONB DEFAULT '[]',
    question_index INT DEFAULT 0,
    scores JSONB DEFAULT '{}',
    started_at TIMESTAMP,
    ended_at TIMESTAMP
);

-- ============================================
-- GRADING
-- ============================================
CREATE TABLE grading_results (
    result_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    assignment_id UUID REFERENCES assignments,
    student_identifier VARCHAR NOT NULL,
    grading_method VARCHAR NOT NULL,  -- 'auto', 'phone_scan', 'upload_scan', 'manual', 'interactive'
    scan_image_path VARCHAR,
    ocr_text JSONB,
    ocr_confidence FLOAT,
    per_question_scores JSONB,
    total_score FLOAT,
    total_possible FLOAT,
    standards_scores JSONB,  -- per-standard breakdown for analytics
    needs_review BOOLEAN DEFAULT false,
    review_notes TEXT,
    graded_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- CREDITS
-- ============================================
CREATE TABLE credit_accounts (
    account_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers ON DELETE CASCADE UNIQUE,
    tier VARCHAR NOT NULL DEFAULT 'basic',
    credits_remaining INT NOT NULL DEFAULT 50,
    credits_total INT NOT NULL DEFAULT 50,
    billing_cycle_start DATE,
    billing_cycle_end DATE
);

CREATE TABLE credit_transactions (
    transaction_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    account_id UUID REFERENCES credit_accounts,
    action VARCHAR NOT NULL,
    credits_spent INT NOT NULL,
    assignment_id UUID,
    refunded BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Active credit ledger (the dual-bucket wallet in tools/credit_manager.py writes
-- here; the legacy credit_transactions/credit_accounts above are unused).
CREATE TABLE credit_transactions_v2 (
    transaction_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id     UUID NOT NULL REFERENCES teachers ON DELETE CASCADE,
    type           VARCHAR NOT NULL,   -- 'generation_charge' | 'refund' | 'pack_purchase' | 'manual_grant'
    amount         INT NOT NULL,       -- negative = spend, positive = grant/refund
    balance_after  INT,
    reference_type VARCHAR,
    reference_id   VARCHAR,            -- assignment_id for charges; original txn id for refunds
    description    TEXT,
    metadata       JSONB,
    created_at     TIMESTAMP DEFAULT NOW()
);
CREATE INDEX idx_credit_txns_v2_teacher ON credit_transactions_v2 (teacher_id, created_at DESC);
CREATE INDEX idx_credit_txns_v2_reference ON credit_transactions_v2 (reference_id);
-- One share-use reward per (content, adopter): reference_id = '{source}:{adopter}'.
CREATE UNIQUE INDEX uq_share_reward_ref ON credit_transactions_v2 (reference_id) WHERE type = 'share_reward';
CREATE UNIQUE INDEX uq_stripe_pack_intent ON credit_transactions_v2 (reference_id)
    WHERE type = 'pack_purchase' AND reference_type = 'stripe_payment_intent';
CREATE UNIQUE INDEX uq_credit_charge_refund ON credit_transactions_v2 (reference_id) WHERE type = 'refund';
CREATE UNIQUE INDEX uq_credit_assignment_charge ON credit_transactions_v2 (reference_id)
    WHERE type = 'generation_charge' AND reference_type = 'assignment' AND reference_id <> '';

-- ============================================
-- ACCOMMODATIONS
-- ============================================
CREATE TABLE accommodation_profiles (
    profile_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers ON DELETE CASCADE,
    name VARCHAR NOT NULL,
    type VARCHAR NOT NULL,  -- 'iep', '504', 'ell', 'gifted', 'custom'
    modifications JSONB NOT NULL,
    is_default BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE student_accommodations (
    record_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers ON DELETE CASCADE,
    class_id UUID REFERENCES classes,
    student_code VARCHAR NOT NULL,
    profile_id UUID REFERENCES accommodation_profiles,
    custom_overrides JSONB,
    notes TEXT
);

-- ============================================
-- EVENTS (Dev event bus — replaced by SQS in prod)
-- ============================================
CREATE TABLE events (
    event_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_type VARCHAR NOT NULL,
    payload JSONB,
    status VARCHAR DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW(),
    processed_at TIMESTAMP
);

-- ============================================
-- SHARING
-- ============================================
CREATE TABLE share_links (
    share_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers,
    assignment_id UUID REFERENCES assignments,
    token VARCHAR NOT NULL UNIQUE,
    remix_count INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- ADMIN AUDIT LOG
-- ============================================
CREATE UNIQUE INDEX idx_teachers_google_sub ON teachers (google_sub) WHERE google_sub IS NOT NULL;
CREATE INDEX idx_teachers_last_active ON teachers (last_active_at DESC);

-- People who asked to join and have no account yet (Phase 59).
CREATE TABLE signup_requests (
    request_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR NOT NULL UNIQUE,
    name VARCHAR,
    google_sub VARCHAR,
    status VARCHAR NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'declined')),
    source VARCHAR NOT NULL DEFAULT 'google' CHECK (source IN ('google', 'invite')),
    note TEXT,
    attempts INT NOT NULL DEFAULT 1,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ,
    decided_by VARCHAR,
    teacher_id UUID REFERENCES teachers(teacher_id) ON DELETE SET NULL
);
CREATE INDEX idx_signup_requests_status ON signup_requests (status, requested_at DESC);

CREATE TABLE platform_settings (
    key VARCHAR PRIMARY KEY,
    value JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_by VARCHAR
);

-- Emailed password reset links (Phase 65). Only a SHA-256 of the token is kept.
CREATE TABLE password_resets (
    token_hash VARCHAR(64) PRIMARY KEY,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ
);
CREATE INDEX idx_password_resets_teacher ON password_resets (teacher_id, created_at DESC);

CREATE TABLE admin_audit_log (
    log_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    admin_email VARCHAR NOT NULL,
    action VARCHAR NOT NULL,
    target_type VARCHAR,
    target_id VARCHAR,
    metadata JSONB,
    ip_address VARCHAR,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- SYSTEM ERRORS LOG
-- ============================================
CREATE TABLE system_errors (
    error_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    error_type VARCHAR NOT NULL,
    message TEXT NOT NULL,
    stack_trace TEXT,
    teacher_id UUID,
    context JSONB,
    severity VARCHAR DEFAULT 'error',
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- SUBMISSIONS & GRADING
-- ============================================
-- assignments.key_corrections (alembic 0017) is added after the table below.
CREATE TABLE submissions (
    submission_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    assignment_id UUID REFERENCES assignments(assignment_id),
    student_id UUID,
    student_name VARCHAR,
    submission_method VARCHAR,
    raw_file_url VARCHAR,
    ocr_responses JSONB,
    confidence_scores JSONB,
    flagged_questions JSONB,
    status VARCHAR DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW(),
    grader JSONB,                 -- the models that read and judged it (alembic 0015)
    class_id UUID,                -- the class this paper belongs to; a sheet can be printed for two
    approved_at TIMESTAMP,        -- the teacher approved this paper's grades
    approved_by UUID
);
CREATE INDEX idx_submissions_class ON submissions(class_id);
ALTER TABLE assignments ADD COLUMN IF NOT EXISTS key_corrections JSONB NOT NULL DEFAULT '{}';   -- a teacher's fix to a wrong key answer

CREATE TABLE grades (
    grade_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    submission_id UUID REFERENCES submissions(submission_id),
    question_number INTEGER,
    student_response TEXT,
    correct_answer TEXT,
    points_earned DECIMAL,
    points_possible DECIMAL,
    feedback TEXT,
    needs_review BOOLEAN DEFAULT false,
    teacher_override BOOLEAN DEFAULT false,
    reason TEXT,                  -- why Lulia marked it this way; for the teacher only (alembic 0015)
    decided_by VARCHAR,           -- rules, model, none or teacher
    ai_points DECIMAL,            -- the score Lulia first gave, kept when the teacher changes it
    criterion_scores JSONB,       -- confirmed teacher-selected scores for this writing response
    read_confidence DECIMAL,      -- how sure the reader was of this answer
    comment TEXT,                 -- for the student: the teacher's own, or Lulia's draft (alembic 0060)
    comment_by VARCHAR,           -- lulia or teacher
    comment_basis VARCHAR         -- the mark the comment was written for (paper_comments.basis)
);
CREATE INDEX idx_grades_submission ON grades(submission_id);

CREATE TABLE grade_spreads (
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
CREATE INDEX idx_grade_spreads_scope ON grade_spreads(assignment_id, class_id) WHERE undo_result IS NULL;

ALTER TABLE grades ADD COLUMN mark_revision UUID NOT NULL DEFAULT gen_random_uuid();

CREATE FUNCTION revise_grade_mark() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.mark_revision := gen_random_uuid();
    RETURN NEW;
END
$$;

CREATE TRIGGER grades_mark_revision
BEFORE UPDATE OF points_earned, points_possible, student_response, correct_answer, decided_by, needs_review,
                 teacher_override, ai_points, reason, feedback, read_confidence, criterion_scores
ON grades FOR EACH ROW EXECUTE FUNCTION revise_grade_mark();

-- ============================================
-- LAUNCH ROADMAP: DNA, QUALITY, RETEACH
-- ============================================
CREATE TABLE IF NOT EXISTS teacher_dna_summaries (
    summary_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    sources_analyzed INTEGER NOT NULL DEFAULT 0,
    style_json JSONB NOT NULL DEFAULT '{}',
    pacing_json JSONB NOT NULL DEFAULT '{}',
    standards_json JSONB NOT NULL DEFAULT '{}',
    summary_json JSONB NOT NULL DEFAULT '{}',
    teacher_edits_json JSONB NOT NULL DEFAULT '{}',
    status VARCHAR NOT NULL DEFAULT 'draft',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE (class_id)
);

CREATE INDEX IF NOT EXISTS idx_teacher_dna_teacher
    ON teacher_dna_summaries(teacher_id);

ALTER TABLE assignments
    ADD COLUMN IF NOT EXISTS approval_status VARCHAR NOT NULL DEFAULT 'unreviewed';
ALTER TABLE assignments
    ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP;

CREATE TABLE IF NOT EXISTS content_quality_scores (
    score_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    plan_id UUID REFERENCES lesson_plans(plan_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    class_id UUID REFERENCES classes(class_id) ON DELETE SET NULL,
    overall_score INTEGER NOT NULL DEFAULT 0,
    standards_score INTEGER NOT NULL DEFAULT 0,
    grade_fit_score INTEGER NOT NULL DEFAULT 0,
    style_match_score INTEGER NOT NULL DEFAULT 0,
    completeness_score INTEGER NOT NULL DEFAULT 0,
    answer_key_score INTEGER NOT NULL DEFAULT 0,
    freshness_score INTEGER NOT NULL DEFAULT 0,
    render_score INTEGER NOT NULL DEFAULT 0,
    status VARCHAR NOT NULL DEFAULT 'needs_review',
    issues_json JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_quality_assignment
    ON content_quality_scores(assignment_id);
CREATE INDEX IF NOT EXISTS idx_quality_plan
    ON content_quality_scores(plan_id);
CREATE INDEX IF NOT EXISTS idx_quality_teacher
    ON content_quality_scores(teacher_id);

CREATE TABLE IF NOT EXISTS misconception_events (
    misconception_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    submission_id UUID REFERENCES submissions(submission_id) ON DELETE SET NULL,
    grade_id UUID REFERENCES grades(grade_id) ON DELETE SET NULL,
    student_id UUID,
    question_number INTEGER,
    standard_code VARCHAR,
    subject VARCHAR,
    topic VARCHAR,
    misconception_label VARCHAR NOT NULL,
    misconception_description TEXT,
    evidence_text TEXT,
    confidence REAL NOT NULL DEFAULT 0.5,
    recommended_action TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_misconception_class
    ON misconception_events(class_id);
CREATE INDEX IF NOT EXISTS idx_misconception_assignment
    ON misconception_events(assignment_id);

CREATE TABLE IF NOT EXISTS reteach_recommendations (
    recommendation_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    topic VARCHAR,
    summary TEXT NOT NULL,
    student_groups_json JSONB NOT NULL DEFAULT '[]',
    recommended_artifacts_json JSONB NOT NULL DEFAULT '[]',
    evidence_json JSONB NOT NULL DEFAULT '[]',
    teacher_status VARCHAR NOT NULL DEFAULT 'draft',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reteach_class_created
    ON reteach_recommendations(class_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_reteach_assignment
    ON reteach_recommendations(assignment_id);

-- ============================================
-- STUDENT MASTERY TRACKING
-- ============================================
CREATE TABLE student_mastery (
    mastery_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id UUID,
    standard_id VARCHAR,
    total_questions INTEGER,
    correct_questions INTEGER,
    mastery_percentage DECIMAL,
    last_assessed TIMESTAMP DEFAULT NOW(),
    trend VARCHAR,
    submission_id UUID            -- the submission that wrote the row (alembic 0014); removed with it on a re-scan
);
CREATE INDEX idx_student_mastery_submission ON student_mastery(submission_id);

-- ============================================
-- ANALYTICS
-- ============================================
CREATE TABLE analytics_snapshots (
    snapshot_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID,
    snapshot_date DATE,
    period_type VARCHAR DEFAULT 'daily',
    aggregated_data JSONB,
    insights JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE standard_mastery_history (
    history_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID,
    standard_code VARCHAR,
    date DATE,
    mastery_percent DECIMAL
);

-- ============================================
-- VIDEO PIPELINE
-- ============================================
CREATE TABLE videos (
    video_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    assignment_id UUID REFERENCES assignments(assignment_id),
    teacher_id UUID REFERENCES teachers(teacher_id),
    class_id UUID REFERENCES classes(class_id),
    title VARCHAR,
    duration_seconds INTEGER,
    file_url VARCHAR,
    thumbnail_url VARCHAR,
    script_json JSONB,
    transcript_text TEXT,
    voice_used VARCHAR,
    theme_used VARCHAR,
    status VARCHAR DEFAULT 'pending',
    character_count INTEGER DEFAULT 0,
    cost_estimate DECIMAL DEFAULT 0,
    -- Video library fields (Phase 24b)
    grade_level VARCHAR,
    subject VARCHAR,
    domain VARCHAR,
    grade_bands TEXT[] DEFAULT '{}',
    reading_level REAL,
    hosting_type VARCHAR NOT NULL DEFAULT 'self_hosted',
        -- 'self_hosted' | 'youtube_embed' | 'external_url'
    youtube_video_id VARCHAR,
    external_url TEXT,
    source_lane VARCHAR NOT NULL DEFAULT 'generated',
        -- 'generated' | 'teacher_upload' | 'youtube_embed' | 'oer_public_domain' | 'lulia_signature'
    scope VARCHAR NOT NULL DEFAULT 'teacher',
        -- 'teacher' | 'class' | 'public'
    attribution TEXT,
    license VARCHAR,
    source_url TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_videos_class           ON videos(class_id);
CREATE INDEX idx_videos_scope_lane      ON videos(scope, source_lane);
CREATE INDEX idx_videos_grade_subject   ON videos(grade_level, subject);
CREATE INDEX idx_videos_hosting         ON videos(hosting_type);
CREATE INDEX idx_videos_youtube_id      ON videos(youtube_video_id) WHERE youtube_video_id IS NOT NULL;

CREATE TABLE video_standards (
    video_id    UUID    NOT NULL REFERENCES videos(video_id) ON DELETE CASCADE,
    standard_id UUID    NOT NULL REFERENCES standards(standard_id) ON DELETE CASCADE,
    strength    VARCHAR NOT NULL,  -- 'strong' | 'partial'
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (video_id, standard_id)
);

CREATE INDEX idx_video_standards_std    ON video_standards(standard_id);
CREATE INDEX idx_video_standards_strong ON video_standards(video_id, strength) WHERE strength = 'strong';

-- Teacher image library: uploads + AI-generated images (Replicate Flux),
-- with Haiku-generated descriptions/captions for searchable retrieval.
-- Referenced by routers/images.py, tools/image_captioner.py, tools/image_library.py.
-- migrate_teacher_images_captions.py adds description + GIN search indexes on top.
CREATE TABLE teacher_images (
    image_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    filename VARCHAR(500),
    storage_url TEXT,
    thumbnail_url TEXT,
    source VARCHAR(50) DEFAULT 'upload',  -- 'upload' | 'generated'
    file_size INTEGER,
    width INTEGER,
    height INTEGER,
    generation_prompt TEXT,
    tags TEXT[] DEFAULT '{}',
    description TEXT,
    caption_generated_at TIMESTAMPTZ,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_teacher_images_teacher_id ON teacher_images(teacher_id);
CREATE INDEX idx_teacher_images_created_at ON teacher_images(created_at DESC);

CREATE TABLE tts_usage (
    usage_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers(teacher_id),
    characters_used INTEGER,
    cost_estimate DECIMAL,
    cache_hit BOOLEAN DEFAULT false,
    date DATE DEFAULT CURRENT_DATE
);

-- Phase 31 (chat-first Phase 0): one row per Claude call, written by
-- tools/llm_usage.py from the shared client. Cost per artifact is a query.
CREATE TABLE IF NOT EXISTS class_summary_readings (
    assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    class_id UUID REFERENCES classes(class_id) ON DELETE CASCADE,
    labels JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (assignment_id, class_id)
);

CREATE TABLE llm_usage (
    usage_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    assignment_id UUID,
    thread_id UUID,
    teacher_id UUID,
    work_order_id VARCHAR,
    agent VARCHAR,
    model VARCHAR NOT NULL,
    input_tokens INT NOT NULL DEFAULT 0,
    output_tokens INT NOT NULL DEFAULT 0,
    cache_read_tokens INT NOT NULL DEFAULT 0,
    cache_write_tokens INT NOT NULL DEFAULT 0,
    cost_usd NUMERIC(10, 6) NOT NULL DEFAULT 0,
    ms INT,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX idx_llm_usage_assignment ON llm_usage(assignment_id);
CREATE INDEX idx_llm_usage_teacher_created ON llm_usage(teacher_id, created_at DESC);

-- Chat sidebar sessions (routers/chat.py, tools/chat_assistant.py). Phase 31
-- added the DDL the code had assumed since Phase 14.
CREATE TABLE chat_sessions (
    session_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers(teacher_id),
    messages JSONB NOT NULL DEFAULT '[]',
    context JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX idx_chat_sessions_teacher ON chat_sessions(teacher_id, updated_at DESC);

-- Phase 33: Create page threads (chat-first Phase 2)
CREATE TABLE create_threads (
    thread_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    class_id UUID REFERENCES classes(class_id) ON DELETE SET NULL,
    title VARCHAR,
    messages JSONB NOT NULL DEFAULT '[]',
    context JSONB NOT NULL DEFAULT '{}',
    artifact_ids UUID[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX idx_create_threads_teacher ON create_threads(teacher_id, updated_at DESC);

-- Chat-first Phase 4: what happened to a sheet after it existed (shelf copy taken,
-- PDF / PowerPoint built, filed under a class, problem reported, key checked).
-- Mirrors alembic revision 0011_chat_first_phase4.
CREATE TABLE assignment_events (
    event_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    assignment_id UUID,
    teacher_id UUID,
    kind VARCHAR NOT NULL,
    meta JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX idx_assignment_events_teacher ON assignment_events(teacher_id, created_at DESC);
CREATE INDEX idx_assignment_events_assignment ON assignment_events(assignment_id);

-- Teacher calendar (Phase 50): what a teacher puts on their own calendar
-- (notes, reminders, meetings, events; any number per day). Belongs to the
-- teacher, not to a class. Mirrors alembic revision 0012_calendar_items.
CREATE TABLE calendar_items (
    item_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers ON DELETE CASCADE,
    item_date DATE NOT NULL,
    kind VARCHAR NOT NULL DEFAULT 'note',  -- note, reminder, meeting, event
    title TEXT NOT NULL,
    details TEXT,
    start_time TIME,
    end_time TIME,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX idx_calendar_items_teacher_date ON calendar_items(teacher_id, item_date);

-- ============================================
-- INTERACTIVE ACTIVITIES
-- ============================================
-- (interactive_activities is defined once, above, as a merged superset of the
--  live-game and interactive-assessment column sets. The duplicate definition
--  that used to live here has been removed.)

CREATE TABLE interactive_submissions (
    submission_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    activity_id UUID REFERENCES interactive_activities(activity_id),
    student_name VARCHAR NOT NULL,
    student_code VARCHAR,
    responses_json JSONB,
    score DECIMAL,
    max_score DECIMAL,
    percentage DECIMAL,
    time_spent_seconds INTEGER,
    standards_mastery_json JSONB,
    submitted_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- PREBUILT ACTIVITY LIBRARY
-- ============================================
CREATE TABLE IF NOT EXISTS prebuilt_activities (
    activity_id TEXT PRIMARY KEY,
    grade_level TEXT,
    grade_band TEXT,
    subject TEXT NOT NULL,
    course TEXT,
    unit_number INT,
    unit_title TEXT,
    lesson_number INT,
    lesson_title TEXT,
    activity_type TEXT NOT NULL,
    standards JSONB DEFAULT '[]'::jsonb,
    standard_description TEXT,                     -- worksheet library: plain-language standard text
    use_count INT NOT NULL DEFAULT 0,              -- worksheet library: times a teacher clicked Use
    visual_surface JSONB DEFAULT '{}'::jsonb,
    content JSONB DEFAULT '{}'::jsonb,
    checks JSONB DEFAULT '[]'::jsonb,
    reflection_prompt JSONB DEFAULT '{}'::jsonb,
    tags TEXT[] DEFAULT ARRAY[]::TEXT[],
    difficulty TEXT DEFAULT 'core',
    estimated_minutes INT DEFAULT 10,
    status TEXT DEFAULT 'draft',
    source TEXT DEFAULT 'lulia_prebuilt',
    version INT DEFAULT 1,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_grade_subject
ON prebuilt_activities (grade_level, subject);

CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_course
ON prebuilt_activities (course);

CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_unit
ON prebuilt_activities (course, unit_number, lesson_number);

CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_type
ON prebuilt_activities (activity_type);

CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_tags
ON prebuilt_activities USING GIN (tags);

CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_standards
ON prebuilt_activities USING GIN (standards);

-- Worksheet library: teacher-language search over title + unit + standard text (pg_trgm)
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS idx_prebuilt_activities_search_trgm
ON prebuilt_activities USING GIN (
    (COALESCE(lesson_title, '') || ' ' || COALESCE(unit_title, '') || ' ' || COALESCE(standard_description, '')) gin_trgm_ops
);

-- ============================================
-- LIVE GAME SESSIONS
-- ============================================
CREATE TABLE game_sessions_v2 (
    session_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers(teacher_id),
    assignment_id UUID REFERENCES assignments(assignment_id),
    game_shell_id VARCHAR NOT NULL,
    pin VARCHAR(6) UNIQUE NOT NULL,
    status VARCHAR DEFAULT 'lobby',
    settings_json JSONB DEFAULT '{}',
    max_players INTEGER DEFAULT 40,
    started_at TIMESTAMP,
    ended_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE game_players (
    player_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID REFERENCES game_sessions_v2(session_id) ON DELETE CASCADE,
    name VARCHAR NOT NULL,
    avatar VARCHAR DEFAULT '🐻',
    final_score INTEGER DEFAULT 0,
    rank INTEGER,
    answers_json JSONB DEFAULT '[]',
    joined_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE game_results (
    result_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID REFERENCES game_sessions_v2(session_id) ON DELETE CASCADE,
    total_questions INTEGER,
    total_players INTEGER,
    average_score DECIMAL,
    fastest_player VARCHAR,
    most_correct VARCHAR,
    standards_mastery_json JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- LULINGS (Custom Avatars)
-- ============================================
CREATE TABLE lulings (
    luling_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR NOT NULL,
    category VARCHAR NOT NULL,
    file_url VARCHAR,
    thumbnail_url VARCHAR,
    subject_affinity VARCHAR DEFAULT 'all',
    rarity VARCHAR DEFAULT 'common',
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- CUSTOM TEMPLATES (Design Studio)
-- ============================================
CREATE TABLE custom_templates (
    template_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers(teacher_id),
    name VARCHAR NOT NULL,
    description TEXT,
    canvas_json JSONB NOT NULL DEFAULT '{}',
    thumbnail_url VARCHAR,
    design_theme VARCHAR DEFAULT 'modern_clean',
    category VARCHAR DEFAULT 'custom_worksheet',
    is_public BOOLEAN DEFAULT false,
    usage_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- ADMIN: CONTENT FLAGS / MODERATION
-- ============================================
CREATE TABLE content_flags (
    flag_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    content_type VARCHAR NOT NULL,
    content_id UUID NOT NULL,
    teacher_id UUID,
    reason VARCHAR NOT NULL,
    description TEXT,
    status VARCHAR DEFAULT 'pending',
    flagged_by VARCHAR,
    reviewed_by VARCHAR,
    reviewed_at TIMESTAMP,
    action_taken VARCHAR,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- SUPPORT TICKETS
-- ============================================
CREATE TABLE support_tickets (
    ticket_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID REFERENCES teachers(teacher_id),
    subject VARCHAR NOT NULL,
    message TEXT NOT NULL,
    status VARCHAR DEFAULT 'open',
    priority VARCHAR DEFAULT 'medium',
    category VARCHAR DEFAULT 'other',
    details JSONB NOT NULL DEFAULT '{}',  -- feedback: its kind, the part of Lulia, what the teacher teaches
    assigned_to VARCHAR,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    resolved_at TIMESTAMP
);

CREATE TABLE ticket_replies (
    reply_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ticket_id UUID REFERENCES support_tickets(ticket_id) ON DELETE CASCADE,
    author_email VARCHAR NOT NULL,
    author_type VARCHAR DEFAULT 'teacher',
    message TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- FEATURE FLAGS
-- ============================================
CREATE TABLE feature_flags (
    flag_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    key VARCHAR UNIQUE NOT NULL,
    name VARCHAR NOT NULL,
    description TEXT,
    default_enabled BOOLEAN DEFAULT false,
    rollout_percentage INTEGER DEFAULT 100,
    tier_required VARCHAR,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE teacher_feature_overrides (
    teacher_id UUID,
    flag_key VARCHAR,
    enabled BOOLEAN NOT NULL,
    PRIMARY KEY (teacher_id, flag_key)
);

-- Worksheet library flag (docs/WORKSHEET_LIBRARY_PLAN.md); off by default, enable per teacher or via
-- scripts/migrate_prebuilt_worksheets.py --enable
INSERT INTO feature_flags (key, name, description, default_enabled)
VALUES ('worksheet_library', 'Worksheet Library',
        'Browse, preview, download and use the prebuilt worksheet library (s3://lulia-worksheets).', false)
ON CONFLICT (key) DO NOTHING;

-- ============================================
-- ANNOUNCEMENTS
-- ============================================
CREATE TABLE announcements (
    announcement_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR NOT NULL,
    message TEXT NOT NULL,
    type VARCHAR DEFAULT 'info',
    audience VARCHAR DEFAULT 'all',
    audience_filter JSONB,
    delivery VARCHAR DEFAULT 'in_app',
    scheduled_at TIMESTAMP,
    expires_at TIMESTAMP,
    created_by VARCHAR,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE announcement_dismissals (
    teacher_id UUID,
    announcement_id UUID,
    dismissed_at TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (teacher_id, announcement_id)
);

-- ============================================
-- LULIA SCAN (stage 1): roster, sheet codes, scan batches, devices
-- ============================================
CREATE TABLE students (
    student_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    class_number INTEGER NOT NULL,
    display_name VARCHAR,
    active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE (class_id, class_number)
);

CREATE TABLE sheet_codes (
    code VARCHAR(16) PRIMARY KEY,
    teacher_id UUID NOT NULL,
    assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    version INTEGER NOT NULL DEFAULT 1,
    class_id UUID,
    student_id UUID REFERENCES students(student_id) ON DELETE SET NULL,
    pages INTEGER,
    meta JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_sheet_codes_assignment ON sheet_codes(assignment_id, version);
CREATE INDEX idx_sheet_codes_class ON sheet_codes(class_id);

CREATE TABLE scan_devices (
    device_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL,
    name VARCHAR,
    pairing_code VARCHAR(12),
    pairing_expires TIMESTAMP,
    token_hash VARCHAR(64),
    paired_at TIMESTAMP,
    last_seen_at TIMESTAMP,
    revoked BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_scan_devices_token ON scan_devices(token_hash);

CREATE TABLE scan_batches (
    batch_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL,
    class_id UUID,
    assignment_id UUID,
    device_id UUID,
    source VARCHAR NOT NULL DEFAULT 'upload',
    status VARCHAR NOT NULL DEFAULT 'open',
    summary JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP,
    heartbeat_at TIMESTAMP,       -- last sign of work, so a stopped batch can be noticed (alembic 0016)
    checked JSONB,                -- what the teacher is shown before grading, emptied once graded (alembic 0059)
    sides VARCHAR,                -- how a one-sided scanner's second pass came out: reverse or same
    plain JSONB,                  -- which sheet the stack's pages printed without codes are, and for which class (alembic 0071)
    no_codes BOOLEAN              -- the teacher said the stack is not Lulia sheets: no search for damaged codes (alembic 0072)
);

CREATE INDEX idx_scan_batches_teacher ON scan_batches(teacher_id, created_at DESC);

CREATE TABLE scan_files (
    file_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    batch_id UUID NOT NULL REFERENCES scan_batches(batch_id) ON DELETE CASCADE,
    seq INTEGER NOT NULL DEFAULT 0,
    storage_key VARCHAR NOT NULL,
    filename VARCHAR,
    content_type VARCHAR,
    reading JSONB,                -- what was read off each page, so it is read once (alembic 0059)
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE scan_pages (
    page_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    batch_id UUID NOT NULL REFERENCES scan_batches(batch_id) ON DELETE CASCADE,
    seq INTEGER NOT NULL DEFAULT 0,
    code VARCHAR(16),
    page_number INTEGER,
    page_count INTEGER,
    assignment_id UUID,
    student_id UUID,
    class_number INTEGER,
    status VARCHAR NOT NULL DEFAULT 'matched',
    note VARCHAR,
    storage_key VARCHAR,
    submission_id UUID,
    file_id UUID,
    file_page INTEGER,
    name_key VARCHAR,             -- a plain copy's name, pictured for the teacher alone, kept two weeks (alembic 0071)
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_scan_pages_batch ON scan_pages(batch_id, seq);

-- Lulia alongside the teacher (Phase 57, alembic 0018): the Waiting list, limits, prepared drafts.
ALTER TABLE teachers ADD COLUMN IF NOT EXISTS timezone VARCHAR;
ALTER TABLE teachers ADD COLUMN IF NOT EXISTS lulia_checked_at TIMESTAMPTZ;
ALTER TABLE teachers ADD COLUMN IF NOT EXISTS lulia_prepare_drafts BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE assignments ADD COLUMN IF NOT EXISTS prepared_at TIMESTAMPTZ;
ALTER TABLE assignments ADD COLUMN IF NOT EXISTS kept_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS lulia_items (
    item_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    class_id UUID REFERENCES classes(class_id) ON DELETE CASCADE,
    kind VARCHAR NOT NULL,
    repeat_key VARCHAR NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    note_line TEXT,
    action JSONB NOT NULL DEFAULT '{}',
    facts JSONB NOT NULL DEFAULT '{}',
    rank INTEGER NOT NULL DEFAULT 100,
    status VARCHAR NOT NULL DEFAULT 'open',
    snooze_until DATE,
    draft_assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE SET NULL,
    draft_thread_id UUID,
    draft_by VARCHAR,
    draft_claimed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (teacher_id, repeat_key)
);
CREATE INDEX IF NOT EXISTS idx_lulia_items_list ON lulia_items(teacher_id, status, rank);
CREATE TABLE IF NOT EXISTS lulia_usage (
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    period DATE NOT NULL,
    kind VARCHAR NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (teacher_id, period, kind)
);

-- Tables that older migrate_*.py scripts made, or failed to make on an empty database.
-- Taken from a working database so a fresh one matches it (the CI stack depends on this).
CREATE TABLE openstax_catalog (
    id integer NOT NULL,
    repository_name text NOT NULL,
    book_uuid text NOT NULL,
    book_slug text NOT NULL,
    style text,
    license text,
    last_synced_at timestamp without time zone DEFAULT now()
);

CREATE SEQUENCE openstax_catalog_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE openstax_catalog_id_seq OWNED BY openstax_catalog.id;

CREATE TABLE short_clips (
    clip_id uuid NOT NULL,
    teacher_id uuid NOT NULL,
    class_id uuid,
    prompt text NOT NULL,
    topic_label character varying(255),
    duration_sec integer NOT NULL,
    aspect_ratio character varying(12) DEFAULT '16:9'::character varying NOT NULL,
    video_uris text[],
    primary_uri text,
    segments integer DEFAULT 1 NOT NULL,
    model character varying(64),
    credits_charged integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    status text DEFAULT 'complete'::text NOT NULL
);

CREATE TABLE standard_activity_log (
    log_id uuid DEFAULT uuid_generate_v4() NOT NULL,
    class_id uuid NOT NULL,
    teacher_id uuid NOT NULL,
    standard_code character varying NOT NULL,
    activity_type character varying NOT NULL,
    source_id character varying,
    created_at timestamp without time zone DEFAULT now()
);

CREATE TABLE teacher_themes (
    theme_id uuid DEFAULT uuid_generate_v4() NOT NULL,
    teacher_id uuid NOT NULL,
    name character varying(50) NOT NULL,
    primary_color character varying(7) NOT NULL,
    font_pairing character varying(20) DEFAULT 'classic'::character varying NOT NULL,
    overrides jsonb DEFAULT '{}'::jsonb,
    created_at timestamp without time zone DEFAULT now()
);

ALTER TABLE ONLY openstax_catalog ALTER COLUMN id SET DEFAULT nextval('openstax_catalog_id_seq'::regclass);

ALTER TABLE ONLY openstax_catalog
    ADD CONSTRAINT openstax_catalog_book_slug_key UNIQUE (book_slug);

ALTER TABLE ONLY openstax_catalog
    ADD CONSTRAINT openstax_catalog_pkey PRIMARY KEY (id);

ALTER TABLE ONLY short_clips
    ADD CONSTRAINT short_clips_pkey PRIMARY KEY (clip_id);

ALTER TABLE ONLY standard_activity_log
    ADD CONSTRAINT standard_activity_log_pkey PRIMARY KEY (log_id);

ALTER TABLE ONLY teacher_themes
    ADD CONSTRAINT teacher_themes_pkey PRIMARY KEY (theme_id);

CREATE INDEX idx_sal_class ON standard_activity_log USING btree (class_id);

CREATE INDEX idx_sal_class_standard ON standard_activity_log USING btree (class_id, standard_code);

CREATE INDEX idx_sal_standard ON standard_activity_log USING btree (standard_code);

CREATE INDEX idx_sal_teacher ON standard_activity_log USING btree (teacher_id);

CREATE INDEX idx_short_clips_class ON short_clips USING btree (class_id);

CREATE INDEX idx_short_clips_teacher ON short_clips USING btree (teacher_id, created_at DESC);

ALTER TABLE ONLY teacher_themes
    ADD CONSTRAINT teacher_themes_teacher_id_fkey FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id);

-- Phase 61: which standards a teacher has marked as taught, per class.
CREATE TABLE class_standards_taught (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    standard_code VARCHAR NOT NULL,
    taught_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    taught_by UUID REFERENCES teachers(teacher_id) ON DELETE SET NULL,
    PRIMARY KEY (class_id, standard_code)
);

-- Optional pacing metadata and progress for the teacher's adopted curriculum.
CREATE TABLE class_pacing_maps (
    class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
    revision INT NOT NULL CHECK (revision > 0),
    map_data JSONB NOT NULL
);

INSERT INTO feature_flags (key, name, description, default_enabled)
VALUES ('class_pacing', 'Class pacing', 'Plan next week from a class lesson sequence.', false)
ON CONFLICT (key) DO NOTHING;

-- A class's textbook lessons, read by the teacher's bookmark from HMH Ed (Phase 106, alembic 0050): titles,
-- numbers, links, the I Can line and HMH's standards as the class's catalog writes them. No student data.
CREATE TABLE IF NOT EXISTS class_textbook_lessons (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    publisher TEXT NOT NULL,
    program_id TEXT NOT NULL,
    program_name TEXT NOT NULL,
    lesson_ref TEXT NOT NULL,
    unit_label TEXT NOT NULL DEFAULT '',
    unit_name TEXT NOT NULL DEFAULT '',
    unit_number INT,
    lesson_label TEXT NOT NULL DEFAULT '',
    lesson_number INT,
    title TEXT NOT NULL,
    hmh_url TEXT NOT NULL,
    i_can TEXT,
    target_standards JSONB NOT NULL DEFAULT '[]'::jsonb,
    review_standards JSONB NOT NULL DEFAULT '[]'::jsonb,
    unknown_standards JSONB NOT NULL DEFAULT '[]'::jsonb,
    standards_read_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, publisher, lesson_ref)
);
-- The discipline a Science lesson is filed under in HMH (alembic 0054). Empty for a program that has none.
ALTER TABLE class_textbook_lessons ADD COLUMN IF NOT EXISTS group_name TEXT NOT NULL DEFAULT '';
-- Phase 108 (alembic 0051): each lesson's HMH pieces with HMH's label, and the student book's page numbers read
-- from the Student eBook's own contents pages.
ALTER TABLE class_textbook_lessons ADD COLUMN IF NOT EXISTS pieces JSONB NOT NULL DEFAULT '[]'::jsonb;
CREATE TABLE IF NOT EXISTS class_textbook_pages (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    book_id TEXT NOT NULL,
    book_title TEXT NOT NULL,
    unit_number INT NOT NULL,
    unit_name TEXT NOT NULL DEFAULT '',
    lesson_number INT NOT NULL,
    title TEXT NOT NULL,
    first_page INT NOT NULL,
    last_page INT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, book_id, unit_number, lesson_number)
);

-- Standards kept for a calendar lesson that names none (Phase 109, alembic 0052).
CREATE TABLE IF NOT EXISTS class_lesson_standards (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    lesson_key TEXT NOT NULL,
    unit_name TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    codes JSONB NOT NULL DEFAULT '[]'::jsonb,
    source TEXT NOT NULL CHECK (source IN ('lulia', 'teacher')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, lesson_key)
);

-- Which textbook lesson a calendar lesson is (Phase 115, alembic 0053): Lulia's suggestion or the teacher's choice.
CREATE TABLE IF NOT EXISTS class_lesson_textbook (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    lesson_key TEXT NOT NULL,
    unit_name TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    hmh_keys JSONB NOT NULL DEFAULT '[]'::jsonb,
    source TEXT NOT NULL CHECK (source IN ('suggested', 'teacher')),
    listed INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, lesson_key)
);

-- How a class's week went, a lesson at a time (Phase 131, alembic 0057): the teacher's answers, and whether the later
-- lessons moved. The weeks after are worked out from the calendar and these; the pacing map's dates are never rewritten.
CREATE TABLE IF NOT EXISTS class_week_recaps (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    week_start DATE NOT NULL,
    answers JSONB NOT NULL DEFAULT '[]'::jsonb,
    move_later BOOLEAN NOT NULL DEFAULT TRUE,
    moved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, week_start)
);

-- Lessons given more or fewer days when planning ahead (Phase 145, alembic 0061): a change in days, never a date.
CREATE TABLE IF NOT EXISTS class_lesson_days (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    lesson_id TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    change INTEGER NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, lesson_id)
);

-- The rest of a class's year (Phase 164, alembic 0065): the teacher's finish date and last day of school, the review's
-- days, and the units Lulia planned (names, codes, days, in order; which are written into the pacing map). No unit's
-- date is stored: tools/year_plan.py works them out each time. No student data.
CREATE TABLE IF NOT EXISTS class_year_plans (
    class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    finish_date DATE,
    last_day DATE,
    review_days INTEGER NOT NULL DEFAULT 5,
    late_ok BOOLEAN NOT NULL DEFAULT FALSE,
    source VARCHAR(20),
    units JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- A class's own games (Phase 152, alembic 0062): a set of questions for one class, played from the teacher's laptop
-- (the quiz board or Beat the Clock) or on paper. `game` (alembic 0063, 0079) says which game:
-- it is empty on a row an older API wrote, which reads by its way.
-- A team's score is never a grade, and no student is named. Not the shelved live games (game_sessions, arcade_*).
CREATE TABLE IF NOT EXISTS class_games (
    game_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'Class game',
    way VARCHAR(20) NOT NULL CHECK (way IN ('laptop', 'paper')),
    game VARCHAR(20) CHECK (game IN ('board', 'bingo', 'loop', 'room', 'clock', 'four')),
    status VARCHAR(20) NOT NULL DEFAULT 'ready' CHECK (status IN ('ready', 'writing', 'failed')),
    source JSONB NOT NULL DEFAULT '{}'::jsonb,
    questions JSONB NOT NULL DEFAULT '[]'::jsonb,
    state JSONB NOT NULL DEFAULT '{}'::jsonb,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_class_games_class ON class_games (class_id, created_at DESC);

-- Who turned a Classroom assignment in, as Lulia last saw it (Phase 159, alembic 0064), for the gradebook: a student
-- who turned it in but whose copy is not graded yet is not missing. Lulia's own student id only: no name, no Google id.
CREATE TABLE IF NOT EXISTS classroom_turn_ins (
    assignment_id UUID NOT NULL REFERENCES assignments(assignment_id) ON DELETE CASCADE,
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    turned_in BOOLEAN NOT NULL,
    seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (assignment_id, class_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_classroom_turn_ins_class ON classroom_turn_ins (class_id);

-- Which of the state's standards each HMH lesson teaches (Phase 132, alembic 0058): Lulia's match or the teacher's choice.
CREATE TABLE IF NOT EXISTS class_textbook_standards (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    lesson_key TEXT NOT NULL,
    codes JSONB NOT NULL DEFAULT '[]'::jsonb,
    source TEXT NOT NULL CHECK (source IN ('lulia', 'teacher')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (class_id, lesson_key)
);

-- The practice sites a teacher added for Next Week (Phase 82, alembic 0038).
ALTER TABLE teachers ADD COLUMN IF NOT EXISTS practice_sites JSONB NOT NULL DEFAULT '[]'::jsonb;

-- The gradebook (Phase 89, alembic 0039): a class's weights, a teacher's terms, sheet
-- column settings and added columns, and what the teacher typed into a cell.
CREATE TABLE gradebook_settings (
    class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    weighted BOOLEAN NOT NULL DEFAULT false,
    weights JSONB NOT NULL DEFAULT '{}'::jsonb,
    exit_tickets_count BOOLEAN NOT NULL DEFAULT false,
    missing_counts_zero BOOLEAN NOT NULL DEFAULT false,
    suggest_comments BOOLEAN NOT NULL DEFAULT true,
    paper_comments BOOLEAN NOT NULL DEFAULT true,     -- comments for students on marked papers (alembic 0060)
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE gradebook_terms (
    term_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    name VARCHAR(40) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    CHECK (end_date >= start_date)
);
CREATE INDEX idx_gradebook_terms_teacher ON gradebook_terms (teacher_id, start_date);

CREATE TABLE gradebook_columns (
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
);

CREATE TABLE gradebook_marks (
    mark_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    column_id UUID NOT NULL REFERENCES gradebook_columns(column_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    status VARCHAR(10) NOT NULL CHECK (status IN ('score', 'excused', 'missing')),
    points DECIMAL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (column_id, student_id)
);


-- Phase 101: grades into the school's own gradebook. The school's student list as the teacher pasted it,
-- paired with Lulia's students, and what each send of a column carried.
CREATE TABLE school_gradebook_classes (
    class_id UUID PRIMARY KEY REFERENCES classes(class_id) ON DELETE CASCADE,
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    system VARCHAR(32) NOT NULL DEFAULT 'other',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE school_gradebook_rows (
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    school_name VARCHAR(120) NOT NULL,
    school_id VARCHAR(32),
    student_id UUID REFERENCES students(student_id) ON DELETE SET NULL,
    PRIMARY KEY (class_id, position)
);
CREATE UNIQUE INDEX idx_school_gradebook_rows_student ON school_gradebook_rows (class_id, student_id) WHERE student_id IS NOT NULL;

CREATE TABLE school_gradebook_sends (
    send_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    column_key VARCHAR(80) NOT NULL,
    system VARCHAR(32) NOT NULL,
    route VARCHAR(10) NOT NULL CHECK (route IN ('file', 'copy')),
    scores JSONB NOT NULL DEFAULT '{}'::jsonb,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_school_gradebook_sends_column ON school_gradebook_sends (class_id, column_key, sent_at DESC);

-- Report comments (Phase 102): one a student and term; a NULL term is the whole year.
CREATE TABLE gradebook_comments (
    comment_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    term_id UUID REFERENCES gradebook_terms(term_id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    suggested BOOLEAN NOT NULL DEFAULT false,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX idx_gradebook_comments_student_term
    ON gradebook_comments (class_id, student_id, COALESCE(term_id, '00000000-0000-0000-0000-000000000000'::uuid));

-- IXL skills in the gradebook (Phase 104, alembic 0049): where a column came from, what a cell Lulia filled was
-- worked out from (a cell the teacher typed has none), and the class's way of grading IXL.
ALTER TABLE gradebook_columns ADD COLUMN IF NOT EXISTS source JSONB;
ALTER TABLE gradebook_marks ADD COLUMN IF NOT EXISTS detail JSONB;
ALTER TABLE gradebook_settings ADD COLUMN IF NOT EXISTS ixl_rule JSONB;
CREATE UNIQUE INDEX IF NOT EXISTS idx_gradebook_columns_ixl_skill
    ON gradebook_columns (class_id, (source->>'skill')) WHERE source->>'provider' = 'ixl';
