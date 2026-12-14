"""Run through the restricted API database role with real PostgreSQL policies."""
from contextlib import closing

import psycopg2
import pytest
from psycopg2.pool import ThreadedConnectionPool

from src.lms_agents.tools import db
from tests.test_billing_isolation import accounts  # shared synthetic session fixture
from tests.test_browser_sessions import browser, CSRF, ME, LOGOUT


def test_production_cookie_with_real_redis_and_restricted_database(browser, monkeypatch):
    client, create = browser
    monkeypatch.setenv("DB_TENANT_POLICIES", "1")
    params = db._db_kwargs()
    params["options"] += " -c role=lulia_runtime"
    pool = ThreadedConnectionPool(1, 4, **params)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(db, "_pool", pool)
            first = create()
            a = first.json()["teacher_id"]
            headers = {CSRF: first.headers[CSRF]}
            assert client.get(ME, headers=headers).json()["teacher_id"] == a
            second = create()
            b = second.json()["teacher_id"]
            assert a != b
            assert client.get(ME, headers=headers).status_code == 403
            headers = {CSRF: second.headers[CSRF]}
            assert client.get(ME, headers=headers).json()["teacher_id"] == b
            assert client.post(LOGOUT, headers=headers).status_code == 204
            assert client.get(ME).status_code == 401
    finally:
        pool.closeall()


@pytest.fixture
def isolated(accounts, monkeypatch):
    first, second, admin, _ = accounts
    with admin, admin.cursor() as cur:
        for tid, _, _ in (first, second):
            cur.execute("""INSERT INTO classes(class_id, teacher_id, name, subject, grade_level, school_year)
                           VALUES (%s,%s,'Math','Math',5,'2026-27')""", (tid, tid))
            cur.execute("""INSERT INTO knowledge_sources(source_id,teacher_id,class_id,name,file_type,
                           original_path,upload_lane,processing_status,scope)
                           VALUES (%s,%s,%s,'Unit 1','pdf','fixture','materials','complete','teacher')""",
                        (tid, tid, tid))
            cur.execute("INSERT INTO knowledge_chunks(source_id,chunk_number,content) VALUES (%s,1,%s)",
                        (tid, tid))
    monkeypatch.setenv("DB_TENANT_POLICIES", "1")
    params = db._db_kwargs()
    params["options"] += " -c role=lulia_runtime"
    pool = ThreadedConnectionPool(1, 4, **params)
    monkeypatch.setattr(db, "_pool", pool)
    token = db._principal.set(("", ""))
    try:
        yield first, second
    finally:
        db._principal.reset(token)
        pool.closeall()
        with admin, admin.cursor() as cur:
            for tid, _, _ in (first, second):
                cur.execute("DELETE FROM knowledge_chunks WHERE source_id=%s", (tid,))
                cur.execute("DELETE FROM knowledge_sources WHERE teacher_id=%s", (tid,))
                cur.execute("DELETE FROM classes WHERE teacher_id=%s", (tid,))


def test_schema_coverage_and_role(isolated):
    with closing(db.get_connection()) as conn, conn.cursor() as cur:
        db.verify_runtime_role(cur)
        cur.execute("""SELECT current_user, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb,
                       has_schema_privilege('public','CREATE') FROM pg_roles WHERE rolname=current_user""")
        assert cur.fetchone() == ("lulia_runtime", False, False, False, False, False)
        cur.execute("""SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace
                       AND relkind IN ('r','p','v','m') AND
                       (relowner=current_user::regrole OR NOT relrowsecurity)""")
        assert {row[0] for row in cur} == {
            "alembic_version", "schema_migrations", "assignment_class_uses",
            "hotspot_diagrams", "lulings", "openstax_catalog", "standards",
            "standards_crosswalks", "standards_frameworks", "events", "processed_webhooks",
        }
        cur.execute("""SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace
                    AND relrowsecurity AND (NOT row_security_active(oid)
                    OR NOT has_table_privilege(oid, 'select') OR has_table_privilege(oid, 'truncate'))""")
        assert cur.fetchall() == []
        cur.execute("SELECT reloptions FROM pg_class WHERE oid='assignment_class_uses'::regclass")
        assert "security_invoker=true" in cur.fetchone()[0]


def test_pool_reuse_forgets_every_teacher_and_unfinished_transaction(isolated):
    first, second = isolated
    pids = set()
    for identity in (None, first[0], second[0], first[0], None):
        db._principal.set(("", ""))
        if identity:
            db.set_teacher_context(identity)
        with closing(db.get_connection()) as conn, conn.cursor() as cur:
            pids.add(conn.get_backend_pid())
            for finish in (conn.commit, conn.rollback, lambda: None):
                cur.execute("SELECT teacher_id::text FROM teachers")
                assert cur.fetchall() == ([(identity,)] if identity else [])
                cur.execute("SELECT content FROM knowledge_chunks WHERE content=ANY(%s)",
                            ([first[0], second[0]],))
                assert cur.fetchall() == ([(identity,)] if identity else [])
                finish()
    assert len(pids) == 1


