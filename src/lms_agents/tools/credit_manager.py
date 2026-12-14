"""
Credit Manager — atomic credit operations with transaction logging.

CRITICAL: charge_credits uses database transactions to prevent race conditions.
"""
import logging
import os
from contextlib import closing
from uuid import uuid4

import psycopg2
from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.db import bind_teacher, get_connection
from src.lms_agents.config.feature_flags import billing_enabled
from src.lms_agents.config.pricing import get_credit_cost, TIERS

log = logging.getLogger(__name__)


def credits_enforced() -> bool:
    """Meter generated work when billing is on, or during an explicit metering pilot."""
    return billing_enabled() or os.environ.get("CREDITS_ENFORCED", "0") == "1"



def get_balance(teacher_id: str) -> int:
    """Combined balance (monthly + purchased)."""
    b = get_balance_breakdown(teacher_id)
    return b["monthly"] + b["purchased"]


def get_balance_breakdown(teacher_id: str) -> dict:
    """Return {monthly, purchased, total}. Monthly resets each billing cycle; purchased never expires."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(credit_balance, 0), COALESCE(credits_purchased, 0) FROM teachers WHERE teacher_id = %s",
        (teacher_id,),
    )
    row = cur.fetchone()
    cur.close(); conn.close()
    monthly = (row[0] if row else 0) or 0
    purchased = (row[1] if row else 0) or 0
    return {"monthly": monthly, "purchased": purchased, "total": monthly + purchased}


def check_credits(teacher_id: str, cost: int) -> dict:
    """Check if teacher has enough credits (monthly + purchased combined)."""
    b = get_balance_breakdown(teacher_id)
    total = b["total"]
    return {
        "sufficient": total >= cost,
        "balance": total,
        "monthly": b["monthly"],
        "purchased": b["purchased"],
        "cost": cost,
        "unlimited": False,
    }


class InsufficientCredits(Exception):
    def __init__(self, cost: int, balance: int):
        self.cost = cost
        self.balance = balance
        unit = "credit" if cost == 1 else "credits"
        super().__init__(f"This work needs {cost} {unit}. You have {balance} available.")


def check_generation_funds(work_order: dict) -> None:
    if credits_enforced() and not work_order.get("prepared"):
        cost = estimate_cost(work_order.get("output_template_id", "worksheet"),
                             len(work_order.get("accommodation_versions") or []))
        funds = check_credits(work_order["teacher_id"], cost)
        if not funds["sufficient"]:
            raise InsufficientCredits(cost, funds["balance"])


def debit_credits(cur, teacher_id, cost, reference_type, reference_id, description):
    """Spend the teacher's monthly credits first, preserving purchased rollover."""
    if type(cost) is not int or cost < 0:
        raise ValueError("Credit charges must be non-negative whole numbers")
    cur.execute(
        """SELECT credit_balance, COALESCE(credits_purchased, 0)
           FROM teachers WHERE teacher_id = %s FOR UPDATE""",
        (teacher_id,),
    )
    row = cur.fetchone()
    if not row:
        return {"success": False, "error": "Teacher not found"}

    monthly, purchased = row
    monthly = monthly or 0
    purchased = purchased or 0
    total = monthly + purchased

    if total < cost:
        return {
            "success": False, "error": "Insufficient credits",
            "balance": total, "monthly": monthly, "purchased": purchased, "cost": cost,
        }

    # Spend monthly first, then purchased
    monthly_used = min(cost, monthly)
    purchased_used = cost - monthly_used
    new_monthly = monthly - monthly_used
    new_purchased = purchased - purchased_used
    new_total = new_monthly + new_purchased

    transaction_id = str(uuid4())

    cur.execute(
        "UPDATE teachers SET credit_balance = %s, credits_purchased = %s WHERE teacher_id = %s",
        (new_monthly, new_purchased, teacher_id),
    )
    cur.execute(
        """INSERT INTO credit_transactions_v2
           (transaction_id, teacher_id, type, amount, balance_after,
            reference_type, reference_id, description, metadata)
           VALUES (%s, %s, 'generation_charge', %s, %s, %s, %s, %s, %s)""",
        (transaction_id, teacher_id, -cost, new_total,
         reference_type, reference_id, description,
         Json({"monthly_used": monthly_used, "purchased_used": purchased_used})),
    )
    log.info(
        f"[Credits] Charged {cost} from {teacher_id[:8]} "
        f"({monthly_used} monthly + {purchased_used} purchased), total: {new_total}"
    )
    return {
        "success": True,
        "balance_after": new_total,
        "monthly_after": new_monthly,
        "purchased_after": new_purchased,
        "monthly_used": monthly_used,
        "purchased_used": purchased_used,
        "transaction_id": transaction_id,
    }


