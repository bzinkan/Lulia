"""A class's own games (Phase 152).

`class_games` keeps one game a row: a set of questions for one class of one teacher, played from the teacher's laptop
(a quiz board; `state` is the teams and the taps, so a page opened again shows the same game) or on paper (bingo).
`source` says where the questions came from: the class's sheets, or a sheet Lulia wrote for the game. A team's score is
never a grade and no student is named here. Nothing to do with the shelved live games (`game_sessions`, `arcade_*`).
"""
from alembic import op

revision = "0062_class_games"
down_revision = "0061_lesson_days"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS class_games (
            game_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            title TEXT NOT NULL DEFAULT 'Class game',
            way VARCHAR(20) NOT NULL CHECK (way IN ('laptop', 'paper')),
            status VARCHAR(20) NOT NULL DEFAULT 'ready' CHECK (status IN ('ready', 'writing', 'failed')),
            source JSONB NOT NULL DEFAULT '{}'::jsonb,
            questions JSONB NOT NULL DEFAULT '[]'::jsonb,
            state JSONB NOT NULL DEFAULT '{}'::jsonb,
            error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
    op.execute("CREATE INDEX IF NOT EXISTS idx_class_games_class ON class_games (class_id, created_at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS class_games")
