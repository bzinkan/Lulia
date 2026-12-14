"""One teacher per Stripe account, one grant or reversal per payment or charge."""
from alembic import op


revision = "0075_billing_isolation"
down_revision = "0074_grade_spreads"
branch_labels = None
depends_on = None


def upgrade():
    # Never guess an owner or delete duplicate financial records. Fail the release
    # before building the indexes, without including identifying values in logs.
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM teachers WHERE stripe_customer_id IS NOT NULL
                       GROUP BY stripe_customer_id HAVING count(*) > 1)
            OR EXISTS (SELECT 1 FROM teachers WHERE stripe_subscription_id IS NOT NULL
                       GROUP BY stripe_subscription_id HAVING count(*) > 1)
            OR EXISTS (SELECT 1 FROM credit_transactions_v2
                       WHERE reference_id IS NOT NULL AND (
                           (type = 'pack_purchase' AND reference_type = 'stripe_payment_intent')
                           OR type = 'refund'
                           OR (type = 'generation_charge' AND reference_type = 'assignment' AND reference_id <> ''))
                       GROUP BY type, reference_id HAVING count(*) > 1)
            THEN
                RAISE EXCEPTION 'Reconcile duplicate Stripe owners or ledger entries before enabling billing isolation';
            END IF;
        END $$;
        ALTER TABLE teachers ADD COLUMN IF NOT EXISTS stripe_subscription_created BIGINT,
                             ADD COLUMN IF NOT EXISTS stripe_credited_period_start BIGINT;
        CREATE UNIQUE INDEX IF NOT EXISTS uq_teacher_stripe_customer ON teachers (stripe_customer_id)
            WHERE stripe_customer_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS uq_teacher_stripe_subscription ON teachers (stripe_subscription_id)
            WHERE stripe_subscription_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS uq_stripe_pack_intent ON credit_transactions_v2 (reference_id)
            WHERE type = 'pack_purchase' AND reference_type = 'stripe_payment_intent';
        CREATE UNIQUE INDEX IF NOT EXISTS uq_credit_charge_refund ON credit_transactions_v2 (reference_id)
            WHERE type = 'refund';
        CREATE UNIQUE INDEX IF NOT EXISTS uq_credit_assignment_charge ON credit_transactions_v2 (reference_id)
            WHERE type = 'generation_charge' AND reference_type = 'assignment' AND reference_id <> '';
    """)


def downgrade():
    op.execute("""
        DROP INDEX IF EXISTS uq_credit_assignment_charge, uq_credit_charge_refund, uq_stripe_pack_intent,
                             uq_teacher_stripe_subscription, uq_teacher_stripe_customer;
        ALTER TABLE teachers DROP COLUMN IF EXISTS stripe_subscription_created,
                             DROP COLUMN IF EXISTS stripe_credited_period_start;
    """)
