"""Round trip through the real runtime role and two revocable dashboard sessions."""
from contextlib import closing
import json
from uuid import uuid4

from psycopg2.extras import Json

from src.lms_agents.tools import db, storage
from tests.test_billing_isolation import accounts  # noqa: F401
from tests.test_database_isolation import isolated  # noqa: F401
from tests.test_private_files import Body


def test_private_file_and_student_derivative_as_runtime(isolated, accounts, monkeypatch):
    (alice, _, first), (bob, _, second) = isolated
    admin = accounts[2]
    files = {}
    monkeypatch.setenv("LULIA_PRODUCT_MODE", "full")
    monkeypatch.setattr(storage, "put_bytes", lambda b, k, data, *a, **kw: files.update({(b, k): data}))
    monkeypatch.setattr(storage, "size", lambda b, k: len(files[b, k]))
    monkeypatch.setattr(storage, "open_stream", lambda b, k, span: Body(files[b, k]))
    monkeypatch.setattr("src.lms_agents.tools.content_moderation.moderate_content",
                        lambda *args, **kwargs: {"action":"approve"})
    shared = str(uuid4())
    path = f"/api/v1/assignments/{shared}"
    try:
        response = first.post("/api/v1/assignments/upload", data={"class_id":alice},
                              files={"file": ("work.txt", b"Fixture", "text/plain")})
        assert response.status_code == 200, response.text
        url = response.json()["preview_url"]
        assert first.get(url).content == b"Fixture"
        assert second.get(url).status_code == 404
        upload = f"/api/v1/assignments/{response.json()['assignment_id']}"
        assert second.get(upload).status_code == 404
        assert second.post(upload + "/use", json={"class_id":bob}).status_code == 404
        assert first.post(upload + "/share", json={"owns_rights":True}).status_code == 409

        with admin, admin.cursor() as cur:
            questions = [{"question_text":"Which animal swims?", "answer":"PRIVATE"}]
            cur.execute("""INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,
                output_format,status,questions,content_json,file_paths,key_corrections)
                VALUES (%s,%s,%s,'Animals','worksheet','pdf','complete',%s,%s,%s,%s)""",
                (shared,alice,alice,Json(questions),Json({"questions":questions, "notes":"PRIVATE"}),
                 Json({"student_html":"PRIVATE","answer_key_html":"PRIVATE"}),Json({"1":"PRIVATE"})))
        assert second.get(path).status_code == 404
        published = first.post(path + "/share", json={"owns_rights":True})
        assert published.status_code == 200, published.text
        with db.teacher_scope(bob), closing(db.get_connection()) as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM assignments WHERE assignment_id=%s", (shared,))
            assert cur.fetchone() is None
            cur.execute("SELECT to_jsonb(c) FROM community_worksheets c WHERE assignment_id=%s", (shared,))
            data = cur.fetchone()[0]
            assert "PRIVATE" not in json.dumps(data) and alice not in json.dumps(data)
            assert data["grade_level"] == "5" and data["subject"] == "Math"
            cur.execute("DELETE FROM community_worksheets WHERE assignment_id=%s", (shared,))
            assert cur.rowcount == 0
            cur.execute("SELECT security.adopt_worksheet(%s,%s)", (shared, str(uuid4())))
            assert cur.fetchone()[0] is None
        listing = second.get("/api/v1/assignments/community?grade_level=5&subject=math")
        assert listing.status_code == 200, listing.text
        assert shared in listing.text and alice not in listing.text and "PRIVATE" not in listing.text
        with admin, admin.cursor() as cur:
            cur.execute("UPDATE assignments SET title='PRIVATE local edit' WHERE assignment_id=%s", (shared,))
        preview = second.get(path)
        assert preview.status_code == 200 and "Which animal" in preview.text
        assert "PRIVATE" not in preview.text and alice not in preview.text
        assert second.get(path + "/preview?version=teacher").status_code == 403
        assert second.post(path + "/use", json={"class_id":alice}).status_code in (403,404)
        adopted = second.post(path + "/use", json={"class_id":bob})
        assert adopted.status_code == 200, adopted.text
        copied = f"/api/v1/assignments/{adopted.json()['assignment_id']}"
        assert first.get(copied).status_code == 404
        with admin, admin.cursor() as cur:
            cur.execute("SELECT to_jsonb(a) FROM assignments a WHERE teacher_id=%s AND class_id=%s", (bob,bob))
            saved = json.dumps(cur.fetchone()[0])
            assert all(term not in saved for term in ("PRIVATE", alice, shared)) and "Which animal" in saved
            cur.execute("SELECT use_count FROM assignments WHERE assignment_id=%s", (shared,))
            assert cur.fetchone()[0] == 1
        assert first.post(path + "/share", json={"make_public":False}).status_code == 200
        assert second.get(path).status_code == 404
        assert shared not in second.get("/api/v1/assignments/community").text
        assert second.get(copied).status_code == 200
    finally:
        with admin, admin.cursor() as cur:
            for tid in (bob,alice):
                cur.execute("DELETE FROM credit_transactions_v2 WHERE teacher_id=%s", (tid,))
                cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (tid,))
