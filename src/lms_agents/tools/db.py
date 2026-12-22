"""Shared database helper — connection factory for tools and routers.

Threaded connection pool
------------------------
Before Phase 28, every request opened a fresh TCP connection to Postgres. Under
even modest Fargate fan-out (10 tasks × ~50 concurrent req) that exhausts the
RDS `max_connections` ceiling almost immediately. This module now maintains a
process-wide ThreadedConnectionPool and wraps the borrowed connection so that
`conn.close()` RETURNS the connection to the pool rather than terminating it.

Caller contract is UNCHANGED — existing code that does:

    conn = get_connection()
    try:
        cur = conn.cursor()
        ...
        conn.commit()
    finally:
        conn.close()

...keeps working. The only difference is "close" now means "release to pool".

Sizing
------
The local defaults are 2 minimum and 20 maximum connections. ECS sets
DB_POOL_MIN and DB_POOL_MAX per task. Allow for overlapping tasks and one
separate readiness connection per process when budgeting RDS connections.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from functools import lru_cache
from uuid import UUID
from typing import Any

import psycopg2
from psycopg2 import pool as _psycopg_pool
from psycopg2.extensions import TRANSACTION_STATUS_IDLE
from psycopg2.extras import RealDictCursor

log = logging.getLogger(__name__)

_principal = ContextVar("lulia_principal", default=("", ""))


def set_teacher_context(teacher_id: str) -> None:
    """Bind a verified identity to this request or trusted worker task."""
    _principal.set(("teacher", str(UUID(str(teacher_id)))))


@contextmanager
def teacher_scope(teacher_id: str):
    """Keep a verified job owner local to a single callback or cron iteration."""
    token = _principal.set(("teacher", str(UUID(str(teacher_id)))))
    try:
        yield
    finally:
        _principal.reset(token)


def set_admin_context() -> None:
    _principal.set(("admin", ""))


def set_identity_context() -> None:
    """Only the sign-in and recovery flows may access the account directory."""
    _principal.set(("identity", ""))


def set_student_activity(activity_id) -> None:
    _principal.set(("activity", str(UUID(str(activity_id)))))


def set_device_context(token_hash: str) -> None:
    _principal.set(("device", token_hash))


def set_maintenance_context(task: str) -> None:
    if task not in {"scan_cleanup", "google_refresh", "analytics", "games", "planning", "writing_cleanup"}:
        raise ValueError("Unknown scheduled task")
    _principal.set((task, ""))


def bind_google_scheduler(cur) -> None:
    """Require the cron context even on local connections without scoped cursors."""
    if _principal.get() != ("google_refresh", ""):
        raise RuntimeError("Google schedules require the refresh worker")
    cur.execute("SELECT set_config('lulia.actor', 'google_refresh', true)")


def bind_writing_cleanup(cur) -> None:
    """As above, for the job that empties old student writing."""
    if _principal.get() != ("writing_cleanup", ""):
        raise RuntimeError("Student writing is emptied by its nightly job")
    cur.execute("SELECT set_config('lulia.actor', 'writing_cleanup', true)")


@lru_cache(maxsize=16)
def _scoped_factory(base):
    # A lease can commit, rollback, and re-use the same cursor. A binding made
    # only at pool checkout would silently disappear after the first commit.
    class ScopedCursor(base):
        def _begin_scope(self):
            conn = self.connection
            if conn.info.transaction_status != TRANSACTION_STATUS_IDLE:
                return
            actor, identity = _principal.get()
            if not actor:
                return
            if conn.autocommit:
                raise RuntimeError("Private queries require a transaction")
            # Use a separate plain cursor, including for named and dict cursors.
            with psycopg2.extensions.connection.cursor(conn) as setup:
                setup.execute(
                    "SELECT set_config('lulia.actor', %s, true), "
                    "set_config('lulia.teacher_id', %s, true), "
                    "set_config('lulia.resource', %s, true)",
                    (actor, identity if actor == 'teacher' else '', identity))

        def execute(self, *args, **kwargs):
            self._begin_scope()
            return super().execute(*args, **kwargs)

        def executemany(self, *args, **kwargs):
            self._begin_scope()
            return super().executemany(*args, **kwargs)

        def callproc(self, *args, **kwargs):
            self._begin_scope()
            return super().callproc(*args, **kwargs)

    return ScopedCursor


class _ScopedConnection(psycopg2.extensions.connection):
    def cursor(self, name=None, cursor_factory=None, *args, **kwargs):
        factory = cursor_factory or self.cursor_factory or psycopg2.extensions.cursor
        return super().cursor(name, _scoped_factory(factory), *args, **kwargs)


class PrincipalMiddleware:
    """Clear authentication across ASGI requests, including exceptional exits."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        token = _principal.set(("", ""))
        try:
            await self.app(scope, receive, send)
        finally:
            _principal.reset(token)


