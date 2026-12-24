"""Sign in with Google, who gets in, and the Super Admin's protections (Phase 59)."""
from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
import jwt

from src.lms_agents.main import app
from src.lms_agents.tools import account_access, admin_auth, google_auth, google_signin
from src.lms_agents.tools import runtime_config as rc
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.signup_access import (
    GoogleIdentity, can_administer, set_signups_open, sign_in_google, verified_super_admin,
)

ROOT = Path(__file__).resolve().parents[1]
CLIENT_ID = "test-client.apps.googleusercontent.com"
SITE = "http://localhost:3001"
ADMIN = "owner@pilot-school.example"


@pytest.fixture()
def client():
    account_access.clear()
    yield TestClient(app, follow_redirects=False)
    account_access.clear()


@pytest.fixture()
def google_on(monkeypatch):
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("SIGNIN_ORIGINS", f"{SITE},https://preview.example.com")
    monkeypatch.setenv("SIGNUPS_OPEN", "false")
    monkeypatch.setenv("SIGNUP_ALLOWED_EMAILS", "")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", ADMIN)


@pytest.fixture()
def people():
    """Addresses a test may create, removed again afterwards."""
    emails: list[str] = []

    def make(prefix: str = "teacher") -> str:
        email = f"{prefix}-{uuid4().hex[:10]}@example.com"
        emails.append(email)
        return email

    yield make
    conn = get_connection()
    cur = conn.cursor()
    try:
        all_emails = emails + [ADMIN]
        cur.execute("DELETE FROM signup_requests WHERE email = ANY(%s)", (all_emails,))
        cur.execute("DELETE FROM teachers WHERE email = ANY(%s)", (all_emails,))
        cur.execute("DELETE FROM platform_settings WHERE key = 'signups_open'")
        conn.commit()
    finally:
        cur.close()
        conn.close()


def identity(email: str, sub: str | None = None, hd: str | None = None, name: str = "Test Teacher") -> GoogleIdentity:
    return GoogleIdentity(sub=sub or uuid4().hex, email=email, name=name, hosted_domain=hd)


def sign_in(person: GoogleIdentity):
    conn = get_connection()
    try:
        return sign_in_google(conn, person)
    finally:
        conn.close()


def query_one(sql: str, params: tuple):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        row = cur.fetchone()
        conn.commit()
        return row
    finally:
        cur.close()
        conn.close()


def make_password_teacher(email: str) -> str:
    teacher_id = str(uuid4())
    query_one(
        """INSERT INTO teachers (teacher_id, email, name, password_hash, credits_purchased, clip_previews_used_this_month)
           VALUES (%s, %s, 'Password Teacher', 'old-hash', 0, 0) RETURNING teacher_id""",
        (teacher_id, email),
    )
    return teacher_id


def good_claims(**changes) -> dict:
    claims = {
        "iss": "https://accounts.google.com", "aud": CLIENT_ID, "nonce": "right-nonce",
        "email_verified": True, "sub": "1234567890", "email": "Teacher@Example.com", "name": "A Teacher",
    }
    claims.update(changes)
    return claims


# ------------------------------------------------------------------ the ID token

def test_good_claims_become_an_identity(google_on):
    person = google_signin.identity_from_claims(good_claims(hd="School.Example"), "right-nonce")
    assert (person.sub, person.email, person.hosted_domain) == ("1234567890", "teacher@example.com", "school.example")


@pytest.mark.parametrize("change", [
    {"iss": "https://evil.example"},
    {"aud": "another-app"},
    {"nonce": "wrong"},
    {"nonce": None},
    {"email_verified": False},
    {"email_verified": None},
    {"sub": ""},
    {"email": "not-an-email"},
])
def test_bad_claims_are_refused(google_on, change):
    with pytest.raises(google_signin.GoogleSignInError):
        google_signin.identity_from_claims(good_claims(**change), "right-nonce")


def test_only_basic_scopes_at_sign_in():
    assert set(google_signin.SCOPES.split()) == {"openid", "email", "profile"}


# ------------------------------------------------------------------ the browser round trip

def complete_round_trip(client, monkeypatch, claims_for):
    started = client.get("/api/v1/auth/google/start", params={"origin": SITE})
    assert started.status_code == 302
    query = parse_qs(urlparse(started.headers["location"]).query)
    assert query["scope"] == ["openid email profile"] and query["code_challenge_method"] == ["S256"]
    assert "offline" not in str(query.get("access_type"))
    monkeypatch.setattr(google_signin, "exchange_code", lambda code, verifier: "id-token")
    monkeypatch.setattr(google_signin, "_verify_with_google", lambda token: {**claims_for, "nonce": query["nonce"][0]})
    return client.get("/api/v1/auth/google/callback", params={"code": "good-code", "state": query["state"][0]}), query


