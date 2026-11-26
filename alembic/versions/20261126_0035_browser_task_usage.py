"""Attribute pilot usage to a teacher command across browser and worker calls."""
from alembic import op

revision = "0035_browser_task_usage"
down_revision = "0034_growth_followup"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE browser_pilot_tasks (
            task_id UUID PRIMARY KEY,
            teacher_id UUID NOT NULL REFERENCES teachers ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes ON DELETE CASCADE,
            kind TEXT NOT NULL DEFAULT 'planning',
            last_step TEXT,
            refused_before_call BOOLEAN NOT NULL DEFAULT FALSE,
            outcome TEXT NOT NULL DEFAULT 'active' CHECK
                (outcome IN ('active','completed','stopped','blocked','uncertain','failed')),
            started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX browser_pilot_period ON browser_pilot_tasks(started_at,teacher_id);
        ALTER TABLE llm_usage
            ALTER COLUMN cost_usd TYPE NUMERIC(16,10),
            ADD COLUMN browser_task_id UUID REFERENCES browser_pilot_tasks ON DELETE SET NULL,
            ADD COLUMN provider_response_id TEXT,
            ADD COLUMN measured BOOLEAN NOT NULL DEFAULT TRUE,
            ADD COLUMN web_search_calls INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN tool_cost_usd NUMERIC(14,8) NOT NULL DEFAULT 0,
            ADD COLUMN billed_usd NUMERIC(14,8) CHECK (billed_usd >= 0),
            ADD COLUMN billing_reference VARCHAR(160);
        CREATE INDEX llm_usage_browser_task ON llm_usage(browser_task_id) WHERE browser_task_id IS NOT NULL;
        CREATE UNIQUE INDEX llm_usage_browser_response ON llm_usage(browser_task_id,provider_response_id)
            WHERE browser_task_id IS NOT NULL AND provider_response_id IS NOT NULL;
        CREATE TABLE browser_pilot_materials (
            assignment_id UUID PRIMARY KEY,
            task_id UUID NOT NULL REFERENCES browser_pilot_tasks ON DELETE CASCADE,
            status TEXT NOT NULL,
            output_template_id TEXT,
            versions INTEGER NOT NULL,
            prepared BOOLEAN NOT NULL
        );
        CREATE INDEX browser_pilot_material_task ON browser_pilot_materials(task_id);
        CREATE FUNCTION record_browser_pilot_material() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                UPDATE browser_pilot_materials SET status='failed'
                    WHERE assignment_id=OLD.assignment_id AND status='generating';
                RETURN OLD;
            END IF;
            INSERT INTO browser_pilot_materials(assignment_id,task_id,status,output_template_id,versions,prepared)
                SELECT NEW.assignment_id,t.task_id,NEW.status,NEW.output_template_id,
                    CASE WHEN jsonb_typeof(NEW.work_order->'accommodation_versions')='array'
                         THEN jsonb_array_length(NEW.work_order->'accommodation_versions') ELSE 0 END,
                    NEW.work_order->>'prepared' IS NOT DISTINCT FROM 'true'
                FROM browser_pilot_tasks t WHERE t.teacher_id=NEW.teacher_id AND t.class_id=NEW.class_id
                  AND t.task_id::text=NEW.work_order->'browser_material'->>'pilot_task_id'
                ON CONFLICT (assignment_id) DO UPDATE SET status=EXCLUDED.status,
                    output_template_id=EXCLUDED.output_template_id,versions=EXCLUDED.versions,prepared=EXCLUDED.prepared;
            RETURN NEW;
        END $$;
        CREATE TRIGGER browser_pilot_material_updated AFTER INSERT OR UPDATE OF status,work_order ON assignments
            FOR EACH ROW WHEN (NEW.source_assignment_id IS NULL AND NEW.work_order->'browser_material' ? 'pilot_task_id')
            EXECUTE FUNCTION record_browser_pilot_material();
        CREATE TRIGGER browser_pilot_material_deleted AFTER DELETE ON assignments
            FOR EACH ROW WHEN (OLD.status='generating' AND OLD.work_order->'browser_material' ? 'pilot_task_id')
            EXECUTE FUNCTION record_browser_pilot_material();
    """)


def downgrade():
    op.execute("""
        DROP TRIGGER browser_pilot_material_updated ON assignments;
        DROP TRIGGER browser_pilot_material_deleted ON assignments;
        DROP FUNCTION record_browser_pilot_material();
        DROP TABLE browser_pilot_materials;
        ALTER TABLE llm_usage DROP COLUMN browser_task_id, DROP COLUMN provider_response_id,
            DROP COLUMN measured, DROP COLUMN web_search_calls, DROP COLUMN tool_cost_usd,
            DROP COLUMN billed_usd, DROP COLUMN billing_reference, ALTER COLUMN cost_usd TYPE NUMERIC(10,6);
        DROP TABLE browser_pilot_tasks;
    """)
