"""Account isolation through the actual HTTP routes and signed Stripe test deliveries."""
from contextlib import closing
import asyncio
import hashlib
import hmac
import json
import logging
import time
from unittest.mock import MagicMock
from uuid import uuid4

import psycopg2
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.routers import billing
from src.lms_agents.tools import browser_sessions as sessions, credit_manager as wallet, stripe_client
from src.lms_agents.tools.db import get_connection


@pytest.fixture
def accounts(monkeypatch):
    origin = "http://localhost:3001"
    for key, value in {
        "ENVIRONMENT": "development", "SIGNIN_ORIGINS": origin, "DEV_AUTH_BYPASS": "0",
        "STRIPE_API_KEY": "sk_test_fixture", "STRIPE_WEBHOOK_SECRET": "whsec_fixture",
        "STRIPE_MODE": "test", "LULIA_PRODUCT_MODE": "launch", "STRIPE_PRICE_PRO": "price_pro_fixture",
        "STRIPE_PRICE_CREDITS_75": "price_pack_fixture",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("LULIA_BILLING_ENABLED", raising=False)
    monkeypatch.delenv("LULIA_CREDIT_PACKS_ENABLED", raising=False)
    store = {}
    monkeypatch.setattr(sessions, "get_redis", lambda: store)
    owners = []
    receipts = []
    with closing(get_connection()) as conn:
        with conn, conn.cursor() as cur:
            for i in range(2):
                tid, customer, token, csrf = str(uuid4()), f"cus_{uuid4().hex}", uuid4().hex, uuid4().hex
                cur.execute("""INSERT INTO teachers (teacher_id, email, name, tier, credit_balance,
                               credits_purchased, stripe_customer_id) VALUES (%s,%s,'Test','free',%s,2,%s)""",
                            (tid, f"{tid}@test.local", 10 + i, customer))
                store[sessions._key(token)] = json.dumps({"origin": origin, "sub": tid, "csrf": csrf, "iat": time.time()})
                client = TestClient(app, cookies={sessions.cookie_name(): token}, headers={
                    "Origin": origin, sessions.CLIENT: "dashboard", sessions.CSRF: csrf,
                })
                owners.append((tid, customer, client))
        try:
            yield *owners, conn, receipts
        finally:
            with conn, conn.cursor() as cur:
                cur.execute("DELETE FROM processed_webhooks WHERE event_id=ANY(%s)", (receipts,))
                for tid, _, client in owners:
                    client.close()
                    cur.execute("DELETE FROM short_clips WHERE teacher_id=%s", (tid,))
                    cur.execute("DELETE FROM invoices WHERE teacher_id=%s", (tid,))
                    cur.execute("DELETE FROM subscription_history WHERE teacher_id=%s", (tid,))
                    cur.execute("DELETE FROM teachers WHERE teacher_id=%s", (tid,))


@pytest.mark.parametrize("handler", [
    billing.billing_status, billing.credit_usage, billing.credit_transactions, billing.list_invoices,
])
def test_private_billing_response_rejects_inconsistent_rows(handler, caplog):
    actor, foreign = str(uuid4()), str(uuid4())
    conn = MagicMock()
    cursor = conn.cursor.return_value
    cursor.fetchone.return_value = {"teacher_id": foreign, "credit_balance": 5, "credits_purchased": 2}
    cursor.fetchall.return_value = [{"teacher_id": actor, "credits_used": 2},
                                    {"teacher_id": foreign, "credits_used": 7}]
    with caplog.at_level(logging.INFO), pytest.raises(HTTPException) as denied:
        asyncio.run(handler(actor, conn))
    assert denied.value.status_code == 403
    checks = [record for record in caplog.records if record.msg == "owner_check"]
    assert len(checks) == 1 and checks[0].owner_match is False
    assert all(value not in str(vars(checks[0])) for value in (actor, foreign))


def test_account_reads_have_private_server_assigned_audit_ids(accounts, caplog):
    (alice, _, a), (bob, _, b), _, _ = accounts
    supplied = uuid4().hex
    with caplog.at_level(logging.INFO):
        responses = [client.get("/api/v1/billing/me", headers={"X-Request-ID": supplied})
                     for client in (a, b)]
    ids = {response.headers["x-request-id"] for response in responses}
    assert len(ids) == 2 and supplied not in ids
    assert all(r.status_code == 200 and "teacher_id" not in r.json() for r in responses)
    checks = [record for record in caplog.records if record.msg == "owner_check"]
    assert len(checks) == 2 and all(record.owner_match is True for record in checks)
    assert all(value not in str(vars(record)) for value in (alice, bob, supplied) for record in checks)


def _deliver(receipts, kind, obj, *, event_id=None, signature="whsec_fixture", live=False):
    event_id = event_id or f"evt_{uuid4().hex}"
    receipts.append(event_id)
    body = json.dumps({"id": event_id, "object": "event", "type": kind, "livemode": live,
                       "data": {"object": obj}}).encode()
    timestamp = int(time.time())
    digest = hmac.new(signature.encode(), str(timestamp).encode() + b"." + body, hashlib.sha256).hexdigest()
    return TestClient(app).post("/api/v1/webhooks/stripe", content=body,
                                headers={"stripe-signature": f"t={timestamp},v1={digest}"})


def _subscription(customer):
    subscription_id = f"sub_{uuid4().hex}"
    return {
        "id": subscription_id, "customer": customer, "livemode": False, "status": "active",
        "created": 1000, "current_period_start": 1000,
        "items": {"data": [{"quantity": 1, "price": {
            "id": "price_pro_fixture", "type": "recurring", "livemode": False, "currency": "usd",
            "unit_amount": 499, "billing_scheme": "per_unit", "active": True,
            "recurring": {"interval": "month", "interval_count": 1, "usage_type": "licensed"},
        }}]},
        "latest_invoice": {"id": f"in_{uuid4().hex}", "customer": customer, "subscription": subscription_id,
                           "currency": "usd", "status": "paid", "amount_paid": 499, "livemode": False},
    }


def test_two_browser_sessions_keep_history_invoices_and_management_separate(accounts, monkeypatch):
    (alice, cus_a, a), (bob, cus_b, b), conn, _ = accounts
    sub_a, sub_b = _subscription(cus_a), _subscription(cus_b)
    with conn, conn.cursor() as cur:
        for tid, subscription in [(alice, sub_a), (bob, sub_b)]:
            cur.execute("UPDATE teachers SET stripe_subscription_id=%s WHERE teacher_id=%s",
                        (subscription["id"], tid))
            cur.execute("""INSERT INTO invoices (invoice_id,teacher_id,status,hosted_invoice_url)
                           VALUES (%s,%s,'paid',%s)""", (f"in_{tid}", tid, f"https://example.test/{tid}"))
    assert wallet.reward_share_use(alice, str(uuid4()), bob)["rewarded"]
    assert wallet.charge_credits(bob, 3, "clip_preview")["success"]
    assert a.get(f"/api/v1/billing/me?teacher_id={bob}").json()["credits_remaining"] == 13
    assert b.get("/api/v1/credits/status").json()["credits_remaining"] == 10
    for path in ("credits/history", "billing/transactions"):
        response = a.get(f"/api/v1/{path}?teacher_id={bob}")
        assert bob not in response.text
        entry, = response.json()["transactions"]
        assert entry["type"] == "share_reward" and entry["amount"] == 1
        assert set(entry) == {"type", "amount", "balance_after", "created_at"}
        assert b.get(f"/api/v1/{path}").json()["transactions"][0]["amount"] == -3
    assert a.get("/api/v1/billing/usage").json()["total_used"] == 0
    assert b.get("/api/v1/billing/usage").json()["total_used"] == 3
    for tid, client in [(alice, a), (bob, b)]:
        invoice, = client.get("/api/v1/billing/invoices").json()["invoices"]
        assert invoice["hosted_invoice_url"] == f"https://example.test/{tid}"
        assert "teacher_id" not in invoice
    monkeypatch.setattr(billing, "create_portal_session", lambda customer, url: customer)
    assert a.post("/api/v1/billing/portal", json={"teacher_id": bob}).json()["portal_url"] == cus_a
    changes = []
    monkeypatch.setattr(stripe_client.stripe.Subscription, "modify", lambda sid, **kw: changes.append((sid, kw)))
    monkeypatch.setattr(stripe_client.stripe.Subscription, "retrieve", lambda *args, **kw: sub_b)
    assert a.post("/api/v1/billing/cancel").json()["status"] == "failed"
    assert not changes
    assert b.post("/api/v1/billing/cancel", json={"teacher_id": alice}).json()["status"] == "canceling"
    assert changes == [(sub_b["id"], {"cancel_at_period_end": True})]


def test_separate_switches_and_checked_prices(accounts, monkeypatch):
    (alice, customer, a), (bob, _, _), _, _ = accounts
    session_calls = []
    def checkout(cid, price, **kwargs):
        session_calls.append((cid, price))
        return "https://example.test/checkout"
    monkeypatch.setattr(billing, "create_checkout_session", checkout)
    price = _subscription(customer)["items"]["data"][0]["price"]
    monkeypatch.setattr(stripe_client.stripe.Price, "retrieve", lambda _: price)
    sub = lambda: a.post("/api/v1/billing/checkout/subscription", json={"tier": "pro", "teacher_id": bob})
    pack = lambda: a.post("/api/v1/billing/checkout/credits", json={"pack_id": "credits_75", "teacher_id": bob})
    def flags():
        response = a.get("/api/v1/config", headers={"Origin": "https://untrusted.example"})
        assert "access-control-allow-origin" not in response.headers
        assert response.headers["cache-control"] == "no-store"
        config = response.json()
        return config["billing_enabled"], config["credit_packs_enabled"]

    assert flags() == (False, False)
    assert not a.get("/api/v1/billing/me").json()["upgrade_checkout_available"]
    assert not any(p["checkout_available"] for p in a.get("/api/v1/billing/credit-packs").json()["packs"])
    assert sub().status_code == 400 and pack().status_code == 503
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "1")
    assert flags() == (True, False)
    price["unit_amount"] += 1
    assert sub().status_code == 503
    price["unit_amount"] -= 1
    assert sub().status_code == 200 and pack().status_code == 503
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "0")
    monkeypatch.setenv("LULIA_CREDIT_PACKS_ENABLED", "1")
    assert flags() == (False, True)
    price.update(type="one_time", unit_amount=1499, id="price_pack_fixture")
    assert sub().status_code == 400 and pack().status_code == 200
    assert session_calls == [(customer, "price_pro_fixture"), (customer, "price_pack_fixture")]
    monkeypatch.setenv("STRIPE_MODE", "live")
    assert pack().status_code == 503