def test_full_sign_in_issues_a_session_without_a_token_in_the_url(client, google_on, people, monkeypatch):
    email = people()
    monkeypatch.setenv("SIGNUP_ALLOWED_EMAILS", email)
    back, _ = complete_round_trip(client, monkeypatch, good_claims(email=email, sub=uuid4().hex))
    assert back.status_code == 302
    target = back.headers["location"]
    assert target.startswith(f"{SITE}/auth/done#code=") and "access_token" not in target
    code = target.split("#code=")[1]

    # The short-lived code is usable only by the browser that started the flow.
    other = TestClient(app, headers={"Origin": SITE, "X-Lulia-Client": "dashboard"})
    assert other.post("/api/v1/auth/google/exchange", json={"code": code}).status_code == 401
    other.close()
    exchanged = client.post("/api/v1/auth/google/exchange", json={"code": code})
    assert exchanged.status_code == 200
    assert exchanged.json()["new_teacher"] is True
    token = exchanged.json()["access_token"]
    from src.lms_agents.tools.auth import _jwt_secret, JWT_ALG
    assert jwt.decode(token, _jwt_secret(), algorithms=[JWT_ALG])["idp"] == "google"
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == email
    assert client.post("/api/v1/auth/google/exchange", json={"code": code}).status_code == 401, "codes work once"


def test_dashboard_signup_signal_only_on_the_creating_exchange(client, google_on, people, monkeypatch):
    client.headers.update({"Origin": SITE, "X-Lulia-Client": "dashboard"})
    monkeypatch.setenv("SIGNUPS_OPEN", "true")

    def exchange(claims):
        back, _ = complete_round_trip(client, monkeypatch, claims)
        code = back.headers["location"].split("#code=")[1]
        response = client.post("/api/v1/auth/google/exchange", json={"code": code})
        assert response.status_code == 200 and "access_token" not in response.json()
        return response.json()

    teacher = good_claims(email=people(), sub=uuid4().hex)
    assert exchange(teacher)["new_teacher"] is True
    assert "new_teacher" not in exchange(teacher)  # Still hasn't completed onboarding.
    owner = good_claims(email=ADMIN, sub=uuid4().hex, hd="pilot-school.example")
    assert "new_teacher" not in exchange(owner)


def test_state_cannot_be_replayed_or_used_by_another_browser(client, google_on, people, monkeypatch):
    email = people()
    monkeypatch.setenv("SIGNUP_ALLOWED_EMAILS", email)
    claims = good_claims(email=email, sub=uuid4().hex)
    _, query = complete_round_trip(client, monkeypatch, claims)
    replay = client.get("/api/v1/auth/google/callback", params={"code": "c", "state": query["state"][0]})
    assert replay.headers["location"].endswith("/login?google=error")

    started = client.get("/api/v1/auth/google/start", params={"origin": SITE})
    state = parse_qs(urlparse(started.headers["location"]).query)["state"][0]
    stranger = TestClient(app, follow_redirects=False)
    stolen = stranger.get("/api/v1/auth/google/callback", params={"code": "c", "state": state})
    assert stolen.headers["location"].endswith("/login?google=error")


def test_a_forged_state_is_refused(client, google_on):
    forged = client.get("/api/v1/auth/google/callback", params={"code": "c", "state": "made-up"})
    assert forged.status_code == 302 and forged.headers["location"].endswith("/login?google=error")


@pytest.mark.parametrize("origin", ["https://evil.example", "https://files.lulialessonlab.com", ""])
def test_sign_in_only_returns_to_our_own_sites(client, google_on, origin, monkeypatch):
    started = client.get("/api/v1/auth/google/start", params={"origin": origin})
    state = parse_qs(urlparse(started.headers["location"]).query)["state"][0]
    back = client.get("/api/v1/auth/google/callback", params={"state": state, "error": "access_denied"})
    assert back.headers["location"] == f"{SITE}/login?google=cancelled"


def test_google_routes_are_closed_until_set_up(client, monkeypatch):
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    assert client.get("/api/v1/auth/google/start").status_code == 404
    assert client.get("/api/v1/auth/providers").json()["google"] is False


