"""Copies printed without Lulia's codes, graded from a scan (Phase 181).

``scan_batches.plain`` is the teacher's word on which sheet the uncoded pages of a stack are, and for which class:
``{"assignment_id", "class_id"}``. ``scan_pages.name_key`` is the private picture of where a plain copy's name is
written, shown to the teacher beside "Whose paper is this?" and deleted after two weeks; it never reaches a model.
"""
from alembic import op

revision = "0071_plain_scans"
down_revision = "0070_analytic_scores"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE scan_batches ADD COLUMN IF NOT EXISTS plain JSONB")
    op.execute("ALTER TABLE scan_pages ADD COLUMN IF NOT EXISTS name_key VARCHAR")


def downgrade():
    op.drop_column("scan_pages", "name_key")
    op.drop_column("scan_batches", "plain")
