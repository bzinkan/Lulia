"""Track selected Drive folders and their authorized direct files."""
from alembic import op

revision = "0028_drive_source_folders"
down_revision = "0027_password_resets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE google_integration_sources
            ADD COLUMN is_drive_folder BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN directly_selected BOOLEAN NOT NULL DEFAULT TRUE,
            ADD COLUMN drive_folder_id UUID REFERENCES google_integration_sources(id) ON DELETE CASCADE,
            ADD CONSTRAINT google_source_folder_type CHECK (
                (NOT is_drive_folder OR (provider = 'drive' AND drive_folder_id IS NULL))
                AND (drive_folder_id IS NULL OR provider = 'drive')
                AND (directly_selected OR drive_folder_id IS NOT NULL)
            );
        CREATE INDEX google_source_drive_folder ON google_integration_sources(drive_folder_id)
            WHERE drive_folder_id IS NOT NULL;
        -- Re-read already linked files once with the updated heading parser.
        -- Keep the last successful check and its planning data until that read succeeds.
        UPDATE google_integration_sources SET version=NULL WHERE provider='drive' AND version IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE google_integration_sources SET drive_folder_id=NULL
            WHERE drive_folder_id IS NOT NULL AND directly_selected;
        DELETE FROM google_integration_sources WHERE is_drive_folder;
        ALTER TABLE google_integration_sources
            DROP CONSTRAINT google_source_folder_type, DROP COLUMN drive_folder_id,
            DROP COLUMN directly_selected, DROP COLUMN is_drive_folder;
    """)
