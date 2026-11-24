"""Email and password sign-in beside Google, reset links and password changes (Phase 65)."""
from __future__ import annotations

import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from src.lms_agents.main import app
from src.lms_agents.tools import account_access, email_sender, password_reset
from src.lms_agents.tools import runtime_config as rc
from src.lms_agents.tools.auth import JWT_ALG, _jwt_secret, make_token
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.signup_access import GoogleIdentity, can_administer, sign_in_google

SITE = "http://localhost:3002"
OTHER_SITE = "http://localhost:3001"
GOOD = "maple-river-42"
BETTER = "cedar-lantern-77"

PRODUCTION = {
    "ENVIRONMENT": "production",
    "GOOGLE_OAUTH_CLIENT_ID": "id.apps.googleusercontent.com",
    "GOOGLE_OAUTH_CLIENT_SECRET": "secret",
}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("SIGNIN_ORIGINS", f"{SITE},{OTHER_SITE}")
    monkeypatch.setenv("SIGNUPS_OPEN", "true")
    monkeypatch.delenv("PASSWORD_SIGNIN_ENABLED", raising=False)
    monkeypatch.setattr(limiter, "enabled", False)
    account_access.clear()
    yield TestClient(app)
    account_access.clear()


@pytest.fixture()
def outbox(monkeypatch):
    """Every email the reset flow would send."""
    sent: list[email_sender.Email] = []

    def capture(message):
        sent.append(message)
        return True

    monkeypatch.setattr(password_reset, "send_email", capture)
    return sent


@pytest.fixture()
def people():
    emails: list[str] = []

    def make(prefix: str = "pw") -> str:
        email = f"{prefix}-{uuid4().hex[:10]}@example.com"
        emails.append(email)
        return email

    yield make
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM teachers WHERE email = ANY(%s)", (emails,))
        conn.commit()
    finally:
        cur.close()
        conn.close()


def query(sql: str, params: tuple = ()):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        row = cur.fetchone() if cur.description else None
        conn.commit()
        return row
    finally:
        cur.close()
        conn.close()


def register(client, email: str, password: str = GOOD) -> dict:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": "Pat Teacher"})
    assert res.status_code == 200, res.text
    return res.json()


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def link_token(message: email_sender.Email) -> str:
    found = re.search(r"/reset-password#token=([A-Za-z0-9_\-]+)", message.text)
    assert found, message.text
    return found.group(1)


def backdate_session(teacher_id: str, seconds: int = 5) -> str:
    """A token issued a few seconds ago, as a session from earlier would be."""
    row = query("SELECT email FROM teachers WHERE teacher_id = %s", (teacher_id,))
    return make_token(teacher_id, row[0], idp="password", issued_at=int(__import__("time").time()) - seconds)


# ------------------------------------------------------------------ settings

def test_local_runs_always_have_passwords():
    assert rc.password_signin_enabled({"ENVIRONMENT": "development", **{k: v for k, v in PRODUCTION.items() if k != "ENVIRONMENT"}})


def test_production_with_google_needs_the_switch():
    assert not rc.password_signin_enabled(PRODUCTION)
    assert rc.password_signin_enabled({**PRODUCTION, "PASSWORD_SIGNIN_ENABLED": "true"})
    assert rc.password_signin_enabled({"ENVIRONMENT": "production"})   # before Google is set up


def test_the_switch_never_reopens_the_admin_password():
    assert not rc.admin_password_login_enabled({**PRODUCTION, "PASSWORD_SIGNIN_ENABLED": "true"})
    assert rc.admin_password_login_enabled({"ENVIRONMENT": "development"})


def test_production_refuses_passwords_without_reset_email():
    flagged = {**PRODUCTION, "PASSWORD_SIGNIN_ENABLED": "true"}
    assert any("EMAIL_BACKEND" in p for p in rc.production_problems(flagged))
    ready = {**flagged, "EMAIL_BACKEND": "ses", "EMAIL_FROM": "Lulia <noreply@lulialessonlab.com>"}
    assert not any("EMAIL_BACKEND" in p for p in rc.production_problems(ready))
    assert not any("EMAIL_BACKEND" in p for p in rc.production_problems(PRODUCTION))


