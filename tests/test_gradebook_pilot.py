"""Run auth and the XLSX export through ASGI without an external database."""
import io
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event, get_ident

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from psycopg2 import OperationalError
from psycopg2.pool import PoolError

from src.lms_agents.routers import class_folder
from src.lms_agents.tools import account_access, auth, db, office_sheets

TEACHER = "00000000-0000-0000-0000-000000000001"
XLSX_URL = "/class-folders/00000000-0000-0000-0000-000000000002/gradebook.xlsx"


@pytest.fixture
def client():
    account_access.clear()
    app = FastAPI()
    app.include_router(class_folder.router)

    @app.get("/teacher")
    async def teacher_route(teacher_id: str = Depends(auth.require_teacher)):
        return {"teacher_id": teacher_id, "event_loop_thread": get_ident()}

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    account_access.clear()


@pytest.fixture
def bearer():
    token = auth.make_token(TEACHER, "teacher@example.test")
    return {"Authorization": f"Bearer {token}"}


class UnavailablePool:
    def __init__(self, error):
        self.error = error

    def getconn(self):
        raise self.error


@pytest.mark.parametrize(("error", "status"), [
    (PoolError("connection pool exhausted"), 503),
    (PoolError("connection pool is closed"), 200),
    (OperationalError("database unreachable"), 200),
])
def test_account_lookup_reports_only_pool_saturation(client, bearer, monkeypatch, error, status):
    monkeypatch.setattr(db, "_pool", UnavailablePool(error))
    response = client.get("/teacher", headers=bearer)
    assert response.status_code == status
    if status == 200:
        assert response.json()["teacher_id"] == TEACHER


@pytest.mark.parametrize(("status", "expected", "detail"), [
    ("suspended", 403, "account_suspended"),
    ("active", 401, "session_ended"),
])
def test_gradebook_still_requires_a_current_account_session(
    client, bearer, monkeypatch, status, expected, detail
):
    state = account_access.AccountState(status, int(time.time()) + 60)
    monkeypatch.setattr(auth, "account_state", lambda _: state)
    response = client.get(XLSX_URL, headers=bearer)
    assert response.status_code == expected
    assert response.json()["detail"] == detail


def test_account_lookup_runs_off_the_event_loop(client, bearer, monkeypatch):
    reader_threads = []

    def active_account(teacher_id):
        reader_threads.append(get_ident())
        return account_access.AccountState("active")

    monkeypatch.setattr(auth, "account_state", active_account)
    response = client.get("/teacher", headers=bearer)
    assert response.status_code == 200
    assert reader_threads and reader_threads[0] != response.json()["event_loop_thread"]


class AccountLookup:
    def __init__(self, row, snapshot_taken, resume):
        self.row = row
        self.snapshot_taken = snapshot_taken
        self.resume = resume

    def cursor(self):
        return self

    def execute(self, _sql, _args):
        pass

    def fetchone(self):
        if self.snapshot_taken is not None:
            self.snapshot_taken.set()
            assert self.resume.wait(timeout=5), "the old lookup was not released"
        return self.row

    def commit(self):
        pass

    def close(self):
        pass


@pytest.mark.parametrize("invalidate_all", [False, True])
def test_invalidated_account_lookup_cannot_restore_the_old_status(monkeypatch, invalidate_all):
    account_access.clear()
    snapshot_taken, resume = Event(), Event()
    queries = iter([
        AccountLookup(("active", None), snapshot_taken, resume),
        AccountLookup(("suspended", 100), None, None),
    ])
    monkeypatch.setattr(account_access, "get_connection", lambda: next(queries))

    try:
        with ThreadPoolExecutor(max_workers=1) as thread:
            in_flight = thread.submit(account_access.account_state, TEACHER)
            try:
                assert snapshot_taken.wait(timeout=5)
                if invalidate_all:
                    account_access.clear()
                else:
                    account_access.forget(TEACHER)
            finally:
                resume.set()
            assert in_flight.result(timeout=5) == account_access.AccountState("suspended", 100)
        assert account_access.account_state(TEACHER) == account_access.AccountState("suspended", 100)
    finally:
        account_access.clear()


@pytest.mark.parametrize(("error", "status"), [
    (PoolError("connection pool exhausted"), 503),
    (PoolError("connection pool is closed"), 500),
    (OperationalError("database unreachable"), 500),
])
def test_gradebook_export_reports_only_pool_saturation(client, bearer, monkeypatch, error, status):
    monkeypatch.setattr(auth, "account_state", lambda _: account_access.AccountState("active"))
    monkeypatch.setattr(db, "_pool", UnavailablePool(error))
    assert client.get(XLSX_URL, headers=bearer).status_code == status


def test_gradebook_returns_the_connection_before_rendering_the_workbook(client, bearer, monkeypatch):
    connection_closed = Event()
    render_threads = []

    class Connection:
        def close(self):
            connection_closed.set()

    def load_data(conn, _class_id, teacher_id):
        assert teacher_id == TEACHER
        return {"name": "Math"}, [{"student_id": "s1", "class_number": 2, "display_name": "Ava"}], [], {}

    render_workbook = office_sheets.gradebook_xlsx

    def render(name, head, rows):
        assert connection_closed.is_set()
        render_threads.append(get_ident())
        return render_workbook(name, head, rows)

    monkeypatch.setattr(auth, "account_state", lambda _: account_access.AccountState("active"))
    monkeypatch.setattr(class_folder, "_pool_get_connection", Connection)
    monkeypatch.setattr(class_folder, "_gradebook_data", load_data)
    monkeypatch.setattr(office_sheets, "gradebook_xlsx", render)
    loop_thread = client.get("/teacher", headers=bearer).json()["event_loop_thread"]
    response = client.get(XLSX_URL, headers=bearer)
    assert response.status_code == 200
    assert render_threads and render_threads[0] != loop_thread
    assert response.headers["content-disposition"] == 'attachment; filename="Math gradebook.xlsx"'
    worksheet = load_workbook(io.BytesIO(response.content)).active
    assert worksheet.title == "Math"
    assert (worksheet["A2"].value, worksheet["B2"].value) == (2, "Ava")
