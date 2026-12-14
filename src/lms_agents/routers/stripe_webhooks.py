"""Verify Stripe deliveries, then reconcile exactly one account per transaction."""
import logging
from contextlib import closing

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from psycopg2.extras import RealDictCursor
from starlette.concurrency import run_in_threadpool

from src.lms_agents.config.pricing import CREDIT_PACKS, TIERS, get_stripe_price_id
from src.lms_agents.tools.db import bind_verified_customer, get_connection
from src.lms_agents.tools.stripe_client import (
    construct_webhook_event, current_subscription, live_mode, price_matches,
)

log = logging.getLogger(__name__)
router = APIRouter(tags=["Stripe Webhooks"])

_EVENTS = {
    "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
    "invoice.payment_succeeded", "invoice.payment_failed", "payment_intent.succeeded",
}
_TERMINAL = {"canceled", "incomplete_expired"}
_ENTITLED = {"active", "trialing"}


@router.post("/api/v1/webhooks/stripe")
async def stripe_webhook(request: Request):
    event = construct_webhook_event(await request.body(), request.headers.get("stripe-signature", ""))
    if not event or event.get("livemode") is not live_mode() or not event.get("id"):
        return JSONResponse({"error": "Invalid Stripe delivery"}, status_code=400)
    kind = event.get("type")
    if kind not in _EVENTS:
        return {"received": True}
    obj = (event.get("data") or {}).get("object") or {}
    if not obj.get("id") or obj.get("livemode") is not live_mode():
        return JSONResponse({"error": "Invalid Stripe resource"}, status_code=400)
    if kind == "payment_intent.succeeded":
        # Subscription invoices also produce payment intents. They are not pack purchases.
        meta = obj.get("metadata") or {}
        if "lulia_pack" not in meta and "credits" not in meta:
            return {"received": True}
    try:
        applied = await run_in_threadpool(_process, event["id"], kind, obj)
    except Exception as exc:
        # No payload, customer identity, database exception details or hosted URLs in logs.
        log.error("Stripe reconciliation failed for %s (%s)", kind, type(exc).__name__)
        return JSONResponse({"error": "Billing reconciliation pending"}, status_code=503)
    return {"received": True, "duplicate": not applied}


