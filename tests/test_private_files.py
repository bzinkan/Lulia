"""Authenticated delivery and explicit teacher-to-teacher student copies."""
import io
import json
import logging
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg2.extras import Json
import pytest

from src.lms_agents.main import app
from src.lms_agents.tools import auth, browser_sessions, community, private_files, storage
from tests.test_account_state import _sql


class Body(io.BytesIO):
    def iter_chunks(self, chunk_size):
        while data := self.read(chunk_size):
            yield data


@pytest.fixture
def room(monkeypatch):
    owner, other = str(uuid4()), str(uuid4())
    for teacher_id in (owner, other):
        _sql("INSERT INTO teachers(teacher_id, email, name) VALUES (%s, %s, 'Fixture')",
             (teacher_id, f"{teacher_id}@example.test"))
    sessions = {"one": owner, "two": other, "fresh": owner}
    origin = browser_sessions.dashboard_origins()[0]
    monkeypatch.setattr(browser_sessions, "_load", lambda token: {
        "origin": origin, "sub": sessions[token], "csrf": "test", "iat": 9999999999
    } if token in sessions else None)
    monkeypatch.setattr(auth.account_access, "live_account_state",
                        lambda tid: SimpleNamespace(status="active", sessions_valid_after=None))
    monkeypatch.setattr("src.lms_agents.tools.credit_manager.reward_share_use", lambda **kwargs: {})
    client = TestClient(app)
    client.headers.update({"Origin": origin, browser_sessions.CLIENT: "dashboard", browser_sessions.CSRF: "test"})

    def as_user(name):
        client.cookies.clear()
        if name:
            client.cookies.set(browser_sessions.cookie_name(), name)
        return client

    objects = {}
    monkeypatch.setattr(storage, "put_bytes", lambda b, k, data, *a, **kw: objects.update({(b, k): data}))
    monkeypatch.setattr(storage, "size", lambda b, k: len(objects[b, k]))
    monkeypatch.setattr(storage, "open_stream", lambda b, k, r: Body(
        objects[b, k][r[0]:r[1]+1] if r else objects[b, k]))
    try:
        yield as_user, owner, other, objects, sessions
    finally:
        for teacher_id in (other, owner):
            _sql("DELETE FROM assignments WHERE teacher_id=%s", (teacher_id,))
            _sql("DELETE FROM videos WHERE teacher_id=%s", (teacher_id,))
            _sql("DELETE FROM lesson_plans WHERE teacher_id=%s", (teacher_id,))
            _sql("DELETE FROM teachers WHERE teacher_id=%s", (teacher_id,))


def test_private_upload_uses_live_session_for_every_read_and_range(room, caplog):
    caplog.set_level(logging.INFO, logger=private_files.__name__)
    user, owner, other, objects, sessions = room
    response = user("one").post("/api/v1/assignments/upload", files={"file": ("page.txt", b"abcdef", "text/plain")})
    assert response.status_code == 200, response.text
    aid = response.json()["assignment_id"]
    url = response.json()["preview_url"]
    assert "/api/v1/assignments/files/" in url and owner not in url
    assert user("one").get(url).content == b"abcdef"
    partial = user("one").get(url, headers={"Range": "bytes=2-4"})
    assert partial.status_code == 206 and partial.content == b"cde"
    assert partial.headers["content-range"] == "bytes 2-4/6"
    assert partial.headers["cache-control"] == "private, no-store"
    assert partial.headers["content-disposition"].startswith("attachment")
    assert user("one").get(url, headers={"Range": "bytes=60-"}).status_code == 416
    assert user(None).get(url).status_code == 401
    assert user("two").get(url).status_code == user("fresh").get(url).status_code == 404
    checks = [record for record in caplog.records if record.msg == "file_session_check"]
    assert [record.session_match for record in checks] == [True, True, True, False, False]
    assert all(value not in str(vars(record)) for value in (url, aid, owner, other) for record in checks)
    assert user("two").get(f"/api/v1/assignments/{aid}").status_code in (403, 404)
    stored, = _sql("SELECT file_paths FROM assignments WHERE assignment_id=%s", (aid,))
    assert set(stored) == {"original_file", "filename", "content_type", "extracted_text"}
    assert stored["original_file"].startswith(f"private/{owner}/")
    again = user("fresh").get(f"/api/v1/assignments/{aid}").json()["file_paths"]
    assert user("fresh").get(again["original_url"]).content == b"abcdef"
    sessions.clear()
    assert user("one").get(url).status_code == 401


def test_video_visibility_change_revokes_playback(room):
    user, owner, other, objects, _ = room
    vid = str(uuid4())
    key = f"private/{owner}/videos/{vid}.mp4"
    objects["lulia-generated", key] = b"video"
    _sql("""INSERT INTO videos(video_id,teacher_id,title,file_url,status,scope,hosting_type,source_lane)
            VALUES (%s,%s,'Video',%s,'ready','public','self_hosted','teacher_upload')""", (vid, owner, key))
    path = f"/api/v1/videos/{vid}"
    url = user("two").get(path).json()["file_url"]
    assert user("two").get(url, headers={"range":"bytes=-2"}).content == b"eo"
    _sql("UPDATE videos SET scope='teacher' WHERE video_id=%s", (vid,))
    assert user("two").get(path).status_code in (403, 404)
    assert user("two").get(url).status_code == 404
    original = user("one").get(path).json()["file_url"]
    assert user("one").get(original).content == b"video"
    assert user("two").get(original).status_code == 404


