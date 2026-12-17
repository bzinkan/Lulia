"""From a teacher's first graded copy through a background check to the next draft."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from src.lms_agents.tools import classroom_poll, classroom_watch as watch
from src.lms_agents.tools.db import teacher_scope
from tests.test_classroom_work import (
    BASE, _approve, _copy, _detail, _full, _grade, _kid, _post_slides, _row, _sql, no_judge, room,  # noqa: F401
)
from tests.test_scan_batches import _new_class


def _turn(at):
    return {"stateHistory": {"state": "TURNED_IN", "stateTimestamp": at.isoformat()}}


def _enable(room, enabled=True):
    resp = room["client"].put(f"{BASE}/watch", json={"class_id": room["class_id"], "enabled": enabled})
    assert resp.status_code == 200 and resp.json()["watch_enabled"] is enabled, resp.text


def _act(room, action, **extra):
    return room["client"].put(f"{BASE}/{room['course']}/work1/watch",
                              json={"class_id": room["class_id"], "action": action, **extra})


def _today(room):
    return room["client"].get("/api/v1/lulia/today", params={"class_id": room["class_id"]}).json()


def _grade_new(room, key):
    return room["client"].post(f"{BASE}/{room['course']}/work1/papers/{key}/grade",
                               json={"class_id": room["class_id"], "only_new": True})


def _due(room):
    teacher = room["teacher"]["teacher_id"]
    _sql("UPDATE classroom_watches SET attempted_at=now()-interval '2 hours' WHERE teacher_id=%s", teacher)
    with teacher_scope(teacher):
        return watch.due(teacher)


def _legacy_slides(room):
    # Simulate the metadata-only watch preserved by migration 0082 while consent is pending.
    _sql("UPDATE classroom_watches SET until_at=now()+interval '10 days' WHERE teacher_id=%s AND slides_auto",
         room["teacher"]["teacher_id"])


def _poll(room, google, *, slides=False, failed=False):
    """Use the actual poller with a stand-in for the eligible Google APIs."""
    teacher = room["teacher"]["teacher_id"]
    providers = []

    async def api_for(owner, provider, *, expected_revision):
        assert owner == teacher and expected_revision
        providers.append(provider)
        return google

    room["monkeypatch"].setattr(classroom_poll, "api_for", api_for)
    assert _due(room)
    with teacher_scope(teacher):
        assert asyncio.run(classroom_poll.poll_teacher(teacher)) == {"checked": int(not failed), "failed": int(failed)}
        assert not watch.due(teacher)
    assert providers == (["classroom", "drive"] if slides else ["classroom"])


def test_late_and_resubmitted_work_end_to_end(room, no_judge):
    now = datetime.now(timezone.utc)
    old = _turn(now - timedelta(days=2))
    google = _post_slides(room, [_kid(1, "Ava Stone", _full(), events=[old]),
                                 _kid(2, "Ben Cole", _full(), state="NEW"),
                                 _kid(3, "Cy Reed", _full(), events=[old], late=True)])
    read = google.submission
    google.submission = lambda s: {**read(s), "submissionHistory": s.get("events", [])}
    assert _detail(room)["watch_enabled"] is False
    _enable(room)
    assert _detail(room)["watch"] is None and not _due(room)
    original = _approve(room, "sub1")
    assert not _due(room)  # Quiz alerts alone cannot enable new background reads of Slides.
    _legacy_slides(room)
    assert _detail(room)["watch"]["pending"] == 0
    fresh = _turn(datetime.now(timezone.utc))
    google.students[0].update(events=[old, fresh], modified="t2", data=_copy(_row(), {1: "nucleus", 2: "3"}))
    google.students[1].update(state="TURNED_IN", late=True, events=[fresh])
    google.students[2]["events"].append({"gradeHistory": {"pointsEarned": 4}})
    files = list(google.exported)
    _poll(room, google)
    _poll(room, google)
    assert google.exported == files and google.patched == []
    today = _today(room)
    assert today["classroom_watching"]
    assert "You have 2 new Classroom submissions to review." in today["note"]["lines"]
    assert today["classroom_alerts"] == [dict(course_id=room["course"], coursework_id="work1",
                                               version=_detail(room)["watch"]["version"],
                                               source="slides", automatic=True, direct=0, needs_access=0, consent_required=True,
                                               title="Plant cells slides", pending=2, late=1, resubmitted=1)]
    assert _today({**room, "class_id": _new_class(room["teacher"])})["classroom_alerts"] == []
    data = room["client"].get(BASE, params={"class_id": room["class_id"]}).json()
    assert data["work"][0]["watch"]["pending"] == 2 and data["watch_enabled"]
    detail = _detail(room)
    assert [p["new_submission"] for p in detail["papers"]] == ["resubmitted", "new", None]
    assert detail["watch"]["pending"] == 2
    stored = _sql("SELECT snapshot::text FROM classroom_watches WHERE course_id=%s", room["course"])[0][0]
    assert not any(word in stored for word in ("Ava", "user1", "copy1", "pointsEarned", "chloroplast", "Hooke"))
    assert _grade_new(room, "sub3").status_code == 409
    google.students[1]["state"] = "RECLAIMED_BY_STUDENT"
    assert _grade_new(room, "sub2").status_code == 409
    google.students[1]["state"] = "TURNED_IN"
    assert _grade_new(room, "sub2").status_code == 200
    assert _grade_new(room, "sub2").status_code == 409
    assert _act(room, "dismiss", version=detail["watch"]["version"]).status_code == 409
    assert _today(room)["classroom_alerts"][0]["pending"] == 1
    changed = _grade_new(room, "sub1").json()["paper"]
    assert changed["submission_id"] != original and changed["review_state"] == "needs_you"
    assert _sql("SELECT approved_at IS NOT NULL FROM submissions WHERE submission_id=%s", original)[0][0]
    _poll(room, google)
    assert _today(room)["classroom_alerts"][0]["pending"] == 0 and not google.patched


def test_history_unavailable_dismiss_and_retract(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", _full(), state="CREATED")])
    _enable(room)
    _detail(room)
    _grade(room, "sub1")
    _legacy_slides(room)
    google.students[1]["state"] = "TURNED_IN"
    _poll(room, google)
    first = _detail(room)
    assert first["papers"][1]["new_submission"] == "new"
    stale = _due(room)[0]
    assert _act(room, "dismiss", version=first["watch"]["version"]).json()["watch"]["pending"] == 0
    with teacher_scope(room["teacher"]["teacher_id"]):
        assert not watch.record_poll(room["teacher"]["teacher_id"], stale, [google.submission(google.students[1])])
    _poll(room, google)
    assert _today(room)["classroom_alerts"][0]["pending"] == 0
    google.students[1]["state"] = "RECLAIMED_BY_STUDENT"
    _poll(room, google)
    google.students[1]["state"] = "TURNED_IN"
    _poll(room, google)
    assert _today(room)["classroom_alerts"][0]["resubmitted"] == 1
    google.students[1]["state"] = "RETURNED"
    _poll(room, google)
    assert _today(room)["classroom_alerts"][0]["pending"] == 0


def test_quiz_opt_in_after_grading_limits_retries_and_revocation(room):
    from tests.test_classroom_forms import _lulia_form, ALL_RIGHT, CLASS

    google = _lulia_form(room, responses=[("r1", "Ava Stone", ALL_RIGHT)], students=[dict(s) for s in CLASS])
    teacher = room["teacher"]["teacher_id"]
    _grade(room, "sub1")
    assert not _due(room)
    _enable(room)
    google.students[1]["state"] = "TURNED_IN"
    new = _turn(datetime.now(timezone.utc))
    read = google.submission
    google.submission = lambda s: {**read(s), "submissionHistory": [new] if s["id"] == "sub2" else []}
    _poll(room, google)
    assert _today(room)["classroom_alerts"][0]["pending"] == 1
    current = _due(room)[0]
    with teacher_scope(teacher):
        assert watch.record_poll(teacher, current, None)
        assert watch.due(teacher) == []
        saved = watch.listed(teacher, room["class_id"])[room["course"], "work1"]
        assert saved["failed"] and saved["pending"] == 1 and saved["last_checked"]
    extended = _act(room, "extend").json()["watch"]
    assert datetime.fromisoformat(extended["until"].replace("Z", "+00:00")) == saved["until"] + timedelta(days=30)
    assert _act(room, "stop").json()["watch"]["until"] is None
    assert _grade(room, "sub1").json()["status"] == "unchanged"
    assert not _due(room) and not _today(room)["classroom_alerts"]
    assert _act(room, "start").status_code == 200
    assert _due(room)
    _sql("UPDATE classroom_watches SET until_at=now()-interval '1 day' WHERE teacher_id=%s", teacher)
    assert not _due(room)
    assert _act(room, "start").status_code == 200
    _enable(room, False)
    assert not _today(room)["classroom_watching"] and not _due(room)
    _sql("UPDATE classroom_papers SET graded_at=now()-interval '31 days' WHERE teacher_id=%s", teacher)
    _enable(room)
    assert _detail(room)["watch"] is None and not _due(room)
    assert _act(room, "start").status_code == 200 and _due(room)
    _sql("DELETE FROM google_integration_sources WHERE teacher_id=%s", teacher)
    assert not _due(room)


def test_watch_cannot_target_foreign_class_or_ungraded_assignment(room):
    from tests.test_scan_batches import _register
    other = _new_class(_register("other-watch"))
    assert room["client"].put(f"{BASE}/watch", json={"class_id": other, "enabled": True}).status_code == 404
    _enable(room)
    assert _act(room, "start").status_code == 404
    assert _act({**room, "class_id": other}, "extend").status_code == 404


def test_form_poll_checks_classroom_only(room):
    from tests.test_classroom_forms import _lulia_form, _response, ALL_RIGHT, CLASS

    google = _lulia_form(room, responses=[("r1", "Ava Stone", ALL_RIGHT)], students=[dict(s) for s in CLASS])
    _enable(room)
    _detail(room)
    assert _grade(room, "sub1").status_code == 200
    google.responses.append(_response(google.form, "r3", "Cy Reed", ALL_RIGHT))
    google.open = False
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]
    google.students[2]["state"] = "TURNED_IN"
    _poll(room, google)
    assert _today(room)["classroom_alerts"][0]["pending"] == 1
    google.open = True
    assert _grade_new(room, "sub3").status_code == 200
    assert not _today(room)["classroom_alerts"]


def test_backfill_for_a_shared_course_uses_only_the_matched_class(room):
    from tests.test_print_for_class import _roster

    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", _full(), state="NEW"),
                                 _kid(4, "Dee Lane", _full(), state="NEW")])
    second = _new_class(room["teacher"])
    _roster(room["teacher"], second, [(1, "Dee Lane")])
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'Homeroom','https://classroom.google.com/c/1')""",
         room["teacher"]["teacher_id"], second, room["course"])
    assert room["client"].post(f"/api/v1/assignments/{google.assignment_id}/use-in-class",
                               json={"class_id": second}).status_code == 200
    assert _grade(room, "sub1").status_code == 200
    assert room["client"].put(f"{BASE}/slides-consent", json={"class_id": room["class_id"]}).status_code == 200
    # The assignment list already reads a shared course's roster to match each class.
    assert room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"][0]["total"] == 2
    google.students[1]["state"] = google.students[2]["state"] = "TURNED_IN"
    _poll(room, google, slides=True)
    assert "copy2xx" in google.exported and "copy4xx" not in google.exported
    assert _today(room)["classroom_alerts"][0]["pending"] == 1
    assert "sub4" not in _sql("SELECT snapshot FROM classroom_watches WHERE course_id=%s", room["course"])[0][0]


