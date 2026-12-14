"""A paid pack is fulfilled once and survives a webhook retry or transient failure."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def wallet():
    from src.lms_agents.tools.db import get_connection

    teacher_id = str(uuid4())
    customer = f"cus_{uuid4().hex}"
    event = f"evt_{uuid4().hex}"
    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO teachers (teacher_id, email, name, tier, credit_balance, stripe_customer_id)
                           VALUES (%s, %s, 'Webhook Test', 'free', 25, %s)""",
                        (teacher_id, f"{teacher_id}@test.local", customer))
        yield teacher_id, customer, event
    finally:
        with conn, conn.cursor() as cur:
            cur.execute("DELETE FROM processed_webhooks WHERE event_id IN (%s, %s)", (event, event + "_repeat"))
            cur.execute("DELETE FROM teachers WHERE teacher_id = %s", (teacher_id,))
        conn.close()


@pytest.mark.parametrize("metadata", [{"credits": "200"}, {"lulia_pack": "credits_200"}], ids=["legacy", "catalog"])
def test_webhook_replay_applies_credits_once(wallet, monkeypatch, metadata):
    from src.lms_agents.main import app
    from src.lms_agents.routers import stripe_webhooks as wh
    from src.lms_agents.tools.db import get_connection

    teacher_id, customer, event_id = wallet
    intent = {"id": f"pi_{uuid4().hex}", "customer": customer, "metadata": metadata, "livemode": False,
              "currency": "usd", "amount": 2999, "amount_received": 2999, "status": "succeeded"}
    event = {"id": event_id, "type": "payment_intent.succeeded", "livemode": False, "data": {"object": intent}}
    monkeypatch.setattr(wh, "construct_webhook_event", lambda payload, sig: event)
    client = TestClient(app, raise_server_exceptions=False)

    def deliver():
        return client.post("/api/v1/webhooks/stripe", content=b"{}", headers={"stripe-signature": "ignored"})

    # A write that fails before fulfillment must be retryable.
    intent["customer"] = "cus_missing"
    assert deliver().status_code == 503
    intent["customer"] = customer
    first = deliver()
    assert first.status_code == 200, first.text
    assert first.json()["received"] and not first.json()["duplicate"]
    assert deliver().json()["duplicate"]
    event["id"] += "_repeat"
    assert deliver().json()["duplicate"]

    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""SELECT credit_balance, credits_purchased, lifetime_credits_purchased
                           FROM teachers WHERE teacher_id = %s""", (teacher_id,))
            assert cur.fetchone() == (25, 200, 200)
            cur.execute("""SELECT type, amount, balance_after, reference_id FROM credit_transactions_v2
                           WHERE teacher_id = %s""", (teacher_id,))
            assert cur.fetchall() == [("pack_purchase", 200, 225, intent["id"])]
    finally:
        conn.close()


def test_preexisting_legacy_receipt_is_honored(wallet):
    from src.lms_agents.routers.stripe_webhooks import _process
    from src.lms_agents.tools.db import get_connection

    teacher_id, customer, event_id = wallet
    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("INSERT INTO processed_webhooks (event_id, event_type) VALUES (%s, 'payment_intent.succeeded')",
                        (event_id,))
        intent = {"id": f"pi_{uuid4().hex}", "customer": customer, "metadata": {"credits": "200"}}
        assert _process(event_id, "payment_intent.succeeded", intent) is False
        with conn, conn.cursor() as cur:
            cur.execute("SELECT credit_balance, credits_purchased FROM teachers WHERE teacher_id = %s", (teacher_id,))
            assert cur.fetchone() == (25, 0)
    finally:
        conn.close()
