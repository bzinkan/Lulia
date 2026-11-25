"""Reset emails through SendGrid (Phase 67): the request Lulia sends, and when sending counts as set up."""
from __future__ import annotations

import httpx
import pytest

from src.lms_agents.tools import email_sender
from src.lms_agents.tools import runtime_config as rc

SENDER = "Lulia Lesson Lab <noreply@lulialessonlab.com>"
PRODUCTION = {"ENVIRONMENT": "production", "GOOGLE_OAUTH_CLIENT_ID": "id.apps.googleusercontent.com",
              "GOOGLE_OAUTH_CLIENT_SECRET": "secret", "PASSWORD_SIGNIN_ENABLED": "true"}


def test_the_message_goes_out_untracked_from_lulias_own_address():
    message = email_sender.Email("teacher@example.com", "Reset your password", "Open https://x/reset?t=1", "<p>hi</p>")
    body = email_sender.sendgrid_payload(message, SENDER)
    assert body["from"] == {"email": "noreply@lulialessonlab.com", "name": "Lulia Lesson Lab"}
    assert body["personalizations"] == [{"to": [{"email": "teacher@example.com"}]}]
    assert [c["type"] for c in body["content"]] == ["text/plain", "text/html"]
    tracking = body["tracking_settings"]
    assert tracking["click_tracking"] == {"enable": False, "enable_text": False}
    assert tracking["open_tracking"] == {"enable": False}
    assert email_sender.sendgrid_payload(email_sender.Email("a@b.c", "s", "t"), "noreply@x.com")["from"] == {"email": "noreply@x.com"}


@pytest.mark.parametrize("env, configured", [
    ({"EMAIL_BACKEND": "sendgrid", "SENDGRID_API_KEY": "SG.key", "EMAIL_FROM": SENDER}, True),
    ({"EMAIL_BACKEND": "sendgrid", "SENDGRID_API_KEY": "unset", "EMAIL_FROM": SENDER}, False),   # Terraform's placeholder
    ({"EMAIL_BACKEND": "sendgrid", "EMAIL_FROM": SENDER}, False),
    ({"EMAIL_BACKEND": "sendgrid", "SENDGRID_API_KEY": "SG.key", "EMAIL_FROM": "noreply"}, False),
    ({"EMAIL_BACKEND": "ses", "EMAIL_FROM": SENDER}, True),
    ({"EMAIL_FROM": SENDER}, False),
])
def test_sending_counts_as_set_up_only_when_it_can_really_send(env, configured):
    assert rc.email_sending_configured(env) is configured


def test_production_refuses_password_sign_in_until_sendgrid_has_its_key():
    waiting = {**PRODUCTION, "EMAIL_BACKEND": "sendgrid", "EMAIL_FROM": SENDER, "SENDGRID_API_KEY": "unset"}
    assert any("EMAIL_BACKEND" in p for p in rc.production_problems(waiting))
    ready = {**waiting, "SENDGRID_API_KEY": "SG.real-key"}
    assert not any("EMAIL_BACKEND" in p for p in rc.production_problems(ready))


@pytest.fixture
def sendgrid_env(monkeypatch):
    monkeypatch.setenv("EMAIL_BACKEND", "sendgrid")
    monkeypatch.setenv("EMAIL_FROM", SENDER)
    monkeypatch.setenv("SENDGRID_API_KEY", "SG.test-key-value")


def test_a_sent_message_uses_the_key_and_reports_success(sendgrid_env, monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append((url, json, headers))
        return httpx.Response(202)
    monkeypatch.setattr(httpx, "post", fake_post)
    assert email_sender.send_email(email_sender.Email("t@example.com", "Reset", "link")) is True
    url, body, headers = calls[0]
    assert url == "https://api.sendgrid.com/v3/mail/send" and headers["Authorization"] == "Bearer SG.test-key-value"
    assert body["tracking_settings"]["click_tracking"]["enable"] is False


@pytest.mark.parametrize("outcome", ["refused", "network"])
def test_a_failed_send_returns_false_and_never_logs_the_key_or_the_link(sendgrid_env, monkeypatch, caplog, outcome):
    def fake_post(url, json, headers, timeout):
        if outcome == "network":
            raise httpx.ConnectError("down")
        return httpx.Response(401, text='{"errors":[{"message":"bad key"}]}')
    monkeypatch.setattr(httpx, "post", fake_post)
    assert email_sender.send_email(email_sender.Email("t@example.com", "Reset", "secret-link-token")) is False
    assert "SG.test-key-value" not in caplog.text and "secret-link-token" not in caplog.text
