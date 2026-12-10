"""Linking every Classroom course to Lulia classes in one save (Phase 68)."""
from fastapi.testclient import TestClient

from src.lms_agents.tools import google_integration_sync as sync

BASE = "/api/v1/integrations/google"


class FakeClassroom:
    def __init__(self):
        self.courses = [
            {"id": "c6math", "name": "6th Math"},
            {"id": "c6math4", "name": "6th Math", "section": "Period 4"},
            {"id": "c5sci", "name": "5th Science"},
            {"id": "homeroom", "name": "Homeroom"},
        ]
        self.listings = 0

    async def pages(self, url, key, params):
        assert url == f"{sync.CLASSROOM}/courses" and key == "courses"
        assert params["teacherId"] == "me" and params["courseStates"] == "ACTIVE"
        self.listings += 1
        return self.courses


def _setup(monkeypatch):
    from src.lms_agents.main import app
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("course-links"), _register("course-links-other")
    classes = [_new_class(teacher) for _ in range(3)]
    foreign = _new_class(other)
    for owner in (teacher, other):
        _sql("""INSERT INTO google_integration_connections
                (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
                VALUES (%s,'classroom','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""",
             owner["teacher_id"])
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    classroom = FakeClassroom()

    async def fake_api(teacher_id, provider, **_kwargs):
        assert provider == "classroom" and teacher_id in (teacher["teacher_id"], other["teacher_id"])
        return classroom

    monkeypatch.setattr(sync, "api_for", fake_api)
    client = TestClient(app, headers=_auth(teacher))
    return client, classroom, classes, foreign, _auth(other)


def _links(client):
    rows = client.get(f"{BASE}/sources").json()["sources"]
    found = {}
    for row in rows:
        if row["provider"] == "classroom":
            found.setdefault(row["external_id"], set()).add(row["class_id"])
    return found, rows


def test_every_course_is_linked_in_one_save_and_a_course_can_serve_several_classes(monkeypatch):
    client, classroom, (math, science, extra), _foreign, _other = _setup(monkeypatch)
    saved = client.put(f"{BASE}/classroom/links", json={"links": [
        {"course_id": "c6math", "class_ids": [math]},
        {"course_id": "c6math4", "class_ids": [math]},
        {"course_id": "c5sci", "class_ids": [science, extra]},
        {"course_id": "homeroom", "class_ids": []},
    ]})
    assert saved.status_code == 200, saved.text
    assert classroom.listings == 1  # one Classroom call for the whole save
    links, rows = _links(client)
    assert links == {"c6math": {math}, "c6math4": {math}, "c5sci": {science, extra}}
    names = {row["external_id"]: row["name"] for row in rows}
    assert names["c6math4"] == "6th Math — Period 4" and names["c6math"] == "6th Math"
    assert {row["kind"] for row in saved.json()["sources"]} == {"course"}

    # A second save sets the listed courses exactly and leaves the others alone.
    again = client.put(f"{BASE}/classroom/links", json={"links": [
        {"course_id": "c5sci", "class_ids": [science]},
        {"course_id": "c6math", "class_ids": []},
    ]})
    assert again.status_code == 200, again.text
    links, _ = _links(client)
    assert links == {"c6math4": {math}, "c5sci": {science}}


def test_teacher_can_link_all_google_courses_to_all_their_periods(monkeypatch):
    from tests.test_print_for_class import _sql

    client, classroom, (first, *_), _, _ = _setup(monkeypatch)
    classes = _sql("""INSERT INTO classes (class_id, teacher_id, name, grade_level, subject, school_year)
                      SELECT gen_random_uuid(), c.teacher_id, 'Period ' || n, '9', 'Math', '2026-2027'
                      FROM classes c CROSS JOIN generate_series(1, 21) AS n
                      WHERE c.class_id=%s RETURNING class_id::text""", first)
    ids = [row[0] for row in classes]
    classroom.courses.extend({"id": f"course{n}", "name": f"Course {n}"} for n in range(100))
    links = [{"course_id": row["id"], "class_ids": ids if row["id"] == "homeroom" else [first]}
             for row in classroom.courses]
    saved = client.put(f"{BASE}/classroom/links", json={"links": links})
    assert saved.status_code == 200, saved.text
    assert _links(client)[0] == {link["course_id"]: set(link["class_ids"]) for link in links}


def test_linking_one_course_no_longer_replaces_another_course_in_the_class(monkeypatch):
    client, _classroom, (math, _science, _extra), _foreign, _other = _setup(monkeypatch)
    for course in ("c6math", "c6math4"):
        result = client.put(f"{BASE}/classroom/sources", json={"class_id": math, "external_id": course})
        assert result.status_code == 200, result.text
    links, _ = _links(client)
    assert links == {"c6math": {math}, "c6math4": {math}}


def test_links_refuse_other_teachers_classes_and_courses_the_teacher_does_not_teach(monkeypatch):
    client, classroom, (math, _science, _extra), foreign, other = _setup(monkeypatch)
    stolen = client.put(f"{BASE}/classroom/links", json={"links": [{"course_id": "c6math", "class_ids": [math, foreign]}]})
    assert stolen.status_code == 404 and stolen.json()["detail"]["code"] == "class_not_found"
    missing = client.put(f"{BASE}/classroom/links", json={"links": [{"course_id": "archived", "class_ids": [math]}]})
    assert missing.status_code == 404 and missing.json()["detail"]["code"] == "course_not_found"
    twice = client.put(f"{BASE}/classroom/links", json={"links": [
        {"course_id": "c6math", "class_ids": [math]}, {"course_id": "c6math", "class_ids": []},
    ]})
    assert twice.status_code == 400 and twice.json()["detail"]["code"] == "duplicate_course"
    assert client.put(f"{BASE}/classroom/links", json={"links": []}).status_code == 422
    assert _links(client)[0] == {}
    # The other teacher's save touches only their own links.
    mine = client.put(f"{BASE}/classroom/links", json={"links": [{"course_id": "c6math", "class_ids": [math]}]})
    assert mine.status_code == 200
    theirs = client.put(f"{BASE}/classroom/links", headers=other, json={"links": [{"course_id": "c6math", "class_ids": [foreign]}]})
    assert theirs.status_code == 200, theirs.text
    assert _links(client)[0] == {"c6math": {math}}
    assert classroom.listings >= 2


def test_links_need_a_classroom_connection(monkeypatch):
    from src.lms_agents.main import app
    from src.lms_agents.tools import google_connections
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("course-links-none")
    math = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    client = TestClient(app, headers=_auth(teacher))
    result = client.put(f"{BASE}/classroom/links", json={"links": [{"course_id": "c6math", "class_ids": [math]}]})
    assert result.status_code == 409 and result.json()["detail"]["code"] == "disconnected"
