"""Opted-in Google Forms checks use response metadata until the teacher opens the assignment."""
import asyncio
from datetime import datetime, timedelta, timezone

from src.lms_agents.tools import classroom_poll, classroom_watch
from src.lms_agents.tools.db import teacher_scope
from src.lms_agents.tools.google_exports import FORMS
from tests.test_classroom_forms import (
    ALL_RIGHT, CLASS, _as_saved, _detail, _grade, _lulia_form, _own, _response, own,  # noqa: F401
)
from tests.test_classroom_watch import _act, _due, _enable, _grade_new, _poll as _poll_classroom, _today
from tests.test_classroom_work import BASE, _review, _sql, no_judge, room  # noqa: F401
from tests.test_scan_batches import _new_class


def _sent(*, before=False):
    at = datetime.now(timezone.utc) - timedelta(days=int(before))
    return at.isoformat().replace("+00:00", "Z")


def _quiz(room):
    google = _lulia_form(room, students=[dict(s) for s in CLASS])
    google.responses = [_response(google.form, "first", "Ava Stone", ALL_RIGHT, sent=_sent(before=True))]
    return google


def _enable_forms(room, enabled=True):
    result = room["client"].put(f"{BASE}/watch", json={
        "class_id": room["class_id"], "enabled": True, "forms_enabled": enabled,
    })
    assert result.status_code == 200, result.text
    assert result.json()["watch_enabled"] and result.json()["forms_watch_enabled"] is enabled


def _list(room):
    result = room["client"].get(BASE, params={"class_id": room["class_id"]})
    assert result.status_code == 200, result.text
    return result.json()


def _poll(room, google, *, failed=False):
    """Use the scheduled path. Unlike the teacher's Google client, this one cannot open a quiz or its answers."""
    teacher = room["teacher"]["teacher_id"]
    calls = []

    class Metadata:
        async def pages(self, url, key, params):
            assert url == f"{FORMS}/{google.form['formId']}/responses" and key == "responses"
            mask = params["fields"]
            assert mask.startswith("nextPageToken,responses(") and mask.endswith(")")
            fields = set(mask.removeprefix("nextPageToken,responses(").removesuffix(")").split(","))
            assert {"responseId", "lastSubmittedTime"} <= fields <= {"responseId", "lastSubmittedTime", "createTime"}
            calls.append(url)
            rows = await google.pages(url, key, params)
            return [{field: row[field] for field in fields if field in row} for row in rows]

    async def api_for(owner, provider, *, expected_revision):
        assert owner == teacher and provider == "drive" and expected_revision
        return Metadata()

    room["monkeypatch"].setattr(classroom_poll, "api_for", api_for)
    assert len(_due(room)) == 1
    with teacher_scope(teacher):
        result = asyncio.run(classroom_poll.poll_teacher(teacher))
        assert result == {"checked": int(not failed), "failed": int(failed)}
        assert not classroom_watch.due(teacher)
    assert len(calls) == 1


def _alert(room, count=1):
    [alert] = _today(room)["classroom_alerts"]
    assert alert["source"] == "forms" and alert["pending"] == count
    assert (alert["course_id"], alert["coursework_id"]) == (room["course"], "work1")


def test_quiz_response_without_mark_as_done(room, no_judge):
    google = _quiz(room)
    assert not _list(room)["forms_watch_enabled"]
    _enable_forms(room)
    assert _detail(room)["forms_watch_enabled"] and not _due(room)
    assert _grade(room, "sub1").status_code == 200
    calls = len(no_judge)
    google.responses.append(_response(google.form, "second", "Cy Reed", ALL_RIGHT,
                                      sent=_sent(), email="cy@example.test"))
    assert google.submission(google.students[2])["state"] == "CREATED"
    _poll(room, google)
    _poll(room, google)
    _alert(room)
    assert len(no_judge) == calls and not google.patched
    assert not _today({**room, "class_id": _new_class(room["teacher"])})["classroom_alerts"]
    stored = _sql("SELECT snapshot::text FROM classroom_watches WHERE course_id=%s", room["course"])[0][0]
    assert not any(field in stored for field in ("Cy Reed", "cy@example.test", "igneous", "answers", "user3"))
    work = _list(room)
    assert work["forms_watch_enabled"] and work["work"][0]["watch"]["source"] == "forms"
    detail = _detail(room)
    assert detail["watch"]["source"] == "forms" and detail["watch"]["pending"] == 1
    assert {p["id"]: p["new_submission"] for p in detail["papers"]} == {
        "sub1": None, "sub2": None, "sub3": "new",
    }
    assert _grade_new(room, "sub1").status_code == 409
    done = _grade_new(room, "sub3")
    assert done.status_code == 200, done.text
    assert _review(room, done.json()["submission_id"])["approved_at"] is None
    assert _grade_new(room, "sub3").status_code == 409
    # Pressing Mark as done later must not bring the graded response back as a second alert.
    google.students[2]["state"] = "TURNED_IN"
    _poll(room, google)
    assert not _today(room)["classroom_alerts"] and not google.patched


