"""
Migration: add dual-bucket credits to teachers table.

Adds `credits_purchased` column for one-time credit-pack purchases that never
expire. The existing `credit_balance` column continues to represent the
monthly subscription allotment that resets each billing cycle.

Spending order in charge_credits(): monthly first, then purchased.

Idempotent — safe to re-run.
"""
import logging
import sys

from src.lms_agents.tools.db import get_connection

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def migrate():
    conn = get_connection()
    cur = conn.cursor()

    # Ensure the full billing column set exists. Phase 15 added the billing
    # *code* but not the schema, so on a fresh DB these columns may be absent.
    # We add every column this migration (and the credit/Stripe code) depends
    # on, all IF NOT EXISTS, so the script is self-contained and idempotent.
    cur.execute("""
        ALTER TABLE teachers
          ADD COLUMN IF NOT EXISTS tier VARCHAR DEFAULT 'free',
          ADD COLUMN IF NOT EXISTS credit_balance INT NOT NULL DEFAULT 25,
          ADD COLUMN IF NOT EXISTS credits_purchased INT NOT NULL DEFAULT 0,
          ADD COLUMN IF NOT EXISTS clip_previews_used_this_month INT NOT NULL DEFAULT 0,
          ADD COLUMN IF NOT EXISTS subscription_status VARCHAR,
          ADD COLUMN IF NOT EXISTS stripe_customer_id VARCHAR,
          ADD COLUMN IF NOT EXISTS stripe_subscription_id VARCHAR;
    """)
    log.info("Ensured billing columns on teachers (tier, credit_balance, "
             "credits_purchased, clip_previews_used_this_month, subscription_status, "
             "stripe_customer_id, stripe_subscription_id)")

    # Backfill: any existing Max tier teachers had "unlimited" (-1) credits.
    # Reset their monthly balance to the new 1500 cap so billing behaves consistently.
    cur.execute("""
        SELECT teacher_id, credit_balance, tier
        FROM teachers
        WHERE tier = 'max' AND (credit_balance IS NULL OR credit_balance < 1500)
    """)
    rows = cur.fetchall()
    for teacher_id, balance, tier in rows:
        log.info(f"Backfilling Max teacher {teacher_id}: balance {balance} -> 1500")
        cur.execute(
            "UPDATE teachers SET credit_balance = 1500 WHERE teacher_id = %s",
            (teacher_id,),
        )

    conn.commit()
    cur.close()
    conn.close()
    log.info(f"Migration complete. {len(rows)} Max-tier teachers backfilled to 1500 monthly credits.")


if __name__ == "__main__":
    try:
        migrate()
    except Exception as e:
        log.error(f"Migration failed: {e}")
        sys.exit(1)