# ------------------------------------------------------------------ who gets in

def test_a_new_person_waits_and_has_no_account(google_on, people):
    email = people()
    person = identity(email)
    assert sign_in(person).status == "pending"
    assert query_one("SELECT 1 FROM teachers WHERE email = %s", (email,)) is None
    assert sign_in(person).status == "pending"
    assert query_one("SELECT attempts FROM signup_requests WHERE email = %s", (email,))[0] == 2


def test_approval_lets_them_in(client, google_on, people):
    email = people()
    person = identity(email)
    sign_in(person)
    request_id = query_one("SELECT request_id FROM signup_requests WHERE email = %s", (email,))[0]
    query_one("UPDATE signup_requests SET status = 'approved' WHERE request_id = %s RETURNING 1", (request_id,))
    result = sign_in(person)
    assert result.status == "ok"
    linked = query_one("SELECT teacher_id, status FROM signup_requests WHERE email = %s", (email,))
    assert str(linked[0]) == result.teacher_id and linked[1] == "approved"


def test_declined_stays_out(google_on, people):
    email = people()
    person = identity(email)
    sign_in(person)
    query_one("UPDATE signup_requests SET status = 'declined' WHERE email = %s RETURNING 1", (email,))
    assert sign_in(person).status == "declined"
    assert query_one("SELECT 1 FROM teachers WHERE email = %s", (email,)) is None


def test_the_open_switch_lets_anyone_in(google_on, people):
    conn = get_connection()
    set_signups_open(conn, True, ADMIN)
    conn.commit()
    conn.close()
    assert sign_in(identity(people())).status == "ok"


def test_open_sign_up_lets_a_new_teacher_straight_in(google_on, people, monkeypatch):
    monkeypatch.setenv("SIGNUPS_OPEN", "true")
    email = people()
    result = sign_in(identity(email))
    assert result.status == "ok"
    assert query_one("SELECT 1 FROM signup_requests WHERE email = %s", (email,)) is None


def test_the_admin_can_close_sign_up_even_when_it_is_open_by_default(google_on, people, monkeypatch):
    monkeypatch.setenv("SIGNUPS_OPEN", "true")
    conn = get_connection()
    set_signups_open(conn, False, ADMIN)
    conn.commit()
    conn.close()
    assert sign_in(identity(people())).status == "pending"


def test_someone_declined_stays_out_when_sign_up_is_open(google_on, people, monkeypatch):
    monkeypatch.setenv("SIGNUPS_OPEN", "true")
    email = people()
    query_one("INSERT INTO signup_requests (email, status) VALUES (%s, 'declined') RETURNING 1", (email,))
    assert sign_in(identity(email)).status == "declined"


def test_password_sign_up_follows_the_same_rules(client, google_on, people, monkeypatch):
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID")
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET")
    body = {"password": "a-good-password", "name": "New Teacher"}
    closed = people()
    assert client.post("/api/v1/auth/register", json={**body, "email": closed}).status_code == 403

    monkeypatch.setenv("SIGNUPS_OPEN", "true")
    opened = people()
    registered = client.post("/api/v1/auth/register", json={**body, "email": opened})
    assert registered.status_code == 200 and registered.json()["new_teacher"] is True
    login = client.post("/api/v1/auth/login", json={"email": opened, "password": body["password"]})
    assert login.status_code == 200 and "new_teacher" not in login.json()
    owner = people("owner")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", owner)
    registered_owner = client.post("/api/v1/auth/register", json={**body, "email": owner})
    assert registered_owner.status_code == 200 and "new_teacher" not in registered_owner.json()
    declined = people()
    query_one("INSERT INTO signup_requests (email, status) VALUES (%s, 'declined') RETURNING 1", (declined,))
    assert client.post("/api/v1/auth/register", json={**body, "email": declined}).status_code == 403


def test_the_release_check_never_creates_an_account():
    path = ROOT / "infra" / "scripts" / "smoke.py"
    if not path.exists():
        pytest.skip("infra is not in this image")
    assert "/auth/register" not in path.read_text(encoding="utf-8")


def test_linking_a_password_account_removes_the_password(google_on, people):
    email = people()
    teacher_id = make_password_teacher(email)
    result = sign_in(identity(email))
    assert result.status == "ok" and result.teacher_id == teacher_id
    assert not result.created
    row = query_one("SELECT password_hash, auth_provider, google_sub FROM teachers WHERE teacher_id = %s", (teacher_id,))
    assert row[0] is None and row[1] == "google" and row[2]


