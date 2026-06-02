"""Create credit_transactions_v2 (the active credit ledger).

Revision ID: 0003_credit_txns_v2
Revises: 0002_genhist_class_id
Create Date: 2026-05-31

tools/credit_manager.py (charge_credits / refund_credits / grant_credits) and
billing.py (/usage, /transactions) all read+write `credit_transactions_v2`, but
NO migration ever created it — so every charge_credits() call fails with
`relation "credit_transactions_v2" does not exist`, silently breaking ALL credit
charging (clips/videos/games and the new assignment enforcement). Create it with
the superset of columns the code uses. The legacy `credit_transactions` /
`credit_accounts` tables are unused by the active code and left as-is.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0003_credit_txns_v2"
down_revision: Union[str, Sequence[str], None] = "0002_genhist_class_id"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS credit_transactions_v2 (
            transaction_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id     UUID NOT NULL REFERENCES teachers ON DELETE CASCADE,
            type           VARCHAR NOT NULL,   -- 'generation_charge' | 'refund' | 'pack_purchase' | 'manual_grant' | ...
            amount         INT NOT NULL,       -- negative = spend, positive = grant/refund
            balance_after  INT,
            reference_type VARCHAR,
            reference_id   VARCHAR,            -- assignment_id for charges; original txn id for refunds
            description    TEXT,
            metadata       JSONB,
            created_at     TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_credit_txns_v2_teacher "
        "ON credit_transactions_v2 (teacher_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_credit_txns_v2_reference "
        "ON credit_transactions_v2 (reference_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS credit_transactions_v2")
