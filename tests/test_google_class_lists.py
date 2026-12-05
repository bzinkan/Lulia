"""Copying Classroom class lists into Lulia (Phase 73)."""
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from src.lms_agents.tools import google_connections as connections
from src.lms_agents.tools import google_integration_sync as sync

BASE = "/api/v1/integrations/google"
ENV = {
    "GOOGLE_CLASSROOM_INTEGRATION_ENABLED": "true",
    "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_ID": "classroom-client",
    "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_SECRET": "classroom-secret",
    "GOOGLE_OAUTH_CLIENT_ID": "identity-client",
    "GOOGLE_INTEGRATION_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "API_URL": "https://api.example.org",
}


def test_class_list_permission_is_asked_for_only_when_requested():
    config = connections.provider_config("classroom", ENV)
    plain = set(parse_qs(urlsplit(connections.authorization_url(config, "s", "n", "v", False)).query)["scope"][0].split())
    assert connections.CLASSROOM_ROSTERS_READ not in plain
    asked = set(parse_qs(urlsplit(connections.authorization_url(config, "s", "n", "v", False, True)).query)["scope"][0].split())
    assert asked == plain | {connections.CLASSROOM_ROSTERS_READ}
    drive = connections.provider_config("drive", {**ENV, "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID": "d"})
    assert connections.CLASSROOM_ROSTERS_READ not in connections.authorization_url(drive, "s", "n", "v", False, True)


def test_a_class_list_request_needs_google_to_grant_it():
    config = connections.provider_config("classroom", ENV)
    now = datetime(2026, 11, 25, tzinfo=timezone.utc)
    base = f"openid email {connections.CLASSROOM_COURSES_READ} {connections.CLASSROOM_SUBMISSIONS_READ}"
    payload = {"access_token": "a", "refresh_token": "r", "expires_in": 3600, "scope": base}
    with pytest.raises(connections.GoogleConnectionError) as refused:
        connections.token_from_response(config, payload, False, now, roster=True)
    assert refused.value.code == "missing_roster_permission"
    payload["scope"] = f"{base} {connections.CLASSROOM_ROSTERS_READ}"
    _, scopes = connections.token_from_response(config, payload, False, now, roster=True)
    assert connections.CLASSROOM_ROSTERS_READ in scopes
    _, plain = connections.token_from_response(config, payload, False, now)
    assert connections.CLASSROOM_ROSTERS_READ not in plain
    assert connections.public_status(True, {"status": "connected", "granted_scopes": scopes})["can_read_rosters"]
    assert not connections.public_status(True, {"status": "connected", "granted_scopes": plain})["can_read_rosters"]