def test_concurrent_google_insert_counts_only_the_winner(google_on, people, monkeypatch):
    from src.lms_agents.tools import signup_access

    monkeypatch.setenv("SIGNUPS_OPEN", "true")
    create = signup_access._create_teacher

    def insert_elsewhere_first(cur, person, email):
        # A second transaction commits between the initial lookup and the conflict-safe insert.
        query_one(
            """INSERT INTO teachers (teacher_id, email, name, auth_provider, google_sub)
               VALUES (%s, %s, 'Teacher', 'google', %s) RETURNING teacher_id""",
            (str(uuid4()), email, person.sub),
        )
        return create(cur, person, email)

    monkeypatch.setattr(signup_access, "_create_teacher", insert_elsewhere_first)
    result = sign_in(identity(people()))
    assert result.status == "ok" and not result.created


def test_a_second_google_identity_cannot_take_an_account(google_on, people):
    email = people()
    assert sign_in_allowed(email, "sub-one", google_on=True).status == "ok"
    assert sign_in(identity(email, sub="sub-two")).status == "conflict"


def sign_in_allowed(email: str, sub: str, google_on: bool):
    query_one(
        """INSERT INTO signup_requests (email, status, source) VALUES (%s, 'approved', 'invite') RETURNING 1""",
        (email,),
    )
    return sign_in(identity(email, sub=sub))


def test_a_changed_email_keeps_the_same_account(google_on, people):
    email, changed = people(), people()
    sub = uuid4().hex
    first = sign_in_allowed(email, sub, google_on=True)
    assert sign_in(identity(changed, sub=sub)).teacher_id == first.teacher_id


# ------------------------------------------------------------------ suspension

def test_suspension_revokes_the_existing_session_after_restore(client, google_on, people):
    email = people()
    teacher_id = make_password_teacher(email)
    old = make_token(teacher_id, email, issued_at=int(time.time()) - 5)
    headers = {"Authorization": f"Bearer {old}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    admin_headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    assert client.post(f"/api/v1/admin/teachers/{teacher_id}/suspend", headers=admin_headers,
                       json={"reason": "test"}).status_code == 200
    blocked = client.get("/api/v1/auth/me", headers=headers)
    assert blocked.status_code == 403 and "account_suspended" in blocked.text

    assert client.post(f"/api/v1/admin/teachers/{teacher_id}/unsuspend", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    fresh = {"Authorization": f"Bearer {make_token(teacher_id, email)}"}
    assert client.get("/api/v1/auth/me", headers=fresh).status_code == 200


def test_a_suspended_teacher_cannot_sign_in_with_google(google_on, people):
    email = people()
    teacher_id = make_password_teacher(email)
    query_one("UPDATE teachers SET account_status = 'suspended' WHERE teacher_id = %s RETURNING 1", (teacher_id,))
    assert sign_in(identity(email)).status == "suspended"


def test_a_super_admin_cannot_be_suspended(client, google_on, people):
    teacher_id = make_password_teacher(ADMIN)
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    assert client.post(f"/api/v1/admin/teachers/{teacher_id}/suspend", headers=headers).status_code == 400


# ------------------------------------------------------------------ the Super Admin

def test_teacher_detail_never_returns_secrets(client, google_on, people):
    email = people()
    teacher_id = make_password_teacher(email)
    query_one(
        "UPDATE teachers SET canva_access_token = 'canva-secret', canva_refresh_token = 'canva-refresh', "
        "google_credentials_encrypted = 'google-secret', google_sub = 'private-sub' WHERE teacher_id = %s RETURNING 1",
        (teacher_id,),
    )
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    response = client.get(f"/api/v1/admin/teachers/{teacher_id}", headers=headers)
    assert response.status_code == 200
    for secret in ("old-hash", "canva-secret", "canva-refresh", "google-secret", "private-sub", "password_hash"):
        assert secret not in response.text


def test_admin_login_gives_one_answer_for_any_failure(client, monkeypatch):
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", ADMIN)
    monkeypatch.setenv("ADMIN_PASSWORD", "the-real-admin-password")
    wrong_person = client.post("/api/v1/admin/login", json={"email": "x@example.com", "password": "the-real-admin-password"})
    wrong_password = client.post("/api/v1/admin/login", json={"email": ADMIN, "password": "nope"})
    assert wrong_person.status_code == wrong_password.status_code == 401
    assert wrong_person.json() == wrong_password.json()


def test_password_admin_login_ends_once_google_is_on_in_production(client, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "real-looking-secret")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", ADMIN)
    monkeypatch.setenv("ADMIN_PASSWORD", "the-real-admin-password")
    assert client.post("/api/v1/admin/login", json={"email": ADMIN, "password": "the-real-admin-password"}).status_code == 403
    assert client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "password1"}).status_code == 403
    assert client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "password1", "name": "A"}).status_code == 403
    assert client.get("/api/v1/auth/providers").json() == {"google": True, "password": False}