def charge_credits(
    teacher_id: str,
    cost: int,
    reference_type: str = "",
    reference_id: str = "",
    description: str = "",
) -> dict:
    """Atomically spend credits for products that manage their own lifecycle."""
    try:
        with closing(get_connection()) as conn, conn, conn.cursor() as cur:
            return debit_credits(cur, teacher_id, cost, reference_type, reference_id, description)
    except Exception as exc:
        log.exception("Credit charge failed")
        return {"success": False, "error": "Credit charge unavailable"}


def debit_generated_material(cur, work_order: dict, assignment_id: str) -> None:
    """Charge in the transaction publishing this material, including legacy reserved jobs."""
    teacher = work_order["teacher_id"]
    cur.execute("SELECT 1 FROM assignments WHERE teacher_id=%s AND assignment_id=%s FOR UPDATE",
                (teacher, assignment_id))
    if not cur.fetchone():
        raise ValueError("Material does not belong to the charged account")
    cur.execute("""SELECT 1 FROM credit_transactions_v2 WHERE teacher_id=%s
                   AND type='generation_charge' AND reference_type='assignment' AND reference_id=%s""",
                (teacher, assignment_id))
    if cur.fetchone():
        return
    template = work_order.get("output_template_id", "worksheet")
    cost = estimate_cost(template, len(work_order.get("accommodation_versions") or []))
    if cost == 0:
        return
    result = debit_credits(cur, teacher, cost, "assignment", assignment_id, f"Assignment generation ({template})")
    if not result["success"]:
        if "balance" in result:
            raise InsufficientCredits(cost, result["balance"])
        raise RuntimeError(result["error"])


def charge_for_clip(
    teacher_id: str,
    duration_sec: int,
    clip_id: str = "",
) -> dict:
    """
    Charge credits for a Short Clip generation.
    Uses CLIP_CREDITS_PER_SECOND from pricing config.
    Returns the same shape as charge_credits().
    """
    from src.lms_agents.config.pricing import CLIP_CREDITS_PER_SECOND
    cost = duration_sec * CLIP_CREDITS_PER_SECOND
    return charge_credits(
        teacher_id=teacher_id,
        cost=cost,
        reference_type="short_clip",
        reference_id=clip_id,
        description=f"Short clip generation ({duration_sec} sec)",
    )


