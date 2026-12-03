"""Which game a class's game is (Phase 153).

`class_games.game` names the game on the shelf: the quiz board, bingo, loop cards or around the room. `way` still
says where it is played. The column is empty on a row an older API writes while a release rolls out, and
`class_games.game_of` reads such a row by its way, so nothing has to be filled in for it to keep working. That is
also why the column has no NOT NULL and no default: the API before this one never names it.
"""
from alembic import op

revision = "0063_class_game_kind"
down_revision = "0062_class_games"
branch_labels = None
depends_on = None

STATEMENTS = (
    "ALTER TABLE class_games ADD COLUMN IF NOT EXISTS game VARCHAR(20)",
    "ALTER TABLE class_games DROP CONSTRAINT IF EXISTS class_games_game_check",
    "ALTER TABLE class_games ADD CONSTRAINT class_games_game_check "
    "CHECK (game IN ('board', 'bingo', 'loop', 'room'))",
    "UPDATE class_games SET game = CASE way WHEN 'paper' THEN 'bingo' ELSE 'board' END WHERE game IS NULL",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("ALTER TABLE class_games DROP CONSTRAINT IF EXISTS class_games_game_check")
    op.execute("ALTER TABLE class_games DROP COLUMN IF EXISTS game")
