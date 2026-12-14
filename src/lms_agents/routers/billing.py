"""Teacher-facing billing — plan info, credit balance, checkout, invoices."""
import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

from src.lms_agents.tools.stripe_client import (
    create_customer, create_checkout_session, create_portal_session, cancel_subscription, pack_price_matches,
    configured, subscription_price_matches,
)
from src.lms_agents.routers.browser_coaching import require_browser_assistant
from src.lms_agents.tools import browser_pilot_costs
from src.lms_agents.tools.credit_manager import credits_enforced, estimate_cost
from src.lms_agents.config.feature_flags import billing_enabled, credit_packs_enabled, launch_mode
from src.lms_agents.config.pricing import TIERS, LAUNCH_TIERS, CREDIT_PACKS, get_stripe_price_id
from src.lms_agents.tools.auth import assert_owners_or_403, require_teacher

router = APIRouter(prefix="/billing", tags=["Billing"])


def _subscription_options():
    if not billing_enabled():
        return []
    return LAUNCH_TIERS if launch_mode() else ["free", "basic", "plus", "premium", "max"]


def _checkout_ready(price_env: str) -> bool:
    return configured(webhook=True) and get_stripe_price_id(price_env).startswith("price_")


def _checkout_customer(conn, teacher_id, *, subscription=False):
    # Hold the row lock through customer creation so two tabs cannot attach
    # different customers to the same teacher. Stripe also deduplicates retries.
    with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""SELECT stripe_customer_id, stripe_subscription_id, subscription_status,
                              email, name FROM teachers
                       WHERE teacher_id = %s FOR UPDATE""", (teacher_id,))
        teacher = cur.fetchone()
        if not teacher:
            raise HTTPException(404, "Teacher not found")
        if subscription and teacher["stripe_subscription_id"] and teacher["subscription_status"] not in (
            "canceled", "incomplete_expired"
        ):
            raise HTTPException(409, "Manage the existing subscription in the billing portal.")
        if teacher["stripe_customer_id"]:
            return teacher["stripe_customer_id"]
        customer_id = create_customer(teacher["email"], teacher["name"], idempotency_key=f"lulia-customer-{teacher_id}")
        if not customer_id:
            raise HTTPException(502, "Could not open checkout")
        cur.execute("UPDATE teachers SET stripe_customer_id = %s WHERE teacher_id = %s", (customer_id, teacher_id))
        return customer_id


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _private_rows(teacher_id, rows):
    """Check every returned owner before projecting the public response fields."""
    result = [dict(row) for row in rows]
    if result:
        assert_owners_or_403(teacher_id, [row.pop("teacher_id", None) for row in result])
    return result


@router.get("/me")
async def billing_status(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Current billing status: tier, credits, subscription info."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT teacher_id, tier, COALESCE(credit_balance, 0) AS credit_balance,
                  COALESCE(credits_purchased, 0) AS credits_purchased, subscription_status,
                  (stripe_subscription_id IS NOT NULL AND COALESCE(subscription_status, '')
                   NOT IN ('canceled', 'incomplete_expired')) AS has_subscription,
                  (stripe_customer_id IS NOT NULL) AS has_billing_account,
                  tier_started_at, lifetime_credits_purchased, lifetime_revenue_cents
           FROM teachers WHERE teacher_id = %s""",
        (teacher_id,),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Teacher not found"}, status_code=404)

    row, = _private_rows(teacher_id, [row])
    tier = row.get("tier", "free")
    tier_config = TIERS.get(tier, TIERS["free"])
    next_tier = next((name for name in _subscription_options()
                      if TIERS[name]["price_cents"] > tier_config["price_cents"]), None)

    return {
        **dict(row),
        "credits_remaining": row["credit_balance"] + row["credits_purchased"],
        "credits_per_month": tier_config["credits_per_month"],
        "max_classes": tier_config["max_classes"],
        "price_cents": tier_config["price_cents"],
        "upgrade_tier": next_tier,
        "upgrade_checkout_available": bool(next_tier and not row["has_subscription"]
                                           and _checkout_ready(TIERS[next_tier]["stripe_price_env"])),
    }


@router.get("/usage")
async def credit_usage(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """This month's credit usage breakdown."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT charge.teacher_id, reference_type, COUNT(*) as count, SUM(ABS(amount)) as credits_used
           FROM credit_transactions_v2 AS charge
           WHERE teacher_id = %s::uuid AND type = 'generation_charge'
             AND NOT EXISTS (SELECT 1 FROM credit_transactions_v2 AS refund
                             WHERE refund.teacher_id = charge.teacher_id AND refund.type = 'refund'
                               AND refund.reference_id = charge.transaction_id::text)
             AND created_at > date_trunc('month', NOW())
           GROUP BY charge.teacher_id, reference_type ORDER BY credits_used DESC""",
        (teacher_id,),
    )
    rows = cur.fetchall()
    cur.close()
    usage = _private_rows(teacher_id, rows)
    total_used = sum(u["credits_used"] for u in usage)
    return {"usage": usage, "total_used": total_used}


@router.get("/browser-tasks", dependencies=[Depends(require_browser_assistant)])
def browser_task_usage(response: Response, teacher_id: str = Depends(require_teacher),
                       month: Optional[str] = Query(None, pattern=r"^\d{4}-(?:0[1-9]|1[012])$")):
    """The signed-in pilot teacher's own task costs and generation credits."""
    selected = month or datetime.now(timezone.utc).strftime("%Y-%m")
    if selected.startswith("0000") or selected == "9999-12":
        raise HTTPException(422, "Choose a supported calendar month.")
    rows = browser_pilot_costs.tasks(selected, teacher_id=teacher_id)
    visible = ("task_id", "started_at", "kind", "outcome", "metered_usd", "actual_usd",
               "credits_used", "projected_credits", "generation_seconds","active_seconds","waiting_seconds",
               "site_steps","site_checkpoints","calls")
    response.headers["Cache-Control"] = "private, no-store"
    return {"month": selected, "credits_enforced": credits_enforced(),
            "tasks": [{field: row[field] for field in visible} for row in reversed(rows)]}


