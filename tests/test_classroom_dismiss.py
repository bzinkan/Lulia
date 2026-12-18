"""Dismiss exactly the Classroom notices a teacher saw, without grading any work."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from psycopg2.extras import Json

from tests.test_classroom_forms import ALL_RIGHT, _response
from tests.test_classroom_watch import _due, _poll, _today, _turn
from tests.test_classroom_work import (
    BASE, _approve, _book_cells, _copy, _detail, _full, _grade, _kid, _post_slides, _row, _sql,
    no_judge, room,  # noqa: F401
)
from tests.test_form_watch import _enable_forms, _list, _poll as _poll_form, _quiz, _sent
from tests.test_scan_batches import _new_assignment, _new_class, _register
from tests.test_slides_watch import _consent


def _alerts(room):
    notices = _today(room)["classroom_alerts"]
    for notice in notices:
        assert str(UUID(notice["version"])) == notice["version"]
    return notices


def _dismiss(room, *versions):
    response = room["client"].put(f"{BASE}/dismiss", json={"class_id": room["class_id"], "versions": list(versions)})
    assert response.status_code == 200, response.text
    return response.json()


def _other_class(room):
    other = {**room, "class_id": _new_class(room["teacher"]), "course": f"course{uuid4().hex[:8]}"}
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'Math','https://classroom.google.com/c/2')""",
         other["teacher"]["teacher_id"], other["class_id"], other["course"])
    return other


def _extra_watch(room, work_id, *, pending=True):
    """A second graded assignment in the linked course, independent of the Google fixture's work1."""
    teacher, cls = room["teacher"]["teacher_id"], room["class_id"]
    snapshot = {"other": {"state": "TURNED_IN", "pending": "new", "late": True}} if pending else {}
    _sql("""INSERT INTO classroom_watches
               (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at,slides_auto,snapshot)
            VALUES (%s,%s,%s,%s,%s,%s,now()-interval '1 day',true,%s)""",
         teacher, cls, room["course"], work_id, _new_assignment(teacher, cls), work_id, Json(snapshot))


def _start(room, *students):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), *students])
    assert _consent(room).status_code == 200
    _detail(room)
    _approve(room, "sub1")
    _poll(room, google, slides=True)
    return google


def test_drive_only_dismissal_survives_opening_the_assignment_and_another_check(room):
    blocked = _kid(2, "Ben Cole", _full(), state="CREATED", open=False)
    later = _kid(3, "Cy Reed", _full(), state="NEW", open=False)
    google = _start(room, blocked, later)
    [first] = _alerts(room)
    assert first["needs_access"] == 1 and first["pending"] == 0
    assert _dismiss(room, first["version"]) == {"dismissed": 1, "changed": 0}
    assert not _alerts(room)
    assert _dismiss(room, first["version"]) == {"dismissed": 0, "changed": 1}
    assert _list(room)["work"][0]["watch"]["pending"] == 0
    assert _detail(room)["watch"]["needs_access"] == 1
    _poll(room, google, slides=True)
    assert not _alerts(room) and blocked["file"] not in google.exported

    later["state"] = "CREATED"
    _poll(room, google, slides=True)
    [second] = _alerts(room)
    assert second["version"] != first["version"] and second["needs_access"] == 1
    assert _detail(room)["watch"]["needs_access"] == 2
    [current] = _alerts(room)
    assert _dismiss(room, current["version"]) == {"dismissed": 1, "changed": 0}

    # Even with the same submission and blocked count, a replacement file needs fresh access.
    blocked["file"] = "replacement-copy"
    _poll(room, google, slides=True)
    [replacement] = _alerts(room)
    assert replacement["needs_access"] == 1 and not replacement["pending"]
    assert _dismiss(room, replacement["version"]) == {"dismissed": 1, "changed": 0}
    blocked.update(state="TURNED_IN", late=True)
    original = google.submission
    google.submission = lambda kid: {**original(kid), "submissionHistory": kid.get("history", [])}
    blocked["history"] = [_turn(datetime.now(timezone.utc))]
    _poll(room, google, slides=True)
    [late] = _alerts(room)
    assert late["late"] == late["pending"] == 1


@pytest.mark.parametrize("changed", ["before", "after", "unknown"])
def test_drive_access_after_dismissal_checks_when_the_student_last_edited(room, changed):
    before = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    blocked = _kid(2, "Ben Cole", _full(), state="CREATED", open=False, modified=before)
    google = _start(room, blocked)
    [notice] = _alerts(room)
    assert _dismiss(room, notice["version"]) == {"dismissed": 1, "changed": 0}
    if changed != "before":
        blocked["modified"] = datetime.now(timezone.utc).isoformat() if changed == "after" else ""
    google.open.add(blocked["file"])
    assert _detail(room)["watch"]["needs_access"] == 0
    _poll(room, google, slides=True)
    assert _book_cells(room, google)[2][2]["state"] == "slides_ready"
    if changed == "before":
        # Access alone does not make a pre-existing answer new. A real edit still does.
        assert not _alerts(room)
        blocked.update(data=_copy(_row(), {1: "different", 2: "12", 3: "Hooke"}),
                       modified=datetime.now(timezone.utc).isoformat())
        _poll(room, google, slides=True)
    [completed] = _alerts(room)
    assert completed["pending"] == completed["direct"] == 1 and not completed["needs_access"]


