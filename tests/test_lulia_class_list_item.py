"""Lulia's "no class list" item: gone as soon as a list is in, and one tap with Classroom (Phase 78)."""
import httpx

from src.lms_agents.tools import lulia_watchers as lw
from src.lms_agents.tools.db import get_connection
from tests.test_lulia_alongside import MONDAY
from tests.test_print_for_class import _sql
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register


def _items(tid):
    conn = get_connection()
    try:
        return lw.today_view(conn, tid, now=MONDAY)["items"]
    finally:
        conn.close()


def _no_list(tid):
    return [item for item in _items(tid) if item["kind"] == "no_list"]


def test_saving_a_class_list_clears_the_item_at_once():
    teacher = _register("no-list-quick")
    class_id = _new_class(teacher)
    _new_assignment(teacher["teacher_id"], class_id)
    _sql("UPDATE teachers SET lulia_checked_at = NULL WHERE teacher_id = %s::uuid", teacher["teacher_id"])
    assert len(_no_list(teacher["teacher_id"])) == 1
    # The list was just checked, so without the save telling it, it would wait five minutes.
    saved = httpx.put(f"{API}/api/v1/classes/{class_id}/students", headers=_auth(teacher), timeout=20,
                      json={"students": [{"class_number": 1, "display_name": "Ana"}]})
    assert saved.status_code == 200, saved.text
    assert _no_list(teacher["teacher_id"]) == []


def test_a_class_with_a_classroom_course_offers_the_copy(monkeypatch):
    from src.lms_agents.tools import google_connections

    teacher = _register("no-list-classroom")
    class_id = _new_class(teacher)
    _new_assignment(teacher["teacher_id"], class_id)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'classroom','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
            VALUES (gen_random_uuid(), %s, 'classroom', %s, 'c', '6th Science', 'https://classroom.google.com/c/x')""",
         teacher["teacher_id"], class_id)
    _sql("UPDATE teachers SET lulia_checked_at = NULL WHERE teacher_id = %s::uuid", teacher["teacher_id"])
    (item,) = _no_list(teacher["teacher_id"])
    assert item["action"] == {"type": "copy_class_list", "label": "Copy from Classroom", "class_id": class_id}
    assert "“6th Science” can fill it in" in item["body"]


def test_copying_from_classroom_tells_the_list_to_look_again(monkeypatch):
    import asyncio

    from src.lms_agents.tools import google_connections
    from src.lms_agents.tools import google_integration_sync as sync

    teacher = _register("no-list-copy")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'classroom','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
            VALUES (gen_random_uuid(), %s, 'classroom', %s, 'c', '6th Science', 'https://classroom.google.com/c/x')""",
         teacher["teacher_id"], class_id)
    _sql("UPDATE teachers SET lulia_checked_at = NOW() WHERE teacher_id = %s::uuid", teacher["teacher_id"])

    class Classroom:
        async def pages(self, url, key, params):
            return [{"profile": {"name": {"fullName": "Ana Diaz", "familyName": "Diaz", "givenName": "Ana"}}}]

    async def fake_api(*_args, **_kwargs):
        return Classroom()

    monkeypatch.setattr(sync, "api_for", fake_api)
    asyncio.run(sync.copy_class_lists(teacher["teacher_id"], [class_id]))
    checked = _sql("SELECT lulia_checked_at FROM teachers WHERE teacher_id = %s::uuid", teacher["teacher_id"])[0][0]
    assert checked is None
