"""Enroll the browser assistant pilot through explicit teacher feature overrides."""
from alembic import op

revision = "0036_browser_pilot_accounts"
down_revision = ("0035_browser_task_usage", "0032_drive_reread_calendars")
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""INSERT INTO feature_flags (key,name,description,default_enabled)
                  VALUES ('browser_assistant','Browser assistant','Teacher-directed browser task pilot.',false)
                  ON CONFLICT (key) DO NOTHING""")


def downgrade():
    op.execute("DELETE FROM teacher_feature_overrides WHERE flag_key='browser_assistant'")
    op.execute("DELETE FROM feature_flags WHERE key='browser_assistant'")
