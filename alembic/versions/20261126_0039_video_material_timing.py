"""Measure accepted-video material latency through the actual ready write."""
from alembic import op

revision = "0039_video_material_timing"
down_revision = "0038_teacher_practice_sites"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE browser_pilot_tasks
            ADD COLUMN material_operation_id UUID,
            ADD COLUMN material_kind TEXT,
            ADD COLUMN material_selected_at TIMESTAMPTZ,
            ADD COLUMN material_ready_at TIMESTAMPTZ;
        CREATE FUNCTION record_video_material_ready() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE browser_pilot_tasks SET material_ready_at = clock_timestamp()
            WHERE task_id::text = NEW.work_order->'browser_material'->>'pilot_task_id'
              AND class_id = NEW.class_id AND teacher_id = NEW.teacher_id
              AND material_ready_at IS NULL AND material_selected_at IS NOT NULL
              AND (material_operation_id = NEW.assignment_id
                   OR material_operation_id::text = NEW.work_order->>'create_thread_id');
            RETURN NEW;
        END $$;
        CREATE TRIGGER video_material_ready AFTER INSERT OR UPDATE OF status ON assignments
        FOR EACH ROW WHEN (NEW.status='complete' AND NEW.source_assignment_id IS NULL
            AND NEW.work_order->'browser_material' ? 'video'
            AND NEW.work_order->'browser_material' ? 'pilot_task_id')
        EXECUTE FUNCTION record_video_material_ready();
    """)


def downgrade():
    op.execute("""
        DROP TRIGGER video_material_ready ON assignments;
        DROP FUNCTION record_video_material_ready();
        ALTER TABLE browser_pilot_tasks DROP COLUMN material_ready_at,
            DROP COLUMN material_selected_at, DROP COLUMN material_kind, DROP COLUMN material_operation_id;
    """)