def bind_teacher(cur, teacher_id: str) -> None:
    """Internal transactions only. SET LOCAL cannot outlive commit/rollback."""
    cur.execute("SELECT set_config('lulia.teacher_id', %s, true), "
                "set_config('lulia.actor', 'teacher', true)", (str(UUID(str(teacher_id))),))


def bind_verified_customer(cur, customer_id: str) -> str | None:
    """Resolve exactly one owner after Stripe signature and mode validation."""
    if not customer_id:
        return None
    if os.getenv("DB_TENANT_POLICIES") == "1":
        cur.execute("SELECT teacher_id::text FROM security.customer_owner(%s)", (customer_id,))
    else:
        cur.execute("SELECT teacher_id::text FROM teachers WHERE stripe_customer_id = %s LIMIT 2",
                    (customer_id,))
    rows = cur.fetchall()
    if len(rows) != 1:
        return None
    owner = rows[0]["teacher_id"] if isinstance(rows[0], dict) else rows[0][0]
    bind_teacher(cur, owner)
    return owner


class PoolExhausted(_psycopg_pool.PoolError):
    """The shared pool has no connection available to borrow."""


def _db_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = dict(
        host=os.environ.get("DB_HOST", "db"),
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname=os.environ.get("DB_NAME", "lulia"),
        user=os.environ.get("DB_USER", "lulia"),
        password=os.environ.get("DB_PASSWORD", "devpassword"),
        # Per-connection statement timeout guard: no single query can hog a
        # pool slot forever. Individual callers can still raise this via
        # `SET LOCAL statement_timeout = ...` when they know a job is slow.
        options=f"-c statement_timeout={os.environ.get('DB_STATEMENT_TIMEOUT_MS', '30000')}",
    )
    if os.environ.get("DB_SSLMODE"):
        kwargs["sslmode"] = os.environ["DB_SSLMODE"]
    if os.getenv("DB_TENANT_POLICIES") == "1":
        kwargs["connection_factory"] = _ScopedConnection
    return kwargs


def verify_runtime_role(cur) -> None:
    """Reject a privileged login or a partial rollout before accepting traffic."""
    cur.execute("""
        SELECT current_user = 'lulia_runtime' AND NOT rolsuper AND NOT rolbypassrls
               AND NOT rolcreaterole AND NOT rolcreatedb
               AND NOT has_schema_privilege('public','create')
               AND NOT has_database_privilege(current_database(), 'create')
               AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
               AND NOT EXISTS (
                   SELECT 1 FROM pg_class c WHERE c.relnamespace='public'::regnamespace
                   AND c.relkind IN ('r','p','v','m') AND c.relowner=r.oid)
               AND row_security_active('public.teachers')
               AND row_security_active('public.knowledge_sources')
               AND row_security_active('public.assignments')
               AND row_security_active('public.invoices')
               AND has_table_privilege('public.teachers','select')
               AND security.teacher() IS NULL
        FROM pg_roles r WHERE rolname=current_user
    """)
    if cur.fetchone() != (True,):
        raise RuntimeError("Unsafe API database role or missing tenant policies")


def check_database() -> None:
    """Run a short probe without borrowing an application pool slot."""
    params = _db_kwargs()
    params.update(connect_timeout=2, options="-c statement_timeout=1000")
    with closing(psycopg2.connect(**params)) as conn, conn.cursor() as cursor:
        if os.getenv("DB_TENANT_POLICIES") == "1":
            verify_runtime_role(cursor)
        else:
            cursor.execute("SELECT 1")
            cursor.fetchone()


_pool: _psycopg_pool.ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()
_pool_metrics_lock = threading.Lock()
_connections_in_use = 0
_last_pool_sample: dict[str, float] = {}
_POOL_SAMPLE_INTERVAL_SECONDS = 15


def _sample_pool(event: str, change: int, started: float) -> None:
    global _connections_in_use
    now = time.monotonic()
    with _pool_metrics_lock:
        _connections_in_use += change
        occupancy = _connections_in_use
        last = _last_pool_sample.get(event)
        if last is not None and now - last < _POOL_SAMPLE_INTERVAL_SECONDS:
            return
        _last_pool_sample[event] = now
    log.info(event, extra={"connections_in_use": occupancy, "duration_ms": round((now - started) * 1000, 1)})