def test_wallet_owner_single_refund_and_unique_customer(accounts):
    (alice, cus_a, _), (bob, _, _), conn, _ = accounts
    with pytest.raises(psycopg2.errors.UniqueViolation), conn, conn.cursor() as cur:
        cur.execute("UPDATE teachers SET stripe_customer_id=%s WHERE teacher_id=%s", (cus_a, bob))
    assert not wallet.charge_credits(alice, -1)["success"]
    charge = wallet.charge_credits(alice, 12, "short_clip")
    charge_id = charge["transaction_id"]
    assert not wallet.refund_credits(bob, charge_id)["success"]
    assert wallet.get_balance(bob) == 13
    assert wallet.refund_credits(alice, charge_id)["success"]
    assert not wallet.refund_credits(alice, charge_id)["success"]
    assert wallet.get_balance_breakdown(alice) == {"total": 12, "purchased": 2, "monthly": 10}


def test_signed_delivery_validation_and_cross_account_replay(accounts):
    (alice, cus_a, _), (bob, cus_b, _), _, receipts = accounts
    obj = {"id": f"pi_{uuid4().hex}", "status": "succeeded", "livemode": False, "customer": cus_a,
           "metadata": {"lulia_pack": "credits_75", "lulia_price": "price_pack_fixture"},
           "currency": "usd", "amount": 1499, "amount_received": 1499}
    kind = "payment_intent.succeeded"
    assert _deliver(receipts, kind, obj, signature="wrong").status_code == 400
    assert _deliver(receipts, kind, obj, live=True).status_code == 400
    assert _deliver(receipts, kind, dict(obj, livemode=True)).status_code == 400
    assert _deliver(receipts, kind, dict(obj, amount_received=1)).status_code == 503
    assert wallet.get_balance(alice) == 12
    assert _deliver(receipts, kind, obj).status_code == 200
    assert _deliver(receipts, kind, obj).json()["duplicate"]
    assert _deliver(receipts, kind, dict(obj, customer=cus_b)).status_code == 503
    assert wallet.get_balance(alice) == 87 and wallet.get_balance(bob) == 13


