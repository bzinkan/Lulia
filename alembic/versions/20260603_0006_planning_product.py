"""Planning product: create missing billing tables + class period length.

Revision ID: 0006_planning_product
Revises: 0005_share_reward_unique
Create Date: 2026-06-03

Additive only (nothing dropped):
  - subscription_history: referenced by stripe_webhooks.py but never created
    (INSERTs were failing silently). Tracks tier changes.
  - invoices: referenced by stripe_webhooks.py + billing.py, never created.
  - classes.period_length_minutes: the teacher's class length, fed to the planner
    (run_planner already accepts period_length_minutes).
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0006_planning_product"
down_revision: Union[str, Sequence[str], None] = "0005_share_reward_unique"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS subscription_history (
            history_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            teacher_id UUID,
            stripe_subscription_id VARCHAR,
            tier VARCHAR,
            action VARCHAR,
            previous_tier VARCHAR,
            amount_cents INT,
            created_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_subscription_history_teacher "
        "ON subscription_history (teacher_id, created_at DESC)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS invoices (
            invoice_id VARCHAR PRIMARY KEY,
            teacher_id UUID,
            amount_cents INT,
            status VARCHAR,
            pdf_url VARCHAR,
            hosted_invoice_url VARCHAR,
            paid_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_invoices_teacher "
        "ON invoices (teacher_id, created_at DESC)"
    )
    op.execute(
        "ALTER TABLE classes ADD COLUMN IF NOT EXISTS period_length_minutes INT DEFAULT 50"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE classes DROP COLUMN IF EXISTS period_length_minutes")
    op.execute("DROP TABLE IF EXISTS invoices")
    op.execute("DROP TABLE IF EXISTS subscription_history")