def _teacher(monkeypatch, scopes=()):
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _register

    teacher = _register("class-lists")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'classroom','fixture','teacher@example.test','fixture',%s,gen_random_uuid())""",
         teacher["teacher_id"], list(scopes))
    return teacher


def test_asking_for_class_lists_keeps_draft_permission(monkeypatch):
    from tests.test_print_for_class import _sql

    teacher = _teacher(monkeypatch, [connections.CLASSROOM_COURSES_READ, connections.CLASSROOM_WORK_WRITE])
    monkeypatch.setattr(connections, "require_provider", lambda provider: connections.provider_config(provider, ENV))
    connections.prepare_authorization(teacher["teacher_id"], "classroom", "https://lulia.test", False, True)
    row = _sql("SELECT write_requested, roster_requested FROM google_integration_oauth_attempts WHERE teacher_id=%s",
               teacher["teacher_id"])[0]
    assert row == (True, True)
    with pytest.raises(connections.GoogleConnectionError):
        connections.prepare_authorization(teacher["teacher_id"], "drive", "https://lulia.test", False, True)


class FakeClassroom:
    rosters = {
        "math": [("Ana Diaz", "Diaz", "Ana"), ("Ben Cole", "Cole", "Ben"), ("Cara Ames", "Ames", "Cara")],
        "math4": [("Dev Bose", "Bose", "Dev"), ("ana  diaz", "Diaz", "Ana")],
        "homeroom": [("Eli Fox", "Fox", "Eli")],
    }

    def __init__(self):
        self.calls = []

    async def pages(self, url, key, params):
        assert key == "students" and "profile(name(" in params["fields"]
        course = url.split("/courses/")[1].split("/")[0]
        self.calls.append(course)
        return [{"profile": {"name": {"fullName": full, "familyName": family, "givenName": given}}}
                for full, family, given in self.rosters[course]]


def test_copy_adds_new_students_after_the_highest_number_and_never_moves_one(monkeypatch):
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class

    teacher = _teacher(monkeypatch)
    math, science = _new_class(teacher), _new_class(teacher)
    for course, class_id in (("math", math), ("math4", math), ("homeroom", math), ("homeroom", science)):
        _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
                VALUES (gen_random_uuid(), %s, 'classroom', %s, %s, %s, 'https://classroom.google.com/c/x')""",
             teacher["teacher_id"], class_id, course, course)
    # Already on the list: Ben (active, number 7) and Cara (retired but on her own number, 9).
    _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 7, 'Ben Cole', true)", math)
    _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 9, 'Cara Ames', false)", math)
    _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 3, NULL, true)", math)
    classroom = FakeClassroom()

    async def fake_api(teacher_id, provider, **kwargs):
        assert provider == "classroom" and kwargs.get("require_roster") is True
        return classroom

    monkeypatch.setattr(sync, "api_for", fake_api)
    from src.lms_agents.tools import google_connections as gc
    monkeypatch.setattr(gc, "provider_enabled", lambda provider: provider == "classroom")
    client = TestClient(app, headers=_auth(teacher))
    copied = client.post(f"{BASE}/classroom/class-lists", json={"class_id": math})
    assert copied.status_code == 200, copied.text
    (result,) = copied.json()["classes"]
    # Ana appears in two periods once; Ben is already there; Cara comes back on 9; Dev and Eli are new.
    assert (result["added"], result["returned"], result["already"], result["skipped"]) == (3, 1, 1, 0)
    assert sorted(classroom.calls) == ["homeroom", "math", "math4"]
    rows = {number: (name, active) for number, name, active in
            _sql("SELECT class_number, display_name, active FROM students WHERE class_id=%s", math)}
    assert rows[7] == ("Ben Cole", True) and rows[9] == ("Cara Ames", True) and rows[3] == (None, True)
    # New names follow the highest number in use, in family-name order.
    assert [rows[n][0] for n in (10, 11, 12)] == ["Dev Bose", "Ana Diaz", "Eli Fox"]

    # Copying again changes nothing, and copying every class reaches the homeroom class too.
    again = client.post(f"{BASE}/classroom/class-lists", json={})
    assert again.status_code == 200
    by_class = {item["class_id"]: item for item in again.json()["classes"]}
    assert by_class[math]["added"] == 0 and by_class[math]["already"] == 5
    assert by_class[science]["added"] == 1


