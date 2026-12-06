"""Several materials to Google Classroom at once: what each can send and what is there already (Phase 125)."""
import uuid

import pytest

from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.tools import google_integration_sync as sync

URL = "/api/v1/integrations/google/classroom/drafts"


def _connect(teacher, *providers, subject="subject"):
    from tests.test_print_for_class import _sql

    for provider in providers:
        _sql("""INSERT INTO google_integration_connections
                (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
                VALUES (%s,%s,%s,'teacher@example.test','fixture','{}',gen_random_uuid())""",
             teacher["teacher_id"], provider, subject)


def _link(teacher, class_id, course, name):
    from tests.test_print_for_class import _sql

    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,%s,%s)""",
         teacher["teacher_id"], class_id, course, name, f"https://classroom.google.com/c/{course}")


def _sheet(teacher, class_id, title, *, files=None, order=None, content=None, status="complete"):
    from tests.test_print_for_class import _sql

    return _sql("""INSERT INTO assignments
                   (class_id,teacher_id,title,output_template_id,output_format,status,file_paths,work_order,content_json)
                   VALUES (%s,%s,%s,'worksheet','html',%s,%s,%s,%s) RETURNING assignment_id::text""",
                class_id, teacher["teacher_id"], title, status, Json(files or {}), Json(order or {}), Json(content or {}))[0][0]


def _setup(monkeypatch, *providers):
    from src.lms_agents.main import app
    from src.lms_agents.tools import google_connections
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("classroom-batch")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider in ("classroom", "drive"))
    _connect(teacher, *(providers or ("classroom", "drive")))
    _link(teacher, class_id, "course-1", "5th Math")
    return teacher, class_id, TestClient(app, headers=_auth(teacher))


def test_same_material_can_be_drafted_and_published_in_a_reuse_destination(monkeypatch):
    from src.lms_agents.tools import classroom_publication
    from tests.test_scan_batches import _new_class

    teacher, primary, client = _setup(monkeypatch)
    tid = teacher["teacher_id"]
    second, unrelated = _new_class(teacher), _new_class(teacher)
    _link(teacher, second, "course-2", "Period 2")
    _link(teacher, unrelated, "course-3", "Period 3")
    aid = _sheet(teacher, primary, "Algebra", files={"activity_url": "https://lulia.test/activities/abc"})
    response = client.post(f"/api/v1/assignments/{aid}/use-in-class", json={"class_id": second})
    assert response.status_code == 200, response.text
    route = f"{URL}/{aid}"
    assert client.get(route).json()["course_ids"] == ["course-1"]
    assert client.get(route, params={"class_id": second}).json()["course_ids"] == ["course-2"]
    assert client.get(route, params={"class_id": unrelated}).status_code == 409
    batch = client.get(URL, params={"assignment_id": aid, "class_id": second})
    assert [c["id"] for c in batch.json()["courses"]] == ["course-2"]
    posted = []

    class Google:
        async def json(self, method, url, **kwargs):
            assert await self.check_current()
            posted.append((method, url))
            return {"id": "newdraft", "alternateLink": "https://classroom.google.com/c/course-2"}

    async def api_for(*args, **kwargs):
        return Google()

    monkeypatch.setattr(sync, "api_for", api_for)
    data = {"course_id": "course-2", "title": "Algebra", "attachment": "link", "version": 1}
    assert client.post(route, json={**data, "course_id": "course-3"}).status_code == 409
    for expected in ("created", "existing"):
        result = client.post(route, json=data)
        assert result.status_code == 200, result.text
        assert result.json()["status"] == expected
    assert posted == [("POST", f"{sync.CLASSROOM}/courses/course-2/courseWork")]
    assert classroom_publication._context(tid, aid, "course-2", second, 1)["google_draft_id"] == "newdraft"
    _link(teacher, unrelated, "course-2", "Shared Google course")
    for cid in (primary, unrelated):
        with pytest.raises(sync.SyncError) as exc:
            classroom_publication._context(tid, aid, "course-2", cid, 1)
        assert exc.value.code == "draft_not_found"


def _read(client, *ids):
    return client.get(URL, params=[("assignment_id", item) for item in ids])


def _slides(teacher, class_id, title):
    return _sheet(teacher, class_id, title, files={"student_html": "<p>copy</p>"}, order={"delivery": "student_slides"},
                  content={"questions": [{"number": 1, "question_text": "1 + 1"}]})


def test_one_read_says_what_each_can_send_and_sends_nothing(monkeypatch):
    teacher, class_id, client = _setup(monkeypatch)

    async def no_google(*_args, **_kwargs):
        raise AssertionError("reading the choices must not reach Google")

    monkeypatch.setattr(sync, "api_for", no_google)
    slides = _slides(teacher, class_id, "Subtracting decimals")
    printed = _sheet(teacher, class_id, "Worksheet", files={"student_html": "<p>copy</p>", "answer_key_html": "<p>key</p>"})
    empty = _sheet(teacher, class_id, "Nothing to send")
    response = _read(client, slides, printed, empty)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["class_id"] == class_id and data["drive_ready"] is True
    assert [course["id"] for course in data["courses"]] == ["course-1"]
    by_id = {row["assignment_id"]: row for row in data["materials"]}
    assert [row["assignment_id"] for row in data["materials"]] == [slides, printed, empty]   # the order asked for
    assert [a["type"] for a in by_id[slides]["attachments"]] == ["slides", "pdf"]
    assert [a["type"] for a in by_id[printed]["attachments"]] == ["pdf"]
    assert by_id[empty]["attachments"] == [] and by_id[empty]["problem"] is None
    assert all(row["version"] == 1 and row["drafts"] == [] for row in data["materials"])
    # The same answer the one-at-a-time window gives.
    single = client.get(f"{URL}/{slides}").json()
    assert single["attachments"] == by_id[slides]["attachments"] and single["course_ids"] == ["course-1"]


def test_what_is_already_in_classroom_counts_only_for_this_version_and_account(monkeypatch):
    from tests.test_print_for_class import _sql

    teacher, class_id, client = _setup(monkeypatch)
    sheet = _slides(teacher, class_id, "Temperatures")
    receipt = """INSERT INTO google_classroom_draft_receipts
                 (teacher_id,google_subject,course_id,assignment_id,version,status,google_draft_id,url)
                 VALUES (%s,%s,%s,%s,%s,%s,'work-1','https://classroom.google.com/c/x/a/y')"""
    _sql(receipt, teacher["teacher_id"], "subject", "course-1", sheet, 1, "created")
    _sql(receipt, teacher["teacher_id"], "subject", "course-2", sheet, 1, "uncertain")
    _sql(receipt, teacher["teacher_id"], "another-account", "course-3", sheet, 1, "created")
    drafts = _read(client, sheet).json()["materials"][0]["drafts"]
    assert {(d["course_id"], d["status"]) for d in drafts} == {("course-1", "created"), ("course-2", "uncertain")}
    _sql("UPDATE assignments SET version = 2 WHERE assignment_id = %s", sheet)
    assert _read(client, sheet).json()["materials"][0]["drafts"] == []


def test_one_that_cannot_be_sent_does_not_stop_the_others(monkeypatch):
    from tests.test_scan_batches import _new_class, _register

    teacher, class_id, client = _setup(monkeypatch)
    ready = _slides(teacher, class_id, "Ready")
    making = _sheet(teacher, class_id, "Still being made", status="generating")
    other = _register("classroom-batch-other")
    theirs = _sheet(other, _new_class(other), "Not yours", files={"student_html": "<p>secret</p>"})
    rows = {row["assignment_id"]: row for row in _read(client, ready, making, theirs, str(uuid.uuid4())).json()["materials"]}
    assert rows[ready]["problem"] is None and rows[ready]["attachments"]
    assert "ready" in rows[making]["problem"]
    assert rows[theirs] == {"assignment_id": theirs, "attachments": [], "drafts": [], "problem": "Material not found."}
    assert len(rows) == 4


def test_a_course_is_offered_only_when_every_one_of_them_may_go_there(monkeypatch):
    from tests.test_scan_batches import _new_class

    teacher, class_id, client = _setup(monkeypatch)
    second = _new_class(teacher)
    _link(teacher, class_id, "course-2", "Homeroom")
    _link(teacher, second, "course-2", "Homeroom")
    fifth, sixth = _slides(teacher, class_id, "Fifth"), _slides(teacher, second, "Sixth")
    both = _read(client, fifth, sixth).json()
    assert [course["id"] for course in both["courses"]] == ["course-2"] and both["class_id"] is None
    assert {course["id"] for course in _read(client, fifth).json()["courses"]} == {"course-1", "course-2"}


def test_without_drive_nothing_that_needs_drive_is_offered(monkeypatch):
    teacher, class_id, client = _setup(monkeypatch, "classroom")
    slides = _slides(teacher, class_id, "Slides")
    online = _sheet(teacher, class_id, "Online", files={"activity_url": "https://lulia.test/activities/abc"})
    data = _read(client, slides, online).json()
    assert data["drive_ready"] is False
    assert [[a["type"] for a in row["attachments"]] for row in data["materials"]] == [[], ["link"]]
    # Drive under another Google account cannot attach to this Classroom either.
    _connect(teacher, "drive", subject="someone-else")
    assert _read(client, slides).json()["drive_ready"] is False


def test_the_read_needs_a_connection_and_a_list(monkeypatch):
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql

    teacher, class_id, client = _setup(monkeypatch)
    sheet = _slides(teacher, class_id, "Slides")
    assert client.get(URL).status_code == 422
    assert _read(client, *[str(uuid.uuid4()) for _ in range(61)]).status_code == 422
    _sql("UPDATE google_integration_connections SET status='reconnect' WHERE teacher_id=%s AND provider='classroom'",
         teacher["teacher_id"])
    refused = _read(client, sheet)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "reconnect"
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: False)
    assert _read(client, sheet).status_code == 404