def test_atomic_subscription_replay_out_of_order_and_replacement(accounts, monkeypatch):
    (alice, customer, a), (bob, _, b), conn, receipts = accounts
    sub = _subscription(customer)
    price = sub["items"]["data"][0]["price"]
    live = {sub["id"]: sub}
    monkeypatch.setattr(stripe_client.stripe.Subscription, "retrieve", lambda sid, **kwargs: live[sid])
    event_id = f"evt_{uuid4().hex}"
    kind = "customer.subscription.created"
    price["id"] = "price_not_in_catalog"
    assert _deliver(receipts, kind, sub, event_id=event_id).status_code == 503
    assert a.get("/api/v1/billing/me").json()["tier"] == "free"
    price["id"] = "price_pro_fixture"
    sub["latest_invoice"]["status"] = "open"
    assert _deliver(receipts, kind, sub, event_id=event_id).status_code == 503
    sub["latest_invoice"]["status"] = "paid"
    assert _deliver(receipts, kind, sub, event_id=event_id).status_code == 200
    assert _deliver(receipts, kind, sub, event_id=event_id).json()["duplicate"]
    assert a.get("/api/v1/billing/me").json()["tier"] == "pro"
    invoice = sub["latest_invoice"]
    assert _deliver(receipts, "invoice.payment_succeeded", invoice).status_code == 200
    assert _deliver(receipts, "invoice.payment_failed", dict(invoice, status="open")).status_code == 200
    assert a.get("/api/v1/billing/me").json()["subscription_status"] == "active"
    assert b.get("/api/v1/billing/invoices").json()["invoices"] == []
    assert b.get("/api/v1/billing/me").json()["tier"] == "free"
    sub["status"] = "canceled"
    assert _deliver(receipts, "customer.subscription.deleted", sub).status_code == 200
    replacement = _subscription(customer)
    replacement.update(created=2000, current_period_start=2000)
    live[replacement["id"]] = replacement
    assert _deliver(receipts, kind, replacement).status_code == 200
    assert _deliver(receipts, "customer.subscription.deleted", sub).status_code == 200
    assert a.get("/api/v1/billing/me").json()["tier"] == "pro"
    with conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM subscription_history WHERE teacher_id=%s", (alice,))
        assert cur.fetchone()[0] == 3