def test_a_company_address_needs_googles_hosted_domain(monkeypatch):
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", f"{ADMIN},owner@gmail.com")
    assert verified_super_admin(ADMIN, "pilot-school.example")
    assert not verified_super_admin(ADMIN, None), "a personal Google account using a work address"
    assert not verified_super_admin(ADMIN, "other.example")
    assert verified_super_admin("owner@gmail.com", None)
    assert not verified_super_admin("someone@gmail.com", None)


def _admin_setup(monkeypatch, email):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "real-looking-secret")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", email)
    teacher_id = make_password_teacher(email)
    query_one(
        "UPDATE teachers SET google_sub = %s, google_hd = %s, password_hash = NULL WHERE teacher_id = %s RETURNING 1",
        (uuid4().hex, "pilot-school.example", teacher_id),
    )
    return teacher_id


def test_admin_session_needs_a_fresh_google_sign_in(client, people, monkeypatch):
    teacher_id = _admin_setup(monkeypatch, ADMIN)

    # A valid pre-migration token no longer elevates a production request.
    fresh = make_token(teacher_id, ADMIN, idp="google")
    assert client.post("/api/v1/admin/session", headers={"Authorization": f"Bearer {fresh}"}).status_code == 401
    assert client.post("/api/v1/admin/session").status_code == 401
    monkeypatch.setenv("SIGNIN_ORIGINS", "https://app.example.com")
    browser = TestClient(app, base_url="https://api.example.com")
    browser.headers.update({"Origin": "https://app.example.com", "X-Lulia-Client": "dashboard"})
    proof = uuid4().hex
    browser.cookies.set("__Host-lulia_google_signin", proof, domain="api.example.com")
    code = google_signin.issue_login_code(teacher_id, ADMIN, "Owner", "https://app.example.com", proof)
    login = browser.post("/api/v1/auth/google/exchange", json={"code": code})
    assert login.status_code == 200 and "access_token" not in login.json()
    browser.headers["X-Lulia-CSRF"] = login.headers["X-Lulia-CSRF"]
    assert browser.get("/api/v1/admin/today").status_code == 403
    elevated = browser.post("/api/v1/admin/session")
    assert elevated.status_code == 200 and "token" not in elevated.json()
    assert browser.get("/api/v1/admin/today").status_code == 200
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", "other@example.com")
    assert browser.get("/api/v1/admin/today").status_code == 403
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", ADMIN)
    assert browser.post("/api/v1/auth/logout").status_code == 204
    assert browser.get("/api/v1/admin/today").status_code == 401


def test_an_ordinary_teacher_gets_no_admin_session(client, people, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "real-looking-secret")
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", ADMIN)
    email = people()
    teacher_id = make_password_teacher(email)
    query_one("UPDATE teachers SET google_sub = %s WHERE teacher_id = %s RETURNING 1", (uuid4().hex, teacher_id))
    monkeypatch.setenv("SIGNIN_ORIGINS", "https://app.example.com")
    browser = TestClient(app, base_url="https://api.example.com")
    browser.headers.update({"Origin": "https://app.example.com", "X-Lulia-Client": "dashboard"})
    proof = uuid4().hex
    browser.cookies.set("__Host-lulia_google_signin", proof, domain="api.example.com")
    code = google_signin.issue_login_code(teacher_id, email, "Teacher", "https://app.example.com", proof)
    login = browser.post("/api/v1/auth/google/exchange", json={"code": code})
    assert login.status_code == 200
    browser.headers["X-Lulia-CSRF"] = login.headers["X-Lulia-CSRF"]
    assert browser.post("/api/v1/admin/session").status_code == 403
    assert browser.post("/api/v1/auth/logout").status_code == 204
    assert can_administer(email, "sub", None) is False


