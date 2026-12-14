"""The Reader may suggest a public watch link. Only another teacher action can use it."""
import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from test_create_video import URL, VID, lab
from src.lms_agents.tools import llm_usage, youtube_worksheet as yt
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.reader_video_lookup import check_publisher, find

PATH = "/create/video-matches"
TITLE = "How plants grow"
PUBLISHER = "PBS"


def request_for(lab, **changes):
    return {"class_id": lab.classroom, "publisher": PUBLISHER, "title": TITLE, **changes}


def test_only_an_enabled_teacher_with_an_active_owned_class_and_grade_can_search(lab, monkeypatch):
    body = request_for(lab)
    assert TestClient(lab.app).post(PATH, json=body).status_code == 401
    assert lab.client.post(PATH, headers=lab.headers(lab.other), json=body).status_code == 404
    monkeypatch.setenv("LULIA_CREATE_VIDEO", "off")
    assert lab.client.post(PATH, json=body).status_code == 403
    monkeypatch.setenv("LULIA_CREATE_VIDEO", "public")
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='?' WHERE class_id=%s", (lab.classroom,))
    assert lab.client.post(PATH, json=body).status_code == 422
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='5', archived_at=now() WHERE class_id=%s", (lab.classroom,))
    assert lab.client.post(PATH, json=body).status_code == 404
    lab.search.assert_not_called()


def test_never_search_for_private_fields_even_when_extra_keys_are_attached(lab):
    for bad in ({"title": ""}, {"title": "x" * 181}, {"publisher": "x" * 81}, {"title": "Rowan Sparks planting seeds"},
                {"title": "growth https://example.com/lesson"}, {"title": "example.org/lesson"},
                {"title": "Plants secret_token=private"}, {"title": "Plants user@example.org"},
                {"title": "Plants video_id=Acde_fG9-12"}, {"title": "nasa:1234"}, {"title": "STUDENT_1_1"},
                {"title": f"Plant {lab.teacher}"}, {"title": "Classroom 12345678"},
                {"publisher": "lesson@example.org"}, {"publisher": URL}, {"credentials": "secret"}):
        assert lab.client.post(PATH, json=request_for(lab, **bad)).status_code == 422
    lab.search.assert_not_called()


def test_title_lookup_uses_real_youtube_search_sources_and_checked_metadata(monkeypatch):
    check_publisher("Ted Smith")
    other = "Other123abc"
    urls = [URL, URL, "https://not-youtube.example/watch?v=" + VID, "https://youtu.be/" + other]
    output = [Obj(type="web_search_call", action=Obj(sources=[Obj(url=url) for url in urls]))]
    search = Mock(return_value=Obj(output=output))
    monkeypatch.setattr(yt, "get_client", Mock(return_value=Obj(raw=Obj(responses=Obj(create=search)))))
    monkeypatch.setattr(yt, "to_message", Mock())
    monkeypatch.setattr(yt, "record", Mock())
    monkeypatch.setattr(yt, "_metadata", Mock(side_effect=[("Earth & Moon", "Science"), ("Earth", "TED-Ed")]))
    monkeypatch.setattr("src.lms_agents.tools.reader_video_lookup.take_check", Mock())
    result = find("teacher", Obj(hide=lambda value: value), "Earth & Moon? | Gravity101a", "PBS")
    assert result["matches"] == [{"video_id": VID, "title": "Earth & Moon", "creator": "Science"}]
    request = search.call_args.kwargs
    assert json.loads(request["input"]) == {"title_and_channel": "Earth & Moon? | Gravity101a PBS"}
    assert request["tools"][0]["filters"] == {"allowed_domains": ["youtube.com"]}
    assert request["store"] is False and yt._metadata.call_count == 2


def test_restrictions_use_the_publisher_and_channel_before_any_model(lab):
    for publisher in ("TED", "TED-Ed", "TED–Ed Español", "The Amoeba Sisters", "Khan Academy", "Khan Academy Kids"):
        assert lab.client.post(PATH, json=request_for(lab, publisher=publisher)).status_code == 422
        lab.metadata.return_value = (TITLE, publisher)
        reply = lab.post(URL)["message"]
        assert "own words" in reply["text"] and not reply.get("actions")
    lab.search.assert_not_called()
    lab.observe.assert_not_called()
    lab.metadata.return_value = ("A crash course about Khan Academy", "CrashCourse")
    assert lab.post(URL)["message"]["actions"]


def test_search_is_metered_off_loop_and_returns_only_possible_matches(lab, monkeypatch):
    monkeypatch.setenv("CREATE_VIDEO_DAILY_CHECKS", "1")

    def search(*args, **kwargs):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        context = llm_usage.current_context()
        assert context["teacher_id"] == lab.teacher and context["work_order_id"]
        assert context["agent"] == "reader_video_lookup"
        return [VID, VID, "Other123abc", "invalid", "Plant123abc"]

    lab.search.side_effect = search
    lab.metadata.side_effect = [(TITLE + " with Rowan", "Sparks Science"), (TITLE, "Khan Academy"),
                                ("A very different lesson", "Geometry")]
    result = lab.client.post(PATH, json=request_for(lab))
    assert result.status_code == 200, result.text
    answer = result.json()
    assert [v["video_id"] for v in answer["matches"]] == [VID]
    assert set(answer["matches"][0]) == {"video_id", "title", "creator"}
    assert "Rowan" not in result.text and "Sparks" not in result.text
    assert "possible" in answer["message"].lower()
    assert lab.client.post(PATH, json=request_for(lab)).status_code == 429
    assert lab.search.call_count == 1
    lab.observe.assert_not_called()
    lab.deck.assert_not_called()
    lab.send.assert_not_called()


def test_empty_search_and_provider_failure_are_distinct_and_do_not_echo_exceptions(lab):
    lab.search.return_value = []
    empty = lab.client.post(PATH, json=request_for(lab))
    assert empty.status_code == 200 and empty.json()["matches"] == []
    assert "topic" in empty.json()["message"]
    lab.search.side_effect = RuntimeError("private server details")
    failure = lab.client.post(PATH, json=request_for(lab))
    assert failure.status_code == 503 and "private" not in failure.text
    lab.search.side_effect = None
    lab.search.return_value = [VID]
    lab.metadata.side_effect = RuntimeError("private metadata details")
    assert lab.client.post(PATH, json=request_for(lab)).status_code == 503
    lab.observe.assert_not_called()