def test_a_password_account_is_never_super_admin_in_production(monkeypatch):
    for key, value in PRODUCTION.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("PASSWORD_SIGNIN_ENABLED", "true")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", "owner@gmail.com")
    assert not can_administer("owner@gmail.com", None, None)
    assert can_administer("owner@gmail.com", "google-sub", None)


def test_production_without_ses_logs_no_link(monkeypatch, caplog):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("EMAIL_BACKEND", raising=False)
    sent = email_sender.send_email(email_sender.Email("a@example.com", "Reset", "secret-link-token"))
    assert sent is False
    assert "secret-link-token" not in caplog.text


@pytest.mark.parametrize("password, email, problem", [
    ("short", None, "at least 8"),
    ("x" * 73, None, "at most 72"),
    ("pat@example.com", "pat@example.com", "email address"),
    ("patrick1", "patrick1@example.com", "email address"),
    ("password123", None, "too easy"),
    ("aaaaaaaaaa", None, "too easy"),
])
def test_weak_passwords_get_plain_words(password, email, problem):
    assert problem in (password_reset.password_problem(password, email) or "")


def test_a_reasonable_password_passes():
    assert password_reset.password_problem(GOOD, "pat@example.com") is None


# ------------------------------------------------------------------ sign-up and sign-in

def test_register_and_sign_in_with_a_password(client, people):
    email = people()
    made = register(client, email)
    assert jwt.decode(made["access_token"], _jwt_secret(), algorithms=[JWT_ALG])["idp"] == "password"
    login = client.post("/api/v1/auth/login", json={"email": email.upper(), "password": GOOD})
    assert login.status_code == 200
    me = client.get("/api/v1/auth/me", headers=bearer(login.json()["access_token"])).json()
    assert me["has_password"] is True and me["signs_in_with_google"] is False


def test_register_refuses_a_weak_password(client, people):
    res = client.post("/api/v1/auth/register", json={"email": people(), "password": "password1", "name": "Pat"})
    assert res.status_code == 400 and "too easy" in res.json()["detail"]


def test_register_twice_points_to_reset(client, people):
    email = people()
    register(client, email)
    again = client.post("/api/v1/auth/register", json={"email": email, "password": BETTER, "name": "Someone"})
    assert again.status_code == 409 and "reset your password" in again.json()["detail"]


def test_production_with_google_and_no_switch_offers_google_only(client, monkeypatch, outbox, people):
    for key, value in PRODUCTION.items():
        monkeypatch.setenv(key, value)
    assert client.get("/api/v1/auth/providers").json() == {"google": True, "password": False}
    for path, body in [
        ("/api/v1/auth/login", {"email": "a@example.com", "password": GOOD}),
        ("/api/v1/auth/password/forgot", {"email": "a@example.com"}),
        ("/api/v1/auth/password/reset", {"token": "t" * 30, "password": GOOD}),
    ]:
        assert client.post(path, json=body).status_code == 403
    assert outbox == []


def test_production_with_the_switch_offers_both(client, monkeypatch):
    for key, value in PRODUCTION.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("PASSWORD_SIGNIN_ENABLED", "true")
    assert client.get("/api/v1/auth/providers").json() == {"google": True, "password": True}


def test_the_switch_keeps_the_admin_password_login_closed(client, monkeypatch):
    for key, value in PRODUCTION.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("PASSWORD_SIGNIN_ENABLED", "true")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", "owner@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "the-real-admin-password")
    res = client.post("/api/v1/admin/login", json={"email": "owner@example.com", "password": "the-real-admin-password"})
    assert res.status_code == 403


# ------------------------------------------------------------------ forgot and reset

def test_unknown_address_gets_the_same_answer_and_no_email(client, outbox):
    res = client.post("/api/v1/auth/password/forgot", json={"email": "nobody-here@example.com", "origin": SITE})
    assert res.status_code == 200 and res.json() == {"ok": True}
    assert outbox == []


