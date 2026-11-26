"""Check pilot discovery and execution with real teacher session tokens and scoped overrides."""
from uuid import uuid4

from fastapi.testclient import TestClient

from src.lms_agents.config.feature_flags import browser_assistant_enabled
from src.lms_agents.main import app
from src.lms_agents.tools.google_integration_sync import transaction
from test_browser_task_routes import browser


def test_discovery_execution_and_revocation_use_the_same_teacher_grant(browser, monkeypatch):
    pinned_id = "amkphjjhladbnifgbibnckafibhohaln"
    store_id = "a" * 32
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "pilot")
    monkeypatch.setenv("LULIA_REPORT_SHARE_EXTENSION_IDS", ",".join([pinned_id, store_id]))
    monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "ixl,quill")
    client = TestClient(app)
    public = client.get("/api/v1/config").json()
    assert public["report_share_providers"] == ["ixl", "quill"]
    assert public["browser_assistant_enabled"] is False and public["report_share_extension_ids"] == []
    base = "/api/v1" + browser.base
    history = base + "/site-work/results"
    profile = "/api/v1/auth/me"
    task_id = str(uuid4())
    try:
        assert client.get(history + "?teacher_id=" + browser.teacher).status_code == 401
        with transaction() as cur:
            cur.execute("INSERT INTO teacher_feature_overrides(teacher_id,flag_key,enabled) "
                        "VALUES (%s,'browser_assistant',true)", (browser.teacher,))
        owner = client.get(profile, headers=browser.headers)
        assert owner.status_code == 200 and "no-store" in owner.headers["Cache-Control"]
        assert owner.json()["browser_assistant_enabled"] is True
        assert owner.json()["browser_assistant_extension_ids"] == [pinned_id, store_id]
        other = client.get(profile + "?teacher_id=" + browser.teacher, headers=browser.other).json()
        assert other["browser_assistant_enabled"] is False and other["browser_assistant_extension_ids"] == []
        assert client.get(history, headers=browser.headers).status_code == 200
        assert client.get(history, headers=browser.other).status_code == 404
        with monkeypatch.context() as prod:
            prod.setenv("ENVIRONMENT", "production")
            prod.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "1")
            assert browser_assistant_enabled() is False
            assert browser_assistant_enabled(browser.teacher) is True
        with transaction() as cur:
            cur.execute("UPDATE teacher_feature_overrides SET enabled=false WHERE flag_key='browser_assistant' "
                        "AND teacher_id=%s", (browser.teacher,))
        assert client.get(profile, headers=browser.headers).json()["browser_assistant_enabled"] is False
        assert client.get(history, headers=browser.headers).status_code == 404
        denied = client.post(base + "/plan", headers={**browser.headers, "X-Lulia-Browser-Task": task_id},
                             json={"message": "Review this teaching site."})
        assert denied.status_code == 404
        with transaction() as cur:
            cur.execute("SELECT 1 FROM browser_pilot_tasks WHERE task_id=%s", (task_id,))
            assert cur.fetchone() is None
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM teacher_feature_overrides WHERE flag_key='browser_assistant' AND teacher_id=%s",
                        (browser.teacher,))
