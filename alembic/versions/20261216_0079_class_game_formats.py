"""Allow Beat the Clock and Four in a Row without changing existing class games."""
from alembic import op


revision = "0079_class_game_formats"
down_revision = "0078_google_handoff"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE class_games DROP CONSTRAINT IF EXISTS class_games_game_check")
    op.execute("ALTER TABLE class_games ADD CONSTRAINT class_games_game_check "
               "CHECK (game IN ('board', 'bingo', 'loop', 'room', 'clock', 'four'))")


def downgrade() -> None:
    # Retain already-created games for the next upgrade. The previous API can only write its four formats.
    op.execute("ALTER TABLE class_games DROP CONSTRAINT IF EXISTS class_games_game_check")
    op.execute("ALTER TABLE class_games ADD CONSTRAINT class_games_game_check "
               "CHECK (game IN ('board', 'bingo', 'loop', 'room')) NOT VALID")
