import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

from fastapi import FastAPI
import httpx
import pytest

from src.lms_agents.routers import assignments, google_exports
from src.lms_agents.tools import assignment_events, assignment_pdf, google_integration_sync
from src.lms_agents.tools import mermaid_renderer, template_renderer


TEACHER = "00000000-0000-4000-a000-000000000001"
MATERIAL = "00000000-0000-4000-a000-000000000002"


class Cursor:
    def __init__(self, row):
        self.row = row
        self.rowcount = 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def execute(self, query, params):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()

    def fetchone(self):
        return self.row

    def close(self):
        # A real cursor has its own close. The context wrapper below keeps
        # connection state separate so closing the cursor cannot pass the test.
        pass


class Connection:
    def __init__(self, row):
        self.row = row
        self.closed = False

    def cursor(self, **kwargs):
        return Cursor(self.row)

    def close(self):
        self.closed = True


def client_for(router_module):
    app = FastAPI()
    app.include_router(router_module.router)
    app.dependency_overrides[router_module.require_teacher] = lambda: TEACHER
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def test_assignment_pdf_releases_db_before_render_and_preserves_variant_ownership(monkeypatch):
    row = {"teacher_id": TEACHER, "visibility": "public", "status": "complete", "title": "Worksheet",
           "version": 1, "file_paths": {"student_html": "<p>Question</p>"}, "output_template_id": "worksheet"}
    leases = []

    def lookup():
        lease = Connection(row)
        leases.append(lease)
        return lease

    def render(assignment_id, stored, variant, **kwargs):
        assert all(lease.closed for lease in leases)
        return {"variant": variant, "version": 1, "url": "https://example.test/worksheet.pdf", "cached": False}

    monkeypatch.setattr(assignments, "_pool_get_connection", lookup)
    monkeypatch.setattr(assignment_pdf, "ensure_pdf", render)
    monkeypatch.setattr(assignment_events, "record", lambda *args, **kwargs: None)

    async def requests():
        async with client_for(assignments) as client:
            response = await client.get(f"/assignments/{MATERIAL}/pdf")
            assert response.status_code == 200
            assert response.json()["pdf_url"] == "https://example.test/worksheet.pdf"
            row["teacher_id"] = "someone-else"
            assert (await client.get(f"/assignments/{MATERIAL}/pdf?variant=teacher")).status_code == 403

    asyncio.run(requests())
    assert all(lease.closed for lease in leases)


def test_drive_docs_releases_lease_before_export_and_preserves_ownership(monkeypatch):
    from src.lms_agents.tools import assignment_docx

    row = {"teacher_id": TEACHER, "status": "complete", "title": "Worksheet", "version": 1,
           "output_template_id": "worksheet", "key_corrections": {"1": "revised"}}
    leases = []
    uploads = []

    def lookup():
        lease = Connection(row)
        leases.append(lease)
        return lease

    def render(assignment_id, stored, variant):
        assert all(lease.closed for lease in leases)
        assert stored["key_corrections"] == {"1": "revised"}
        return b"fixture docx"

    async def upload(*args, **kwargs):
        assert all(lease.closed for lease in leases)
        uploads.append(kwargs)
        return {"url": "https://example.test/document"}

    monkeypatch.setattr(google_exports, "get_connection", lookup)
    monkeypatch.setattr(google_exports.connections, "require_provider", lambda provider: None)
    monkeypatch.setattr(google_exports.exports, "drive_subject", lambda teacher: "account")
    monkeypatch.setattr(google_exports.exports, "existing", lambda *args, **kwargs: None)
    monkeypatch.setattr(google_exports.exports, "upload_office_file", upload)
    monkeypatch.setattr(assignment_docx, "docx_bytes_cached", render)
    monkeypatch.setattr(assignment_events, "record", lambda *args, **kwargs: None)

    async def requests():
        async with client_for(google_exports) as client:
            payload = {"kind": "doc", "assignment_id": MATERIAL}
            assert (await client.post("/google-exports", json=payload)).status_code == 200
            row["teacher_id"] = "someone-else"
            assert (await client.post("/google-exports", json=payload)).status_code == 404

    asyncio.run(requests())
    assert len(uploads) == 1
    assert all(lease.closed for lease in leases)