def _get_or_create_pool() -> _psycopg_pool.ThreadedConnectionPool:
    """Lazy, thread-safe pool init.

    We don't build the pool at import time because (a) scripts that import this
    module for its helpers shouldn't require DB creds just to run, and (b) in
    tests we want to mock `get_connection` without ever opening a socket.
    """
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is not None:
            return _pool
        minconn = int(os.environ.get("DB_POOL_MIN", "2"))
        maxconn = int(os.environ.get("DB_POOL_MAX", "20"))
        _pool = _psycopg_pool.ThreadedConnectionPool(minconn, maxconn, **_db_kwargs())
        log.info(
            "db_pool_initialized",
            extra={"minconn": minconn, "maxconn": maxconn},
        )
        return _pool


class _PooledConnection:
    """Thin wrapper: `.close()` returns the conn to the pool.

    Everything else is forwarded via __getattr__ so callers using the full
    psycopg2 connection surface (cursor, commit, rollback, autocommit, etc.)
    don't notice the wrapping. Context-manager support mirrors psycopg2's own
    semantics (`with conn:` opens an implicit transaction block).
    """

    __slots__ = ("_pool", "_conn", "_released", "_checked_out_at")

    def __init__(self, owning_pool: _psycopg_pool.ThreadedConnectionPool, conn) -> None:
        self._pool = owning_pool
        self._conn = conn
        self._released = False
        self._checked_out_at = time.monotonic()

    def __getattr__(self, name: str):
        # Called only if the attribute is NOT on _PooledConnection itself.
        return getattr(self._conn, name)

    def __setattr__(self, name: str, value) -> None:
        # Store the wrapper's own slots here. Forward autocommit,
        # isolation_level, cursor_factory, etc. to the underlying psycopg2
        # connection so the caller contract in the module docstring (which
        # explicitly lists `autocommit`) actually holds. Without this, a plain
        # `conn.autocommit = False` raises AttributeError because __slots__
        # forbids setting unknown attributes on the wrapper.
        if name in _PooledConnection.__slots__:
            object.__setattr__(self, name, value)
        else:
            setattr(self._conn, name, value)

    def close(self) -> None:
        if self._released:
            return
        self._released = True
        try:
            self._pool.putconn(self._conn, close=self._discard_on_release())
        except Exception as exc:  # pragma: no cover — defensive
            log.error("pool_release_failed", extra={"error_type": type(exc).__name__})
        else:
            _sample_pool("db_pool_release", -1, self._checked_out_at)

    def _discard_on_release(self) -> bool:
        if self._conn.closed:
            return True
        try:
            if self._conn.info.transaction_status != TRANSACTION_STATUS_IDLE:
                self._conn.rollback()
                # psycopg2's rollback can leave an explicit BEGIN in autocommit open.
                if self._conn.info.transaction_status != TRANSACTION_STATUS_IDLE:
                    log.warning("db_pool_transaction_still_open")
                    return True
            self._conn.cursor_factory = None
            self._conn.autocommit = False
        except Exception as exc:
            log.warning("db_pool_reset_failed", extra={"error_type": type(exc).__name__})
            return True
        return False

    # psycopg2 connections support `with conn:` for transactions. Preserve that
    # by delegating to the underlying connection's context manager and keeping
    # the pool release bound to our own `close()` (caller-driven).
    def __enter__(self):
        return self._conn.__enter__()

    def __exit__(self, exc_type, exc, tb):
        return self._conn.__exit__(exc_type, exc, tb)


def get_connection(cursor_factory=None):
    """Borrow a connection from the pool.

    `cursor_factory` kept for API compatibility — callers that pass it today
    expect to be able to use `conn.cursor()` without explicitly passing the
    factory. We set it on the borrowed connection.
    """
    started = time.monotonic()
    try:
        p = _get_or_create_pool()
        conn = p.getconn()
    except Exception as exc:
        log.warning("db_pool_checkout_failed", extra={
            "error_type": type(exc).__name__, "duration_ms": round((time.monotonic() - started) * 1000, 1),
        })
        # psycopg2 also raises PoolError for a closed pool. That is an outage.
        if isinstance(exc, _psycopg_pool.PoolError) and str(exc) == "connection pool exhausted":
            raise PoolExhausted(str(exc)) from exc
        raise
    lease = _PooledConnection(p, conn)
    _sample_pool("db_pool_checkout", 1, started)
    if cursor_factory is not None:
        try:
            conn.cursor_factory = cursor_factory
        except Exception:
            lease.close()
            raise
    return lease


def get_dict_cursor(conn):
    """Return a RealDictCursor for the given connection."""
    # Works transparently whether `conn` is a raw psycopg2 conn or a
    # _PooledConnection (thanks to __getattr__).
    return conn.cursor(cursor_factory=RealDictCursor)


def close_pool() -> None:
    """Release all pooled connections. Useful in tests and on graceful shutdown."""
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.closeall()
            _pool = None
