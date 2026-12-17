"""A teacher grades one copy, then students finish or revise work without clicking Turn in."""
import asyncio

from src.lms_agents.tools import classroom_poll, classroom_watch
from src.lms_agents.tools.db import teacher_scope
from tests.test_classroom_watch import _act, _due, _enable, _grade_new, _poll, _today
from tests.test_classroom_work import (
    BASE, _approve, _book_cells, _copy, _detail, _full, _grade, _kid, _post_slides, _row, _sql,
    no_judge, room,  # noqa: F401
)
from tests.test_scan_batches import _new_class, _register


def _consent(room):
    return room["client"].put(f"{BASE}/slides-consent", json={"class_id": room["class_id"]})


def test_automatic_checks_find_existing_and_later_work_without_turning_it_in(room, no_judge):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()),
                                 _kid(2, "Ben Cole", _full(), state="CREATED"),
                                 _kid(3, "Cy Reed", _copy(_row(), {1: "a"}), state="RECLAIMED_BY_STUDENT")])
    teacher = room["teacher"]["teacher_id"]
    first = _detail(room)
    assert first["slides_watch_enabled"] and first["slides_consent_required"]
    assert not first["watch_enabled"] and not _due(room)
    original = _approve(room, "sub1")
    assert not _due(room) and _today(room)["classroom_alerts"][0]["consent_required"]
    _sql("UPDATE classroom_watches SET since_at=now()-interval '45 days' WHERE teacher_id=%s", teacher)
    assert _consent(room).json() == {"slides_watch_enabled": True, "slides_consent_required": False}
    assert _due(room)[0]["slides_direct"]
    _enable(room)
    assert _act(room, "stop").status_code == 409
    _enable(room, False)
    assert _due(room)[0]["slides_direct"]
    no_judge.clear()
    _poll(room, google, slides=True)
    files = list(google.exported)
    _poll(room, google, slides=True)
    assert google.exported == files and "copy2xx" in files and "copy3xx" in files
    assert not no_judge and not google.patched
    today = _today(room)
    [notice] = today["classroom_alerts"]
    assert notice["automatic"] and notice["pending"] == notice["direct"] == 1
    assert "You have 1 completed Slides copy to review." in today["note"]["lines"]
    book, column, cells = _book_cells(room, google)
    assert cells[2] == {"state": "slides_ready"} and cells[3] == {"state": "missing", "auto": True}
    assert column["to_grade"] == 1 and book["summary"]["missing"] == 1
    found = room["client"].get(f"{BASE}/student-copy", params={
        "class_id": room["class_id"], "assignment_id": google.assignment_id, "student_id": room["kids"][2]}).json()
    assert found["slides_complete"] and not found["turned_in"]
    detail = _detail(room)
    assert not detail["slides_consent_required"] and detail["watch"]["until"] is None
    assert [p["new_submission"] for p in detail["papers"]] == [None, "new", None]
    assert detail["papers"][1]["direct_submission"] and not detail["papers"][1]["turned_in"]
    stored = _sql("SELECT snapshot::text FROM classroom_watches WHERE course_id=%s", room["course"])[0][0]
    assert not any(value in stored for value in ("Ben", "user2", "copy2", "chloroplast", "Hooke"))
    assert not _today({**room, "class_id": _new_class(room["teacher"])})["classroom_alerts"]
    google.students[2].update(data=_full(), modified="t2")
    _poll(room, google, slides=True)
    assert _today(room)["classroom_alerts"][0]["direct"] == 2
    assert _act(room, "dismiss", version=detail["watch"]["version"]).status_code == 409
    assert _grade_new(room, "sub2").status_code == 200
    assert _grade_new(room, "sub2").status_code == 409
    google.students[1]["state"] = "TURNED_IN"
    _poll(room, google, slides=True)
    assert _today(room)["classroom_alerts"][0]["pending"] == 1
    assert _grade_new(room, "sub3").status_code == 200
    assert not _today(room)["classroom_alerts"] and not google.patched
    assert _sql("SELECT approved_at IS NOT NULL FROM submissions WHERE submission_id=%s", original)[0][0]