def test_existing_classroom_draft_is_returned_before_rendering_pdf(monkeypatch):
    existing = {"status": "created", "id": "existing"}
    google = {"revision": "current", "google_subject": "account"}

    async def api_for(*args, **kwargs):
        return type("FakeAPI", (), {})()

    def render(*args):
        pytest.fail("An existing draft does not need another PDF render")

    monkeypatch.setattr(google_integration_sync, "_draft_context", lambda *args: (google, google, {"version": 1}))
    monkeypatch.setattr(google_integration_sync, "api_for", api_for)
    monkeypatch.setattr(google_integration_sync, "_student_pdf", render)
    monkeypatch.setattr(google_integration_sync, "_reserve_draft", lambda *args, **kwargs: existing)
    result = asyncio.run(google_integration_sync.create_draft(TEACHER, MATERIAL, "course", "Title", "pdf"))
    assert result == existing


def test_parallel_worksheet_renders_keep_their_own_theme(monkeypatch):
    simultaneous = Barrier(2)
    monkeypatch.setattr(mermaid_renderer, "warm", lambda content, theme: simultaneous.wait(timeout=3))

    def render(theme):
        return template_renderer.render_template("worksheet", {"title": theme, "questions": []}, theme=theme)

    with ThreadPoolExecutor(max_workers=2) as workers:
        blue = workers.submit(render, "modern_clean")
        green = workers.submit(render, "nature_earth")
    assert "--t-primary: #F97316" in blue.result()
    assert "--t-primary: #059669" in green.result()


@pytest.mark.parametrize("class_print,metrics_checkout_fails,metadata_checkout_fails", [
    (False, False, False), (True, False, False), (True, True, False), (False, False, True),
])
def test_coded_pdf_reserves_codes_and_releases_db_before_render(monkeypatch, class_print, metrics_checkout_fails, metadata_checkout_fails):
    from src.lms_agents.routers import scan_batches
    from src.lms_agents.tools import lulia_watchers, sheet_codes, storage

    row = {"teacher_id": TEACHER, "status": "complete", "title": "Worksheet", "version": 1,
           "file_paths": {"student_html": "<p>Question</p>"}, "output_template_id": "worksheet"}
    class_id = "00000000-0000-4000-a000-000000000003"
    leases, steps = [], []
    handed_off = False
    publication_attempted = False

    def lookup():
        if metrics_checkout_fails and handed_off:
            raise RuntimeError("pool exhausted after PDF storage")
        if metadata_checkout_fails and "render" in steps:
            raise RuntimeError("pool exhausted before PDF metadata")
        lease = Connection(row)
        leases.append(lease)
        return lease

    def issue(conn, **kwargs):
        assert not conn.closed
        steps.append("reserve")
        return "code"

    def render(*args, **kwargs):
        assert all(lease.closed for lease in leases)
        assert kwargs == {"redraw_grids": False}     # no coordinate grid: the stored page (Phase 183)
        steps.append("render")
        return b"%PDF-fixture"

    def stamp(pdf, copies, *args, **kwargs):
        assert pdf == b"%PDF-fixture" and copies[0]["code"] == "code"
        return pdf, {"pages": 1, "name_rect": None, "name_rects": {}, "tops": {}}

    def upload(*args, **kwargs):
        nonlocal publication_attempted
        publication_attempted = True
        assert not metadata_checkout_fails, "must not publish a PDF without scan metadata"
        assert all(lease.closed for lease in leases)
        steps.append("upload")

    def presign(*args, **kwargs):
        nonlocal handed_off
        expected = ["reserve", "render", "commit", "upload"]
        assert steps == (["commit"] + expected if class_print else expected)
        assert all(lease.closed for lease in leases)
        handed_off = True
        return "https://example.test/coded.pdf"

    monkeypatch.setattr(Connection, "commit", lambda self: steps.append("commit"), raising=False)
    monkeypatch.setattr(scan_batches, "_pool_get_connection", lookup)
    monkeypatch.setattr(scan_batches, "_assert_class_owner", lambda *args: None)
    monkeypatch.setattr(sheet_codes, "print_block", lambda row: None)
    monkeypatch.setattr(assignment_events, "record", lambda *args, **kwargs: None)
    monkeypatch.setattr(lulia_watchers, "touch_quietly", lambda *args: None)
    monkeypatch.setattr(sheet_codes, "get_connection", lookup, raising=False)
    monkeypatch.setattr(sheet_codes, "issue_code", issue)
    monkeypatch.setattr(sheet_codes, "_source_pdf", render)
    monkeypatch.setattr(sheet_codes, "stamp_pdf", stamp)
    monkeypatch.setattr(storage, "exists", lambda *args: False)
    monkeypatch.setattr(storage, "put_bytes", upload)
    monkeypatch.setattr(storage, "presigned_get", presign)

    async def request():
        async with client_for(scan_batches) as client:
            if class_print:
                response = await client.post(f"/assignments/{MATERIAL}/print", json={"class_id": class_id, "kind": "master"})
            else:
                response = await client.get(f"/assignments/{MATERIAL}/coded-pdf")
            if metadata_checkout_fails:
                assert response.status_code == 502
                assert not publication_attempted and not handed_off
            else:
                assert response.status_code == 200
                assert response.json()["pdf_url"] == "https://example.test/coded.pdf"

    asyncio.run(request())