def test_enroll_after_grading_and_edit_a_returned_response(room):
    google = _quiz(room)
    google.students[0]["state"] = "RETURNED"
    original = _grade(room, "sub1").json()["submission_id"]
    _sql("UPDATE submissions SET status='graded', approved_at=NOW() WHERE submission_id=%s", original)
    assert not _due(room)
    _enable_forms(room)
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]
    # Editing reuses the response id and creation time. Only lastSubmittedTime changes.
    initial = google.responses[0]
    edited = _response(google.form, "first", "Ava Stone", {"1.": "sedimentary"}, sent=_sent())
    google.responses[0] = {**edited, "createTime": initial["createTime"]}
    _poll(room, google)
    _alert(room)
    ava = _detail(room)["papers"][0]
    assert ava["returned"] and ava["new_submission"] == "resubmitted"
    google.responses[0]["lastSubmittedTime"] = _sent()
    assert _grade_new(room, "sub1").status_code == 409
    _poll(room, google)
    _alert(room)
    assert _detail(room)["papers"][0]["new_submission"] == "resubmitted"
    done = _grade_new(room, "sub1")
    assert done.status_code == 200, done.text
    changed = done.json()["paper"]
    assert changed["submission_id"] != original and changed["review_state"] == "needs_you"
    assert _sql("SELECT approved_at IS NOT NULL FROM submissions WHERE submission_id=%s", original)[0][0]
    _poll(room, google)
    assert not _today(room)["classroom_alerts"] and not google.patched


def test_first_check_catches_work_between_grading_and_opt_in(room):
    google = _quiz(room)
    google.responses.append(_response(google.form, "before-grade", "Ben Cole", ALL_RIGHT, sent=_sent(before=True)))
    assert _grade(room, "sub1").status_code == 200
    google.responses.append(_response(google.form, "after-grade", "Cy Reed", ALL_RIGHT, sent=_sent()))
    _enable_forms(room)
    _poll(room, google)
    _alert(room)
    assert {p["id"]: p["new_submission"] for p in _detail(room)["papers"]} == {
        "sub1": None, "sub2": None, "sub3": "new",
    }
    # Stopping a quiz survives more grades and reconfiguring class alerts.
    assert _act(room, "stop").status_code == 200
    _enable_forms(room, False)
    _enable_forms(room)
    assert _grade(room, "sub3").status_code == 200 and not _due(room)
    assert _act(room, "start").status_code == 200
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]


def test_newest_attempt_wins_across_timestamp_formats_and_submicrosecond_edits(room):
    google = _quiz(room)
    _enable_forms(room)
    assert _grade(room, "sub1").status_code == 200
    second = (datetime.now(timezone.utc) + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%S")
    google.responses.extend([
        _response(google.form, "plain", "Cy Reed", ALL_RIGHT, sent=second + "Z"),
        _response(google.form, "precise", "Cy Reed", ALL_RIGHT, sent=second + ".000000001Z"),
    ])
    _poll(room, google)
    _alert(room, 2)
    detail = _detail(room)
    assert detail["watch"]["pending"] == 1
    assert detail["papers"][-1]["url"].endswith("#response=precise")
    assert _grade_new(room, "sub3").status_code == 200
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]
    google.responses[-1]["lastSubmittedTime"] = second + ".000000002Z"
    _poll(room, google)
    _alert(room)
    assert _detail(room)["papers"][-1]["new_submission"] == "resubmitted"


def test_new_attempt_and_versioned_review(room):
    google = _quiz(room)
    _enable(room)
    assert not _detail(room)["forms_watch_enabled"]
    assert _grade(room, "sub1").status_code == 200
    _enable_forms(room)
    google.responses.append(_response(google.form, "another", "Stone, Ava", ALL_RIGHT, sent=_sent()))
    _poll(room, google)
    _alert(room)
    detail = _detail(room)
    ava = detail["papers"][0]
    assert ava["sent_times"] == 2 and ava["new_submission"] == "resubmitted"
    assert ava["url"].endswith("#response=another")
    stale = detail["watch"]["version"]
    google.responses.append(_response(google.form, "third", "Cy Reed", ALL_RIGHT, sent=_sent()))
    _poll(room, google)
    _alert(room, 2)
    assert _act(room, "dismiss", version=stale).status_code == 409
    _detail(room)
    # Another attempt with identical answers still needs to clear its alert.
    unchanged = _grade_new(room, "sub1")
    assert unchanged.status_code == 200 and unchanged.json()["status"] == "unchanged", unchanged.text
    _alert(room)
    current = _detail(room)["watch"]
    assert _act(room, "dismiss", version=current["version"]).json()["watch"]["pending"] == 0
    assert _grade_new(room, "sub3").status_code == 409
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]
    google.responses[-1]["lastSubmittedTime"] = _sent()
    _poll(room, google)
    _alert(room)


