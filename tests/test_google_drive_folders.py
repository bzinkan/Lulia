"""Google Drive sources retain only files visible to the teacher-authorized app."""
import asyncio
from types import SimpleNamespace

import httpx
import pytest

from src.lms_agents.tools import google_integration_sync as sync


def test_existing_drive_files_refresh_after_heading_parser_upgrade(monkeypatch):
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    migration = ScriptDirectory.from_config(Config("alembic.ini")).get_revision("0028_drive_source_folders").module
    with sync.transaction() as cur:
        cur.execute("""CREATE TEMP TABLE google_integration_sources
                       (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), provider TEXT, version TEXT,
                        data JSONB, last_success_at TIMESTAMPTZ) ON COMMIT DROP""")
        cur.execute("""INSERT INTO google_integration_sources (provider,version,data,last_success_at)
                       VALUES ('drive','5','{"lessons": []}','2026-11-23'),
                              ('classroom','9','{}','2026-11-23')""")
        monkeypatch.setattr(migration.op, "execute", cur.execute)
        migration.upgrade()
        cur.execute("""SELECT provider,version,data,last_success_at::date AS last_check,directly_selected
                       FROM google_integration_sources ORDER BY provider""")
        classroom, drive = cur.fetchall()
        assert classroom["version"] == "9"
        assert drive["version"] is None
        assert drive["data"] == {"lessons": []} and str(drive["last_check"]) == "2026-11-23"
        assert drive["directly_selected"]


class FolderDrive:
    folder_mime = "application/vnd.google-apps.folder"

    def __init__(self):
        self.members = ["guide", "sheet"]
        self.downloads = []
        self.metadata = {key: {"id": key, "name": key, "version": "1", "mimeType": mime}
                         for key, mime in (("folder", self.folder_mime), ("guide", sync.DRIVE_DOC),
                                           ("sheet", sync.DRIVE_SHEET), ("other", sync.DRIVE_DOC))}
        self.list_error = False

    async def json(self, method, url, params):
        assert method == "GET"
        file_id = url.rsplit("/", 1)[1]
        return {**self.metadata[file_id], "parents": ["folder"] if file_id in self.members else []}

    async def pages(self, url, key, params):
        assert url == f"{sync.DRIVE}/files"
        assert key == "files"
        assert "'folder' in parents" in params["q"]
        assert "trashed = false" in params["q"]
        if self.list_error:
            raise sync.SyncError("incomplete_search", "Google returned a partial listing.", 502)
        return [self.metadata[file_id] for file_id in self.members]

    async def request(self, method, url, params):
        file_id = url.split("/")[-2]
        self.downloads.append(file_id)
        return httpx.Response(200, text=(
            "unit,title,objective,periods\nWater cycle,Evaporation,Observe water,1"
            if file_id == "sheet" else "# Lesson 1: Water cycle\n2026-11-24 5.NF.1"))


@pytest.mark.parametrize("unlink_after", ["metadata", "export"])
def test_unlink_during_folder_refresh_stops_further_reads_and_stale_writes(monkeypatch, unlink_after):
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("folder-unlink")
    teacher_id, class_id = teacher["teacher_id"], _new_class(teacher)
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher_id)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")
    folder_meta = {"id": "folder", "name": "Folder", "mimeType": sync.DRIVE_FOLDER}
    file_meta = {"id": "guide", "name": "Guide", "mimeType": sync.DRIVE_DOC, "parents": ["folder"], "version": "3"}
    reads = []
    armed = False

    def google(request):
        path = request.url.path.rsplit("/", 1)[1]
        if path == "folder":
            return httpx.Response(200, json=folder_meta)
        if path == "files":
            return httpx.Response(200, json={"files": [file_meta]})
        stage = {"guide": "metadata", "export": "export"}[path]
        if armed:
            reads.append(stage)
            if stage == unlink_after:
                sync.remove_source(teacher_id, folder["id"])
        if stage == "export":
            return httpx.Response(200, text="# Lesson 1: Rainfall")
        return httpx.Response(200, json=file_meta)

    async def fake_api(*_args, **_kwargs):
        return sync.GoogleAPI("fixture")

    monkeypatch.setattr(sync, "api_for", fake_api)
    monkeypatch.setattr(sync, "httpx", SimpleNamespace(
        AsyncClient=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(google), **kw),
        Response=httpx.Response, HTTPError=httpx.HTTPError,
    ))
    folder = asyncio.run(sync.add_source(teacher_id, "drive", class_id, "folder"))
    if unlink_after == "export":
        # The source record survives removing the folder because it also has
        # an independent link. A stale write would still find its primary key.
        asyncio.run(sync.add_source(teacher_id, "drive", class_id, "guide"))
    armed = True
    result = asyncio.run(sync.refresh_sources(teacher_id, "drive"))
    remaining = sync.list_sources(teacher_id)
    if unlink_after == "metadata":
        assert reads == ["metadata"]
        assert remaining == []
    else:
        assert reads == ["metadata", "export"]
        assert len(remaining) == 1 and remaining[0]["drive_folder_id"] is None
        assert remaining[0]["version"] is None and remaining[0]["last_success_at"] is None
        assert sync.recommendations(teacher_id, class_id) == []
    assert result == {"updated": 1, "failed": 0}