@pytest.mark.parametrize("won_during_render", [False, True])
def test_student_slides_rechecks_receipt_and_uses_its_upload_lease(monkeypatch, won_during_render):
    from src.lms_agents.tools import slide_artwork, student_slides

    lease = Connection(None)
    steps = []
    row = {"title": "Slides", "version": 2, "content_json": {"questions": [{"question_number": 1}]}}

    def render(*args):
        assert steps == []
        steps.append("render")
        return b"pptx"

    def acquire(key):
        assert steps == ["render"]
        steps.append("lock")
        return lease

    def existing(*args, conn=None, **kwargs):
        if conn is None:
            assert steps == []
            return None
        assert conn is lease and not lease.closed
        steps.append("receipt")
        return {"url": "https://example.test/previous"} if won_during_render else None

    async def upload(*args, receipt_conn, **kwargs):
        assert receipt_conn is lease and not lease.closed
        steps.append("upload")
        return {"url": "https://example.test/new"}

    async def drive_api(*args):
        assert steps == ["render"]
        return object()

    monkeypatch.setattr(google_exports, "_student_slides_lock", acquire)
    monkeypatch.setattr(google_exports.exports, "existing", existing)
    monkeypatch.setattr(google_exports.exports, "drive_subject", lambda teacher: "account")
    monkeypatch.setattr(google_exports.exports, "api_for", drive_api)
    monkeypatch.setattr(google_exports.exports, "upload_office_file", upload)
    monkeypatch.setattr(assignment_events, "record", lambda *args, **kwargs: None)
    monkeypatch.setattr(slide_artwork, "make_cover_art", lambda *a, **k: pytest.fail("Export requested new cover art"))
    monkeypatch.setattr(student_slides, "drive_variant", lambda row: "chromebook")
    monkeypatch.setattr(student_slides, "student_slides_bytes", render)
    result = asyncio.run(google_exports._save_student_slides(TEACHER, MATERIAL, row, False, again=False))
    assert steps == (["render", "lock", "receipt"] if won_during_render else ["render", "lock", "receipt", "upload"])
    assert lease.closed
    assert result["url"] == ("https://example.test/previous" if won_during_render else "https://example.test/new")


def test_legacy_own_sheet_pdf_is_read_before_locking_its_privacy_metadata(monkeypatch):
    from src.lms_agents.routers import scan_batches
    from src.lms_agents.tools import own_sheets, sheet_codes

    row = {"teacher_id": TEACHER, "status": "complete", "title": "Old sheet", "version": 1,
           "file_paths": {"own_sheet": {"pdf_key": "legacy.pdf"}}, "output_template_id": "own_sheet"}
    leases = []

    def lookup():
        lease = Connection(row)
        leases.append(lease)
        return lease

    def read(key):
        assert key == "legacy.pdf"
        assert all(lease.closed for lease in leases)
        return b"%PDF-fixture"

    def settle(metadata, data):
        assert data == b"%PDF-fixture"
        return {**metadata, "looked": own_sheets.LOOKED, "names_all": True, "name_from": "teacher"}

    monkeypatch.setattr(Connection, "commit", lambda self: None, raising=False)
    monkeypatch.setattr(Connection, "rollback", lambda self: None, raising=False)
    monkeypatch.setattr(scan_batches, "_pool_get_connection", lookup)
    monkeypatch.setattr(own_sheets, "read_pdf", read)
    monkeypatch.setattr(own_sheets, "settle_old_names", settle)
    monkeypatch.setattr(sheet_codes, "upright", lambda pdf: pdf)
    assert scan_batches._print_source(MATERIAL, TEACHER)["title"] == "Old sheet"
    assert all(lease.closed for lease in leases)


