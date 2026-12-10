"""Use a finished artifact from Create or its detail page with a zero balance."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.tools import auth
from tests.test_account_state import _sql


@pytest.fixture(params=["k8", "high_school"])
def periods(request, monkeypatch):
    owner, other, course, first, second, third, foreign, aid, thread = (str(uuid4()) for _ in range(9))
    for tid in (owner, other):
        _sql("INSERT INTO teachers(teacher_id, email, name, workspace_environment, credit_balance, credits_purchased) "
             "VALUES (%s, %s, 'Teacher', %s, 0, 0)", (tid, f"{tid}@example.test", request.param))
    try:
        if request.param == "high_school":
            _sql("INSERT INTO teacher_courses(course_id, teacher_id, name, subject) VALUES (%s,%s,'Algebra','Math')",
                 (course, owner))
        for i, cid in enumerate((first, second, third, foreign)):
            tid = other if cid == foreign else owner
            link = course if request.param == "high_school" and tid == owner else None
            _sql("INSERT INTO classes(class_id,teacher_id,course_id,name,grade_level,subject,school_year) "
                 "VALUES (%s,%s,%s,%s,'9','Math','2026-2027')", (cid, tid, link, f"Period {i + 1}"))
        _sql("INSERT INTO assignments(assignment_id,teacher_id,class_id,title,status,assigned_date,output_template_id,"
             "output_format,questions,answer_key) VALUES (%s,%s,%s,'Graphing','complete','2026-12-01','worksheet',"
             "'html','[]','[]')", (aid, owner, first))
        _sql("INSERT INTO create_threads(thread_id,teacher_id,class_id,artifact_ids) VALUES (%s,%s,%s,%s::uuid[])",
             (thread, owner, first, [aid]))
        monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: owner)
        yield TestClient(app), owner, other, first, second, third, foreign, aid, thread
    finally:
        _sql("DELETE FROM sheet_codes WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM assignment_events WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM create_threads WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM assignments WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM classes WHERE teacher_id IN (%s,%s)", (owner, other))
        _sql("DELETE FROM teacher_courses WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (owner, other))


def test_saved_sheet_and_create_share_one_artifact_across_periods(periods):
    client, owner, _, first, second, third, _, aid, thread = periods
    detail = f"/api/v1/assignments/{aid}"
    body = {"class_id": second, "assigned_date": "2026-12-03"}
    for _ in range(2):
        saved = client.post(f"{detail}/use-in-class", json=body)
        assert saved.status_code == 200, saved.text
        assert saved.json()["assignment_id"] == aid and saved.json()["assigned_date"] == body["assigned_date"]
    sent = client.post(f"/api/v1/create/threads/{thread}/send", json={"assignment_id": aid, "class_id": third})
    assert sent.status_code == 200, sent.text
    assert set(sent.json()["artifact"]["used_class_ids"]) == {first, second, third}
    assert set(client.get(detail).json()["used_class_ids"]) == {first, second, third}
    assert _sql("SELECT count(*) FROM assignment_reuses WHERE assignment_id=%s", (aid,)) == (2,)
    assert _sql("SELECT count(*) FROM assignment_events WHERE assignment_id=%s AND kind='send'", (aid,)) == (2,)
    assert _sql("SELECT count(*) FROM assignments WHERE teacher_id=%s", (owner,)) == (1,)
    assert _sql("SELECT count(*) FROM credit_transactions_v2 WHERE teacher_id=%s", (owner,)) == (0,)
    assert _sql("SELECT credit_balance,credits_purchased FROM teachers WHERE teacher_id=%s", (owner,)) == (0, 0)
    # A legacy print without a destination belongs with its source, even when the sheet is reused.
    _sql("INSERT INTO sheet_codes(code, teacher_id, assignment_id, version, created_at) "
         "VALUES (%s,%s,%s,1,'2026-12-01')", (uuid4().hex[:10].upper(), owner, aid))
    for cid, day in ((first, "2026-12-01"), (second, "2026-12-03"), (third, None)):
        assert [i["assignment_id"] for i in client.get("/api/v1/assignments/mine", params={"class_id": cid}).json()["items"]] == [aid]
        assert [i["id"] for i in client.get("/api/v1/library/work", params={"class_id": cid}).json()["items"]] == [aid]
        folders = f"/api/v1/class-folders/{cid}"
        material, = client.get(f"{folders}/materials").json()["items"]
        assert (material["assignment_id"], material["assigned_date"], material["filed_class"]) == (aid, day, cid)
        for endpoint, field in (("lessons", "materials"), ("printable", "sheets")):
            card, = client.get(f"{folders}/{endpoint}").json()["lessons"]
            item, = card[field]
            assert (item["assignment_id"], item["class_id"], card["day"]) == (aid, cid, day)
            assert item["printed_at"] == ("2026-12-01" if cid == first else None)


def test_reuse_requires_ownership_active_destination_and_finished_material(periods, monkeypatch):
    client, owner, other, first, second, third, foreign, aid, _ = periods
    endpoint = f"/api/v1/assignments/{aid}/use-in-class"
    _sql("UPDATE assignments SET visibility='public' WHERE assignment_id=%s", (aid,))
    assert client.post(endpoint, json={"class_id": foreign}).status_code == 404
    _sql("UPDATE classes SET archived_at=NOW() WHERE class_id=%s", (third,))
    assert client.post(endpoint, json={"class_id": third}).status_code == 404
    _sql("UPDATE assignments SET status='generating' WHERE assignment_id=%s", (aid,))
    assert client.post(endpoint, json={"class_id": second}).status_code == 409
    assert client.post(endpoint, json={"class_id": second, "assigned_date": "bad date"}).status_code == 422
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: other)
    assert client.post(endpoint, json={"class_id": foreign}).status_code == 404
    assert "used_class_ids" not in client.get(f"/api/v1/assignments/{aid}").json()
    assert _sql("SELECT class_id::text FROM assignments WHERE assignment_id=%s", (aid,)) == (first,)
    assert _sql("SELECT count(*) FROM assignment_reuses WHERE assignment_id=%s", (aid,)) == (0,)
