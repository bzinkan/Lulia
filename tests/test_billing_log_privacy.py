"""Synthetic billing failures must not turn logs into a copy of the ledger."""
import asyncio
import logging
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from src.lms_agents.routers import assignments
from src.lms_agents.tools import assignment_events, credit_manager as wallet, stripe_client as client


CREATOR = "badc0ffe-0001-4000-a000-000000000001"
ADOPTER = "feedbeef-0002-4000-a000-000000000002"
SHEET = "ca11ab1e-0003-4000-a000-000000000003"
DETAIL = f"SELECT credit_balance FROM teachers WHERE teacher_id='{CREATOR}' /* 817236 private-marker */"


def _check_logs(caplog):
    # The JSON formatter also renders structured fields and exception details.
    for record in caplog.records:
        assert not record.exc_info and not record.stack_info
        rendered = str(vars(record))
        for secret in (CREATOR[:8], ADOPTER[:8], SHEET[:8], "817236", "817237", "817235",
                       "SELECT credit_balance", "private-marker", "cus_private", "sub_private"):
            assert secret not in rendered


@pytest.fixture
def ledger(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    conn = MagicMock()
    cur = conn.cursor.return_value
    cur.__enter__.return_value = cur
    monkeypatch.setattr(wallet, "get_connection", lambda: conn)
    return conn, cur


def test_successful_operations_leave_details_in_ledger_only(ledger, caplog):
    _, cur = ledger
    cur.fetchone.side_effect = [(817236, 0), (817237, 0), (817236, 0), None]
    assert wallet.charge_credits(CREATOR, 1, "assignment", SHEET)["balance_after"] == 817235
    assert wallet.grant_credits(CREATOR, 1, "private-marker", ADOPTER)["balance_after"] == 817237
    assert wallet.reward_share_use(CREATOR, SHEET, ADOPTER)["rewarded"]
    _check_logs(caplog)


def test_database_errors_are_generic_and_do_not_log_the_statement(ledger, caplog):
    conn, cur = ledger
    cur.execute.side_effect = RuntimeError(DETAIL)
    assert wallet.charge_credits(CREATOR, 1) == {"success": False, "error": "Credit charge unavailable"}
    assert wallet.reward_share_use(CREATOR, SHEET, ADOPTER) == {
        "rewarded": False, "error": "Share reward unavailable",
    }
    assert not assignment_events.record("private-marker", conn=conn, teacher_id=CREATOR, assignment_id=SHEET)
    assert "Credit charge failed" in caplog.messages
    assert "Share reward failed" in caplog.messages
    assert "Assignment event recording failed" in caplog.messages
    _check_logs(caplog)


def test_rejected_charge_does_not_serialize_wallet_balances(ledger):
    _, cur = ledger
    cur.fetchone.return_value = (817236, 0)
    assert wallet.charge_credits(CREATOR, 900000) == {
        "success": False, "error": "Insufficient credits", "cost": 900000,
    }
    with pytest.raises(wallet.InsufficientCredits) as rejected:
        wallet.debit_credits(cur, CREATOR, 900000, "assignment", SHEET, "", raise_on_insufficient=True)
    assert rejected.value.balance == 817236
    assert "817236" not in str(rejected.value)


def test_failed_reward_cannot_leak_into_an_adoption(monkeypatch, caplog):
    conn = MagicMock()
    conn.cursor.return_value.fetchone.side_effect = [None, {"author": CREATOR}]
    student = {"title": "Practice", "file_paths": {}, "questions": [], "work_order": {}}
    monkeypatch.setenv("DB_TENANT_POLICIES", "1")
    monkeypatch.setattr(assignments, "_public_edition", lambda *_: (student, "edition"))
    monkeypatch.setattr(wallet, "reward_share_use", MagicMock(side_effect=RuntimeError(DETAIL)))
    result = asyncio.run(assignments.use_community_assignment(UUID(SHEET), assignments.UseRequest(), ADOPTER, conn))
    assert result == {"assignment_id": result["assignment_id"], "status": "complete", "creator_rewarded": False}
    assert result["assignment_id"] != SHEET
    assert "Share reward unavailable after assignment adoption" in caplog.messages
    _check_logs(caplog)


def test_provider_diagnostics_do_not_escape_the_adapter(monkeypatch, caplog, capsys):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fixture")
    monkeypatch.setenv("STRIPE_MODE", "test")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_fixture")
    monkeypatch.setattr(client.stripe, "api_key", None)
    monkeypatch.setattr(client.stripe, "log", None, raising=False)
    caplog.set_level(logging.INFO)

    def fail(*args, **kwargs):
        logging.getLogger("stripe").info("Request for sub_private")
        logging.getLogger("stripe.http").warning("Customer cus_private")
        raise RuntimeError(DETAIL)

    for api, method in (
        (client.stripe.Price, "retrieve"), (client.stripe.Subscription, "retrieve"),
        (client.stripe.Customer, "create"), (client.stripe.checkout.Session, "create"),
        (client.stripe.billing_portal.Session, "create"), (client.stripe.Webhook, "construct_event"),
    ):
        monkeypatch.setattr(api, method, fail)
    assert not client.pack_price_matches("price_private", 123)
    assert client.create_customer("contact@example.invalid", "private-marker") is None
    assert client.create_checkout_session("cus_private", "price_private", "ok", "cancel") is None
    assert client.create_portal_session("cus_private", "return") is None
    with pytest.raises(RuntimeError, match="^Stripe subscription lookup unavailable$"):
        client.current_subscription("sub_private", "cus_private")
    assert not client.cancel_subscription("sub_private", "cus_private")
    monkeypatch.setattr(client.stripe.Subscription, "retrieve", lambda *args, **kwargs: {
        "id": "sub_private", "customer": "cus_private", "livemode": False,
    })
    modify = MagicMock(side_effect=fail)
    monkeypatch.setattr(client.stripe.Subscription, "modify", modify)
    assert not client.cancel_subscription("sub_private", "cus_private")
    modify.assert_called_once_with("sub_private", cancel_at_period_end=True)
    assert client.construct_webhook_event(b"private-marker", "private-marker") is None
    assert "Stripe subscription cancellation failed" in caplog.messages
    _check_logs(caplog)
    out, err = capsys.readouterr()
    for marker in (CREATOR, "817236", "private-marker", "cus_private", "sub_private", "contact@example.invalid"):
        assert marker not in out + err