def test_pdf_draft_revalidates_version_and_destination_after_render_before_upload(monkeypatch):
    google = {"revision": "current", "google_subject": "account"}
    steps = []

    async def api_for(*args, **kwargs):
        return type("FakeAPI", (), {})()

    def render(*args):
        steps.append("render")
        return b"%PDF-fixture"

    def stale(*args):
        steps.append("recheck")
        raise google_integration_sync.SyncError("material_changed", "Review the new version.", 409)

    async def upload(*args):
        pytest.fail("A stale draft must never upload its PDF")

    monkeypatch.setattr(google_integration_sync, "_draft_context", lambda *args: (google, google, {"version": 1}))
    monkeypatch.setattr(google_integration_sync, "api_for", api_for)
    monkeypatch.setattr(google_integration_sync, "_student_pdf", render)
    monkeypatch.setattr(google_integration_sync, "_reserve_draft", lambda *args, **kwargs: None)
    monkeypatch.setattr(google_integration_sync, "_refresh_prepared_pdf_draft", stale, raising=False)
    monkeypatch.setattr(google_integration_sync, "_upload_private_pdf", upload)
    monkeypatch.setattr(google_integration_sync, "_release_draft", lambda *args: steps.append("release"))
    with pytest.raises(google_integration_sync.SyncError) as exc:
        asyncio.run(google_integration_sync.create_draft(TEACHER, MATERIAL, "course", "Title", "pdf"))
    assert exc.value.code == "material_changed"
    assert steps == ["render", "recheck", "release"]


@pytest.mark.parametrize("pause_at", ["acquire", "record"])
def test_cancelling_student_slides_joins_the_lease_worker(monkeypatch, pause_at):
    from src.lms_agents.tools import slide_artwork, student_slides

    entered, finish = Event(), Event()
    lease = Connection(None)

    def hold_connection():
        entered.set()
        assert finish.wait(3)
        assert not lease.closed, "the worker still owns this database connection"

    def acquire(key):
        if pause_at == "acquire":
            hold_connection()
        return lease

    def persist(*args, conn, **kwargs):
        assert conn is lease
        if pause_at == "record":
            hold_connection()

    class Drive:
        async def json(self, *args, **kwargs):
            return {"id": "private-document"}

    async def drive_api(*args):
        return Drive()

    monkeypatch.setattr(google_exports, "_student_slides_lock", acquire)
    monkeypatch.setattr(google_exports.exports, "existing", lambda *args, **kwargs: None)
    monkeypatch.setattr(google_exports.exports, "drive_subject", lambda teacher: "account")
    monkeypatch.setattr(google_exports.exports, "api_for", drive_api)
    monkeypatch.setattr(google_exports.exports, "_record", persist)
    monkeypatch.setattr(slide_artwork, "make_cover_art", lambda *a, **k: pytest.fail("Export requested new cover art"))
    monkeypatch.setattr(student_slides, "drive_variant", lambda row: "chromebook")
    monkeypatch.setattr(student_slides, "student_slides_bytes", lambda *args: b"pptx")

    async def cancel_request():
        requested = asyncio.create_task(google_exports._save_student_slides(
            TEACHER, MATERIAL, {"title": "Slides", "version": 2}, False, again=False,
        ))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            requested.cancel()
            await asyncio.wait({requested}, timeout=0.05)
            assert not requested.done(), "cancellation returned before the database worker finished"
            assert not lease.closed
        finally:
            finish.set()
            with pytest.raises(asyncio.CancelledError):
                await requested
        assert lease.closed

    asyncio.run(cancel_request())



