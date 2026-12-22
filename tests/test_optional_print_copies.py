"""Alternate print layouts and supports must never displace a class's selected assignment."""
from contextlib import closing
from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.main import app
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.lulia_watchers import _sheets_for_day
from tests.test_print_for_class import _sql
from tests.test_scan_batches import _auth, _new_assignment, _new_class, _register


DAY = "2031-04-15"


def _class_lists(client, cid):
    def read(path, **params):
        response = client.get("/api/v1/" + path, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    base = f"class-folders/{cid}"
    results = {
        "print": [m for d in read(f"{base}/printable")["lessons"] for m in d["sheets"]],
        "lessons": [m for d in read(f"{base}/lessons")["lessons"] for m in d["materials"]],
        "materials": read(f"{base}/materials")["items"],
        "calendar": read("teacher-calendar/days", start=DAY, end=DAY, class_id=cid)["days"][0]["materials"],
    }
    return {name: [m["assignment_id"] for m in items] for name, items in results.items()}


@pytest.mark.parametrize("variant", ["compact", "support"])
def test_optional_copy_stays_available_without_becoming_the_class_default(variant):
    owner = _register(f"print-alt-{variant}")
    cid, other = _new_class(owner), _new_class(owner)
    tid = owner["teacher_id"]
    client = TestClient(app, headers=_auth(owner))
    template = "homework_packet" if variant == "compact" else "worksheet"

    def sheet(parent=None, *, version=1, renderer="python", order=None, day=None):
        aid = _new_assignment(tid, cid, template)
        _sql("""UPDATE assignments SET status='complete', version=%s, source_assignment_id=%s,
                  assigned_date=%s, renderer=%s, work_order=%s WHERE assignment_id=%s""",
             version, parent, day, renderer, Json(order or {}), aid)
        return aid

    main = sheet(day=DAY)
    if variant == "compact":
        alt = sheet(main, version=2, renderer="compact", order={"compact_review": "checked"})
        label = "One-page copy"
    else:
        # A generated week support copy inherits the day and matches its parent's version.
        alt = sheet(main, day=DAY, order={"week_version_profile": "ell_beginner"})
        label = "Support copy"

    def assert_default(class_id, expected):
        for name, choices in _class_lists(client, class_id).items():
            assert choices == [expected], (name, choices)

    assert_default(cid, main)
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        reminders = _sheets_for_day(cur, tid, [cid], date.fromisoformat(DAY))
        assert [item["assignment_id"] for item in reminders[cid]] == [main]
    result = client.get("/api/v1/library/work", params={"class_id": cid})
    assert result.status_code == 200
    materials = {m["id"]: m for m in result.json()["items"]}
    assert label in materials[alt]["label"] and label not in materials[main]["label"]
    assert "ell_beginner" not in result.text
    # The alternate remains openable and can still be specifically reused in another period.
    assert client.get(f"/api/v1/assignments/{alt}").status_code == 200
    response = client.post(f"/api/v1/assignments/{alt}/use-in-class", json={"class_id": other, "assigned_date": DAY})
    assert response.status_code == 200, response.text
    assert_default(other, alt)
    # An actual edit should still advance the main class's sheet only.
    revision = sheet(main, version=3)
    assert_default(cid, revision)
    assert_default(other, alt)

    # Record a real print of the alternate without marking the main version as printed.
    _sql("""INSERT INTO sheet_codes (code, teacher_id, class_id, assignment_id, version)
            VALUES (%s,%s,%s,%s,%s)""", uuid4().hex[:10].upper(), tid, cid, alt, 2 if variant == "compact" else 1)
    folder = f"/api/v1/class-folders/{cid}"
    printed = {item["assignment_id"]: item for item in client.get(f"{folder}/materials").json()["items"]}
    assert set(printed) == {revision, alt}
    assert printed[alt]["printed"] and label in printed[alt]["title"]
    defaults = client.get(f"{folder}/printable").json()["lessons"][0]["sheets"]
    assert [(m["assignment_id"], m["printed_at"]) for m in defaults] == [(revision, None)]