def test_invoice_collision_rolls_back_entitlement_and_receipt(accounts, monkeypatch):
    (alice, customer, a), (bob, _, _), conn, receipts = accounts
    sub = _subscription(customer)
    invoice = sub["latest_invoice"]
    monkeypatch.setattr(stripe_client.stripe.Subscription, "retrieve", lambda *args, **kwargs: sub)
    with conn, conn.cursor() as cur:
        cur.execute("INSERT INTO invoices (invoice_id,teacher_id,status) VALUES (%s,%s,'paid')", (invoice["id"], bob))
    assert _deliver(receipts, "invoice.payment_succeeded", invoice).status_code == 503
    assert a.get("/api/v1/billing/me").json()["tier"] == "free"
    with conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM processed_webhooks WHERE event_id=%s", (receipts[-1],))
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT teacher_id::text FROM invoices WHERE invoice_id=%s", (invoice["id"],))
        assert cur.fetchone()[0] == bob


def test_signed_renewal_credits_only_once_per_period(accounts, monkeypatch):
    (alice, customer, _), (bob, _, _), _, receipts = accounts
    monkeypatch.setenv("STRIPE_PRICE_PLUS", "price_plus_fixture")
    sub = _subscription(customer)
    sub["items"]["data"][0]["price"].update(id="price_plus_fixture", unit_amount=2999)
    invoice = sub["latest_invoice"]
    invoice["amount_paid"] = 2999
    monkeypatch.setattr(stripe_client.stripe.Subscription, "retrieve", lambda *args, **kwargs: sub)
    assert _deliver(receipts, "invoice.payment_succeeded", invoice).status_code == 200
    assert wallet.charge_credits(alice, 12, "clip_preview")["success"]
    assert _deliver(receipts, "customer.subscription.created", sub).status_code == 200
    assert _deliver(receipts, "invoice.payment_succeeded", invoice).status_code == 200
    assert wallet.get_balance_breakdown(alice) == {"monthly": 188, "purchased": 2, "total": 190}
    sub["current_period_start"] += 1000
    sub["latest_invoice"] = dict(invoice, id=f"in_{uuid4().hex}")
    assert _deliver(receipts, "invoice.payment_succeeded", sub["latest_invoice"]).status_code == 200
    assert wallet.get_balance_breakdown(alice) == {"monthly": 200, "purchased": 2, "total": 202}
    assert wallet.get_balance(bob) == 13


