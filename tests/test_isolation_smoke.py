"""Exercise the offline release fixtures and the HTTPS verifier without outbound requests."""
from contextlib import closing
import secrets
from uuid import uuid4

from fastapi.testclient import TestClient
import psycopg2
from psycopg2.pool import ThreadedConnectionPool
import pytest

from scripts import prepare_isolation_smoke as seed, verify_isolation_smoke as smoke
from src.lms_agents.main import app
from src.lms_agents.tools import assignment_pdf, db, storage
from src.lms_agents.tools.rate_limit import limiter
from tests.test_private_files import Body


@pytest.fixture
def settings():
    env = {}
    for prefix in ("SMOKE_", "SMOKE2_"):
        env[prefix + "EMAIL"] = f"lulia-smoke-{secrets.token_hex(16)}@example.org"
        env[prefix + "PASSWORD"] = secrets.token_urlsafe(32)
        env[prefix + "ASSIGNMENT_ID"] = str(uuid4())
    return env


@pytest.fixture
def operator(settings):
    pair = seed.fixtures(settings)
    with closing(psycopg2.connect(**db._db_kwargs())) as conn:
        try:
            yield conn
        finally:
            conn.rollback()
            with conn, conn.cursor() as cur:
                for item in pair:
                    cur.execute("DELETE FROM assignment_events WHERE teacher_id=%s", (item.teacher_id,))
                    cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (item.teacher_id,))
                    cur.execute("DELETE FROM teachers WHERE teacher_id=%s", (item.teacher_id,))


def test_unsafe_settings_are_rejected_before_any_connection(settings):
    db_env = {"DB_USER": "operator", "DB_HOST": "db", "DB_PASSWORD": secrets.token_urlsafe(32)}
    assert seed.connection_options(db_env)["sslmode"] == "require"
    with pytest.raises(seed.FixtureError):
        seed.connection_options({**db_env, "DB_SSLMODE": "disable"})
    for key, value in (("EMAIL", "real@example.com"), ("PASSWORD", "weak"), ("ASSIGNMENT_ID", "not-an-id")):
        with pytest.raises(seed.FixtureError):
            seed.fixtures({**settings, "SMOKE_" + key: value})
        with pytest.raises(seed.FixtureError):
            seed.fixtures({**settings, "SMOKE2_" + key: settings["SMOKE_" + key]})
    for key, value in (("api", "http://api.lulialessonlab.com"), ("site", "https://example.invalid")):
        with pytest.raises(smoke.CheckFailed):
            smoke.verify(settings, **{key: value}, client_factory=lambda **kw: pytest.fail("Unexpected connection"))


def test_preflight_exact_rerun_and_no_account_takeover(operator, settings):
    assert "Preflight" in seed.prepare(operator, settings)
    assert "Created" in seed.prepare(operator, settings, apply=True)
    assert "Verified" in seed.prepare(operator, settings, apply=True)
    bad = {**settings, "SMOKE2_PASSWORD": secrets.token_urlsafe(32)}
    with pytest.raises(seed.FixtureError):
        seed.prepare(operator, bad, apply=True)
    assert "Verified" in seed.prepare(operator, settings)
    first, second = seed.fixtures(settings)
    with operator, operator.cursor() as cur:
        cur.execute("UPDATE assignments SET teacher_id=%s WHERE assignment_id=%s",
                    (first.teacher_id, second.assignment_id))
    with pytest.raises(seed.FixtureError):
        seed.prepare(operator, settings, apply=True)


def test_conflict_on_second_account_writes_nothing(operator, settings):
    first, second = seed.fixtures(settings)
    with operator, operator.cursor() as cur:
        cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Unrelated')",
                    (second.teacher_id, second.email))
    with pytest.raises(seed.FixtureError):
        seed.prepare(operator, settings, apply=True)
    with operator, operator.cursor() as cur:
        cur.execute("SELECT name FROM teachers WHERE teacher_id IN (%s,%s)", (first.teacher_id, second.teacher_id))
        assert cur.fetchall() == [("Unrelated",)]


def test_two_teacher_verifier_through_restricted_api(operator, settings, monkeypatch):
    seed.prepare(operator, settings, apply=True)
    for key, value in {
        "ENVIRONMENT": "production", "DEV_AUTH_BYPASS": "0", "DB_TENANT_POLICIES": "1",
        "PASSWORD_SIGNIN_ENABLED": "true", "SIGNIN_ORIGINS": smoke.SITE, "API_URL": smoke.API,
        "LULIA_BILLING_ENABLED": "0", "LULIA_CREDIT_PACKS_ENABLED": "0", "LULIA_PRODUCT_MODE": "launch",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(limiter, "enabled", False)
    files = {}
    monkeypatch.setattr(assignment_pdf, "html_to_pdf_bytes", lambda html: b"%PDF" + html.encode())
    monkeypatch.setattr(storage, "exists", lambda b, k: (b, k) in files)
    monkeypatch.setattr(storage, "put_bytes", lambda b, k, data, **kw: files.update({(b, k): data}))
    monkeypatch.setattr(storage, "size", lambda b, k: len(files[b, k]))
    monkeypatch.setattr(storage, "open_stream", lambda b, k, span: Body(files[b, k]))

    def in_process(**options):
        assert not options["follow_redirects"] and not options["trust_env"]
        return closing(TestClient(app, base_url=options["base_url"], headers=options["headers"],
                                  follow_redirects=False))

    params = db._db_kwargs()
    params["options"] += " -c role=lulia_runtime"
    pool = ThreadedConnectionPool(1, 5, **params)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(db, "_pool", pool)
            smoke.verify(settings, client_factory=in_process)
            assert len(files) == 2
    finally:
        pool.closeall()
