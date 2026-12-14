"""A production process refuses unsafe settings, and a release migrates exactly once."""
from __future__ import annotations

import importlib
import types

import pytest
from starlette.requests import Request

from scripts import run_release_migrations as release
from src.lms_agents.tools import rate_limit, runtime_config as rc


def good_env(**changes):
    env = {
        "ENVIRONMENT": "production",
        "AUTO_MIGRATE": "false",
        "ADMIN_PASSWORD": "a-long-private-admin-value",
        "TOKEN_ENCRYPTION_KEY": "fernet-key",
        "CORS_ORIGINS": "https://lulialessonlab.com",
        "SIGNIN_ORIGINS": "https://lulialessonlab.com",
        "REDIS_HOST": "cache.example",
        "REDIS_TLS": "true",
        "S3_PUBLIC_ENDPOINT": "https://files.lulialessonlab.com",
        "INNGEST_BASE_URL": "http://inngest.lulia.internal:8288",
        "INNGEST_EVENT_KEY": "event",
        "INNGEST_SIGNING_KEY": "abcd",
        "RATE_LIMIT_STORAGE_URI": "rediss://cache.example:6379/1",
        "TRUSTED_PROXY_HOPS": "1",
        "DB_USER": "lulia_runtime",
        "DB_TENANT_POLICIES": "1",
        "DB_SSLMODE": "require",
    }
    env.update(changes)
    return {k: v for k, v in env.items() if v is not None}


def test_a_good_production_environment_starts():
    assert rc.production_problems(good_env()) == []
    rc.validate_runtime_config(good_env())


@pytest.mark.parametrize("change, word", [
    ({"AUTO_MIGRATE": None}, "AUTO_MIGRATE"),
    ({"AUTO_MIGRATE": "true"}, "AUTO_MIGRATE"),
    ({"ADMIN_PASSWORD": "admin"}, "ADMIN_PASSWORD"),
    ({"ADMIN_PASSWORD": "change-me-in-production"}, "ADMIN_PASSWORD"),
    ({"ADMIN_PASSWORD": None}, "ADMIN_PASSWORD"),
    ({"TOKEN_ENCRYPTION_KEY": ""}, "TOKEN_ENCRYPTION_KEY"),
    ({"CORS_ORIGINS": "https://lulialessonlab.com,http://localhost:3001"}, "CORS_ORIGINS"),
    ({"CORS_ORIGINS": "http://lulialessonlab.com"}, "CORS_ORIGINS"),
    ({"SIGNIN_ORIGINS": None}, "SIGNIN_ORIGINS"),
    ({"SIGNIN_ORIGINS": "https://*.lulialessonlab.com"}, "SIGNIN_ORIGINS"),
    ({"CORS_ORIGINS": "https://files.lulialessonlab.com", "SIGNIN_ORIGINS": "https://files.lulialessonlab.com"}, "public files"),
    ({"REDIS_TLS": "false"}, "REDIS_TLS"),
    ({"REDIS_HOST": ""}, "REDIS_HOST"),
    ({"S3_PUBLIC_ENDPOINT": "http://localhost:9000"}, "S3_PUBLIC_ENDPOINT"),
    ({"S3_ENDPOINT": "http://minio:9000"}, "S3_ENDPOINT"),
    ({"S3_ACCESS_KEY": "minioadmin"}, "S3_ACCESS_KEY"),
    ({"INNGEST_DEV": "1"}, "INNGEST_DEV"),
    ({"INNGEST_SIGNING_KEY": None}, "INNGEST_SIGNING_KEY"),
    ({"RATE_LIMIT_STORAGE_URI": "memory://"}, "RATE_LIMIT_STORAGE_URI"),
    ({"RATE_LIMIT_ENABLED": "false"}, "RATE_LIMIT_ENABLED"),
    ({"TRUSTED_PROXY_HOPS": "0"}, "TRUSTED_PROXY_HOPS"),
    ({"DB_USER": "lulia_migrate"}, "DB_USER"),
    ({"DB_TENANT_POLICIES": "0"}, "DB_TENANT_POLICIES"),
    ({"DB_SSLMODE": "prefer"}, "DB_SSLMODE"),
])
def test_each_unsafe_setting_stops_a_production_process(change, word):
    with pytest.raises(RuntimeError, match=word):
        rc.validate_runtime_config(good_env(**change))


def test_names_are_read_only_once_amazon_is_set_not_to_keep_them():
    """Phase 189: the name on a paper with no code is read by Amazon Textract. Amazon may keep what it is sent
    unless the AWS organization opts out, so production will not start with the reader on and that unsaid."""
    assert rc.production_problems(good_env(NAME_READER="off")) == []
    assert rc.production_problems(good_env(NAME_READER="textract", NAME_READER_AI_OPT_OUT="true")) == []
    with pytest.raises(RuntimeError, match="NAME_READER_AI_OPT_OUT"):
        rc.validate_runtime_config(good_env(NAME_READER="textract"))
    with pytest.raises(RuntimeError, match="NAME_READER_AI_OPT_OUT"):
        rc.validate_runtime_config(good_env(NAME_READER="Textract", NAME_READER_AI_OPT_OUT="false"))
    with pytest.raises(RuntimeError, match="NAME_READER must be off or textract"):
        rc.validate_runtime_config(good_env(NAME_READER="openai"))      # never a model that writes or grades


