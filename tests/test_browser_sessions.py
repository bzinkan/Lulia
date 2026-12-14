"""Dashboard sessions use real Redis, the API dependencies and a clean test DB."""
from contextlib import closing
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.lms_agents.main import app, _cors_origins
from src.lms_agents.tools import account_access, browser_sessions
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.rate_limit import limiter

ORIGIN = "https://school.example"
SITE = {"Origin": ORIGIN, "X-Lulia-Client": "dashboard"}
API = "/api/v1"
ME = API + "/auth/me"
LOGOUT = API + "/auth/logout"
LOGIN = API + "/auth/login"
REGISTER = API + "/auth/register"
FIXTURE_PASSWORD = "Teacher-" + uuid4().hex
CSRF = "X-Lulia-CSRF"


@pytest.fixture
def browser(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    monkeypatch.setenv("SIGNIN_ORIGINS", ORIGIN + ",https://preview.school.example")
    monkeypatch.setenv("PASSWORD_SIGNIN_ENABLED", "true")
    monkeypatch.setenv("SIGNUPS_OPEN", "true")
    monkeypatch.setattr(limiter, "enabled", False)
    client = TestClient(app, base_url="https://api.school.example", headers=SITE)
    emails = []

    def create():
        email = f"secure-{uuid4().hex}@example.com"
        emails.append(email)
        result = client.post(REGISTER, json={"email": email, "password": FIXTURE_PASSWORD, "name": "Teacher"})
        assert result.status_code == 200
        assert "access_token" not in result.json()
        cookie = result.headers["set-cookie"].lower()
        assert "__host-lulia=" in cookie and "domain=" not in cookie
        assert all(part in cookie for part in ("path=/", "httponly", "samesite=strict", "secure"))
        return result

    yield client, create
    client.close()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM teachers WHERE email = ANY(%s)", (emails,))
        conn.commit()
    finally:
        conn.close()


def test_cookie_binding_blocks_stale_tabs_and_replay(browser):
    client, create = browser
    a = create()
    old = client.cookies.get("__Host-lulia")
    first = {CSRF: a.headers[CSRF]}
    assert client.get(ME).headers[CSRF] == first[CSRF]
    assert client.get(API + "/billing/me", headers=first).status_code == 200
    assert client.post(API + "/admin/session", headers=first).status_code == 401
    assert client.get(API + "/billing/me").status_code == 403
    assert client.post(LOGOUT).status_code == 403
    assert client.put(ME + "/state", headers={CSRF: "wrong"}, json={"state_code": "OH"}).status_code == 403
    assert client.get(ME, headers={"Origin": "https://files.school.example"}).status_code == 403
    assert client.get(ME, headers={"Origin": "https://preview.school.example"}).status_code == 401
    other = client.post(LOGOUT, headers={**first, "Origin": "https://preview.school.example"})
    assert other.status_code == 401 and "set-cookie" not in other.headers
    b = create()
    second = {CSRF: b.headers[CSRF]}
    assert first != second
    assert client.get(API + "/billing/me", headers=first).status_code == 403
    assert client.post(LOGOUT, headers=first).status_code == 403
    assert client.get(ME, headers=second).json()["teacher_id"] == b.json()["teacher_id"]
    current = client.cookies.get("__Host-lulia")
    assert current != old
    assert client.post(LOGOUT, headers=second).status_code == 204
    assert client.get(ME).status_code == 401
    for token in (old, current):
        assert client.get(ME, headers={"Cookie": "__Host-lulia=" + token}).status_code == 401


def test_password_change_rotates_session_and_revokes_other_devices(browser):
    client, create = browser
    teacher = create()
    previous = client.cookies.get("__Host-lulia")
    old = FIXTURE_PASSWORD
    with closing(TestClient(app, base_url="https://api.school.example", headers=SITE)) as other:
        login = other.post(LOGIN, json={"email": teacher.json()["email"], "password": old})
        assert login.status_code == 200 and "access_token" not in login.json()
        assert other.get(ME).status_code == 200
        changed = client.post(API + "/auth/password/change", headers={CSRF: teacher.headers[CSRF]},
                              json={"current_password": old, "new_password": "New-" + uuid4().hex})
        assert changed.status_code == 200 and "access_token" not in changed.json()
        assert changed.headers[CSRF] != teacher.headers[CSRF]
        assert previous != client.cookies.get("__Host-lulia")
        assert other.get(ME).status_code == 401
        assert client.get(ME, headers={CSRF: changed.headers[CSRF]}).status_code == 200
        assert other.post(LOGOUT, headers={CSRF: login.headers[CSRF]}).status_code == 204
        assert client.post(LOGOUT, headers={CSRF: changed.headers[CSRF]}).status_code == 204


def test_production_rejects_legacy_tokens_and_untrusted_login(browser):
    client, create = browser
    credentials = {"email": "unknown@example.com", "password": "unknown-password"}
    assert client.post(LOGIN, json=credentials, headers={"Origin": "https://files.school.example"}).status_code == 403
    assert client.post(LOGIN, json=credentials, headers={"X-Lulia-Client": ""}).status_code == 403
    legacy = make_token(str(uuid4()), "teacher@example.com")
    assert client.get(ME, headers={"Authorization": f"Bearer {legacy}"}).status_code == 401
    assert client.get(API + "/admin/today", headers={"X-Admin-Token": "legacy"}).status_code == 401
    response = create()
    assert client.get(ME, headers={"Authorization": f"Bearer {legacy}"}).status_code == 403
    assert client.post(LOGOUT, headers={CSRF: response.headers[CSRF]}).status_code == 204


def test_session_and_account_outages_deny_access(browser, monkeypatch):
    client, create = browser
    login = create()
    with monkeypatch.context() as patch:
        patch.setattr(account_access, "live_account_state", lambda _: None)
        assert client.get(ME).status_code == 503
        patch.setattr(account_access, "live_account_state", lambda _: account_access.AccountState("suspended"))
        assert client.get(ME).status_code == 403
        patch.setattr(account_access, "live_account_state", lambda _: account_access.AccountState("active", 1e12))
        assert client.get(ME).status_code == 401
    with monkeypatch.context() as patch:
        def down():
            raise ConnectionError()
        patch.setattr(browser_sessions, "get_redis", down)
        assert client.get(ME).status_code == 503
        assert client.post(LOGOUT, headers={CSRF: login.headers[CSRF]}).status_code == 503
    assert client.post(LOGOUT, headers={CSRF: login.headers[CSRF]}).status_code == 204


def test_student_submission_preflight_never_allows_dashboard_credentials():
    student = TestClient(browser_sessions.SessionCors(
        app, allow_origins=[ORIGIN], files_endpoint="https://files.example/lulia-activities"))
    headers = {"Origin": "https://files.example", "Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "Content-Type"}
    path = f"/api/v1/interactive/{uuid4()}/submit"
    result = student.options(path, headers=headers)
    assert result.status_code == 200
    assert result.headers["access-control-allow-origin"] == "https://files.example"
    assert "access-control-allow-credentials" not in result.headers
    assert student.options(LOGOUT, headers=headers).status_code == 400
    assert student.options(path, headers={**headers, "Access-Control-Request-Headers": CSRF}).status_code == 400


def test_credentialed_cors_is_limited_to_dashboard_origins():
    client = TestClient(app)
    headers = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "X-Lulia-CSRF"}
    blocked = client.options(LOGOUT, headers={**headers, "Origin": "https://files.lulialessonlab.com"})
    assert blocked.status_code == 400 and "access-control-allow-origin" not in blocked.headers
    allowed = client.options(LOGOUT, headers={**headers, "Origin": _cors_origins[0]})
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-credentials"] == "true"