def test_copy_needs_a_linked_course_and_stops_at_99(monkeypatch):
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class

    teacher = _teacher(monkeypatch)
    lonely, full = _new_class(teacher), _new_class(teacher)
    from src.lms_agents.tools import google_connections as gc
    monkeypatch.setattr(gc, "provider_enabled", lambda provider: provider == "classroom")
    client = TestClient(app, headers=_auth(teacher))
    missing = client.post(f"{BASE}/classroom/class-lists", json={"class_id": lonely})
    assert missing.status_code == 409 and missing.json()["detail"]["code"] == "no_linked_courses"

    _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
            VALUES (gen_random_uuid(), %s, 'classroom', %s, 'math', 'math', 'https://classroom.google.com/c/x')""",
         teacher["teacher_id"], full)
    for number in range(1, 98):
        _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, %s, NULL, true)", full, number)

    async def fake_api(*_args, **_kwargs):
        return FakeClassroom()

    monkeypatch.setattr(sync, "api_for", fake_api)
    result = client.post(f"{BASE}/classroom/class-lists", json={"class_id": full}).json()["classes"][0]
    assert (result["added"], result["skipped"]) == (2, 1)


def test_the_class_list_permission_is_checked_before_reading(monkeypatch):
    import asyncio

    teacher = _teacher(monkeypatch, [connections.CLASSROOM_COURSES_READ])
    monkeypatch.setattr(connections, "require_provider", lambda provider: connections.provider_config(provider, ENV))
    with pytest.raises(connections.GoogleConnectionError) as refused:
        asyncio.run(connections.get_access_token(teacher["teacher_id"], "classroom", require_roster=True))
    assert refused.value.code == "roster_required"


def test_the_class_list_page_reads_classroom_names_and_writes_nothing(monkeypatch):
    """Update from Google Classroom (Phase 163): the page gets the linked courses' names, A to Z by last name and
    each once, and sets them beside its own list; nothing is saved until the teacher saves."""
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class

    teacher = _teacher(monkeypatch)
    math, lonely = _new_class(teacher), _new_class(teacher)
    for course in ("math", "math4"):
        _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
                VALUES (gen_random_uuid(), %s, 'classroom', %s, %s, %s, 'https://classroom.google.com/c/x')""",
             teacher["teacher_id"], math, course, course)
    classroom = FakeClassroom()

    async def fake_api(teacher_id, provider, **kwargs):
        assert provider == "classroom" and kwargs.get("require_roster") is True
        return classroom

    monkeypatch.setattr(sync, "api_for", fake_api)
    from src.lms_agents.tools import google_connections as gc
    monkeypatch.setattr(gc, "provider_enabled", lambda provider: provider == "classroom")
    client = TestClient(app, headers=_auth(teacher))
    read = client.get(f"{BASE}/classroom/class-lists/{math}")
    assert read.status_code == 200, read.text
    assert [s["name"] for s in read.json()["students"]] == ["Cara Ames", "Dev Bose", "Ben Cole", "Ana Diaz"]
    assert read.json()["courses"] == 2
    assert _sql("SELECT count(*) FROM students WHERE class_id = %s", math) == [(0,)]
    missing = client.get(f"{BASE}/classroom/class-lists/{lonely}")
    assert missing.status_code == 409 and missing.json()["detail"]["code"] == "no_linked_courses"


def test_a_copy_brings_back_a_student_whose_number_went_to_another_child(monkeypatch):
    """A student retired below zero (Phase 163 renumbering, or a new child on their number) comes back from Classroom
    with their own record on a free number, never as a new student."""
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class

    teacher = _teacher(monkeypatch)
    room = _new_class(teacher)
    _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
            VALUES (gen_random_uuid(), %s, 'classroom', %s, 'homeroom', 'homeroom', 'https://classroom.google.com/c/x')""",
         teacher["teacher_id"], room)
    _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, -1, 'Eli Fox', false)", room)
    _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 1, 'Gia Hale', true)", room)
    (eli,) = _sql("SELECT student_id::text FROM students WHERE class_id = %s AND display_name = 'Eli Fox'", room)[0]

    async def fake_api(*_args, **_kwargs):
        return FakeClassroom()

    monkeypatch.setattr(sync, "api_for", fake_api)
    from src.lms_agents.tools import google_connections as gc
    monkeypatch.setattr(gc, "provider_enabled", lambda provider: provider == "classroom")
    result = TestClient(app, headers=_auth(teacher)).post(f"{BASE}/classroom/class-lists", json={"class_id": room})
    (summary,) = result.json()["classes"]
    assert (summary["added"], summary["returned"]) == (0, 1)
    assert _sql("SELECT student_id::text, class_number, active FROM students WHERE class_id = %s AND display_name = 'Eli Fox'",
                room) == [(eli, 2, True)]