def test_drive_missing_work_releases_the_snapshot_lease_before_writing_xlsx(monkeypatch):
    from src.lms_agents.routers import gradebook
    from src.lms_agents.tools import office_sheets

    lease = Connection({"name": "Example class"})
    class_id = "00000000-0000-4000-a000-000000000003"
    rows = [{"assignment": "Reading"}]

    def write(name, snapshot, term):
        assert lease.closed
        assert (name, snapshot, term) == ("Example class", rows, "Fall")
        return b"xlsx"

    monkeypatch.setattr(google_exports, "get_connection", lambda: lease)
    monkeypatch.setattr(gradebook, "_class", lambda *args: {"name": "Example class"})
    monkeypatch.setattr(gradebook, "_term", lambda *args: ([], {"name": "Fall"}))
    monkeypatch.setattr(gradebook.gb, "load", lambda *args: {"fixture": "snapshot"})
    monkeypatch.setattr(gradebook.gb, "missing_rows", lambda snapshot: rows)
    monkeypatch.setattr(office_sheets, "missing_work_xlsx", write)
    request = google_exports.ExportRequest(kind="sheet", sheet="missing", class_id=class_id)
    assert google_exports._class_sheet(request, TEACHER) == (b"xlsx", "Example class missing work - Fall")


def test_print_checks_empty_roster_under_authorized_class_lock(monkeypatch):
    from src.lms_agents.routers import scan_batches
    from src.lms_agents.tools import sheet_codes

    row = {"teacher_id": TEACHER, "status": "complete", "name": "Example class"}
    lease = Connection(row)
    class_id = "00000000-0000-4000-a000-000000000003"
    seeded, locked = [], False

    def owner(conn, requested_class, teacher, *, lock=False):
        nonlocal locked
        assert (conn, requested_class, teacher, lock) == (lease, class_id, TEACHER, True)
        locked = True

    def roster(conn, requested_class):
        assert locked
        return []

    def query(self, sql, params):
        if "INSERT INTO students" in sql:
            assert locked
            seeded.append(params[1])

    monkeypatch.setattr(scan_batches, "_print_source", lambda *args: row)
    monkeypatch.setattr(scan_batches, "_pool_get_connection", lambda: lease)
    monkeypatch.setattr(scan_batches, "_assert_class_owner", owner)
    monkeypatch.setattr(sheet_codes, "roster", roster)
    monkeypatch.setattr(sheet_codes, "print_block", lambda row: None)
    monkeypatch.setattr(Connection, "commit", lambda self: None, raising=False)
    monkeypatch.setattr(Cursor, "execute", query)
    body = scan_batches.PrintIn(class_id=class_id, kind="master", student_count=2)
    scan_batches._prepare_class_print(MATERIAL, class_id, TEACHER, body)
    assert seeded == [1, 2]


def test_missing_work_download_closes_lease_before_xlsx_and_checks_owner(monkeypatch):
    from src.lms_agents.routers import gradebook
    from src.lms_agents.tools import office_sheets

    class_id = "00000000-0000-4000-a000-000000000003"
    row = {"teacher_id": TEACHER, "name": "Example class"}
    leases = []
    renders = []

    def lookup():
        lease = Connection(row)
        leases.append(lease)
        return lease

    def render(name, rows, term):
        assert all(lease.closed for lease in leases)
        renders.append((name, rows, term))
        return b"fixture xlsx"

    monkeypatch.setattr(gradebook, "_pool_get_connection", lookup)
    monkeypatch.setattr(gradebook.gb, "terms_for", lambda cur, teacher: [{"term_id": "fall", "name": "Fall"}])
    monkeypatch.setattr(gradebook.gb, "load", lambda *args: {"snapshot": True})
    monkeypatch.setattr(gradebook.gb, "missing_rows", lambda snapshot: [{"assignment": "Reading"}])
    monkeypatch.setattr(office_sheets, "missing_work_xlsx", render)

    async def request():
        path = f"/gradebook/classes/{class_id}/missing.xlsx?term_id=fall"
        async with client_for(gradebook) as client:
            response = await client.get(path)
            assert response.status_code == 200
            assert response.content == b"fixture xlsx"
            assert response.headers["content-type"] == gradebook.XLSX_MIME
            assert response.headers["content-disposition"] == 'attachment; filename="Example class missing work - Fall.xlsx"'
            row["teacher_id"] = "someone-else"
            assert (await client.get(path)).status_code == 403

    asyncio.run(request())
    assert renders == [("Example class", [{"assignment": "Reading"}], "Fall")]
    assert all(lease.closed for lease in leases)
