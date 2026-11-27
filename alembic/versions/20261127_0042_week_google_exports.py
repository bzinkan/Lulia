"""A week's plan saved to Google Sheets or Google Docs (Phase 90).

google_exports remembers each file Lulia saved to a teacher's Drive, so a second click
opens it instead of making a copy. A week's files belong to a plan, and a plan changes
(a revised day, a material made), so the row keeps the plan and a fingerprint of what
the file holds: the same week reopens its file, a changed week gets a new one.
"""
from alembic import op

revision = "0042_week_google_exports"
down_revision = "0041_browser_agent_runs"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      ALTER TABLE google_exports
        ADD COLUMN IF NOT EXISTS plan_id UUID REFERENCES lesson_plans(plan_id) ON DELETE CASCADE,
        ADD COLUMN IF NOT EXISTS fingerprint VARCHAR(64);
      ALTER TABLE google_exports DROP CONSTRAINT IF EXISTS google_exports_check;
      ALTER TABLE google_exports DROP CONSTRAINT IF EXISTS google_exports_target_check;
      ALTER TABLE google_exports ADD CONSTRAINT google_exports_target_check
        CHECK (assignment_id IS NOT NULL OR class_id IS NOT NULL OR plan_id IS NOT NULL);
      CREATE INDEX IF NOT EXISTS idx_google_exports_plan
        ON google_exports (teacher_id, plan_id, kind, created_at DESC) WHERE plan_id IS NOT NULL;
    """)


def downgrade():
    op.execute("""
      DELETE FROM google_exports WHERE assignment_id IS NULL AND class_id IS NULL;
      DROP INDEX IF EXISTS idx_google_exports_plan;
      ALTER TABLE google_exports DROP CONSTRAINT IF EXISTS google_exports_target_check;
      ALTER TABLE google_exports ADD CONSTRAINT google_exports_check
        CHECK (assignment_id IS NOT NULL OR class_id IS NOT NULL);
      ALTER TABLE google_exports DROP COLUMN IF EXISTS fingerprint, DROP COLUMN IF EXISTS plan_id;
    """)