@router.get("/transactions")
async def credit_transactions(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Credit transaction history."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT teacher_id, type, amount, balance_after, created_at FROM credit_transactions_v2
           WHERE teacher_id = %s::uuid ORDER BY created_at DESC LIMIT 50""",
        (teacher_id,),
    )
    rows = cur.fetchall()
    cur.close()
    return {"transactions": _private_rows(teacher_id, rows)}


@router.get("/invoices")
async def list_invoices(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Invoice history."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT teacher_id, amount_cents, status, pdf_url, hosted_invoice_url, paid_at, created_at FROM invoices
           WHERE teacher_id = %s::uuid ORDER BY created_at DESC LIMIT 20""",
        (teacher_id,),
    )
    rows = cur.fetchall()
    cur.close()
    return {"invoices": _private_rows(teacher_id, rows)}


@router.get("/credit-packs")
async def credit_packs():
    """Available credit packs for purchase."""
    return {"packs": [{"id": p["id"], "credits": p["credits"], "name": p["name"], "price_cents": p["price_cents"],
                       "checkout_available": credit_packs_enabled() and _checkout_ready(p["stripe_price_env"])}
                      for p in CREDIT_PACKS]}


@router.get("/estimate")
async def estimate(template_id: str = Query("worksheet"), accommodations: int = Query(0)):
    """Estimate credit cost before generation."""
    cost = estimate_cost(template_id, accommodations)
    return {"template_id": template_id, "cost": cost, "accommodations": accommodations}


class CheckoutRequest(BaseModel):
    tier: Optional[str] = None
    pack_id: Optional[str] = None


@router.post("/checkout/subscription")
async def checkout_subscription(
    req: CheckoutRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Create Stripe checkout session for subscription."""
    if req.tier not in _subscription_options() or req.tier == "free":
        return JSONResponse({"error": "Invalid tier"}, status_code=400)
    if not _checkout_ready(TIERS[req.tier]["stripe_price_env"]):
        return JSONResponse({"error": "Subscription checkout is unavailable"}, status_code=503)

    price_id = get_stripe_price_id(TIERS[req.tier]["stripe_price_env"])
    if not subscription_price_matches(price_id, TIERS[req.tier]["price_cents"]):
        return JSONResponse({"error": "This plan is unavailable at the displayed price"}, status_code=503)
    customer_id = _checkout_customer(conn, teacher_id, subscription=True)

    dashboard_url = os.environ.get("DASHBOARD_URL", "http://localhost:3001")
    url = create_checkout_session(
        customer_id, price_id,
        success_url=f"{dashboard_url}/billing",
        cancel_url=f"{dashboard_url}/billing",
    )
    if not url:
        return JSONResponse({"error": "Could not create checkout session"}, status_code=500)
    return {"checkout_url": url}


@router.post("/checkout/credits")
async def checkout_credits(
    req: CheckoutRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Create Stripe checkout session for credit pack purchase."""
    pack = next((p for p in CREDIT_PACKS if p["id"] == req.pack_id), None)
    if not pack:
        return JSONResponse({"error": "Invalid pack"}, status_code=400)
    if not credit_packs_enabled() or not _checkout_ready(pack["stripe_price_env"]):
        return JSONResponse({"error": "Credit checkout is unavailable"}, status_code=503)

    price_id = get_stripe_price_id(pack["stripe_price_env"])
    if not pack_price_matches(price_id, pack["price_cents"]):
        return JSONResponse({"error": "This credit pack is unavailable at the displayed price"}, status_code=503)
    customer_id = _checkout_customer(conn, teacher_id)

    dashboard_url = os.environ.get("DASHBOARD_URL", "http://localhost:3001")
    url = create_checkout_session(
        customer_id, price_id,
        success_url=f"{dashboard_url}/billing",
        cancel_url=f"{dashboard_url}/billing",
        mode="payment", payment_metadata={"lulia_pack": pack["id"], "lulia_price": price_id},
    )
    if not url:
        return JSONResponse({"error": "Could not create checkout session"}, status_code=502)
    return {"checkout_url": url}


@router.post("/portal")
async def customer_portal(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Create Stripe customer portal session."""
    if not configured():
        raise HTTPException(503, "The billing portal is unavailable.")
    cur = conn.cursor()
    cur.execute("SELECT stripe_customer_id FROM teachers WHERE teacher_id = %s", (teacher_id,))
    row = cur.fetchone()
    cur.close()
    if not row or not row[0]:
        return JSONResponse({"error": "No Stripe customer"}, status_code=400)

    dashboard_url = os.environ.get("DASHBOARD_URL", "http://localhost:3001")
    url = create_portal_session(row[0], f"{dashboard_url}/billing")
    if not url:
        raise HTTPException(502, "Could not open the billing portal.")
    return {"portal_url": url}


@router.post("/cancel")
async def cancel(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Cancel subscription at period end."""
    cur = conn.cursor()
    cur.execute("SELECT stripe_subscription_id, stripe_customer_id FROM teachers WHERE teacher_id = %s", (teacher_id,))
    row = cur.fetchone()
    cur.close()
    if not row or not row[0] or not row[1]:
        return JSONResponse({"error": "No subscription"}, status_code=400)

    success = cancel_subscription(row[0], row[1])
    return {"status": "canceling" if success else "failed"}