def test_database_rejects_foreign_writes_and_mixed_ownership(isolated):
    for owner, other in (isolated, reversed(isolated)):
        db.set_teacher_context(owner[0])
        with closing(db.get_connection()) as conn, conn.cursor() as cur:
            cur.execute("UPDATE teachers SET name='Other' WHERE teacher_id=%s", (other[0],))
            assert cur.rowcount == 0
            cur.execute("DELETE FROM knowledge_chunks WHERE source_id=%s", (other[0],))
            assert cur.rowcount == 0
            cur.execute("UPDATE classes SET name='Owner' WHERE class_id=%s", (owner[0],))
            assert cur.rowcount == 1
            conn.commit()
            for sql in (
                "UPDATE knowledge_sources SET class_id=%s",
                "UPDATE classes SET teacher_id=%s",
                "INSERT INTO knowledge_chunks(source_id,chunk_number,content) VALUES (%s,2,'foreign')",
            ):
                with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                    cur.execute(sql, (other[0],))
                conn.rollback()


def test_http_sessions_through_runtime_role(isolated):
    for owner, other in (isolated, reversed(isolated)):
        tid, _, client = owner
        result = client.get("/api/v1/auth/me")
        assert result.status_code == 200, result.text
        assert result.json()["teacher_id"] == tid
        result = client.get(f"/api/v1/billing/me?teacher_id={other[0]}")
        assert result.status_code == 200, result.text
        assert result.json()["credits_remaining"] == (12 if tid == isolated[0][0] else 13)
        assert other[0] not in result.text
        assert db._principal.get() == ("", "")


def test_live_student_submission_is_scoped_to_one_activity(isolated, accounts):
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app

    (owner, _, first), (_, _, second) = isolated
    admin = accounts[2]
    activity = str(uuid4())
    path = f"/api/v1/interactive/{activity}"
    payload = {"student_name": "Fixture", "responses": {"1": "4"}}
    with admin, admin.cursor() as cur:
        cur.execute("""INSERT INTO interactive_activities
                    (activity_id, teacher_id, status, content_json)
                    VALUES (%s,%s,'live','{"questions":[{"question_number":1,"answer":"4"}]}')""",
                    (activity, owner))
    try:
        guest = TestClient(app)
        answer = guest.post(path + "/submit", json=payload)
        assert answer.status_code == 200 and answer.json()["score"] == 1
        assert guest.get(path + "/submissions").status_code == 401
        assert second.get(path + "/submissions").status_code in (403, 404)
        assert "Fixture" in first.get(path + "/submissions").text
        with admin, admin.cursor() as cur:
            cur.execute("UPDATE interactive_activities SET expires_at=now()-interval '1 minute' "
                        "WHERE activity_id=%s", (activity,))
        assert guest.get(path + "/info").status_code == 404
        assert guest.post(path + "/submit", json=payload).status_code == 404
    finally:
        with admin, admin.cursor() as cur:
            cur.execute("DELETE FROM interactive_submissions WHERE activity_id=%s", (activity,))
            cur.execute("DELETE FROM interactive_activities WHERE activity_id=%s", (activity,))


def test_signed_subscription_on_runtime_role_only_changes_its_owner(isolated, accounts, monkeypatch):
    from tests.test_billing_isolation import _deliver, _subscription
    from src.lms_agents.tools import stripe_client

    (alice, customer, first), (bob, other, second) = isolated
    receipts = accounts[-1]
    sub = _subscription(customer)
    monkeypatch.setattr(stripe_client.stripe.Subscription, "retrieve", lambda *args, **kwargs: sub)
    kind = "customer.subscription.created"
    assert _deliver(receipts, kind, sub).status_code == 200
    assert _deliver(receipts, "invoice.payment_succeeded", sub["latest_invoice"]).status_code == 200
    assert first.get("/api/v1/billing/me").json()["tier"] == "pro"
    assert _deliver(receipts, kind, dict(sub, customer=other)).status_code == 503
    assert second.get(f"/api/v1/billing/me?teacher_id={alice}").json()["tier"] == "free"
    assert second.get(f"/api/v1/billing/invoices?teacher_id={alice}").json()["invoices"] == []
    invoices = first.get(f"/api/v1/billing/invoices?teacher_id={bob}").json()["invoices"]
    assert len(invoices) == 1
    assert db._principal.get() == ("", "")


def test_only_administrators_can_publish_to_the_global_catalog(isolated):
    owner, other = isolated
    for tid, _, client in (owner, other):
        result = client.post("/api/v1/prebuilt-activities/import", json={})
        assert result.status_code in (401, 403)
        db.set_teacher_context(tid)
        with closing(db.get_connection()) as conn, conn.cursor() as cur:
            cur.execute("UPDATE prebuilt_activities SET status='published'")
            assert cur.rowcount == 0
            cur.execute("SELECT count(*) FROM admin_audit_log")
            assert cur.fetchone() == (0,)