def refund_credits(teacher_id: str, original_transaction_id: str, reason: str = "") -> dict:
    """Reverse exactly one debit belonging to this account."""
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""SELECT transaction_id, amount, metadata FROM credit_transactions_v2
                       WHERE teacher_id=%s AND transaction_id=%s AND type='generation_charge'
                         AND amount < 0 FOR UPDATE""", (teacher_id, original_transaction_id))
        return _refund_locked_charge(cur, teacher_id, cur.fetchone(), reason)


def grant_credits(
    teacher_id: str,
    amount: int,
    reason: str = "",
    granted_by: str = "",
    bucket: str = "monthly",
) -> dict:
    """
    Grant credits.

    bucket="monthly" — adds to subscription balance (resets on billing cycle).
                       Used for: signup bonuses, subscription renewal, admin grants.
    bucket="purchased" — adds to purchased balance (never expires).
                         Used for: Stripe credit-pack purchases.
    """
    if type(amount) is not int or amount <= 0 or bucket not in ("monthly", "purchased"):
        raise ValueError("Invalid credit grant")
    column = "credit_balance" if bucket == "monthly" else "credits_purchased"
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        bind_teacher(cur, teacher_id)
        cur.execute(
            f"""UPDATE teachers SET {column} = COALESCE({column}, 0) + %s
                WHERE teacher_id = %s RETURNING credit_balance, COALESCE(credits_purchased, 0)""",
            (amount, teacher_id),
        )
        row = cur.fetchone()
        if not row:
            return {"success": False, "error": "Teacher not found"}
        monthly_after, purchased_after = row[0] or 0, row[1] or 0
        total_after = monthly_after + purchased_after
        cur.execute(
            """INSERT INTO credit_transactions_v2
               (transaction_id, teacher_id, type, amount, balance_after, description, metadata)
               VALUES (%s, %s, 'manual_grant', %s, %s, %s, %s)""",
            (str(uuid4()), teacher_id, amount, total_after, reason,
             Json({"granted_by": granted_by, "bucket": bucket})),
        )
    log.info(f"[Credits] Granted {amount} to {bucket} bucket for {teacher_id[:8]}, total: {total_after}")
    return {
        "success": True,
        "balance_after": total_after,
        "monthly_after": monthly_after,
        "purchased_after": purchased_after,
    }


def reward_share_use(
    creator_id: str,
    source_assignment_id: str,
    using_teacher_id: str,
    amount: int = 1,
) -> dict:
    """Reward a CREATOR with credits when another teacher adopts (copies/uses) their
    shared community content. Earned credits land in the never-expire 'purchased'
    bucket.

    Idempotent + farm-resistant:
      - No reward when a teacher uses their OWN content (creator == user).
      - At most ONE reward per (source content, adopting teacher) pair — re-using
        the same content again never pays again.
      - Race-safe: locks the creator's teacher row (SELECT FOR UPDATE) so two
        concurrent uses for the same creator serialize and can't both slip past
        the dedupe check.

    Best-effort: callers must not let a reward failure break the /use flow.
    Returns {rewarded: bool, ...}.
    """
    if not creator_id or not using_teacher_id or not source_assignment_id:
        return {"rewarded": False, "skipped": "missing ids"}
    if str(creator_id) == str(using_teacher_id):
        return {"rewarded": False, "skipped": "self-use"}
    if amount <= 0:
        return {"rewarded": False, "skipped": "non-positive amount"}

    ref = f"{source_assignment_id}:{using_teacher_id}"  # one reward per (content, adopter)
    conn = get_connection()
    conn.autocommit = False
    cur = conn.cursor()
    try:
        # Lock the creator row so concurrent rewards for the same creator serialize.
        bind_teacher(cur, creator_id)
        cur.execute(
            "SELECT COALESCE(credit_balance, 0), COALESCE(credits_purchased, 0) "
            "FROM teachers WHERE teacher_id = %s FOR UPDATE",
            (creator_id,),
        )
        row = cur.fetchone()
        if not row:
            conn.rollback()
            return {"rewarded": False, "skipped": "creator not found"}
        # Already rewarded for this (content, adopter)? Then no-op.
        cur.execute(
            "SELECT 1 FROM credit_transactions_v2 "
            "WHERE type = 'share_reward' AND reference_id = %s LIMIT 1",
            (ref,),
        )
        if cur.fetchone():
            conn.rollback()
            return {"rewarded": False, "skipped": "already rewarded"}

        monthly, purchased = (row[0] or 0), (row[1] or 0)
        new_purchased = purchased + amount
        new_total = monthly + new_purchased
        cur.execute(
            "UPDATE teachers SET credits_purchased = %s WHERE teacher_id = %s",
            (new_purchased, creator_id),
        )
        cur.execute(
            """INSERT INTO credit_transactions_v2
               (transaction_id, teacher_id, type, amount, balance_after,
                reference_type, reference_id, description, metadata)
               VALUES (%s, %s, 'share_reward', %s, %s, 'share_reward', %s, %s, %s)""",
            (str(uuid4()), creator_id, amount, new_total, ref,
             "Community share used by another teacher",
             Json({"source_assignment_id": str(source_assignment_id),
                   "using_teacher_id": str(using_teacher_id), "bucket": "purchased"})),
        )
        conn.commit()
        log.info(
            f"[Credits] Share reward +{amount} to creator {str(creator_id)[:8]} "
            f"for {str(source_assignment_id)[:8]} adopted by {str(using_teacher_id)[:8]}"
        )
        return {"rewarded": True, "amount": amount, "balance_after": new_total}
    except psycopg2.errors.UniqueViolation:
        # A concurrent reward for this exact (content, adopter) won the race and the
        # partial unique index (uq_share_reward_ref) caught the duplicate. Safe no-op.
        conn.rollback()
        return {"rewarded": False, "skipped": "already rewarded (race)"}
    except Exception as e:
        conn.rollback()
        log.error(f"[Credits] Share reward failed: {e}")
        return {"rewarded": False, "error": str(e)}
    finally:
        cur.close()
        conn.close()


def estimate_cost(template_id: str, accommodation_count: int = 0) -> int:
    """Estimate credit cost for a generation."""
    base = get_credit_cost(template_id)
    return base + (accommodation_count * get_credit_cost("accommodation_version"))


def refund_generation_charge(cur, teacher_id: str, reference_id: str, reason: str, *, reference_type=None) -> dict:
    """Reverse the matching charge once, in the caller's assignment/ledger transaction."""
    cur.execute("""SELECT transaction_id, amount, metadata FROM credit_transactions_v2
                   WHERE teacher_id=%s AND reference_id=%s AND type='generation_charge' AND amount < 0
                     AND (%s::text IS NULL OR reference_type=%s)
                   ORDER BY created_at DESC LIMIT 1 FOR UPDATE""",
                (teacher_id, reference_id, reference_type, reference_type))
    charge = cur.fetchone()
    return _refund_locked_charge(cur, teacher_id, charge, reason)


