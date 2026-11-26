"""Reserve each browser-agent observation once and meter active and waiting time."""
from alembic import op

revision = "0041_browser_agent_runs"
down_revision = ("0040_teacher_site_tasks", "0039_gradebook_video_merge")
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      ALTER TABLE browser_pilot_tasks ADD COLUMN site_planned BOOLEAN NOT NULL DEFAULT FALSE;
      CREATE TABLE browser_site_plans (
        task_id UUID PRIMARY KEY REFERENCES browser_pilot_tasks ON DELETE CASCADE,
        fingerprint CHAR(64) NOT NULL,
        proposal BYTEA
      );
      UPDATE browser_pilot_tasks SET site_planned=TRUE WHERE kind='work_on_site' OR last_step='work_on_site';
      CREATE TABLE browser_site_runs (
        task_id UUID PRIMARY KEY REFERENCES browser_pilot_tasks ON DELETE CASCADE,
        run_id UUID NOT NULL UNIQUE,
        host TEXT,
        command_hash CHAR(64),
        state TEXT NOT NULL CHECK (state IN ('working','waiting','paused','stopped','complete')),
        reason TEXT,
        steps INTEGER NOT NULL DEFAULT 0,
        allowance INTEGER NOT NULL,
        checkpoint INTEGER NOT NULL DEFAULT 0,
        last_progress INTEGER NOT NULL DEFAULT 0,
        revisions TEXT[] NOT NULL DEFAULT '{}',
        surfaces TEXT[] NOT NULL DEFAULT '{}',
        activity JSONB NOT NULL DEFAULT '[]',
        pending_revision UUID,
        pending_at TIMESTAMPTZ,
        changed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        active_ms BIGINT NOT NULL DEFAULT 0,
        waiting_ms BIGINT NOT NULL DEFAULT 0
      );
      CREATE TABLE browser_task_timing (
        task_id UUID PRIMARY KEY REFERENCES browser_pilot_tasks ON DELETE CASCADE,
        phase TEXT NOT NULL CHECK (phase IN ('working','waiting','finished')),
        sequence BIGINT NOT NULL,
        changed_at TIMESTAMPTZ NOT NULL,
        active_ms BIGINT NOT NULL,
        waiting_ms BIGINT NOT NULL
      );
    """)


def downgrade():
    op.execute("DROP TABLE browser_task_timing,browser_site_plans,browser_site_runs; ALTER TABLE browser_pilot_tasks DROP COLUMN site_planned")
