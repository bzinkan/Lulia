"""Exercise the consent handoff and tenant-scoped routes against the test database."""

from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet
import httpx

from src.lms_agents.tools import google_connections as connections
from tests.test_scan_batches import API, _auth, _new_class, _register
from tests.test_print_for_class import _sql


def test_picker_exchanges_tokens_only_with_configured_drive_settings(monkeypatch):
    import asyncio
    import json
    from unittest.mock import AsyncMock

    import pytest
    from fastapi import HTTPException
    from src.lms_agents.routers.google_connections import picker_token

    monkeypatch.setattr(connections, "require_provider", lambda _: None)
    token = AsyncMock(return_value="fixture-oauth")
    monkeypatch.setattr(connections, "get_access_token", token)
    for key, project in (("", "12345"), ("unset", "12345"), ("fixture-key", "unset")):
        monkeypatch.setenv("GOOGLE_DRIVE_PICKER_DEVELOPER_KEY", key)
        monkeypatch.setenv("GOOGLE_DRIVE_PICKER_APP_ID", project)
        with pytest.raises(HTTPException) as error:
            asyncio.run(picker_token("fixture-teacher"))
        assert error.value.status_code == 503
        token.assert_not_awaited()

    monkeypatch.setenv("GOOGLE_DRIVE_PICKER_DEVELOPER_KEY", "fixture-key")
    monkeypatch.setenv("GOOGLE_DRIVE_PICKER_APP_ID", "12345")
    result = asyncio.run(picker_token("fixture-teacher"))
    assert json.loads(result.body) == {"access_token": "fixture-oauth", "app_id": "12345", "developer_key": "fixture-key"}
    assert result.headers["cache-control"] == "no-store"
    token.assert_awaited_once_with("fixture-teacher", "drive")


def test_default_off_connections_do_not_prompt_for_google():
    teacher = _register("optional-google")
    base = f"{API}/api/v1/integrations/google"
    headers = _auth(teacher)
    result = httpx.get(base, headers=headers, timeout=15)
    assert result.status_code == 200, result.text
    assert set(result.json()["providers"]) == {"drive", "classroom"}
    for provider in result.json()["providers"].values():
        assert not provider["enabled"]
        assert not provider["connected"]
        assert not provider["daily_enabled"]
    denied = httpx.post(f"{base}/drive/connect", headers=headers, json={}, timeout=15)
    assert denied.status_code == 404