def test_mixed_notice_dismisses_answers_and_access_together_without_changing_grades(room, no_judge):
    ready = _kid(2, "Ben Cole", _full(), state="CREATED")
    blocked = _kid(3, "Cy Reed", _full(), state="CREATED", open=False)
    google = _start(room, ready, blocked)
    [notice] = _alerts(room)
    assert notice["pending"] == notice["direct"] == notice["needs_access"] == 1
    cells = _book_cells(room, google)[2]
    assert cells[1]["state"] == "approved" and cells[2]["state"] == "slides_ready"
    no_judge.clear()
    requests = list(google.needs)
    assert _dismiss(room, notice["version"]) == {"dismissed": 1, "changed": 0}
    assert google.needs == requests and not _alerts(room)
    assert _list(room)["work"][0]["watch"]["pending"] == 0
    detail = _detail(room)
    assert detail["watch"]["pending"] == 0 and detail["watch"]["needs_access"] == 1
    assert not any(p["new_submission"] for p in detail["papers"])
    _poll(room, google, slides=True)
    assert not _alerts(room) and _book_cells(room, google)[2] == cells
    assert not no_judge and not google.patched
    ready.update(modified="t2", data=_copy(_row(), {1: "leaf", 2: "12", 3: "Hooke"}))
    _poll(room, google, slides=True)
    [edited] = _alerts(room)
    assert edited["pending"] == edited["direct"] == 1 and not edited["needs_access"]


def test_consent_dismissal_covers_the_class_without_granting_access_or_hiding_other_classes(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full())])
    assert _grade(room, "sub1").status_code == 200
    _extra_watch(room, "work2", pending=False)
    other = _other_class(room)
    _extra_watch(other, "other", pending=False)
    [prompt] = _alerts(room)
    assert prompt["consent_required"] and not prompt["pending"]
    assert _dismiss(room, prompt["version"]) == {"dismissed": 1, "changed": 0}
    assert not _alerts(room)
    assert _list(room)["slides_consent_required"] and _detail(room)["slides_consent_required"]
    assert not _alerts(room) and not _due(room)
    assert _alerts(other)[0]["consent_required"]
    assert _sql("""SELECT slides_consent_at FROM google_integration_connections
                   WHERE teacher_id=%s AND provider='drive'""", room["teacher"]["teacher_id"]) == [(None,)]


def test_dismiss_all_skips_stale_unknown_and_foreign_versions_and_preserves_new_work(room):
    kid = _kid(2, "Ben Cole", _full(), state="CREATED")
    google = _start(room, kid)
    [stale] = _alerts(room)
    kid.update(modified="t2", data=_copy(_row(), {1: "different", 2: "12", 3: "Hooke"}))
    _poll(room, google, slides=True)
    [newer] = _alerts(room)
    assert newer["version"] != stale["version"]
    _extra_watch(room, "work2")
    _extra_watch(room, "work3")
    shown = {a["coursework_id"]: a["version"] for a in _alerts(room)}
    _extra_watch(room, "arrived-later")
    other = _other_class(room)
    _extra_watch(other, "foreign")
    [foreign] = _alerts(other)
    cells = _book_cells(room, google)[2]

    assert _dismiss(room, stale["version"], shown["work2"], shown["work3"], foreign["version"], str(uuid4())) == {
        "dismissed": 2, "changed": 3,
    }
    remaining = {a["coursework_id"]: a for a in _alerts(room)}
    assert set(remaining) == {"work1", "arrived-later"} and remaining["work1"] == newer
    assert _alerts(other) == [foreign]
    assert _dismiss(room, *(a["version"] for a in remaining.values())) == {"dismissed": 2, "changed": 0}
    assert not _alerts(room) and _alerts(other) == [foreign]
    assert _book_cells(room, google)[2] == cells and not google.patched
    stranger = _new_class(_register("dismiss-foreign"))
    denied = room["client"].put(f"{BASE}/dismiss", json={"class_id": stranger, "versions": [foreign["version"]]})
    assert denied.status_code == 404 and _alerts(other) == [foreign]


def test_dismissing_a_form_response_leaves_the_quiz_watched_for_edits(room):
    google = _quiz(room)
    _enable_forms(room)
    assert _grade(room, "sub1").status_code == 200
    google.responses.append(_response(google.form, "second", "Cy Reed", ALL_RIGHT, sent=_sent()))
    _poll_form(room, google)
    [notice] = _alerts(room)
    assert notice["source"] == "forms" and notice["pending"] == 1
    assert _dismiss(room, notice["version"]) == {"dismissed": 1, "changed": 0}
    _poll_form(room, google)
    assert not _alerts(room)
    google.responses[-1]["lastSubmittedTime"] = _sent()
    _poll_form(room, google)
    [updated] = _alerts(room)
    assert updated["pending"] == 1 and updated["version"] != notice["version"]


def test_batch_requires_explicit_versions_and_accepts_each_one_only_once(room):
    _extra_watch(room, "quiz")
    [notice] = _alerts(room)
    for versions in ([], ["everything"], [None]):
        response = room["client"].put(f"{BASE}/dismiss", json={"class_id": room["class_id"], "versions": versions})
        assert response.status_code == 422
    assert _alerts(room) == [notice]
    assert _dismiss(room, notice["version"], notice["version"]) == {"dismissed": 1, "changed": 0}
    assert not _alerts(room)
