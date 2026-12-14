"""
Stripe Client — wrapper around the Stripe Python SDK.
"""
import logging
import os

import stripe

log = logging.getLogger(__name__)


def live_mode() -> bool:
    env = (os.getenv("ENVIRONMENT") or os.getenv("ENV") or "").strip().lower()
    return env in ("production", "prod")


def configured(*, webhook=False) -> bool:
    """Never mix test and live resources. Only production can use a live key."""
    mode = "live" if live_mode() else "test"
    key = os.getenv("STRIPE_API_KEY", "").strip()
    return (os.getenv("STRIPE_MODE", mode).strip().lower() == mode
            and key.startswith((f"sk_{mode}_", f"rk_{mode}_"))
            and (not webhook or os.getenv("STRIPE_WEBHOOK_SECRET", "").strip().startswith("whsec_")))


def _init():
    if not configured():
        raise ValueError("Stripe is not configured for this environment")
    stripe.api_key = os.environ["STRIPE_API_KEY"].strip()


def price_matches(price, price_id, cents, *, recurring=False) -> bool:
    interval = price.get("recurring") or {}
    return (price.get("id") == price_id and bool(price_id) and price.get("livemode") is live_mode()
            and price.get("currency") == "usd" and price.get("unit_amount") == cents
            and price.get("billing_scheme") == "per_unit"
            and not price.get("transform_quantity") and not price.get("custom_unit_amount")
            and (price.get("type") == "recurring" and interval.get("interval") == "month"
                 and interval.get("interval_count") == 1 and interval.get("usage_type") == "licensed"
                 if recurring else price.get("type") == "one_time"))


def _checkout_price(price_id: str, cents: int, *, recurring=False) -> bool:
    try:
        _init()
        price = stripe.Price.retrieve(price_id)
        return price.get("active") is True and price_matches(price, price_id, cents, recurring=recurring)
    except Exception as exc:
        log.warning("Stripe price validation failed (%s)", type(exc).__name__)
        return False


def pack_price_matches(price_id: str, cents: int) -> bool:
    """Only offer the one-time USD price shown in the teacher's catalog."""
    return _checkout_price(price_id, cents)


def subscription_price_matches(price_id: str, cents: int) -> bool:
    return _checkout_price(price_id, cents, recurring=True)


def current_subscription(subscription_id: str, customer_id: str):
    """Reconcile from the provider even when notifications arrive out of order."""
    _init()
    sub = stripe.Subscription.retrieve(subscription_id, expand=["latest_invoice"])
    if (sub.get("id") != subscription_id or sub.get("customer") != customer_id
            or sub.get("livemode") is not live_mode()):
        raise ValueError("Stripe subscription owner or mode mismatch")
    return sub


def create_customer(email: str, name: str, idempotency_key: str | None = None) -> str | None:
    _init()
    try:
        customer = stripe.Customer.create(email=email, name=name, metadata={"app": "lulia"},
                                          **({"idempotency_key": idempotency_key} if idempotency_key else {}))
        return customer.id
    except Exception as e:
        log.error("Stripe customer creation failed (%s)", type(e).__name__)
        return None


def create_checkout_session(customer_id: str, price_id: str, success_url: str, cancel_url: str,
                            mode: str = "subscription", payment_metadata: dict | None = None) -> str | None:
    _init()
    try:
        session = stripe.checkout.Session.create(
            customer=customer_id,
            payment_method_types=["card"],
            line_items=[{"price": price_id, "quantity": 1}],
            mode=mode,
            success_url=success_url,
            cancel_url=cancel_url,
            **({"payment_intent_data": {"metadata": payment_metadata}} if payment_metadata else {}),
        )
        return session.url
    except Exception as e:
        log.error("Stripe checkout failed (%s)", type(e).__name__)
        return None


def create_portal_session(customer_id: str, return_url: str) -> str | None:
    _init()
    try:
        session = stripe.billing_portal.Session.create(customer=customer_id, return_url=return_url)
        return session.url
    except Exception as e:
        log.error("Stripe portal failed (%s)", type(e).__name__)
        return None


def cancel_subscription(subscription_id: str, customer_id: str) -> bool:
    try:
        current_subscription(subscription_id, customer_id)
        stripe.Subscription.modify(subscription_id, cancel_at_period_end=True)
        return True
    except Exception as e:
        log.error("Stripe subscription cancellation failed (%s)", type(e).__name__)
        return False


def update_subscription(subscription_id: str, new_price_id: str) -> bool:
    _init()
    try:
        sub = stripe.Subscription.retrieve(subscription_id)
        stripe.Subscription.modify(
            subscription_id,
            items=[{"id": sub["items"]["data"][0].id, "price": new_price_id}],
            proration_behavior="create_prorations",
        )
        return True
    except Exception as e:
        log.error(f"[Stripe] update subscription failed: {e}")
        return False


def construct_webhook_event(payload: bytes, sig_header: str) -> dict | None:
    signing_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()
    if not configured(webhook=True):
        return None
    _init()
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, signing_secret
        )
        return event
    except Exception as e:
        log.warning("Stripe webhook verification failed (%s)", type(e).__name__)
        return None