def _refund_locked_charge(cur, teacher_id, charge, reason):
    if not charge:
        return {"success": False, "skipped": "no charge found"}
    charge_id = str(charge["transaction_id"])
    cur.execute("""SELECT 1 FROM credit_transactions_v2 WHERE teacher_id=%s AND type='refund' AND reference_id=%s""",
                (teacher_id, charge_id))
    if cur.fetchone():
        return {"success": False, "skipped": "already refunded"}

    amount = -charge["amount"]
    # Before purchased credits existed, all charges came from the monthly balance.
    purchased = (charge["metadata"] or {}).get("purchased_used", 0)
    if type(purchased) is not int or not 0 <= purchased <= amount:
        raise ValueError("Invalid credit allocation on original charge")
    monthly = amount - purchased
    cur.execute("""UPDATE teachers SET credit_balance=COALESCE(credit_balance,0)+%s,
                   credits_purchased=COALESCE(credits_purchased,0)+%s WHERE teacher_id=%s
                   RETURNING credit_balance+credits_purchased AS total""", (monthly, purchased, teacher_id))
    balance = cur.fetchone()["total"]
    cur.execute("""INSERT INTO credit_transactions_v2
                   (transaction_id,teacher_id,type,amount,balance_after,reference_id,description)
                   VALUES (%s,%s,'refund',%s,%s,%s,%s)""", (str(uuid4()), teacher_id, amount, balance, charge_id, reason))
    return {"success": True, "refunded": amount, "balance_after": balance}


def refund_for_reference(teacher_id: str, reference_id: str, reason: str = "") -> dict:
    """Refund the generation charge for a reference as a standalone transaction."""
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        return refund_generation_charge(cur, teacher_id, reference_id, reason)
