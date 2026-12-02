"""A teacher changes their state in Settings (Phase 141)."""
from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.tools import account_access, scan_ingest
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection

# A state code no standards are ever loaded for in a test database, and one this test loads itself.
EMPTY_STATE = "WY"
LOADED_STATE = "VT"


def _sql(sql: str, params: tuple = ()):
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


@pytest.fixture()
def client():
    account_access.clear()
    yield TestClient(app)
    account_access.clear()


@pytest.fixture()
def teacher():
    teacher_id, email = str(uuid4()), f"state-{uuid4().hex[:10]}@example.com"
    _sql(
        """INSERT INTO teachers (teacher_id, email, name, auth_provider, state_code, onboarding_complete)
           VALUES (%s::uuid, %s, 'Pat Teacher', 'email', 'OH', true)""",
        (teacher_id, email),
    )
    yield {"id": teacher_id, "headers": {"Authorization": f"Bearer {make_token(teacher_id, email)}"}}
    _sql("DELETE FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))


def test_a_teacher_changes_their_state_and_me_follows(client, teacher):
    res = client.put("/api/v1/auth/me/state", json={"state_code": "tx"}, headers=teacher["headers"])
    assert res.status_code == 200, res.text
    assert res.json()["state_code"] == "TX"
    assert client.get("/api/v1/auth/me", headers=teacher["headers"]).json()["state_code"] == "TX"


def test_a_code_that_is_not_a_state_is_refused_and_nothing_changes(client, teacher):
    for bad in ("ZZ", "1!", "O"):
        res = client.put("/api/v1/auth/me/state", json={"state_code": bad}, headers=teacher["headers"])
        assert res.status_code in (400, 422), (bad, res.text)
    assert _sql("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", (teacher["id"],))[0] == "OH"


def test_the_reply_says_whether_lulia_has_that_states_standards(client, teacher):
    framework = str(uuid4())
    had = _sql(
        "SELECT count(*) FROM standards_frameworks WHERE tier = 'state' AND state_code = %s AND is_active = true",
        (EMPTY_STATE,),
    )[0]
    if had:
        pytest.skip(f"{EMPTY_STATE} standards are loaded in this database")
    _sql(
        """INSERT INTO standards_frameworks (framework_id, name, tier, state_code, is_active, priority)
           VALUES (%s::uuid, 'Phase 141 test framework', 'state', %s, true, 2)""",
        (framework, LOADED_STATE),
    )
    try:
        loaded = client.put("/api/v1/auth/me/state", json={"state_code": LOADED_STATE}, headers=teacher["headers"])
        missing = client.put("/api/v1/auth/me/state", json={"state_code": EMPTY_STATE}, headers=teacher["headers"])
    finally:
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", (framework,))
    assert loaded.json() == {"state_code": LOADED_STATE, "standards_loaded": True}
    assert missing.json() == {"state_code": EMPTY_STATE, "standards_loaded": False}


def test_one_teacher_never_changes_anothers_state(client, teacher):
    other_id, other_email = str(uuid4()), f"state-{uuid4().hex[:10]}@example.com"
    _sql(
        """INSERT INTO teachers (teacher_id, email, name, auth_provider, state_code, onboarding_complete)
           VALUES (%s::uuid, %s, 'Other Teacher', 'email', 'OH', true)""",
        (other_id, other_email),
    )
    try:
        client.put("/api/v1/auth/me/state", json={"state_code": "CA"}, headers=teacher["headers"])
        assert _sql("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", (other_id,))[0] == "OH"
    finally:
        _sql("DELETE FROM teachers WHERE teacher_id = %s::uuid", (other_id,))


def test_a_failed_stack_keeps_the_raw_error_out_of_what_the_teacher_reads():
    assert "Try it again" in scan_ingest.STACK_FAILED
    assert "Traceback" not in scan_ingest.STACK_FAILED and "Error" not in scan_ingest.STACK_FAILED