def test_teacher_selected_form_permission_failure_and_opt_out(room, own):
    setup = _own(room, "post", file_ids=[own.form["formId"]]).json()["setup"]
    assert _own(room, "put", boxes=_as_saved(setup)).status_code == 200
    own.responses = [_response(own.form, "own-first", "Ava Stone", {"Which part": "nucleus"},
                               name_title="First and Last", sent=_sent(before=True))]
    _enable_forms(room)
    _detail(room)
    assert _grade(room, "sub1").status_code == 200
    own.responses.append(_response(own.form, "own-next", "Cy Reed", {"Which part": "mitochondria"},
                                   name_title="First and Last", sent=_sent()))
    _poll(room, own)
    _alert(room)
    own.open = False
    _poll(room, own, failed=True)
    _alert(room)
    _enable_forms(room, False)
    _poll_classroom(room, own)
    assert not _today(room)["classroom_alerts"]
    _enable(room, False)
    assert not _due(room)


def test_unplaced_response_waits_for_teacher_assignment_or_dismissal(room):
    google = _quiz(room)
    _enable_forms(room)
    _detail(room)
    assert _grade(room, "sub1").status_code == 200
    google.responses.append(_response(google.form, "loose", "Nickname", ALL_RIGHT, sent=_sent()))
    _poll(room, google)
    detail = _detail(room)
    assert [r["response_id"] for r in detail["form"]["loose"]] == ["loose"]
    assert detail["watch"]["pending"] == 1
    assert not any(p["new_submission"] for p in detail["papers"])
    assert _grade_new(room, "sub3").status_code == 409
    _poll(room, google)
    _alert(room)
    placed = _grade(room, "sub3", response_id="loose")
    assert placed.status_code == 200, placed.text
    assert not _detail(room)["form"]["loose"]
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]

    google.responses.append(_response(google.form, "anonymous", None, ALL_RIGHT, sent=_sent()))
    _poll(room, google)
    other = _detail(room)
    assert [r["response_id"] for r in other["form"]["loose"]] == ["anonymous"]
    assert other["watch"]["pending"] == 1
    assert _act(room, "dismiss", version=other["watch"]["version"]).status_code == 200
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]
    # Clearing an alert doesn't assign a name or remove the response from the teacher's page.
    assert [r["response_id"] for r in _detail(room)["form"]["loose"]] == ["anonymous"]


def test_shared_quiz_activity_is_resolved_against_this_class_only_when_opened(room):
    from tests.test_print_for_class import _roster

    google = _quiz(room)
    google.students.append({"id": "sub4", "user": "user4", "name": "Dee Lane"})
    second = _new_class(room["teacher"])
    _roster(room["teacher"], second, [(1, "Dee Lane")])
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'Homeroom','https://classroom.google.com/c/1')""",
         room["teacher"]["teacher_id"], second, room["course"])
    reused = room["client"].post(f"/api/v1/assignments/{google.assignment_id}/use-in-class",
                                 json={"class_id": second})
    assert reused.status_code == 200, reused.text
    _enable_forms(room)
    _detail(room)
    assert _grade(room, "sub1").status_code == 200
    google.responses.extend([
        _response(google.form, "theirs", "Dee Lane", ALL_RIGHT, sent=_sent()),
        _response(google.form, "ours", "Cy Reed", ALL_RIGHT, sent=_sent()),
    ])
    _poll(room, google)
    # Without the answers there is no way to say whose class the new responses are from.
    [activity] = _today(room)["classroom_alerts"]
    assert activity["source"] == "forms" and activity["shared"] and activity["pending"] == 2
    assert not _today({**room, "class_id": second})["classroom_alerts"]
    detail = _detail(room)
    assert detail["watch"]["pending"] == 1
    assert {p["id"]: p["new_submission"] for p in detail["papers"]} == {
        "sub1": None, "sub2": None, "sub3": "new",
    }
    assert _grade_new(room, "sub4").status_code == 409
    _poll(room, google)
    _alert(room)
    assert _grade_new(room, "sub3").status_code == 200
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]


def test_quiz_in_different_courses_does_not_leave_hidden_alerts(room):
    from tests.test_print_for_class import _roster

    google = _quiz(room)
    second = _new_class(room["teacher"])
    _roster(room["teacher"], second, [(1, "Dee Lane")])
    assert room["client"].post(f"/api/v1/assignments/{google.assignment_id}/use-in-class",
                               json={"class_id": second}).status_code == 200
    _enable_forms(room)
    assert _grade(room, "sub1").status_code == 200
    google.responses.append(_response(google.form, "theirs", "Dee Lane", ALL_RIGHT, sent=_sent()))
    _poll(room, google)
    assert _list(room)["work"][0]["watch"]["shared"]
    detail = _detail(room)
    assert detail["form"]["elsewhere"] and not detail["form"]["loose"]
    assert detail["watch"]["shared"] and not detail["watch"]["pending"]
    _poll(room, google)
    assert not _today(room)["classroom_alerts"]
