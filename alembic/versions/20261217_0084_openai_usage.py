"""OpenAI cache, reasoning and media accounting. No prompt or media content."""
from alembic import op

revision = "0084_openai_usage"
down_revision = "0083_dismiss_classroom_alerts"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""ALTER TABLE public.llm_usage
        ADD COLUMN reasoning_tokens integer NOT NULL DEFAULT 0,
        ADD COLUMN cache_write_12h_tokens integer NOT NULL DEFAULT 0,
        ADD COLUMN image_input_tokens integer NOT NULL DEFAULT 0,
        ADD COLUMN image_cache_read_tokens integer NOT NULL DEFAULT 0,
        ADD COLUMN operation text NOT NULL DEFAULT 'text',
        ADD COLUMN outcome text NOT NULL DEFAULT 'completed',
        ADD COLUMN retries integer NOT NULL DEFAULT 0""")


def downgrade():
    op.execute("""ALTER TABLE public.llm_usage
        DROP COLUMN reasoning_tokens, DROP COLUMN cache_write_12h_tokens,
        DROP COLUMN image_input_tokens, DROP COLUMN image_cache_read_tokens,
        DROP COLUMN operation, DROP COLUMN outcome, DROP COLUMN retries""")
