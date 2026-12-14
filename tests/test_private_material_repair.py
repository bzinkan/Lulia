"""Legacy repair uses isolated temp tables and in-memory recovery objects only."""
from contextlib import closing
import json
from uuid import uuid4

from cryptography.fernet import Fernet
import pytest
from psycopg2.extras import Json

from scripts import repair_private_materials as repair
from src.lms_agents.tools.db import get_connection


def test_legacy_copy_repair_keeps_edits_and_is_repeatable(monkeypatch):
    left, right, source, adopted, edited, lost, upload, foreign = [str(uuid4()) for _ in range(8)]
    ids = [source, adopted, edited, lost, upload, foreign]
    key = f"uploads/{uuid4()}.pdf"
    old_paths = {"original_file":key, "original_url":"https://files.invalid/x", "student_html":"SECRET"}
    saved = {}
    cipher = Fernet(Fernet.generate_key())
    monkeypatch.setattr(repair.storage, "put_bytes", lambda b,k,data,*args: saved.update({k:data}))
    monkeypatch.setattr(repair.storage, "get_to_fileobj", lambda b,k,f: f.write(saved[k]))
    with closing(get_connection()) as conn:
        try:
            with conn.cursor() as cur:
                for table in ("assignments", "community_worksheets", "lesson_plans", "teacher_images"):
                    cur.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING DEFAULTS) ON COMMIT DROP")
                for idx, (owner, parent) in enumerate(((left,None), (right,source), (right,adopted),
                                                    (right,str(uuid4())), (left,None), (right,upload))):
                    q = {"question_text":"Recipient edit" if idx==2 else "Student version", "answer":"SECRET"}
                    cur.execute("""INSERT INTO assignments (assignment_id,teacher_id,title,output_template_id,
                                output_format,source_assignment_id,content_json,key_corrections,file_paths)
                                VALUES (%s,%s,'Work','worksheet','pdf',%s,%s,%s,%s)""",
                                (ids[idx], owner, parent, Json({"questions":[q]}),
                                 Json({"1":"Local correction" if idx==2 else "SECRET"}),
                                 Json(old_paths if idx>=4 else {"answer_key_html":"SECRET"})))
                cur.execute("UPDATE assignments SET status='complete', visibility='public', shared_at=now() "
                            "WHERE assignment_id=%s", (source,))
                counts = repair.run(conn)
                assert counts == {"student_copy":1, "student_copy_review":1, "quarantine":2,
                                  "verified_upload":1, "publish_student":1}
                assert not saved
                assert repair.run(conn, apply=True, cipher=cipher) == counts
                assert len(saved) == 5
                assert all(json.loads(cipher.decrypt(data))["record"]["assignment_id"] in ids for data in saved.values())
                assert any("Local correction" in cipher.decrypt(data).decode() for data in saved.values())
                assert repair.run(conn) == {}
                cur.execute("SELECT to_jsonb(w) FROM community_worksheets w WHERE assignment_id=%s", (source,))
                published = json.dumps(cur.fetchone()[0])
                assert "Student version" in published and "SECRET" not in published and left not in published
                cur.execute("SELECT content_json FROM assignments WHERE assignment_id=%s", (source,))
                assert "SECRET" in json.dumps(cur.fetchone()[0])
                cur.execute("SELECT to_jsonb(a) FROM assignments a WHERE teacher_id=%s", (right,))
                rows = [r[0] for r in cur.fetchall()]
                assert "SECRET" not in json.dumps(rows) and "Recipient edit" in json.dumps(rows)
                assert all(r["source_assignment_id"] is None for r in rows)
                assert sum(r["status"] == "quarantined" for r in rows) == 2
                cur.execute("SELECT file_paths FROM assignments WHERE assignment_id=%s", (upload,))
                assert cur.fetchone()[0] == {"original_file":key, "verified_owner":left}
        finally:
            conn.rollback()


def test_apply_refuses_unverified_backup(monkeypatch):
    monkeypatch.setattr(repair.storage,"put_bytes",lambda *args: None)
    monkeypatch.setattr(repair.storage,"get_to_fileobj",lambda *args: None)
    from cryptography.fernet import InvalidToken
    with pytest.raises(InvalidToken):
        repair.backup(Fernet(Fernet.generate_key()),"assignments",{"id":"1"},"id","quarantine")