def test_community_only_transfers_student_text(room, monkeypatch):
    user, owner, other, _, _ = room
    aid = str(uuid4())
    question = {"question_text": "Which animal swims?", "answer": "SECRET",
                "choices": [{"text":"Fish", "correct":True}, {"text":"Horse", "note":"SECRET"}]}
    _sql("""INSERT INTO assignments(assignment_id,teacher_id,title,output_template_id,output_format,
            status,visibility,questions,answer_key,content_json,work_order,file_paths,key_corrections)
            VALUES (%s,%s,'Animals','worksheet','pdf','complete','public',%s,%s,%s,%s,%s,%s)""",
         (aid, owner, Json([question]), Json([{"correct_answer":"SECRET"}]),
          Json({"questions":[question], "teacher_notes":"SECRET"}), Json({"teacher_id":owner, "notes":"SECRET"}),
          Json({"answer_key_html":"SECRET", "student_html":"<script>SECRET</script>"}), Json({"1":"SECRET"})))
    path = f"/api/v1/assignments/{aid}"
    monkeypatch.setenv("LULIA_PRODUCT_MODE", "launch")
    assert user("two").get("/api/v1/assignments/community").status_code == 404
    assert user("two").get(path).status_code == 403
    assert user("two").get(path + "/preview").status_code == 403
    assert user("two").post(path + "/use", json={}).status_code == 403
    assert user("one").post(path + "/share", json={"owns_rights": True}).status_code == 404
    assert user("one").get(path).status_code == 200
    monkeypatch.setenv("LULIA_PRODUCT_MODE", "full")
    # A legacy visibility flag alone cannot open even the student preview.
    assert user("two").get(path).status_code == 403
    monkeypatch.setattr("src.lms_agents.tools.content_moderation.moderate_content",
                        lambda *args, **kwargs: {"action":"approve"})
    assert user("one").post(path + "/share", json={"owns_rights": True}).status_code == 200
    preview = user("two").get(path)
    assert preview.status_code == 200, preview.text
    assert set(preview.json()) == {"assignment_id","title","student_html"}
    assert "Fish" in preview.text and "SECRET" not in preview.text
    assert user("two").get(path + "/preview?version=teacher").status_code == 403
    assert user("two").get(path + "/docx?variant=student").status_code == 403
    adopted = user("two").post(path + "/use", json={})
    assert adopted.status_code == 200, adopted.text
    stored, = _sql("SELECT to_jsonb(a) FROM assignments a WHERE assignment_id=%s AND teacher_id=%s",
                   (adopted.json()["assignment_id"], other))
    snapshot = json.dumps(stored)
    assert "SECRET" not in snapshot and owner not in snapshot and aid not in snapshot
    assert stored["visibility"] == "private" and "Fish" in snapshot and not stored["key_corrections"]
    _sql("UPDATE assignments SET visibility='private' WHERE assignment_id=%s", (aid,))
    assert user("two").post(path + "/use", json={}).status_code in (403,404)
    assert user("two").get("/api/v1/assignments/" + stored["assignment_id"]).status_code == 200


def test_signing_failure_cannot_yield_public_url(monkeypatch):
    backend = storage._S3Backend()
    def fail():
        raise RuntimeError("no signing")
    monkeypatch.setattr(backend, "_public_client", fail)
    with pytest.raises(RuntimeError):
        backend.presigned_get("lulia-generated", "private/p.pdf")
    with pytest.raises(ValueError):
        private_files.link("lulia-generated", "private/p.pdf")
    with pytest.raises(community.NeedsReview):
        community.student_material({"file_paths":{"original_file":"uploads/x.pdf"}})


def test_private_plan_and_image_do_not_retain_old_links(room, monkeypatch):
    user, owner, _, objects, _ = room
    plan, photo = str(uuid4()), str(uuid4())
    _sql("""INSERT INTO lesson_plans(plan_id,teacher_id,duration_type,plan_data,pdf_path)
            VALUES (%s,%s,'week','{}','https://files.example.invalid/old.pdf')""", (plan,owner))
    monkeypatch.setattr("src.lms_agents.tools.plan_renderer.render_plan_pdf",lambda data:b"%PDF-fixture")
    path = f"/api/v1/plans/{plan}/export-pdf"
    assert user("two").post(path).status_code in (403,404)
    url = user("one").post(path).json()["pdf_url"]
    assert user("one").get(url).content == b"%PDF-fixture"
    assert user("two").get(url).status_code == 404
    assert _sql("SELECT pdf_path FROM lesson_plans WHERE plan_id=%s",(plan,))[0].startswith("private/")
    old = f"images/{owner}/{photo}/photo.jpg"
    legacy = "https://files.example.invalid/lulia-uploads/" + old
    objects["lulia-uploads",old] = b"photo"
    _sql("""INSERT INTO teacher_images(image_id,teacher_id,filename,storage_url,thumbnail_url)
            VALUES (%s,%s,'photo.jpg',%s,%s)""",(photo, owner, legacy, legacy))
    try:
        photo_url = user("one").get("/api/v1/images").json()["images"][0]["storage_url"]
        assert user("one").get(photo_url).content == b"photo"
        assert user("two").get(photo_url).status_code == 404
        assert not user("two").get("/api/v1/images").json()["images"]
    finally:
        _sql("DELETE FROM teacher_images WHERE image_id=%s", (photo,))
