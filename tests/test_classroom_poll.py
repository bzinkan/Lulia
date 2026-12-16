"""The scheduled path may fetch only Classroom submission metadata."""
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