def test_reset_link_goes_to_an_allowed_site_only(client, outbox, people):
    email = people()
    register(client, email)
    client.post("/api/v1/auth/password/forgot", json={"email": email, "origin": OTHER_SITE})
    client.post("/api/v1/auth/password/forgot", json={"email": email, "origin": "https://evil.example"})
    assert outbox[0].text.count(f"{OTHER_SITE}/reset-password#token=") == 1
    assert outbox[1].text.count(f"{SITE}/reset-password#token=") == 1
    assert "evil.example" not in outbox[1].text and "evil.example" not in (outbox[1].html or "")
    assert outbox[0].to == email and outbox[0].subject == "Reset your Lulia Lesson Lab password"


def test_the_email_never_quotes_the_account_name(client, outbox, people):
    email = people()
    res = client.post("/api/v1/auth/register", json={
        "email": email, "password": GOOD, "name": "Visit http://phish.example now",
    })
    assert res.status_code == 200
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert "phish" not in outbox[0].text and "phish" not in outbox[0].html


def test_only_a_hash_of_the_token_is_stored(client, outbox, people):
    email = people()
    register(client, email)
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    token = link_token(outbox[0])
    assert query("SELECT COUNT(*) FROM password_resets WHERE token_hash = %s", (token,))[0] == 0
    assert query("SELECT COUNT(*) FROM password_resets WHERE token_hash = %s", (password_reset._digest(token),))[0] == 1


