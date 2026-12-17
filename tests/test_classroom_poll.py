"""Classroom status and Forms checks stay metadata-only without a direct Slides grant."""
import asyncio
from functools import partial
from unittest.mock import AsyncMock

import httpx
import pytest

from src.lms_agents.tools import classroom_poll as poll, classroom_watch, google_connections
from src.lms_agents.tools.google_integration_sync import GoogleAPI


def watch(key):
    return {"course_id": "course", "coursework_id": key, "version": "v1",
            "watch_id": f"watch-{key}", "revision": "r1"}


@pytest.fixture
def scheduled(monkeypatch):
    watches, recorded = [], []
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    monkeypatch.setattr(classroom_watch, "due", lambda teacher: list(watches))

    def store(teacher, item, rows):
        recorded.append((item["coursework_id"], rows))
        return True

    monkeypatch.setattr(classroom_watch, "record_poll", store)
    api = AsyncMock(side_effect=lambda *a, **kw: GoogleAPI("fixture"))
    monkeypatch.setattr(poll, "api_for", api)
    return watches, recorded, api


def test_metadata_only_all_pages_or_no_results_saved(scheduled, monkeypatch, caplog):
    watches, recorded, api = scheduled
    watches.extend([watch("denied"), watch("changed"), watch("ready")])
    first = {"id": "private-1", "state": "CREATED"}
    second = {"id": "private-2", "state": "TURNED_IN", "late": True,
              "submissionHistory": [{"stateHistory": {"state": "TURNED_IN", "stateTimestamp": "2026-12-16T19:00:00Z"}}]}
    calls = []

    def respond(request):
        assert request.method == "GET"
        assignment = request.url.path.split("/")[-2]
        assert str(request.url).split("?")[0] == (
            f"https://classroom.googleapis.com/v1/courses/course/courseWork/{assignment}/studentSubmissions")
        params = dict(request.url.params)
        page = params.pop("pageToken", None)
        assert params == {"pageSize": "100", "fields": "nextPageToken,studentSubmissions("
                          "id,state,late,submissionHistory(stateHistory(state,stateTimestamp)))"}
        calls.append((assignment, page))
        if not page:
            if assignment == "changed":
                # Teacher revoked or changed the watch before page two.
                watches[1] = dict(watches[1], version="v2")
            return httpx.Response(200, json={"studentSubmissions": [first], "nextPageToken": "next"})
        if assignment == "denied":
            return httpx.Response(403, json={"error": {"message": "private-1"}})
        return httpx.Response(200, json={"studentSubmissions": [second]})

    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)))
    counts = asyncio.run(poll.poll_teacher("teacher"))
    assert counts == {"checked": 1, "failed": 1}
    assert calls == [("denied", None), ("denied", "next"), ("changed", None), ("ready", None), ("ready", "next")]
    assert recorded == [("denied", None), ("ready", [first, second])]
    assert "private-" not in caplog.text
    assert api.await_count == 3
    api.assert_awaited_with("teacher", "classroom", expected_revision="r1")


def test_poll_skips_disabled_integration_and_bounds_per_teacher_work(scheduled, monkeypatch):
    watches, recorded, api = scheduled
    watches.extend([watch("-")] + [watch(str(i)) for i in range(poll.MAX_WATCHES)])
    with monkeypatch.context() as disabled:
        disabled.setattr(google_connections, "provider_enabled", lambda _: False)
        assert poll.candidates() == []
        assert asyncio.run(poll.poll_teacher("teacher")) == {"checked": 0, "failed": 0}
        api.assert_not_awaited()
    api.side_effect = TimeoutError()
    assert asyncio.run(poll.poll_teacher("teacher")) == {"checked": 0, "failed": poll.MAX_WATCHES}
    assert api.await_count == poll.MAX_WATCHES - 1  # never request the Classroom wildcard
    assert recorded == [(w["coursework_id"], None) for w in watches[:poll.MAX_WATCHES]]


@pytest.fixture
def scheduled_form(scheduled, monkeypatch):
    watches, recorded, api = scheduled
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider in {"classroom", "drive"})
    watches.append(dict(watch("quiz"), form_id="editor-id", drive_revision="drive-1"))
    return watches, recorded, api


