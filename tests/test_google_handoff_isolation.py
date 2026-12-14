"""Exercise Google handoffs as lulia_runtime without contacting Google."""
from base64 import urlsafe_b64encode
from contextlib import closing
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet

from src.lms_agents.tools import browser_sessions, db, google_connections as google
from tests.test_billing_isolation import accounts
from tests.test_database_isolation import isolated


BASE = "/api/v1/integrations/google"


@pytest.fixture
def consent(isolated, monkeypatch):
    monkeypatch.setenv("GOOGLE_INTEGRATION_ENCRYPTION_KEY", Fernet.generate_key().decode())
    for provider in ("drive", "classroom"):
        prefix = f"GOOGLE_{provider.upper()}_INTEGRATION_"
        monkeypatch.setenv(prefix + "ENABLED", "true")
        monkeypatch.setenv(prefix + "CLIENT_ID", f"fixture-{provider}")
        monkeypatch.setenv(prefix + "CLIENT_SECRET", "fixture")
        monkeypatch.setenv(prefix + "REDIRECT_URI", f"http://localhost{BASE}/{provider}/callback")

    exchanges = []

    async def token(data):
        provider = data["client_id"].removeprefix("fixture-")
        digest = sha256(data["code_verifier"].encode()).digest()
        exchanges.append(urlsafe_b64encode(digest).rstrip(b"=").decode())
        return {"access_token": "fixture", "refresh_token": "fixture", "expires_in": 3600,
                "scope": " ".join(google.provider_config(provider).scopes), "id_token": "fixture"}

    def identity(claim, config, nonce):
        exchanges.append(nonce)
        return "linked-account", "linked@example.test"

    monkeypatch.setattr(google, "_token_request", token)
    monkeypatch.setattr(google, "_verified_identity", identity)
    return exchanges


def _start(client, provider):
    response = client.post(f"{BASE}/{provider}/connect", json={})
    assert response.status_code == 200, response.text
    link = urlsplit(response.json()["authorization_url"])
    return link.path + "?" + link.query


def _authorize(client, handoff):
    reply = client.get(handoff, follow_redirects=False)
    assert reply.status_code == 303
    return {key: values[0] for key, values in parse_qs(urlsplit(reply.headers["location"]).query).items()}


def _finish(client, provider, query):
    result = client.get(f"{BASE}/{provider}/callback", params={"state": query["state"], "code": "fixture"},
                        follow_redirects=False)
    assert result.status_code == 303
    return parse_qs(urlsplit(result.headers["location"]).query)["google_result"][0]


@pytest.mark.parametrize("provider", ["drive", "classroom"])
def test_browser_handoff_and_callback_stay_with_one_account(isolated, consent, provider):
    (teacher, _, a), (_, _, b) = isolated
    handoff = _start(a, provider)
    assert _authorize(b, handoff)["google_result"] == "failed"
    query = _authorize(a, handoff)
    assert query["code_challenge_method"] == "S256"
    assert _authorize(a, handoff)["google_result"] == "failed"
    second = _authorize(b, _start(b, provider))
    assert _finish(b, provider, query) == "failed"
    assert _finish(a, provider, second) == "failed"
    assert consent == []
    with closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM google_integration_oauth_attempts")
        assert cur.fetchone() == (0,)
    # Google returns cross-site, so only the Lax integration cookie is available.
    token = a.cookies.get(browser_sessions.cookie_name())
    a.cookies.delete(browser_sessions.cookie_name())
    assert _finish(a, provider, query) == "connected"
    assert _finish(a, provider, query) == "failed"
    assert consent == [query["code_challenge"], query["nonce"]]
    a.cookies.set(browser_sessions.cookie_name(), token)
    assert a.get(BASE).json()["providers"][provider]["email"] == "linked@example.test"
    assert not b.get(BASE).json()["providers"][provider]["connected"]
    with db.teacher_scope(teacher), closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM google_integration_oauth_attempts")
        assert cur.fetchone() == (0,)


@pytest.mark.parametrize("invalidate", ["session_ended", "switched", "suspended", "expired", "replaced", "reset"])
def test_stale_recipient_is_rejected_before_token_exchange(accounts, isolated, consent, invalidate):
    (teacher, _, a), (_, _, b) = isolated
    query = _authorize(a, _start(a, "drive"))
    name = browser_sessions.cookie_name()
    if invalidate == "session_ended":
        browser_sessions.get_redis().pop(browser_sessions._key(a.cookies.get(name)))
        a.cookies.delete(name)
    elif invalidate == "switched":
        a.cookies.set(name, b.cookies.get(name))
    elif invalidate == "replaced":
        _start(a, "drive")
    else:
        with accounts[2] as admin, admin.cursor() as cur:
            if invalidate == "suspended":
                cur.execute("UPDATE teachers SET account_status='suspended' WHERE teacher_id=%s", (teacher,))
            elif invalidate == "reset":
                cur.execute("UPDATE teachers SET sessions_valid_after=now()+interval '1 minute' WHERE teacher_id=%s",
                            (teacher,))
            else:
                cur.execute("UPDATE google_integration_oauth_attempts SET expires_at=now() WHERE teacher_id=%s",
                            (teacher,))
    assert _finish(a, "drive", query) == "failed"
    assert consent == []
    with accounts[2] as admin, admin.cursor() as cur:
        cur.execute("SELECT count(*) FROM google_integration_connections WHERE teacher_id=%s", (teacher,))
        assert cur.fetchone() == (0,)
