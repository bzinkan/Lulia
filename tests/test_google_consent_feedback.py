"""Repeat consent, partial grants and teacher-visible callback results."""
import asyncio
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from src.lms_agents.routers import google_connections as routes
from src.lms_agents.tools import google_connections as google


@pytest.fixture
def classroom(monkeypatch):
    monkeypatch.setenv("GOOGLE_INTEGRATION_ENCRYPTION_KEY", Fernet.generate_key().decode())
    config = google.ProviderConfig("classroom", "classroom-client", "fixture", "https://example.test/callback")
    monkeypatch.setattr(google, "require_provider", lambda _: config)
    monkeypatch.setattr(google, "_verified_identity", lambda *_: ("verified-subject", "teacher@example.test"))
    return config


def finish(monkeypatch, classroom, *, row, scopes, write=False, **updates):
    txn = MagicMock()
    cur = txn.__enter__.return_value
    cur.fetchone.side_effect = [{"account_status": "active"}, {"exists": True}, row]
    monkeypatch.setattr(google, "_transaction", lambda: txn)
    payload = {"access_token": "new-access", "expires_in": 3600, "scope": " ".join(scopes),
               "id_token": "fixture-id", **updates}
    monkeypatch.setattr(google, "_token_request", AsyncMock(return_value=payload))
    attempt = {"teacher_id": "00000000-0000-0000-0000-000000000001", "provider": classroom.provider, "nonce": "nonce",
               "state_digest": "state", "encrypted_verifier": google._fernet().encrypt(b"verifier").decode(),
               "write_requested": write}
    asyncio.run(google.finish_authorization(attempt, "fixture"))
    return [sql for (sql, _), _ in cur.execute.call_args_list]


def stored(classroom, **updates):
    return {"provider": classroom.provider, "google_subject": "verified-subject", "status": "connected",
            "granted_scopes": list(classroom.scopes),
            "encrypted_tokens": google.encrypt_tokens({"refresh_token": "saved-classroom-refresh"}), **updates}


def test_repeat_consent_keeps_refresh_token_for_same_classroom_grant(monkeypatch, classroom):
    queries = finish(monkeypatch, classroom, row=stored(classroom), scopes=classroom.scopes)
    assert not any("INSERT INTO google_integration_connections" in query for query in queries)
    assert any("DELETE FROM google_integration_oauth_attempts" in query for query in queries)


@pytest.mark.parametrize("case", ["new", "other_account", "expired", "write_upgrade", "read_only", "missing_token"])
def test_repeat_consent_needs_its_own_matching_offline_grant(monkeypatch, classroom, case):
    row = stored(classroom)
    scopes = list(classroom.scopes)
    if case == "new":
        row = None
    elif case == "other_account":
        row["google_subject"] = "different-account"
    elif case == "expired":
        row["status"] = "reconnect"
    elif case == "write_upgrade":
        scopes.append(google.CLASSROOM_WORK_WRITE)
    elif case == "read_only":
        row["granted_scopes"].append(google.CLASSROOM_WORK_WRITE)
    elif case == "missing_token":
        row["encrypted_tokens"] = google.encrypt_tokens({})
    with pytest.raises(google.GoogleConnectionError) as error:
        finish(monkeypatch, classroom, row=row, scopes=scopes, write=case == "write_upgrade")
    assert error.value.code == "offline_access_missing"


def test_existing_token_cannot_supply_missing_classroom_permission(monkeypatch, classroom):
    with pytest.raises(google.GoogleConnectionError) as error:
        finish(monkeypatch, classroom, row=stored(classroom), scopes=[google.CLASSROOM_COURSES_READ])
    assert error.value.code == "missing_permissions"


def test_only_draft_permission_missing(monkeypatch, classroom):
    with pytest.raises(google.GoogleConnectionError) as error:
        finish(monkeypatch, classroom, row=stored(classroom), scopes=classroom.scopes, write=True)
    assert error.value.code == "missing_draft_permission"


TEACHER_SUBMISSIONS_READ = "https://www.googleapis.com/auth/classroom.student-submissions.students.readonly"


def test_google_teacher_read_alias_is_accepted_on_consent(monkeypatch, classroom):
    queries = finish(monkeypatch, classroom, row=None,
                     scopes=[google.CLASSROOM_COURSES_READ, TEACHER_SUBMISSIONS_READ], refresh_token="new")
    assert any("INSERT INTO google_integration_connections" in query for query in queries)


@pytest.mark.parametrize(("scopes", "write", "result"), [
    ([TEACHER_SUBMISSIONS_READ], False, "missing_permissions"),
    ([google.CLASSROOM_COURSES_READ, "https://www.googleapis.com/auth/classroom.student-submissions.me.readonly"],
     False, "missing_permissions"),
    ([google.CLASSROOM_COURSES_READ, TEACHER_SUBMISSIONS_READ], True, "missing_draft_permission"),
])
def test_teacher_read_alias_authorizes_only_teacher_read(monkeypatch, classroom, scopes, write, result):
    with pytest.raises(google.GoogleConnectionError) as error:
        finish(monkeypatch, classroom, row=stored(classroom), scopes=scopes, write=write, refresh_token="fixture")
    assert error.value.code == result


def test_refresh_accepts_google_teacher_read_alias_for_existing_connections(monkeypatch, classroom):
    row = stored(classroom, revision="current", encrypted_tokens=google.encrypt_tokens({
        "refresh_token": "original", "expires_at": "2024-01-01T00:00:00+00:00",
    }))
    monkeypatch.setattr(google, "_load_connection", lambda *_: row)
    update = MagicMock(return_value=True)
    monkeypatch.setattr(google, "_update_if_current", update)
    monkeypatch.setattr(google, "_token_request", AsyncMock(return_value={
        "access_token": "fresh", "expires_in": 3600,
        "scope": " ".join((google.CLASSROOM_COURSES_READ, TEACHER_SUBMISSIONS_READ)),
    }))
    assert asyncio.run(google.get_access_token("teacher", "classroom")) == "fresh"
    assert update.call_args.args[-1] == "connected"


@pytest.mark.parametrize(("error", "code", "failure", "outcome"), [
    ("access_denied", "", None, "denied"),
    ("server_error", "", None, "failed"),
    ("", "", None, "failed"),
    ("admin_policy_enforced", "", None, "blocked"),
    ("", "code", "missing_permissions", "missing_permissions"),
    ("", "code", "missing_draft_permission", "missing_draft_permission"),
    ("", "code", "offline_access_missing", "offline_access_missing"),
    ("", "code", "account_mismatch", "account_mismatch"),
    ("", "code", "unavailable", "failed"),
])
def test_callback_explains_only_known_results(monkeypatch, error, code, failure, outcome):
    app = FastAPI()
    app.include_router(routes.router)
    origin = "https://example.test"
    monkeypatch.setattr(routes, "signin_origins", lambda: [origin])
    monkeypatch.setattr(google, "consume_authorization", lambda *_: {"origin": origin})
    monkeypatch.setattr(google, "clear_authorization", lambda *_: None)
    finish_call = AsyncMock(side_effect=google.GoogleConnectionError(failure, "sensitive detail") if failure else None)
    monkeypatch.setattr(google, "finish_authorization", finish_call)
    with TestClient(app, follow_redirects=False) as client:
        result = client.get("/integrations/google/classroom/callback",
                            params={"error": error, "state": "sensitive-state", "code": code})
    assert result.status_code == 303
    assert parse_qs(urlsplit(result.headers["location"]).query) == {
        "google_integration": ["classroom"], "google_result": [outcome],
    }
    assert finish_call.await_count == int(bool(code) and not error)