@pytest.mark.parametrize("state", ["CREATED", "NEW", "RETURNED", "RECLAIMED_BY_STUDENT"])
def test_unsubmitted_and_returned_states_do_not_alert(state):
    now = datetime.now(timezone.utc)
    assert not watch._observe({"state": state, "late": True, "submissionHistory": [_turn(now)]},
                              {"state": "TURNED_IN", "pending": "new"}, now - timedelta(days=1)).get("pending")


def test_slow_read_cannot_rewind_a_more_recent_resubmission():
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=2)
    first = _turn(now - timedelta(hours=1))
    active = watch._observe({"state": "TURNED_IN", "submissionHistory": [first, _turn(now)]}, {}, since)
    assert active["pending"] == "resubmitted"
    older = {"state": "RETURNED", "submissionHistory": [first]}
    assert watch._observe(older, active, since) == active
    assert watch._observe(older, active, None) == active


def test_dismissed_historyless_turn_in_does_not_reappear_when_google_fills_in_history():
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=1)
    sub = {"state": "TURNED_IN"}
    item = watch._observe(sub, {"state": "CREATED"}, since)
    reviewed = watch._reviewed({"slides_auto": False, "snapshot": {"sub": item}})["sub"]
    quiet = watch._observe(sub, reviewed, since)
    history = [_turn(now - timedelta(minutes=1))]
    later = watch._observe({**sub, "submissionHistory": history}, quiet, since)
    assert not later.get("pending")
    history.append(_turn(now + timedelta(minutes=1)))
    assert watch._observe({**sub, "submissionHistory": history}, later, since)["pending"] == "resubmitted"
