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
from contextlib import closing
from typing import Any

import psycopg2
from psycopg2 import pool as _psycopg_pool
from psycopg2.extensions import TRANSACTION_STATUS_IDLE
from psycopg2.extras import RealDictCursor

log = logging.getLogger(__name__)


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
    return kwargs


def check_database() -> None:
    """Run a short probe without borrowing an application pool slot."""
    params = _db_kwargs()
    params.update(connect_timeout=2, options="-c statement_timeout=1000")
    with closing(psycopg2.connect(**params)) as conn, conn.cursor() as cursor:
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