def test_browser_bound_consent_uses_distinct_connections_and_disconnection(monkeypatch):
    from fastapi.testclient import TestClient

    from src.lms_agents.main import app

    teacher = _register("google-consent")
    other = _register("google-other")
    class_id = _new_class(teacher)
    headers = _auth(teacher)
    api_host = "https://api.lulia.test"
    dashboard = "https://lulia.test"
    base = "/api/v1/integrations/google"
    monkeypatch.setenv("API_URL", api_host)
    monkeypatch.setenv("SIGNIN_ORIGINS", dashboard)
    monkeypatch.setenv("GOOGLE_INTEGRATION_ENCRYPTION_KEY", Fernet.generate_key().decode())
    for provider in ("DRIVE", "CLASSROOM"):
        monkeypatch.setenv(f"GOOGLE_{provider}_INTEGRATION_ENABLED", "true")
        monkeypatch.setenv(f"GOOGLE_{provider}_INTEGRATION_CLIENT_ID", f"mock-client-{provider}")
        monkeypatch.setenv(f"GOOGLE_{provider}_INTEGRATION_CLIENT_SECRET", "mock-client-secret")
        monkeypatch.setenv(f"GOOGLE_{provider}_INTEGRATION_REDIRECT_URI",
                           f"{api_host}{base}/{provider.lower()}/callback")

    async def token(data):
        provider = "drive" if data["client_id"].endswith("DRIVE") else "classroom"
        scopes = ((connections.CLASSROOM_COURSES_READ, connections.CLASSROOM_SUBMISSIONS_READ)
                  if provider == "classroom" else (connections.DRIVE_FILE,))
        assert data["grant_type"] == "authorization_code" and data["code_verifier"]
        return {
            "access_token": f"test-access-{provider}", "refresh_token": f"test-refresh-{provider}",
            "expires_in": 3600, "scope": " ".join(("openid", "email", *scopes)), "id_token": "fake",
        }

    monkeypatch.setattr(connections, "_token_request", token)
    monkeypatch.setattr(connections, "_verified_identity", lambda *_: ("same-test-subject", "teacher@example.test"))
    monkeypatch.setattr(connections.httpx, "post", lambda *_args, **_kwargs: httpx.Response(200))

    with_http = TestClient(app, base_url=api_host, follow_redirects=False)
    different_browser = TestClient(app, base_url=api_host, follow_redirects=False)

    # The browser consent flow uses the same cookie and CSRF pair as the dashboard.
    browser = TestClient(app, base_url=api_host, follow_redirects=False)
    web_headers = {"Origin": dashboard, "X-Lulia-Client": "dashboard"}
    signed_in = browser.post("/api/v1/auth/login", headers=web_headers,
                             json={"email": teacher["email"], "password": "TestPass123"})
    assert signed_in.status_code == 200
    web_headers["X-Lulia-CSRF"] = signed_in.headers["X-Lulia-CSRF"]
    for provider in ("drive", "classroom"):
        initiated = browser.post(f"{base}/{provider}/connect", headers=web_headers, json={})
        assert initiated.status_code == 200, initiated.text
        assert different_browser.get(initiated.json()["authorization_url"]).headers["location"].endswith(
            "google_result=failed")
        approval = browser.get(initiated.json()["authorization_url"])
        assert approval.status_code == 303, approval.text
        query = parse_qs(urlsplit(approval.headers["location"]).query)
        assert query["code_challenge_method"] == ["S256"]
        assert connections.CLASSROOM_WORK_WRITE not in query["scope"][0].split()
        callback = f"{base}/{provider}/callback"
        params = {"state": query["state"][0], "code": "fixture-code"}
        rejected = different_browser.get(callback, params=params)
        assert rejected.headers["location"].endswith("google_result=failed")
        consented = browser.get(callback, params=params)
        assert consented.headers["location"].endswith("google_result=connected")
        repeated = browser.get(callback, params=params)
        assert repeated.headers["location"].endswith("google_result=failed")

    assert browser.post("/api/v1/auth/logout", headers=web_headers).status_code == 204
    mine = with_http.get(base, headers=headers).json()["providers"]
    theirs = with_http.get(base, headers=_auth(other)).json()["providers"]
    assert all(item["connected"] and not item["daily_enabled"] for item in mine.values())
    assert all(not item["connected"] for item in theirs.values())

    async def repeat_token(data):
        payload = await token(data)
        del payload["refresh_token"]
        if data["code"] == "partial":
            payload["scope"] = connections.CLASSROOM_COURSES_READ
        return payload

    def repeat_classroom(code):
        initiated = with_http.post(f"{base}/classroom/connect", headers=headers, json={})
        approval = with_http.get(initiated.json()["authorization_url"])
        state = parse_qs(urlsplit(approval.headers["location"]).query)["state"][0]
        response = with_http.get(f"{base}/classroom/callback", params={"state": state, "code": code})
        return parse_qs(urlsplit(response.headers["location"]).query)["google_result"][0]

    monkeypatch.setattr(connections, "_token_request", repeat_token)
    before_repeat = connections._load_connection(teacher["teacher_id"], "classroom")
    assert set(before_repeat["granted_scopes"]) == set(connections.provider_config("classroom").scopes)
    assert repeat_classroom("repeat") == "connected"
    saved = connections._load_connection(teacher["teacher_id"], "classroom")
    assert saved["encrypted_tokens"] == before_repeat["encrypted_tokens"]
    assert saved["revision"] == before_repeat["revision"]
    # A refresh already in flight must still be able to commit Google's rotated refresh token.
    rotated = {**connections.decrypt_tokens(saved["encrypted_tokens"]), "refresh_token": "rotated-classroom-refresh"}
    assert connections._update_if_current(teacher["teacher_id"], "classroom", before_repeat,
                                          connections.encrypt_tokens(rotated), "connected")
    assert repeat_classroom("partial") == "missing_permissions"
    assert connections._load_connection(teacher["teacher_id"], "classroom")["revision"] == saved["revision"]
    with monkeypatch.context() as changed_account:
        changed_account.setattr(connections, "_verified_identity", lambda *_: ("different-subject", "other@example.test"))
        assert repeat_classroom("repeat") == "offline_access_missing"
    assert connections._load_connection(teacher["teacher_id"], "classroom")["revision"] == saved["revision"]
    unchanged_drive = connections._load_connection(teacher["teacher_id"], "drive")
    assert connections.decrypt_tokens(unchanged_drive["encrypted_tokens"])["refresh_token"] == "test-refresh-drive"

    updated = with_http.patch(f"{base}/drive", headers=headers,
                              json={"daily_enabled": True, "timezone": "America/New_York"})
    assert updated.status_code == 200 and updated.json()["daily_enabled"]

    source = _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
                     VALUES (gen_random_uuid(), %s, 'drive', %s, 'test-file', 'Guide','https://drive.google.com/')
                     RETURNING id""", teacher["teacher_id"], class_id)
    source_id = source[0][0]
    assert with_http.delete(f"{base}/sources/{source_id}", headers=_auth(other)).status_code == 404
    assert len(with_http.get(f"{base}/sources", headers=headers).json()["sources"]) == 1
    assert with_http.get(f"{base}/sources", headers=_auth(other)).json()["sources"] == []

    verify_drafts(monkeypatch, with_http, base, teacher, other, class_id)

    _sql("UPDATE google_integration_connections SET status='reconnect' WHERE teacher_id=%s AND provider='drive'",
         teacher["teacher_id"])
    monkeypatch.setenv("GOOGLE_DRIVE_INTEGRATION_ENABLED", "false")
    monkeypatch.setenv("GOOGLE_CLASSROOM_INTEGRATION_ENABLED", "false")
    paused = with_http.get(base, headers=headers).json()["providers"]
    assert paused["drive"]["status"] == "reconnect" and paused["drive"]["email"] == "teacher@example.test"
    assert paused["classroom"]["connected"]

    removed = with_http.delete(f"{base}/drive", headers=headers)
    assert removed.status_code == 200 and removed.json()["revoked"]
    status = with_http.get(base, headers=headers).json()["providers"]
    assert not status["drive"]["connected"] and status["classroom"]["connected"]
    assert with_http.get(f"{base}/sources", headers=headers).json()["sources"] == []


def verify_drafts(monkeypatch, client, base, teacher, other, class_id):
    import json

    from src.lms_agents.tools import assignment_pdf
    from src.lms_agents.tools import google_integration_sync as sync

    headers = _auth(teacher)
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(), %s, 'classroom', %s, 'course-1', 'Course','https://classroom.google.com/c/course-1')""",
         teacher["teacher_id"], class_id)
    _sql("""UPDATE google_integration_connections SET granted_scopes=granted_scopes || ARRAY[%s]
            WHERE provider='classroom' AND teacher_id=%s""", connections.CLASSROOM_WORK_WRITE, teacher["teacher_id"])

    records = []

    class FakeGoogle:
        def __init__(self, provider):
            self.provider = provider

        async def json(self, method, url, **kwargs):
            assert await self.check_current()
            records.append((self.provider, method, url, kwargs))
            if self.provider == "drive":
                assert kwargs["params"]["uploadType"] == "multipart"
                assert b"application/pdf" in kwargs["content"]
                assert b"private-student-copy" in kwargs["content"]
                assert b"teacher-key" not in kwargs["content"]
                return {"id": "private-file"}
            return {"id": "new-draft", "alternateLink": "https://classroom.google.com/c/course-1"}

    async def api_for(_teacher_id, provider, **kwargs):
        assert kwargs["require_write"] if provider == "classroom" else not kwargs.get("require_write")
        return FakeGoogle(provider)

    def render_student(html):
        assert "private-student-copy" in html and "teacher-key" not in html
        return b"%PDF-1.4 fixture private-student-copy"

    monkeypatch.setattr(sync, "api_for", api_for)
    monkeypatch.setattr(assignment_pdf, "html_to_pdf_bytes", render_student)
    for kind, paths in (
        ("link", {"activity_url": "https://lulia.test/activities/abc"}),
        ("pdf", {"student_html": "<p>private-student-copy</p>", "answer_key_html": "<p>teacher-key</p>"}),
    ):
        assignment = _sql("""INSERT INTO assignments
                             (class_id,teacher_id,title,output_template_id,output_format,status,file_paths)
                             VALUES (%s,%s,'Test material','worksheet','html','complete',%s)
                             RETURNING assignment_id""", class_id, teacher["teacher_id"], json.dumps(paths))[0][0]
        url = f"{base}/classroom/drafts/{assignment}"
        assert client.get(url, headers=_auth(other)).status_code == 404
        preview = client.get(url, headers=headers)
        assert preview.status_code == 200, preview.text
        assert preview.json()["attachments"][0]["type"] == kind
        assert preview.json()["course_ids"] == ["course-1"]
        body = {"course_id": "course-1", "title": "Review", "attachment": kind, "version": 1}
        assert client.post(url, headers=headers, json={**body, "version": 2}).status_code == 409
        posted = client.post(url, headers=headers, json=body)
        assert posted.status_code == 200, posted.text
        assert posted.json()["status"] == "created"
        assert records[-1][3]["json"]["state"] == "DRAFT"
        assert client.post(url, headers=headers, json=body).json()["status"] == "existing"
    assert [provider for provider, _, _, _ in records] == ["classroom", "drive", "classroom"]
