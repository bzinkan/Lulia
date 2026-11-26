import hashlib
import json
from unittest.mock import Mock
from uuid import uuid4

import pytest

from scripts.browser_pilot_account import EXTENSION_ID, PilotError, manage_account, result_receipt
from src.lms_agents.tools.google_integration_sync import transaction


def account_digest(teacher):
    return hashlib.sha256((teacher + "@pilot.example").encode()).hexdigest()


@pytest.fixture
def pilot_teachers():
    teachers = [str(uuid4()) for _ in range(3)]
    with transaction() as cur:
        for teacher in teachers:
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Pilot fixture')",
                        (teacher, teacher + "@pilot.example"))
    try:
        yield teachers
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM teacher_feature_overrides WHERE teacher_id=ANY(%s::uuid[])", (teachers,))
            cur.execute("DELETE FROM admin_audit_log WHERE target_id=ANY(%s)", (teachers,))
            cur.execute("DELETE FROM teachers WHERE teacher_id=ANY(%s::uuid[])", (teachers,))


@pytest.mark.parametrize("store_id", [None, "a" * 32])
def test_enrollment_round_trip_and_account_scope(monkeypatch, tmp_path, store_id, pilot_teachers):
    release_ids = [EXTENSION_ID, store_id] if store_id else [EXTENSION_ID]
    rollout = tmp_path / "report_share.json"
    rollout.write_text(json.dumps({"LULIA_REPORT_SHARE_EXTENSION_IDS": ",".join(release_ids)}))
    monkeypatch.setattr("scripts.browser_pilot_account.REPORT_SHARE_CONFIG", rollout)
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "pilot")
    monkeypatch.setenv("LULIA_REPORT_SHARE_EXTENSION_IDS", ",".join(release_ids))
    teacher, other, _ = map(account_digest, pilot_teachers)
    assert not manage_account("status", teacher)["effective"]
    for unexpected in ("", ",".join([*release_ids, "b" * 32])):
        with monkeypatch.context() as mismatch:
            mismatch.setenv("LULIA_REPORT_SHARE_EXTENSION_IDS", unexpected)
            with pytest.raises(PilotError, match="pinned"):
                manage_account("enable", teacher)
    assert not manage_account("status", teacher)["enrolled"]
    for _ in range(2):
        assert manage_account("enable", teacher) == {
            "pilot_mode": True, "matched_accounts": 1, "account_status": "active", "enrolled": True,
            "effective": True, "pinned_id_matches": True, "public_discovery_off": True, "other_enrolled_accounts": 0}
    with pytest.raises(PilotError, match="Another account"):
        manage_account("enable", other)
    assert not manage_account("status", other)["effective"]
    assert not manage_account("disable", teacher)["effective"]
    with transaction() as cur:
        cur.execute("SELECT count(*) AS n FROM admin_audit_log WHERE target_id=%s", (pilot_teachers[0],))
        assert cur.fetchone()["n"] == 2


def test_pair_requires_exact_active_enrolled_peer_and_excludes_every_third_account(pilot_teachers, monkeypatch):
    from scripts.browser_pilot_account import REPORT_SHARE_CONFIG

    release_ids = json.loads(REPORT_SHARE_CONFIG.read_text())["LULIA_REPORT_SHARE_EXTENSION_IDS"]
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "pilot")
    monkeypatch.setenv("LULIA_REPORT_SHARE_EXTENSION_IDS", release_ids)
    teacher, reviewer, other = map(account_digest, pilot_teachers)
    with pytest.raises(PilotError, match="enable"):
        manage_account("disable", teacher, reviewer)
    with pytest.raises(PilotError, match="enrolled"):
        manage_account("enable", reviewer, teacher)
    assert manage_account("enable", teacher)["enrolled"]
    with pytest.raises(PilotError, match="enrolled"):
        manage_account("enable", reviewer, other)
    with pytest.raises(PilotError, match="different"):
        manage_account("enable", teacher, teacher)
    with transaction() as cur:
        cur.execute("UPDATE teachers SET account_status='suspended' WHERE teacher_id=%s", (pilot_teachers[0],))
    with pytest.raises(PilotError, match="active"):
        manage_account("enable", reviewer, teacher)
    with transaction() as cur:
        cur.execute("UPDATE teachers SET account_status='active' WHERE teacher_id=%s", (pilot_teachers[0],))
    with transaction() as cur:
        cur.execute("UPDATE teachers SET account_status='suspended' WHERE teacher_id=%s", (pilot_teachers[1],))
    with pytest.raises(PilotError, match="active"):
        manage_account("enable", reviewer, teacher)
    with transaction() as cur:
        cur.execute("UPDATE teachers SET account_status='active' WHERE teacher_id=%s", (pilot_teachers[1],))
    for _ in range(2):
        assert manage_account("enable", reviewer, teacher)["other_enrolled_accounts"] == 1
    with pytest.raises(PilotError, match="enrolled"):
        manage_account("enable", other, teacher)
    assert not manage_account("status", other)["enrolled"]
    assert manage_account("status", teacher)["effective"]
    assert not manage_account("disable", teacher)["enrolled"]
    assert manage_account("enable", teacher, reviewer)["effective"]
    assert not manage_account("disable", reviewer)["enrolled"]
    assert manage_account("status", teacher)["other_enrolled_accounts"] == 0


def test_log_receipt_waits_for_delivery_without_repeating_the_operation():
    client = Mock()
    receipt = {"matched_accounts": 1, "effective": True, "enrolled": True, "pinned_id_matches": True,
               "public_discovery_off": True, "other_enrolled_accounts": 0}
    client.get_log_events.side_effect = [{"events": []}, {"events": [{"message": "Browser pilot: " + json.dumps(receipt)}]}]
    sleep = Mock()
    result_receipt(client, "group", "stream", sleep=sleep)
    sleep.assert_called_once()
    client.get_log_events.side_effect = None
    client.get_log_events.return_value = {"events": []}
    with pytest.raises(PilotError, match="No receipt"):
        result_receipt(client, "group", "stream", sleep=sleep)
