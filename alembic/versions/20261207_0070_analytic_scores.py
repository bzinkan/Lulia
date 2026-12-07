"""Store a teacher's criterion selections with the grade they determine."""
from alembic import op

revision = "0070_analytic_scores"
down_revision = "0069_humanities_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE grades ADD COLUMN IF NOT EXISTS criterion_scores JSONB")


def downgrade():
    op.drop_column("grades", "criterion_scores")