def test_dismissed_copy_only_reappears_for_changed_answers_and_rechecks_before_grading(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", _full(), state="CREATED")])
    assert _consent(room).status_code == 200
    _detail(room)
    assert not _due(room)
    assert _grade(room, "sub1").status_code == 200
    _poll(room, google, slides=True)
    detail = _detail(room)
    assert _act(room, "dismiss", version=detail["watch"]["version"]).json()["watch"]["pending"] == 0
    kid = google.students[1]
    kid.update(modified="t2", data=_copy(_row(), {1: "chloroplast", 2: "12", 3: "Robert   Hooke"}, name="Student"))
    _poll(room, google, slides=True)
    assert not _today(room)["classroom_alerts"]
    kid.update(modified="t3", data=_copy(_row(), {1: "b", 2: "answers", 3: "c"}))
    _poll(room, google, slides=True)
    assert _today(room)["classroom_alerts"][0]["direct"] == 1
    kid.update(modified="t4", data=_copy(_row(), {1: "a"}))
    assert _grade_new(room, "sub2").status_code == 409
    _poll(room, google, slides=True)
    assert not _today(room)["classroom_alerts"]
    assert _book_cells(room, google)[2][2] == {"state": "missing", "auto": True}


def test_blocked_copy_checked_as_soon_as_access_is_granted_and_subject_must_match(room):
    teacher = room["teacher"]["teacher_id"]
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()),
                                 _kid(2, "Ben Cole", _full(), state="CREATED", open=False)])
    assert _consent({**room, "class_id": _new_class(_register("other-slides"))}).status_code == 404
    assert _consent({**room, "class_id": _new_class(room["teacher"])}).status_code == 409
    assert _grade(room, "sub1").status_code == 200
    _sql("UPDATE google_integration_connections SET google_subject='other' WHERE provider='drive' AND teacher_id=%s", teacher)
    assert _consent(room).status_code == 409 and not _due(room)
    _sql("UPDATE google_integration_connections SET google_subject='subject' WHERE provider='drive' AND teacher_id=%s", teacher)
    assert _consent(room).status_code == 200
    _poll(room, google, slides=True)
    [notice] = _today(room)["classroom_alerts"]
    assert notice["pending"] == 0 and notice["needs_access"] == 1 and "copy2xx" not in google.exported
    google.open.add("copy2xx")
    _detail(room)
    with teacher_scope(teacher):
        assert classroom_watch.due(teacher)
    _poll(room, google, slides=True)
    [notice] = _today(room)["classroom_alerts"]
    assert notice["pending"] == notice["direct"] == 1 and notice["needs_access"] == 0
    _sql("DELETE FROM google_integration_sources WHERE teacher_id=%s", teacher)
    assert not _due(room) and not _today(room)["classroom_alerts"]
    from src.lms_agents.tools import google_integration_sync as sync

    async def courses(_api):
        return [{"id": room["course"], "name": "Test", "url": "https://classroom.google.com/c/1"}]

    room["monkeypatch"].setattr(sync, "api_for", classroom_poll.api_for)
    room["monkeypatch"].setattr(sync, "active_courses", courses)
    with teacher_scope(teacher):
        asyncio.run(sync.link_courses(teacher, [{"course_id": room["course"], "class_ids": [room["class_id"]]}]))
    # As after migration, the restored watch has no roster entries. Opening the list once
    # matches all of this course's older work without downloading student copies.
    files = list(google.exported)
    assert room["client"].get(BASE, params={"class_id": room["class_id"]}).status_code == 200
    assert google.exported == files
    with teacher_scope(teacher):
        assert not classroom_watch.missing_matches(teacher, room["class_id"])
    _poll(room, google, slides=True)
    assert _today(room)["classroom_alerts"][0]["direct"] == 1  # previously graded copy stays quiet
    assert _book_cells(room, google)[2][2] == {"state": "slides_ready"}
    google.students[1]["file"] = None
    _poll(room, google, slides=True)
    assert not _today(room)["classroom_alerts"]


def test_direct_status_mask_excludes_roster_grades_and_file_names():
    fields = classroom_poll.SLIDE_FIELDS
    assert "assignmentSubmission(attachments(driveFile(id,alternateLink)))" in fields
    assert fields.count("(") == fields.count(")")
    assert all(field not in fields for field in ("title", "userId", "Grade", "profile", "name"))


def test_student_revises_a_previously_approved_copy_without_resubmitting(room, no_judge):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full(), state="CREATED")])
    assert _consent(room).status_code == 200
    original = _approve(room, "sub1")
    _poll(room, google, slides=True)
    assert not _today(room)["classroom_alerts"]
    google.students[0].update(data=_copy(_row(), {1: "different", 2: "12", 3: "Robert Hooke"}), modified="t3")
    no_judge.clear()
    _poll(room, google, slides=True)
    [paper] = _detail(room)["papers"]
    assert paper["new_submission"] == "resubmitted" and paper["direct_submission"] and not paper["turned_in"]
    assert not no_judge and paper["paper"]["submission_id"] == original
    updated = _grade_new(room, "sub1").json()["paper"]
    assert updated["submission_id"] != original and updated["review_state"] == "needs_you"
    assert _sql("SELECT approved_at IS NOT NULL FROM submissions WHERE submission_id=%s", original)[0][0]
    assert not _today(room)["classroom_alerts"] and not google.patched


def test_bad_export_preserves_previous_alert_and_other_students_still_get_checked(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()),
                                 _kid(2, "Ben Cole", _full(), state="CREATED"),
                                 _kid(3, "Cy Reed", _copy(_row()), state="CREATED")])
    assert _grade(room, "sub1").status_code == 200 and _consent(room).status_code == 200
    _poll(room, google, slides=True)
    assert _today(room)["classroom_alerts"][0]["pending"] == 1
    google.students[1].update(modified="t2", data=b"broken")
    google.students[2].update(modified="t2", data=_full())
    _poll(room, google, slides=True, failed=True)
    detail = _detail(room)
    assert detail["watch"]["failed"] and detail["watch"]["needs_access"] == 0
    assert detail["watch"]["direct"] == 2
    google.students[1].update(data=_copy(_row()))
    _poll(room, google, slides=True)
    assert _today(room)["classroom_alerts"][0]["direct"] == 1