def test_removing_an_admin_ends_their_session(client, monkeypatch):
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", ADMIN)
    token = admin_auth.create_admin_session(ADMIN)
    assert client.get("/api/v1/admin/today", headers={"X-Admin-Token": token}).status_code == 200
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", "someone-else@example.com")
    assert client.get("/api/v1/admin/today", headers={"X-Admin-Token": token}).status_code == 403


@pytest.mark.parametrize("method,path", [
    ("get", "/api/v1/admin/today"),
    ("get", "/api/v1/admin/signups"),
    ("post", "/api/v1/admin/signups/invite"),
    ("put", "/api/v1/admin/signups/settings"),
    ("get", "/api/v1/admin/errors/groups"),
    ("get", "/api/v1/admin/costs"),
])
def test_admin_routes_need_an_admin(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_impersonation_is_gone(client, monkeypatch):
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", ADMIN)
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    response = client.post(f"/api/v1/admin/teachers/{uuid4()}/impersonate", headers=headers)
    assert response.status_code in (404, 405)


def test_sign_up_flow_through_the_admin_pages(client, google_on, people):
    email = people()
    person = identity(email, name="New Teacher")
    sign_in(person)
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    listed = client.get("/api/v1/admin/signups", headers=headers).json()
    entry = next(r for r in listed["requests"] if r["email"] == email)
    assert listed["counts"]["pending"] >= 1 and entry["name"] == "New Teacher"

    url = f"/api/v1/admin/signups/{entry['request_id']}"
    assert client.post(f"{url}/decline", headers=headers, json={}).status_code == 200
    assert sign_in(person).status == "declined"
    assert client.post(f"{url}/reopen", headers=headers).status_code == 200
    assert client.post(f"{url}/approve", headers=headers, json={}).status_code == 200
    assert sign_in(person).status == "ok"
    assert client.post(f"{url}/decline", headers=headers, json={}).status_code == 409, "they already have an account"


def test_invite_lets_a_person_in(client, google_on, people):
    email = people()
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    assert client.post("/api/v1/admin/signups/invite", headers=headers, json={"email": email.upper()}).status_code == 200
    assert sign_in(identity(email)).status == "ok"
    assert client.post("/api/v1/admin/signups/invite", headers=headers, json={"email": email}).status_code == 409
    assert client.post("/api/v1/admin/signups/invite", headers=headers, json={"email": "nope"}).status_code == 400


def test_open_switch_through_the_admin_page(client, google_on, people):
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    assert client.put("/api/v1/admin/signups/settings", headers=headers, json={"open": True}).json()["signups_open"] is True
    assert client.get("/api/v1/admin/today", headers=headers).json()["signups_open"] is True
    assert client.put("/api/v1/admin/signups/settings", headers=headers, json={"open": False}).json()["signups_open"] is False


def test_admin_pages_answer(client, google_on, people):
    teacher_id = make_password_teacher(people())
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    today = client.get("/api/v1/admin/today", headers=headers)
    assert today.status_code == 200 and {"teachers", "sheets", "papers", "errors"} <= set(today.json())
    costs = client.get("/api/v1/admin/costs", headers=headers)
    assert costs.status_code == 200 and "ai_cost_month" in costs.json()
    assert client.get("/api/v1/admin/errors/groups", headers=headers).status_code == 200
    listed = client.get("/api/v1/admin/teachers", params={"sort": "cost"}, headers=headers)
    assert listed.status_code == 200 and any(t["teacher_id"] == teacher_id for t in listed.json()["teachers"])
    assert "00000000-0000-0000-0000-000000000000" not in listed.text


def test_the_super_admin_is_not_counted_as_a_teacher(client, google_on, people, monkeypatch):
    owner, school_account = people("owner"), people("school")
    owner_id = make_password_teacher(owner)
    school_id = make_password_teacher(school_account)
    query_one(
        "UPDATE teachers SET last_active_at = NOW() WHERE teacher_id = ANY(%s::uuid[]) RETURNING 1",
        ([owner_id, school_id],),
    )
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    before = client.get("/api/v1/admin/today", headers=headers).json()["teachers"]

    monkeypatch.setenv("SUPER_ADMIN_EMAILS", f"{ADMIN}, {owner.upper()}")
    after = client.get("/api/v1/admin/today", headers=headers).json()["teachers"]
    for count in ("total", "new_7d", "active_24h", "active_7d"):
        assert after[count] == before[count] - 1, count

    listed = client.get("/api/v1/admin/teachers", params={"limit": 200}, headers=headers).json()
    assert owner_id not in {t["teacher_id"] for t in listed["teachers"]}
    assert school_id in {t["teacher_id"] for t in listed["teachers"]}, "their school account is a normal teacher"
    joined = client.get("/api/v1/admin/signups", headers=headers).json()["joined"]
    assert owner_id not in {t["teacher_id"] for t in joined}
    assert school_id in {t["teacher_id"] for t in joined}
    assert client.get(f"/api/v1/admin/teachers/{owner_id}", headers=headers).status_code == 200


def test_the_super_admins_own_work_is_not_counted_as_teaching(client, google_on, people, monkeypatch):
    owner = people("owner")
    owner_id = make_password_teacher(owner)
    assignment_id, submission_id = str(uuid4()), str(uuid4())
    headers = {"X-Admin-Token": admin_auth.create_admin_session(ADMIN)}
    try:
        query_one(
            """INSERT INTO assignments (assignment_id, teacher_id, title, output_format, output_template_id, status)
               VALUES (%s, %s, 'Owner test sheet', 'pdf', 'worksheet', 'complete') RETURNING 1""",
            (assignment_id, owner_id),
        )
        query_one(
            "INSERT INTO submissions (submission_id, assignment_id, status) VALUES (%s, %s, 'needs_review') RETURNING 1",
            (submission_id, assignment_id),
        )
        query_one(
            "INSERT INTO llm_usage (teacher_id, model, cost_usd) VALUES (%s, 'test-model', 50) RETURNING 1",
            (owner_id,),
        )
        before = client.get("/api/v1/admin/today", headers=headers).json()
        costs_before = client.get("/api/v1/admin/costs", headers=headers).json()
        assert owner_id in {t["teacher_id"] for t in costs_before["top_teachers"]}

        monkeypatch.setenv("SUPER_ADMIN_EMAILS", f"{ADMIN},{owner}")
        after = client.get("/api/v1/admin/today", headers=headers).json()
        costs_after = client.get("/api/v1/admin/costs", headers=headers).json()
        assert after["sheets"]["sheets_24h"] == before["sheets"]["sheets_24h"] - 1
        assert after["sheets"]["sheets_7d"] == before["sheets"]["sheets_7d"] - 1
        assert after["papers"]["waiting_review"] == before["papers"]["waiting_review"] - 1
        assert after["ai_spend_month"] == before["ai_spend_month"], "what the owner spends is still real money"
        assert costs_after["ai_cost_month"] == costs_before["ai_cost_month"]
        assert owner_id not in {t["teacher_id"] for t in costs_after["top_teachers"]}
    finally:
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM llm_usage WHERE teacher_id = %s", (owner_id,))
            cur.execute("DELETE FROM submissions WHERE submission_id = %s", (submission_id,))
            cur.execute("DELETE FROM assignments WHERE assignment_id = %s", (assignment_id,))
            conn.commit()
        finally:
            cur.close()
            conn.close()


# ------------------------------------------------------------------ the Classroom connection

def test_classroom_state_is_signed_and_single_use():
    state = google_auth.sign_connect_state("teacher-1")
    assert google_auth.read_connect_state(state) == "teacher-1"
    assert google_auth.read_connect_state(state) is None, "a state works once"


@pytest.mark.parametrize("state", ["", "00000000-0000-0000-0000-000000000001", "not.a.token"])
def test_classroom_callback_ignores_a_made_up_teacher(client, state, monkeypatch):
    called = []
    monkeypatch.setattr("src.lms_agents.routers.classroom.handle_callback", lambda *a: called.append(a))
    response = client.get("/api/v1/classroom/auth/callback", params={"code": "c", "state": state})
    assert response.status_code == 400 and not called


def test_a_session_token_is_not_a_classroom_state():
    assert google_auth.read_connect_state(make_token("teacher-1", "a@example.com")) is None


def test_classroom_connect_stays_off_in_production(client, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("GOOGLE_CLASSROOM_ENABLED", raising=False)
    assert not rc.classroom_connect_enabled()
    assert client.get("/api/v1/classroom/auth/callback", params={"code": "c", "state": "x"}).status_code == 404


# ------------------------------------------------------------------ storing the client

def _setup_script():
    path = ROOT / "infra" / "scripts" / "set_google_signin.py"
    if not path.exists():
        pytest.skip("infra is not in this image")
    spec = importlib.util.spec_from_file_location("set_google_signin", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_setup_script_reads_a_good_client_file(tmp_path):
    module = _setup_script()
    file = tmp_path / "client.json"
    file.write_text(json.dumps({"web": {
        "client_id": CLIENT_ID, "client_secret": "s3cret", "redirect_uris": [module.CALLBACK],
    }}), encoding="utf-8")
    assert module.read_client_file(file) == (CLIENT_ID, "s3cret")


@pytest.mark.parametrize("body", [
    {"installed": {"client_id": CLIENT_ID, "client_secret": "s"}},
    {"web": {"client_id": "not-google", "client_secret": "s", "redirect_uris": []}},
    {"web": {"client_id": CLIENT_ID, "client_secret": "", "redirect_uris": []}},
    {"web": {"client_id": CLIENT_ID, "client_secret": "s", "redirect_uris": ["https://wrong.example/callback"]}},
])
def test_setup_script_refuses_the_wrong_client(tmp_path, body):
    module = _setup_script()
    file = tmp_path / "client.json"
    file.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(ValueError):
        module.read_client_file(file)


# ------------------------------------------------------------------ settings

def test_placeholder_google_keys_do_not_count():
    assert not rc.google_signin_configured({"GOOGLE_OAUTH_CLIENT_ID": "unset", "GOOGLE_OAUTH_CLIENT_SECRET": "unset"})
    assert rc.google_signin_configured({"GOOGLE_OAUTH_CLIENT_ID": "a", "GOOGLE_OAUTH_CLIENT_SECRET": "b"})


def test_production_keeps_passwords_until_google_is_real():
    production = {"ENVIRONMENT": "production", "GOOGLE_OAUTH_CLIENT_ID": "unset", "GOOGLE_OAUTH_CLIENT_SECRET": "unset"}
    assert rc.password_signin_enabled(production)
    assert not rc.password_signin_enabled({**production, "GOOGLE_OAUTH_CLIENT_ID": "a", "GOOGLE_OAUTH_CLIENT_SECRET": "b"})
    assert rc.password_signin_enabled({"ENVIRONMENT": "development", "GOOGLE_OAUTH_CLIENT_ID": "a", "GOOGLE_OAUTH_CLIENT_SECRET": "b"})


def test_production_needs_https_sign_in_sites_once_google_is_on():
    env = {"ENVIRONMENT": "production", "GOOGLE_OAUTH_CLIENT_ID": "a", "GOOGLE_OAUTH_CLIENT_SECRET": "b",
           "SIGNIN_ORIGINS": "http://localhost:3001", "API_URL": "http://localhost:8000"}
    problems = " ".join(rc.production_problems(env))
    assert "SIGNIN_ORIGINS" in problems and "API_URL" in problems
    good = {**env, "SIGNIN_ORIGINS": "https://lulialessonlab.com", "API_URL": "https://api.lulialessonlab.com"}
    problems = " ".join(rc.production_problems(good))
    assert "SIGNIN_ORIGINS" not in problems and "API_URL" not in problems


def test_report_pilot_flags_are_explicit_and_do_not_grant_api_access(client, monkeypatch):
    for name in ('PROVIDERS', 'MODES', 'EXTENSION_IDS'):
        monkeypatch.delenv(f'LULIA_REPORT_SHARE_{name}', raising=False)

    def report_config():
        response = client.get('/api/v1/config')
        assert response.status_code == 200
        return {k: v for k, v in response.json().items() if k.startswith('report_share_')}

    closed = dict(report_share_providers=[], report_share_modes={}, report_share_extension_ids=[])
    assert report_config() == closed

    monkeypatch.setenv('LULIA_REPORT_SHARE_PROVIDERS', 'quill,brainpop,unknown')
    monkeypatch.setenv('LULIA_REPORT_SHARE_MODES', 'ixl:lessons,quill:lessons,quill:grades,brainpop:lessons')
    monkeypatch.setenv('LULIA_REPORT_SHARE_EXTENSION_IDS',
                       'AMKPHJJHLADBNIFGBIBNCKAFIBHOHALN, short, amkphjjhladbnifgbibnckafibhohaln,zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz')
    assert report_config() == dict(report_share_providers=['quill'], report_share_modes={'quill': ['lessons']},
                                   report_share_extension_ids=['amkphjjhladbnifgbibnckafibhohaln'])
    monkeypatch.setenv('DEV_AUTH_BYPASS', '0')
    response = client.get('/api/v1/standards/match', params={'topic': 'Equivalent fractions'})
    assert response.status_code == 401
