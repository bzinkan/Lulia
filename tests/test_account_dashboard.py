"""Account dashboard values, profile ownership and Stripe checkout configuration."""
import asyncio
from uuid import UUID, uuid4

import pytest

from src.lms_agents.routers import accommodations, billing
from src.lms_agents.tools.accommodation_engine import get_profile
from src.lms_agents.tools.db import get_connection


@pytest.fixture
def teachers():
    owner, other = (str(uuid4()) for _ in range(2))
    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            for teacher in (owner, other):
                cur.execute("""INSERT INTO teachers (teacher_id, email, name, tier, credit_balance, credits_purchased)
                               VALUES (%s, %s, 'Account test', 'free', 0, 12)""", (teacher, f"{teacher}@test.local"))
        yield conn, owner, other
    finally:
        with conn, conn.cursor() as cur:
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s, %s)", (owner, other))
        conn.close()


def test_builtin_and_custom_profiles_respect_ownership(teachers):
    conn, owner, other = teachers
    assert get_profile("iep_reading_reduced", owner)["modifications"]["reduce_questions_pct"] == 50
    profile = accommodations.CreateProfileRequest(name="Reading with visuals", type="iep", modifications={"larger_font": True})
    result = asyncio.run(accommodations.create_profile(profile, owner, conn))
    key = UUID(result["profile_id"])
    assert get_profile(str(key), owner)["name"] == profile.name
    assert get_profile(str(key), other) is None
    assert asyncio.run(accommodations.update_profile(key, profile, other, conn)).status_code == 404
    assert asyncio.run(accommodations.delete_profile(key, other, conn)).status_code == 404
    assert asyncio.run(accommodations.update_profile(key, profile, owner, conn))["status"] == "updated"
    assert asyncio.run(accommodations.delete_profile(key, owner, conn))["status"] == "deleted"


def test_monthly_wallet_and_offered_tiers(teachers, monkeypatch):
    conn, owner, _ = teachers
    monkeypatch.setenv("LULIA_PRODUCT_MODE", "launch")
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "0")
    free = asyncio.run(billing.billing_status(owner, conn))
    assert (free["credit_balance"], free["credits_per_month"], free["credits_purchased"]) == (0, 25, 12)
    assert free["upgrade_tier"] is None
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "1")
    assert asyncio.run(billing.billing_status(owner, conn))["upgrade_tier"] == "pro"
    assert asyncio.run(billing.checkout_subscription(billing.CheckoutRequest(tier="basic"), owner, conn)).status_code == 400
    monkeypatch.setenv("LULIA_PRODUCT_MODE", "full")
    assert asyncio.run(billing.billing_status(owner, conn))["upgrade_tier"] == "basic"
    with conn, conn.cursor() as cur:
        cur.execute("UPDATE teachers SET tier = 'pro' WHERE teacher_id = %s", (owner,))
    monkeypatch.setenv("LULIA_PRODUCT_MODE", "launch")
    pro = asyncio.run(billing.billing_status(owner, conn))
    assert pro["credits_per_month"] == 0 and pro["upgrade_tier"] is None


def test_pack_checkout_sends_catalog_identity_and_reuses_customer(teachers, monkeypatch):
    conn, owner, _ = teachers
    monkeypatch.setenv("LULIA_CREDIT_PACKS_ENABLED", "1")
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fixture")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_fixture")
    monkeypatch.setenv("STRIPE_PRICE_CREDITS_75", "price_fixture")
    monkeypatch.setattr(billing, "pack_price_matches", lambda price_id, cents: cents == 1499)
    customer_calls = []
    def make_customer(email, name, idempotency_key):
        customer_calls.append(idempotency_key)
        return "cus_" + owner
    monkeypatch.setattr(billing, "create_customer", make_customer)
    calls = []
    def open_session(customer_id, price_id, **kwargs):
        calls.append((customer_id, kwargs))
        return "https://example.test/test-checkout"
    monkeypatch.setattr(billing, "create_checkout_session", open_session)
    req = billing.CheckoutRequest(pack_id="credits_75")
    for _ in range(2):
        assert asyncio.run(billing.checkout_credits(req, owner, conn))["checkout_url"]
    assert customer_calls == ["lulia-customer-" + owner]
    assert all(customer == "cus_" + owner for customer, _ in calls)
    for _, args in calls:
        assert args["payment_metadata"] == {"lulia_pack": "credits_75", "lulia_price": "price_fixture"}
        assert args["mode"] == "payment" and args["success_url"].endswith("/billing")
    monkeypatch.delenv("STRIPE_PRICE_CREDITS_75")
    assert asyncio.run(billing.checkout_credits(req, owner, conn)).status_code == 503


def test_pack_price_must_match_the_display_before_checkout(teachers, monkeypatch):
    from src.lms_agents.tools import stripe_client

    class Price(dict):
        __getattr__ = dict.__getitem__

    monkeypatch.setenv("LULIA_CREDIT_PACKS_ENABLED", "1")
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fixture")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_fixture")
    monkeypatch.setenv("STRIPE_PRICE_CREDITS_1500", "price_fixture")
    price = Price(id="price_fixture", livemode=False, active=True, type="one_time", currency="usd",
                  unit_amount=9999, billing_scheme="per_unit")
    monkeypatch.setattr(stripe_client.stripe.Price, "retrieve", lambda price_id: price)
    assert stripe_client.pack_price_matches("price_fixture", 9999)
    conn, owner, _ = teachers
    for field, mismatch in (("unit_amount", 17999), ("currency", "eur"), ("active", False), ("type", "recurring")):
        with monkeypatch.context() as each:
            each.setitem(price, field, mismatch)
            each.setattr(billing, "_checkout_customer", lambda *a: pytest.fail("must stop before opening checkout"))
            req = billing.CheckoutRequest(pack_id="credits_1500")
            assert asyncio.run(billing.checkout_credits(req, owner, conn)).status_code == 503


def test_webhook_verification_requires_configured_secret(monkeypatch):
    from src.lms_agents.tools import stripe_client

    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", " ")
    monkeypatch.setattr(stripe_client.stripe.Webhook, "construct_event", lambda *a: pytest.fail("missing signing secret"))
    assert stripe_client.construct_webhook_event(b"{}", "test") is None
