"""Add billing lifetime columns to teachers (fixes GET /billing/me 500).

Revision ID: 0001_billing_lifetime_cols
Revises: 0000_baseline
Create Date: 2026-05-31

billing.py `/me` selects `tier_started_at`, `lifetime_credits_purchased`, and
`lifetime_revenue_cents` from `teachers`, but no prior migration (or init.sql)
ever created them — so the endpoint 500s with `UndefinedColumn`, which makes the
whole credit/billing surface unreadable. Add them idempotently. They default to
0/NULL (safe to read immediately); populating them on subscription/purchase
events is a separate, optional enhancement.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0001_billing_lifetime_cols"
down_revision: Union[str, Sequence[str], None] = "0000_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Raw IF NOT EXISTS so this is a no-op on any DB that already has the columns.
    op.execute(
        """
        ALTER TABLE teachers
            ADD COLUMN IF NOT EXISTS tier_started_at TIMESTAMP,
            ADD COLUMN IF NOT EXISTS lifetime_credits_purchased INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS lifetime_revenue_cents INT NOT NULL DEFAULT 0
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE teachers
            DROP COLUMN IF EXISTS tier_started_at,
            DROP COLUMN IF EXISTS lifetime_credits_purchased,
            DROP COLUMN IF EXISTS lifetime_revenue_cents
        """
    )
