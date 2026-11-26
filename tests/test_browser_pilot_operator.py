import hashlib
import json
from unittest.mock import Mock
from uuid import uuid4

import pytest

from scripts.browser_pilot_account import EXTENSION_ID, PilotError, manage_account, result_receipt
from src.lms_agents.tools.google_integration_sync import transaction


def test_enrollment_round_trip_and_account_scope(monkeypatch):
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "pilot")
    monkeypatch.setenv("LULIA_REPORT_SHARE_EXTENSION_IDS", EXTENSION_ID)
    teachers = [str(uuid4()) for _ in range(2)]
    def digest(teacher):
        return hashlib.sha256((teacher + "@pilot.example").encode()).hexdigest()
    with transaction() as cur:
        for teacher in teachers:
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Pilot fixture')",
                        (teacher, teacher + "@pilot.example"))
    try:
        assert not manage_account("status", digest(teachers[0]))["effective"]
        with monkeypatch.context() as mismatch:
            mismatch.setenv("LULIA_REPORT_SHARE_EXTENSION_IDS", "")
            with pytest.raises(PilotError, match="pinned"):
                manage_account("enable", digest(teachers[0]))
        assert not manage_account("status", digest(teachers[0]))["enrolled"]
        for _ in range(2):
            assert manage_account("enable", digest(teachers[0])) == {
                "pilot_mode": True, "matched_accounts": 1, "account_status": "active", "enrolled": True,
                "effective": True, "pinned_id_matches": True, "public_discovery_off": True, "other_enrolled_accounts": 0}
        with pytest.raises(PilotError, match="Another account"):
            manage_account("enable", digest(teachers[1]))
        assert not manage_account("status", digest(teachers[1]))["effective"]
        assert not manage_account("disable", digest(teachers[0]))["effective"]
        with transaction() as cur:
            cur.execute("SELECT count(*) AS n FROM admin_audit_log WHERE target_id=%s", (teachers[0],))
            assert cur.fetchone()["n"] == 2
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM teacher_feature_overrides WHERE teacher_id=ANY(%s::uuid[])", (teachers,))
            cur.execute("DELETE FROM admin_audit_log WHERE target_id=ANY(%s)", (teachers,))
            cur.execute("DELETE FROM teachers WHERE teacher_id=ANY(%s::uuid[])", (teachers,))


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