def test_clip_refunds_reverse_the_owners_charge_once(accounts, monkeypatch):
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.inngest.functions.clip_generation import fail_clip
    from src.lms_agents.routers import clips

    (alice, _, a), (bob, _, _), conn, _ = accounts
    with conn, conn.cursor() as cur:
        cur.execute("UPDATE teachers SET tier='plus', clip_previews_used_this_month=6 WHERE teacher_id=%s", (alice,))
    monkeypatch.setattr(clips, "generate_previews", lambda *args, **kwargs: {"success": False})
    assert a.post("/api/v1/clips/preview", json={"prompt": "Test"}).status_code == 502
    original = {"monthly": 10, "purchased": 2, "total": 12}
    assert wallet.get_balance_breakdown(alice) == original

    async def send(event):
        assert event.data["teacher_id"] == alice

    monkeypatch.setattr(inngest_client, "send", send)
    response = a.post("/api/v1/clips/generate", json={"teacher_id": bob, "prompt": "Test", "duration_sec": 4})
    assert response.status_code == 200, response.text
    clip_id = response.json()["clip_id"]
    fail_clip(bob, clip_id)
    assert wallet.get_balance(alice) == 0 and wallet.get_balance(bob) == 13
    fail_clip(alice, clip_id)
    fail_clip(alice, clip_id)
    assert wallet.get_balance_breakdown(alice) == original


def test_assignment_debit_requires_the_same_owner(accounts):
    from src.lms_agents.crews import assignment_crew

    (alice, _, _), (bob, _, _), conn, _ = accounts
    aid = assignment_crew.create_pending_assignment({"teacher_id": alice, "output_template_id": "worksheet"})
    try:
        with pytest.raises(ValueError, match="charged account"), conn, conn.cursor() as cur:
            wallet.debit_generated_material(cur, {"teacher_id": bob}, aid)
        assert wallet.get_balance(alice) == 12 and wallet.get_balance(bob) == 13
    finally:
        with conn, conn.cursor() as cur:
            cur.execute("DELETE FROM assignments WHERE assignment_id=%s AND teacher_id=%s", (aid, alice))