def test_picker_metadata_accepts_folders_without_exporting_them():
    drive = FolderDrive()
    folder = sync.drive_file(drive.metadata["folder"])
    assert folder["mime_type"] == drive.folder_mime
    assert sync.drive_file(drive.metadata["guide"])["mime_type"] == sync.DRIVE_DOC
    with pytest.raises(sync.SyncError):
        sync.drive_file({"id": "shortcut", "mimeType": "application/vnd.google-apps.shortcut"})


def test_truncated_google_listing_is_not_treated_as_authoritative(monkeypatch):
    api = sync.GoogleAPI("fake")

    async def partial(*_args, **_kwargs):
        return {"files": [], "incompleteSearch": True}

    monkeypatch.setattr(api, "json", partial)
    with pytest.raises(sync.SyncError) as error:
        asyncio.run(api.pages(f"{sync.DRIVE}/files", "files", {}))
    assert error.value.code == "incomplete_search"


def test_folder_sources_through_authenticated_routes(monkeypatch):
    from fastapi.testclient import TestClient

    from src.lms_agents.main import app
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, unrelated = _register("folder-owner"), _register("other-folder-owner")
    class_id = _new_class(teacher)
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""",
         teacher["teacher_id"])
    base = "/api/v1/integrations/google"
    drive = FolderDrive()
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")

    async def fake_api(teacher_id, provider, **_kwargs):
        assert teacher_id == teacher["teacher_id"] and provider == "drive"
        return drive

    monkeypatch.setattr(sync, "api_for", fake_api)
    client = TestClient(app, headers=_auth(teacher))

    def select(file_id):
        result = client.put(f"{base}/drive/sources", json={"class_id": class_id, "external_id": file_id})
        assert result.status_code == 200, result.text
        return result.json()["source"]

    def sources():
        return {row["external_id"]: row for row in client.get(f"{base}/sources").json()["sources"]}

    def refresh(source):
        result = client.post(f"{base}/sources/{source['id']}/refresh")
        assert result.status_code == 200, result.text
        return result.json()

    folder = select("folder")
    assert folder["kind"] == "folder" and folder["folder_file_count"] == 0
    standalone = select("other")
    assert standalone["kind"] == "file" and standalone["directly_selected"]
    assert refresh(standalone)["updated"] == 1
    assert drive.downloads == ["other"]

    # An empty but authorized folder stays linked. An unrelated teacher cannot
    # learn about it or initiate a read on the original teacher's credentials.
    drive.members = []
    assert refresh(folder) == {"updated": 1, "failed": 0}
    assert client.post(f"{base}/sources/{folder['id']}/refresh", headers=_auth(unrelated)).status_code == 404
    assert client.get(f"{base}/sources", headers=_auth(unrelated)).json()["sources"] == []
    drive.members = ["guide", "sheet"]
    assert refresh(folder) == {"updated": 3, "failed": 0}
    eligible = sources()
    assert eligible["folder"]["folder_file_count"] == 2
    for name in drive.members:
        assert eligible[name]["drive_folder_id"] == folder["id"] and not eligible[name]["directly_selected"]
    assert eligible["sheet"]["has_pacing"]
    preview = client.get(f"{base}/sources/{eligible['sheet']['id']}/pacing")
    assert preview.json()["preview"]["units"][0]["lessons"][0]["title"] == "Evaporation"
    suggestions = client.get(f"{base}/recommendations", params={"class_id": class_id}).json()["recommendations"]
    guide = next(row for row in suggestions if row["source_id"] == eligible["guide"]["id"])
    assert "Water cycle" in guide["detail"] and "Water cycle" not in guide["planner_note"]
    assert sorted(drive.downloads) == ["guide", "other", "sheet"]
    assert refresh(folder)["updated"] == 3
    assert sorted(drive.downloads) == ["guide", "other", "sheet"]

    # Losing one listing must not erase the last complete set. Successfully
    # listing a smaller set on a later check removes files that moved away.
    drive.list_error = True
    assert refresh(folder) == {"updated": 0, "failed": 1}
    assert sources()["guide"]["error"] == "incomplete_search"
    drive.list_error = False
    drive.members = ["sheet"]
    assert refresh(folder)["updated"] == 2
    assert "guide" not in sources()
    sheet = sources()["sheet"]
    assert sheet["id"] == eligible["sheet"]["id"] and not sheet["error"]
    assert client.delete(f"{base}/sources/{sheet['id']}").status_code == 409

    # Directly selecting a child preserves its identity and review history when
    # the folder is unlinked. Other children leave with the folder.
    assert select("sheet")["id"] == sheet["id"]
    drive.members = ["sheet", "guide"]
    assert refresh(folder)["updated"] == 3
    assert client.delete(f"{base}/sources/{folder['id']}").status_code == 204
    remaining = sources()
    assert set(remaining) == {"sheet", "other"}
    assert remaining["sheet"]["directly_selected"] and remaining["sheet"]["drive_folder_id"] is None