def test_form_poll_uses_drive_and_keeps_only_response_ids_and_times(scheduled_form, monkeypatch, caplog):
    _, recorded, api = scheduled_form
    created = "2026-12-16T19:00:00Z"
    first = {"responseId": "r1", "createTime": created, "lastSubmittedTime": "2026-12-17T09:00:00.123456789Z"}
    second = {"responseId": "r2", "lastSubmittedTime": created}
    calls = []

    def respond(request):
        assert request.method == "GET"
        assert str(request.url).split("?")[0] == "https://forms.googleapis.com/v1/forms/editor-id/responses"
        params = dict(request.url.params)
        token = params.pop("pageToken", None)
        assert params == {"pageSize": "5000", "fields": "nextPageToken,responses(responseId,createTime,lastSubmittedTime)"}
        calls.append(token)
        if token:
            return httpx.Response(200, json={"responses": [first, second]})
        # Even a provider sending fields outside our mask cannot put them in the snapshot.
        extra = dict(first, answers={"q": "private answer"}, respondentEmail="private email", totalScore=80)
        return httpx.Response(200, json={"responses": [extra], "nextPageToken": "next"})

    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)))
    assert asyncio.run(poll.poll_teacher("teacher")) == {"checked": 1, "failed": 0}
    assert calls == [None, "next"]
    assert recorded == [("quiz", [first, second])]
    api.assert_awaited_once_with("teacher", "drive", expected_revision="drive-1")
    assert "private" not in caplog.text


@pytest.mark.parametrize("change", [
    {"form_id": "another-form"}, {"form_id": None}, {"drive_revision": "drive-2"}, {"revision": "classroom-2"},
])
def test_form_poll_rechecks_both_accounts_and_the_selected_form_on_each_page(scheduled_form, monkeypatch, change):
    watches, recorded, _ = scheduled_form
    calls = []

    def respond(request):
        calls.append(request.url.params.get("pageToken"))
        watches[0] = dict(watches[0], **change)
        return httpx.Response(200, json={"responses": [], "nextPageToken": "next"})

    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)))
    assert asyncio.run(poll.poll_teacher("teacher")) == {"checked": 0, "failed": 0}
    assert calls == [None] and recorded == []


@pytest.mark.parametrize("disabled", [True, False])
def test_drive_unavailable_does_not_request_classroom_instead(scheduled_form, monkeypatch, disabled):
    watches, recorded, api = scheduled_form
    if disabled:
        monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    else:
        watches[0]["drive_revision"] = None
    assert asyncio.run(poll.poll_teacher("teacher")) == {"checked": 0, "failed": 1}
    api.assert_not_awaited()
    assert recorded == [("quiz", None)]


@pytest.mark.parametrize("bad", [
    None, {"responseId": "r2"}, {"responseId": " ", "createTime": "2026-12-17T12:00:00Z"},
    {"responseId": "r2", "lastSubmittedTime": "private"},
    {"responseId": "r2", "lastSubmittedTime": "2026-12-17T12:00:00"},  # no timezone
    {"responseId": "r2", "createTime": "2026-12-17T12:00:00.000000002Z",
     "lastSubmittedTime": "2026-12-17T12:00:00.000000001Z"},
    {"responseId": "r2", "createTime": "2026-12-17T12:00:00Z", "lastSubmittedTime": "2026-12-16T12:00:00Z"},
    {"responseId": "r1", "createTime": "2026-12-18T00:00:00Z"},  # conflicting duplicate across pages
    403, 429,
])
def test_form_poll_discards_partial_results_on_bad_second_page(scheduled_form, monkeypatch, caplog, bad):
    _, recorded, _ = scheduled_form
    good = {"responseId": "r1", "createTime": "2026-12-16T19:00:00Z"}

    def respond(request):
        if not request.url.params.get("pageToken"):
            return httpx.Response(200, json={"responses": [good], "nextPageToken": "next"})
        if isinstance(bad, int):
            return httpx.Response(bad, json={"error": {"message": "private"}})
        return httpx.Response(200, json={"responses": [bad]})

    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)))
    assert asyncio.run(poll.poll_teacher("teacher")) == {"checked": 0, "failed": 1}
    assert recorded == [("quiz", None)]
    assert "private" not in caplog.text