def _process(event_id, kind, obj):
    # A failed operation rolls back the receipt too. Concurrent copies of this
    # event wait on its unique key. Distinct events serialize on the owner's row.
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""INSERT INTO processed_webhooks (event_id, event_type)
                       VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING event_id""", (event_id, kind))
        if not cur.fetchone():
            return False
        customer = obj.get("customer")
        teacher = bind_verified_customer(cur, customer)
        if not teacher:
            raise ValueError("Missing or ambiguous Stripe owner")
        cur.execute("""SELECT tier, stripe_subscription_id, subscription_status, stripe_subscription_created,
                              stripe_credited_period_start, credit_balance FROM teachers
                       WHERE teacher_id=%s AND stripe_customer_id=%s FOR UPDATE""", (teacher, customer))
        owner = cur.fetchone()
        if not owner:
            raise ValueError("Stripe owner changed")
        if kind == "payment_intent.succeeded":
            return _purchase(cur, teacher, obj)

        is_invoice = kind.startswith("invoice.")
        subscription_id = _invoice_subscription(obj) if is_invoice else obj["id"]
        if not subscription_id:
            raise ValueError("Missing invoice subscription")
        # The current provider state is authoritative, even on delayed failures,
        # same-second updates, and out-of-order creation and renewal events.
        sub = current_subscription(subscription_id, customer)
        _reconcile(cur, teacher, owner, sub)
        if kind == "invoice.payment_succeeded":
            _record_invoice(cur, teacher, obj)
        return True


def _invoice_subscription(invoice):
    details = (invoice.get("parent") or {}).get("subscription_details") or {}
    return invoice.get("subscription") or details.get("subscription")


def _record_invoice(cur, teacher, invoice):
    if invoice.get("status") != "paid" or invoice.get("currency") != "usd":
        raise ValueError("Expected a paid USD invoice")
    cur.execute("""INSERT INTO invoices (invoice_id, teacher_id, amount_cents, status,
                                        pdf_url, hosted_invoice_url, paid_at)
                   VALUES (%s, %s, %s, 'paid', %s, %s, NOW())
                   ON CONFLICT (invoice_id) DO UPDATE SET status='paid'
                   WHERE invoices.teacher_id=EXCLUDED.teacher_id RETURNING invoice_id""",
                (invoice["id"], teacher, invoice["amount_paid"], invoice.get("invoice_pdf"),
                 invoice.get("hosted_invoice_url")))
    if not cur.fetchone():
        raise ValueError("Invoice owner mismatch")


def _plan(sub):
    items = sub.get("items") or {}
    rows = items.get("data") or []
    if items.get("has_more") or len(rows) != 1 or rows[0].get("quantity") != 1:
        raise ValueError("Expected one subscription item")
    price = rows[0].get("price") or {}
    matches = [name for name, cfg in TIERS.items() if cfg.get("stripe_price_env")
               and get_stripe_price_id(cfg["stripe_price_env"]) == price.get("id")]
    if len(matches) != 1 or not price_matches(price, price["id"], TIERS[matches[0]]["price_cents"], recurring=True):
        raise ValueError("Unrecognized plan price")
    return matches[0], rows[0].get("current_period_start") or sub.get("current_period_start")


def _reconcile(cur, teacher, owner, sub):
    sub_id, created, status = sub["id"], sub["created"], sub["status"]
    previous = owner["stripe_subscription_id"]
    changed = previous != sub_id
    if previous and changed:
        # A late cancellation of a retired subscription must not cancel its replacement.
        if created < (owner["stripe_subscription_created"] or 0):
            return
        if owner["subscription_status"] not in _TERMINAL or created == owner["stripe_subscription_created"]:
            raise ValueError("Subscription conflict requires reconciliation")
    if status not in _ENTITLED | _TERMINAL | {"incomplete", "unpaid", "past_due", "paused"}:
        raise ValueError("Unrecognized subscription status")
    if not changed and owner["subscription_status"] in _TERMINAL and status not in _TERMINAL:
        raise ValueError("Cannot reactivate a terminated subscription")

    # Retain the last subscription as a tombstone. A status notification cannot
    # replenish spent credits, including after a week of delivery retries.
    credited = None if changed else owner["stripe_credited_period_start"]
    balance = owner["credit_balance"]
    tier = "free"
    if status in _ENTITLED:
        tier, period = _plan(sub)
        invoice = sub.get("latest_invoice") or {}
        if status == "active" and (
            invoice.get("status") != "paid" or invoice.get("customer") != sub["customer"]
            or _invoice_subscription(invoice) != sub_id or invoice.get("livemode") is not live_mode()
            or invoice.get("currency") != "usd"
        ):
            raise ValueError("Subscription payment has not been verified")
        if not period or (credited and period < credited):
            raise ValueError("Invalid subscription period")
        if period != credited:
            # Existing subscribers predate the period marker. Do not replenish a
            # partially used wallet merely because an unrelated update arrived.
            if changed or credited is not None or owner["subscription_status"] not in _ENTITLED:
                balance = TIERS[tier]["credits_per_month"]
            credited = period
    elif not changed and owner["subscription_status"] in _ENTITLED:
        balance = 0

    cur.execute("""UPDATE teachers SET tier=%s, stripe_subscription_id=%s, subscription_status=%s,
                       stripe_subscription_created=%s, stripe_credited_period_start=%s, credit_balance=%s,
                       tier_started_at=CASE WHEN tier IS DISTINCT FROM %s THEN NOW() ELSE tier_started_at END
                   WHERE teacher_id=%s AND stripe_customer_id=%s""",
                (tier, sub_id, status, created, credited, balance, tier, teacher, sub["customer"]))
    if cur.rowcount != 1:
        raise ValueError("Expected exactly one subscription owner")
    if changed or owner["tier"] != tier or owner["subscription_status"] != status:
        cur.execute("""INSERT INTO subscription_history
                           (teacher_id, stripe_subscription_id, tier, action, previous_tier, amount_cents)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (teacher, sub_id, tier, status, owner["tier"], TIERS[tier]["price_cents"]))


def _purchase(cur, teacher, intent):
    metadata = intent["metadata"]
    # Legacy quantities must match a complete catalog entry and its actual
    # settled amount. A metadata value alone can never authorize an arbitrary grant.
    pack = next((item for item in CREDIT_PACKS if (
        item["id"] == metadata["lulia_pack"] if "lulia_pack" in metadata
        else str(item["credits"]) == str(metadata.get("credits"))
    )), None)
    if (not pack or intent.get("status") != "succeeded" or intent.get("currency") != "usd"
            or intent.get("amount_received") != pack["price_cents"]
            or intent.get("amount") != pack["price_cents"]
            or ("lulia_price" in metadata and metadata["lulia_price"] != get_stripe_price_id(pack["stripe_price_env"]))):
        raise ValueError("Payment does not match a catalog pack")
    cur.execute("""SELECT 1 FROM credit_transactions_v2
                   WHERE teacher_id=%s AND type='pack_purchase' AND reference_id=%s""", (teacher, intent["id"]))
    if cur.fetchone():
        return False
    credits = pack["credits"]
    cur.execute("""UPDATE teachers SET credits_purchased = COALESCE(credits_purchased, 0) + %s,
                       lifetime_credits_purchased = COALESCE(lifetime_credits_purchased, 0) + %s
                   WHERE teacher_id=%s AND stripe_customer_id=%s
                   RETURNING COALESCE(credit_balance, 0) + credits_purchased AS balance""",
                (credits, credits, teacher, intent["customer"]))
    balance = cur.fetchone()["balance"]
    cur.execute("""INSERT INTO credit_transactions_v2
                       (teacher_id, type, amount, balance_after, reference_type, reference_id, description)
                   VALUES (%s, 'pack_purchase', %s, %s, 'stripe_payment_intent', %s, %s)""",
                (teacher, credits, balance, intent["id"], f"{credits} credit pack"))
    return True
