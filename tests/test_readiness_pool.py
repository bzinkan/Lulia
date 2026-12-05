"""Readiness and application connection pool regressions."""
import asyncio
from concurrent.futures import Future
from contextlib import ExitStack, closing
from threading import Event, Lock

import httpx
import pytest
from anyio import to_thread
from fastapi import FastAPI, Response
from psycopg2.extensions import TRANSACTION_STATUS_IDLE
from psycopg2.extras import RealDictCursor
from psycopg2.pool import PoolError

from src.lms_agents.main import app
from src.lms_agents.tools import db


@pytest.fixture()
def application_pool(monkeypatch, request):
    options = db._db_kwargs()
    options["connect_timeout"] = 2
    pool = db._psycopg_pool.ThreadedConnectionPool(1, getattr(request, "param", 1), **options)
    monkeypatch.setattr(db, "_pool", pool)
    try:
        yield
    finally:
        pool.closeall()


@pytest.mark.parametrize("autocommit", [False, True])
def test_pool_restores_connection_settings_before_reuse(application_pool, autocommit):
    with closing(db.get_connection()) as conn:
        backend_pid = conn.get_backend_pid()
        conn.cursor_factory = RealDictCursor
        conn.autocommit = autocommit
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 AS value")
            assert cursor.fetchone()["value"] == 1

    with closing(db.get_connection()) as conn, conn.cursor() as cursor:
        assert conn.get_backend_pid() == backend_pid
        assert conn.autocommit is False
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)


def test_pool_does_not_reuse_a_connection_left_in_an_explicit_transaction(application_pool):
    with closing(db.get_connection()) as conn:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("BEGIN READ ONLY")

    with closing(db.get_connection()) as conn:
        assert conn.info.transaction_status == TRANSACTION_STATUS_IDLE


def test_readiness_does_not_need_an_application_pool_slot(application_pool):
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with closing(db.get_connection()):
                with pytest.raises(PoolError):
                    db.get_connection()
                ready = await client.get("/ready")
                assert ready.status_code == 200
                assert ready.json() == {"status": "ready"}

    asyncio.run(run())


@pytest.mark.parametrize("application_pool", [15], indirect=True)
def test_probes_respond_during_simultaneous_pool_and_worker_saturation(application_pool):
    traffic = FastAPI()
    all_workers_busy = Event()
    release_workers = Event()
    lock = Lock()
    active_workers = 0

    @traffic.get("/borrow-connection")
    def try_db():
        nonlocal active_workers
        try:
            with closing(db.get_connection()) as conn, conn.cursor() as cursor:
                cursor.execute("SELECT 1")
            status = 200
        except PoolError:
            status = 503
        with lock:
            active_workers += 1
            if active_workers == 40:
                all_workers_busy.set()
        release_workers.wait(8)
        return Response(status_code=status)

    traffic.mount("/", app)

    async def run():
        to_thread.current_default_thread_limiter().total_tokens = 40
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=traffic), base_url="http://test") as client:
            with ExitStack() as held:
                for _ in range(15):
                    held.enter_context(closing(db.get_connection()))
                requests = asyncio.gather(*(client.get("/borrow-connection") for _ in range(45)))
                try:
                    assert await asyncio.to_thread(all_workers_busy.wait, 4)
                    health, ready = await asyncio.wait_for(
                        asyncio.gather(client.get("/health"), client.get("/ready")), timeout=4.5,
                    )
                    assert health.status_code == 200
                    assert ready.status_code == 200
                    assert not requests.done()
                finally:
                    release_workers.set()
                    overloaded = await requests
                assert len(overloaded) == 45
                assert all(response.status_code == 503 for response in overloaded)

    asyncio.run(run())


def test_slow_readiness_keeps_health_responsive_and_shares_the_probe(monkeypatch):
    started = Event()
    released = Event()
    closed = Event()
    connections = []

    class ProbeCursor:
        def execute(self, sql):
            assert sql == "SELECT 1"
            if len(connections) == 1:
                started.set()
                released.wait(1.5)

        def fetchone(self):
            return (1,)

        def close(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_error):
            self.close()

    class ProbeConnection:
        def cursor(self):
            return ProbeCursor()

        def close(self):
            closed.set()

    def connect(**_options):
        conn = ProbeConnection()
        connections.append(conn)
        return conn

    monkeypatch.setattr(db.psycopg2, "connect", connect)
    monkeypatch.setattr(db, "get_connection", connect)
    monkeypatch.setattr("src.lms_agents.main._READINESS_RESPONSE_TIMEOUT", 0.1, raising=False)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            first = asyncio.create_task(client.get("/ready"))
            try:
                assert await asyncio.to_thread(started.wait, 1)
                health = await client.get("/health")
                assert health.status_code == 200
                assert not closed.is_set(), "a stalled database probe held up liveness"
                second = await client.get("/ready")
                assert second.status_code == 503
                assert second.json() == {"status": "not_ready"}
                assert (await first).status_code == 503
                assert len(connections) == 1
            finally:
                released.set()
                await first
            assert await asyncio.to_thread(closed.wait, 1)
            assert (await client.get("/ready")).status_code == 200

    asyncio.run(run())


def test_readiness_reuses_the_waiter_per_loop_and_replaces_it_after_recovery(monkeypatch):
    class ObservedProbe(Future):
        callbacks_added = 0

        def add_done_callback(self, callback):
            self.callbacks_added += 1
            return super().add_done_callback(callback)

    stalled, recovered = ObservedProbe(), ObservedProbe()
    recovered.set_result(True)
    submissions = iter((stalled, recovered))

    class ProbeExecutor:
        def submit(self, check):
            return next(submissions)

    monkeypatch.setattr("src.lms_agents.main._readiness_check", None)
    monkeypatch.setattr("src.lms_agents.main._readiness_executor", ProbeExecutor())
    monkeypatch.setattr("src.lms_agents.main._READINESS_RESPONSE_TIMEOUT", 0.1)

    async def run(*, recover=False):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            replies = await asyncio.gather(*(client.get("/ready") for _ in range(12)))
            assert all(reply.status_code == 503 and reply.json() == {"status": "not_ready"} for reply in replies)
            if recover:
                stalled.set_result(False)
                ready = await client.get("/ready")
                assert ready.status_code == 200
                assert ready.json() == {"status": "ready"}

    asyncio.run(run())
    assert stalled.callbacks_added == 1
    asyncio.run(run(recover=True))
    assert stalled.callbacks_added == 2
    assert recovered.callbacks_added == 1


def test_pool_samples_occupancy_and_reports_exhaustion(application_pool, monkeypatch, caplog):
    monkeypatch.setattr(db, "_last_pool_sample", {}, raising=False)
    with caplog.at_level("INFO", logger=db.__name__):
        for _ in range(2):
            with closing(db.get_connection()):
                with pytest.raises(PoolError):
                    db.get_connection()

    events = [record for record in caplog.records if record.name == db.__name__]
    checkout, = [record for record in events if record.msg == "db_pool_checkout"]
    release, = [record for record in events if record.msg == "db_pool_release"]
    assert checkout.connections_in_use == 1
    assert checkout.duration_ms >= 0
    assert release.connections_in_use == 0
    assert release.duration_ms >= 0
    failures = [record for record in events if record.msg == "db_pool_checkout_failed"]
    assert len(failures) == 2
    assert all(record.error_type == "PoolError" for record in failures)