def test_a_reset_sets_the_password_and_ends_older_sessions(client, outbox, people):
    email = people()
    teacher_id = register(client, email)["teacher_id"]
    earlier = backdate_session(teacher_id)
    assert client.get("/api/v1/auth/me", headers=bearer(earlier)).status_code == 200

    client.post("/api/v1/auth/password/forgot", json={"email": email})
    token = link_token(outbox[0])
    check = client.post("/api/v1/auth/password/reset/check", json={"token": token}).json()
    assert check == {"valid": True, "email": email}

    weak = client.post("/api/v1/auth/password/reset", json={"token": token, "password": "password1"})
    assert weak.status_code == 400
    assert client.post("/api/v1/auth/password/reset/check", json={"token": token}).json()["valid"] is True

    done = client.post("/api/v1/auth/password/reset", json={"token": token, "password": BETTER})
    assert done.status_code == 200
    fresh = done.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers=bearer(fresh)).status_code == 200

    account_access.clear()   # another server, with nothing held
    ended = client.get("/api/v1/auth/me", headers=bearer(earlier))
    assert ended.status_code == 401 and ended.json()["detail"] == "session_ended"

    assert client.post("/api/v1/auth/login", json={"email": email, "password": GOOD}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": BETTER}).status_code == 200
    again = client.post("/api/v1/auth/password/reset", json={"token": token, "password": "willow-stone-19"})
    assert again.status_code == 410
    proven = query("SELECT email_verified_at IS NOT NULL FROM teachers WHERE teacher_id = %s", (teacher_id,))
    assert proven[0] is True


def test_using_one_link_voids_the_others(client, outbox, people):
    email = people()
    register(client, email)
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    first, second = (link_token(m) for m in outbox)
    assert client.post("/api/v1/auth/password/reset", json={"token": second, "password": BETTER}).status_code == 200
    assert client.post("/api/v1/auth/password/reset/check", json={"token": first}).json()["valid"] is False


def test_an_expired_link_does_nothing(client, outbox, people):
    email = people()
    register(client, email)
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    token = link_token(outbox[0])
    query("UPDATE password_resets SET expires_at = NOW() - INTERVAL '1 minute' WHERE token_hash = %s",
          (password_reset._digest(token),))
    assert client.post("/api/v1/auth/password/reset/check", json={"token": token}).json() == {"valid": False, "email": None}
    assert client.post("/api/v1/auth/password/reset", json={"token": token, "password": BETTER}).status_code == 410
    assert client.post("/api/v1/auth/login", json={"email": email, "password": GOOD}).status_code == 200


def test_three_links_an_hour_at_most(client, outbox, people):
    email = people()
    register(client, email)
    for _ in range(5):
        assert client.post("/api/v1/auth/password/forgot", json={"email": email}).status_code == 200
    assert len(outbox) == password_reset.MAX_LINKS_PER_HOUR


def test_a_paused_account_gets_no_link(client, outbox, people):
    email = people()
    teacher_id = register(client, email)["teacher_id"]
    query("UPDATE teachers SET account_status = 'suspended' WHERE teacher_id = %s", (teacher_id,))
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert outbox == []


def test_a_link_for_a_paused_account_stops_working(client, outbox, people):
    email = people()
    teacher_id = register(client, email)["teacher_id"]
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    query("UPDATE teachers SET account_status = 'suspended' WHERE teacher_id = %s", (teacher_id,))
    token = link_token(outbox[0])
    assert client.post("/api/v1/auth/password/reset", json={"token": token, "password": BETTER}).status_code == 410


# ------------------------------------------------------------------ Google accounts

def google_teacher(email: str) -> str:
    conn = get_connection()
    try:
        result = sign_in_google(conn, GoogleIdentity(sub=uuid4().hex, email=email, name="G Teacher"))
    finally:
        conn.close()
    assert result.status == "ok"
    return result.teacher_id


def test_a_google_account_can_add_a_password_through_its_inbox(client, outbox, people):
    email = people("google")
    teacher_id = google_teacher(email)
    session = make_token(teacher_id, email, idp="google")
    me = client.get("/api/v1/auth/me", headers=bearer(session)).json()
    assert me["has_password"] is False and me["signs_in_with_google"] is True

    change = client.post("/api/v1/auth/password/change", headers=bearer(session),
                         json={"current_password": "x", "new_password": BETTER})
    assert change.status_code == 409 and change.json()["detail"] == "no_password"

    client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert outbox[0].subject == "Set a password for Lulia Lesson Lab"
    done = client.post("/api/v1/auth/password/reset", json={"token": link_token(outbox[0]), "password": BETTER})
    assert done.status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": email, "password": BETTER}).status_code == 200


def test_google_removes_an_unproven_password_and_its_sessions(client, people):
    email = people("squat")
    squatter = register(client, email)
    earlier = backdate_session(squatter["teacher_id"])
    assert google_teacher(email) == squatter["teacher_id"]
    account_access.clear()
    assert client.get("/api/v1/auth/me", headers=bearer(earlier)).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": GOOD}).status_code == 401


def test_google_keeps_a_password_proven_by_email(client, outbox, people):
    email = people("both")
    register(client, email)
    client.post("/api/v1/auth/password/forgot", json={"email": email})
    client.post("/api/v1/auth/password/reset", json={"token": link_token(outbox[0]), "password": BETTER})
    google_teacher(email)
    assert client.post("/api/v1/auth/login", json={"email": email, "password": BETTER}).status_code == 200


# ------------------------------------------------------------------ changing a password

def test_change_password_needs_the_current_one_and_ends_other_sessions(client, people):
    email = people()
    teacher_id = register(client, email)["teacher_id"]
    other_device = backdate_session(teacher_id)
    session = backdate_session(teacher_id, seconds=3)

    wrong = client.post("/api/v1/auth/password/change", headers=bearer(session),
                        json={"current_password": "not-it-at-all", "new_password": BETTER})
    assert wrong.status_code == 400
    same = client.post("/api/v1/auth/password/change", headers=bearer(session),
                       json={"current_password": GOOD, "new_password": GOOD})
    assert same.status_code == 400

    done = client.post("/api/v1/auth/password/change", headers=bearer(session),
                       json={"current_password": GOOD, "new_password": BETTER})
    assert done.status_code == 200
    assert client.get("/api/v1/auth/me", headers=bearer(done.json()["access_token"])).status_code == 200
    account_access.clear()
    assert client.get("/api/v1/auth/me", headers=bearer(other_device)).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": BETTER}).status_code == 200


def test_a_password_session_cannot_open_the_admin_console(client, people, monkeypatch):
    email = people("owner")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", email)
    made = register(client, email)
    res = client.post("/api/v1/admin/session", headers=bearer(made["access_token"]))
    assert res.status_code == 401