def test_local_runs_are_not_held_to_production_rules():
    rc.validate_runtime_config({"ENVIRONMENT": "development", "ADMIN_PASSWORD": "admin"})
    rc.validate_runtime_config({})


def test_production_signups_are_closed_except_named_people():
    closed = good_env(SIGNUP_ALLOWED_EMAILS="Teacher@Example.com, other@example.com")
    assert rc.signups_open_for("teacher@example.com", closed)
    assert rc.signups_open_for(" OTHER@example.com ", closed)
    assert not rc.signups_open_for("stranger@example.com", closed)
    assert not rc.signups_open_for("stranger@example.com", good_env())
    assert not rc.signups_open_for("", good_env())
    assert rc.signups_open_for("stranger@example.com", good_env(SIGNUPS_OPEN="true"))
    assert not rc.signups_open_for("stranger@example.com", good_env(SIGNUPS_OPEN="false"))


def test_local_signups_stay_open_unless_turned_off():
    assert rc.signups_open_for("anyone@example.com", {"ENVIRONMENT": "development"})
    assert rc.signups_open_for("anyone@example.com", {})
    assert not rc.signups_open_for("anyone@example.com", {"ENVIRONMENT": "development", "SIGNUPS_OPEN": "false"})


def _request(forwarded=None, peer="10.0.0.9"):
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234), "method": "GET", "path": "/"})


def test_a_client_cannot_forge_its_rate_limit_address(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert rate_limit._client_key(_request("1.2.3.4, 203.0.113.7")) == "203.0.113.7"
    assert rate_limit._client_key(_request("203.0.113.7")) == "203.0.113.7"
    assert rate_limit._client_key(_request()) == "10.0.0.9"


def test_without_a_proxy_the_header_is_ignored(monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    assert rate_limit._client_key(_request("1.2.3.4")) == "10.0.0.9"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "nonsense")
    assert rate_limit._client_key(_request("1.2.3.4")) == "10.0.0.9"


def test_database_ssl_is_passed_through_when_set(monkeypatch):
    from src.lms_agents.tools import db
    monkeypatch.delenv("DB_SSLMODE", raising=False)
    assert "sslmode" not in db._db_kwargs()
    monkeypatch.setenv("DB_SSLMODE", "require")
    assert db._db_kwargs()["sslmode"] == "require"


def test_public_file_reads_use_the_role_on_aws(monkeypatch):
    from src.lms_agents.tools import storage
    seen = {}

    class Body:
        def read(self):
            return b"file"

    backend = storage._S3Backend()
    monkeypatch.setattr(backend, "_client", lambda: types.SimpleNamespace(
        get_object=lambda **kw: seen.update(kw) or {"Body": Body()}))
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT", "https://files.lulialessonlab.com")
    monkeypatch.delenv("S3_ENDPOINT", raising=False)
    url = "https://files.lulialessonlab.com/lulia-generated/worksheets/a/student.pdf"
    assert backend.read_public_bytes(url) == b"file"
    assert seen == {"Bucket": "lulia-generated", "Key": "worksheets/a/student.pdf"}
    for path in ("lulia-uploads/images/t/i/a.png", "lulia-generated/assignments/a/key.pdf", "lulia-scans/a"):
        assert backend.read_public_bytes("https://files.lulialessonlab.com/" + path) is None


class _Cursor:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def execute(self, sql, args=None):
        self.calls.append(sql)

    def fetchone(self):
        return (self.answers.pop(0),)


def test_only_one_release_can_migrate_at_a_time():
    cur = _Cursor([False, False, True])
    release._take_lock(cur, wait_seconds=60, sleep=lambda _: None)
    assert len(cur.calls) == 3
    with pytest.raises(release.MigrationFailed, match="Another release"):
        release._take_lock(_Cursor([False] * 3), wait_seconds=0, sleep=lambda _: None)


def test_a_blank_database_is_never_stamped():
    with pytest.raises(release.MigrationFailed, match="Restore"):
        release._require_restored_schema(_Cursor([False]))
    release._require_restored_schema(_Cursor([True]))


def test_a_failed_migration_stops_the_release(monkeypatch):
    def boom():
        raise release.MigrationFailed("bad migration")
    monkeypatch.setattr(release, "run", boom)
    assert release.main() == 1
    monkeypatch.setattr(release, "run", lambda: None)
    assert release.main() == 0


def test_a_legacy_failure_names_the_script(monkeypatch):
    import scripts.run_migrations as legacy
    monkeypatch.setattr(legacy, "run_pending", lambda: {"ran": [], "skipped": [], "failed": [("migrate_x.py", "no")]})
    with pytest.raises(release.MigrationFailed, match="migrate_x.py"):
        release._run_legacy()


def test_production_never_publishes_the_api_map(monkeypatch):
    from src.lms_agents.tools import auth
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert auth.is_prod_like_env()
    source = importlib.import_module("inspect").getsource(importlib.import_module("src.lms_agents.main"))
    assert 'docs_url=None if is_prod_like_env()' in source and 'openapi_url=None if is_prod_like_env()' in source
