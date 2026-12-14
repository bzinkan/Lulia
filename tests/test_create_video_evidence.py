"""A selected public video is read across its running time without changing the pilot."""
import json
from contextlib import closing, nullcontext
from types import SimpleNamespace as Obj
from unittest.mock import Mock
from uuid import uuid4

import pytest
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import browser_video as sources
from src.lms_agents.tools import youtube_worksheet as video
from src.lms_agents.tools.db import get_connection


ID = "Time1234abc"
URL = "https://www.youtube.com/watch?v=" + ID
TITLE = "How glaciers move"
CHANNEL = "Field trip"
KIND = "video_observations"


def _reading(*times, duration="45:00", whole=True, warn=False):
    return {
        "duration": duration, "whole_video_checked": whole, "warn": warn,
        "points": [{"time": time, "observation": f"The marker on the glacier advances {i} meters downhill."}
                   for i, time in enumerate(times, 1)],
    }


def _resolve():
    return video.resolve_youtube_lesson("teacher", "class", "glacier movement", create=True, video_id=ID,
                                        search_title=f"{TITLE} {CHANNEL}")


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.setattr(video, "public_youtube_video", Mock(return_value=("3", None)))
    monkeypatch.setattr(video, "_metadata", Mock(return_value=(TITLE, CHANNEL)))
    monkeypatch.setattr(video, "_search", Mock(return_value=[ID]))
    generate = Mock()
    monkeypatch.setattr(video, "gemini_client", lambda: nullcontext(Obj(models=Obj(generate_content=generate))))
    monkeypatch.setattr(video, "record_gemini", Mock())
    return generate


def test_create_ignores_formatting_marks_in_public_metadata(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {"title": "How\u00a0\u202aglaciers\u202c move", "author_name": "Fie\u200dld trip"}
    monkeypatch.setattr(video.httpx, "get", Mock(return_value=response))
    assert video._metadata(ID, create=True) == (TITLE, CHANNEL)
    assert video._metadata(ID) == (None, None)
    response.json.return_value = {"title": "\u202a\u202c", "author_name": "Invalid\x00channel"}
    assert video._metadata(ID, create=True) == (None, None)


def test_public_verification_sends_only_clean_title_and_channel(monkeypatch):
    output = [Obj(type="web_search_call", action=Obj(sources=[Obj(url=URL), Obj(url="https://youtu.be/Other123abc")]))]
    search = Mock(return_value=Obj(output=output))
    client = Obj(raw=Obj(responses=Obj(create=search)))
    monkeypatch.setattr(video, "get_client", Mock(return_value=client))
    monkeypatch.setattr(video, "to_message", Mock())
    monkeypatch.setattr(video, "record", Mock())
    assert video._search("other topic", "3", requested_id=ID, search_title=f"{TITLE} {CHANNEL} {ID} {URL}") == [ID]
    request = search.call_args.kwargs
    assert json.loads(request["input"]) == {"title_and_channel": f"{TITLE} {CHANNEL}"}
    assert ID not in str(request) and "short" not in request["instructions"]
    assert request["store"] is False


@pytest.mark.parametrize("results", [[], ["Other123abc"]])
def test_same_title_or_oembed_alone_cannot_authorize_model(reader, results):
    video._search.return_value = results
    with pytest.raises(video.VideoLessonUnavailable, match="public"):
        _resolve()
    reader.assert_not_called()


def test_exact_public_catalog_match_ignores_grade_and_topic_but_never_takes_private_rows(monkeypatch):
    teacher, classroom, video_id = str(uuid4()), str(uuid4()), uuid4().hex[:11]
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        monkeypatch.setattr(sources, "transaction", lambda: nullcontext(cur))
        cur.execute("INSERT INTO teachers(teacher_id, email, name) VALUES (%s, %s, 'Test teacher')",
                    (teacher, f"{teacher}@test.example"))
        cur.execute("INSERT INTO classes(class_id, teacher_id, name, subject, school_year, grade_level) "
                    "VALUES (%s, %s, 'Class', 'Science', '2026-27', '3')", (classroom, teacher))
        cur.execute("INSERT INTO videos(title, hosting_type, youtube_video_id, status, scope, teacher_id, "
                    "grade_level, duration_seconds) VALUES ('A documentary', 'youtube_embed', %s, 'ready', "
                    "'teacher', %s, '11', 2400)", (video_id, teacher))
        assert sources.public_youtube_video(teacher, classroom, video_id) == ("3", None)
        cur.execute("UPDATE videos SET scope='public', teacher_id=NULL WHERE youtube_video_id=%s", (video_id,))
        assert sources.public_youtube_video(teacher, classroom, video_id)[1]["duration_seconds"] == 2400
        with pytest.raises(sources.VideoClassUnavailable):
            sources.public_youtube_video(str(uuid4()), classroom, video_id)
        conn.rollback()


@pytest.mark.parametrize("warn", [False, True])
def test_teacher_decides_suitability_and_receives_late_evidence(reader, warn):
    data = _reading("00:09", "20:15", "44:59", warn=warn)
    data.update(grade_safety="block", matches_language=False, teaches_topic=False)
    reader.return_value = Obj(text=json.dumps(data))
    grade, lesson = _resolve()
    assert grade == "3" and lesson.creator == CHANNEL
    assert bool(lesson.warning) == warn
    assert not lesson.partial and lesson.duration_seconds == 2700
    assert sources.create_coverage(lesson) == "Beginning, middle and end"
    result = sources.worksheet_sources(lesson.evidence, KIND, create=True, duration_seconds=lesson.duration_seconds)
    assert [(s["id"], s["section"], s["seconds"]) for s in result] == [
        ("v1", "beginning", 9), ("v2", "middle", 1215), ("v3", "end", 2699)]
    media, prompt = reader.call_args.kwargs["contents"]
    assert media.file_data.file_uri == URL and "MM:SS" in prompt and "first twelve" not in prompt


def test_public_transcript_supplies_sections_without_inventing_times(reader):
    transcript = "A moving glacier carries the rocks at its base. " * 3
    video.public_youtube_video.return_value = ("3", {"transcript_text": transcript, "duration_seconds": 300})
    reader.return_value = Obj(text=json.dumps(_reading("00:09", "00:30", "01:15")))
    _, lesson = _resolve()
    video._search.assert_not_called()
    assert lesson.evidence_kind == "transcript" and lesson.partial
    assert sources.create_coverage(lesson) == "Available transcript passages only"
    passages = sources.worksheet_sources(lesson.evidence, lesson.evidence_kind, create=True)
    assert {s["section"] for s in passages} == {"beginning", "middle", "end"}
    assert all("seconds" not in s for s in passages)
    assert " ".join(s["text"] for s in passages) == transcript.strip()


@pytest.mark.parametrize("concern, expected", [
    ("graphic_violence", "graphic violence"), ("explicit_content", "explicit content"),
    ("hate_advocacy", "language promoting hate"), ("unexpected raw text", "inappropriate material")])
def test_warning_reasons_are_closed_and_do_not_echo_the_model(reader, concern, expected):
    data = _reading("00:10", "20:00", "42:59", warn=True)
    reader.return_value = Obj(text=json.dumps({**data, "concern": concern}))
    _, lesson = _resolve()
    assert expected in lesson.warning and "unexpected raw text" not in lesson.warning
    assert lesson.evidence and not lesson.partial


def test_complete_timed_evidence_wins_over_fragmentary_public_captions(reader):
    video.public_youtube_video.return_value = ("3", {
        "transcript_text": "The opening shows a glacier and a river. " * 4, "duration_seconds": 2400})
    reader.return_value = Obj(text=json.dumps(_reading("01:00", "18:00", "39:00")))
    _, lesson = _resolve()
    assert video.record_gemini.call_args.kwargs["agent"] == "create_video"
    assert not lesson.partial and lesson.duration_seconds == 2400
    assert lesson.evidence_kind == KIND and "39:00" in lesson.evidence


@pytest.mark.parametrize("times, coverage", [
    (["01:20"], "Beginning only"), (["00:19", "44:23"], "Beginning and end only")])
def test_one_or_two_supported_moments_are_partial_only_in_create(reader, times, coverage):
    reader.return_value = Obj(text=json.dumps(_reading(*times)))
    _, lesson = _resolve()
    assert lesson.partial and sources.create_coverage(lesson) == coverage
    assert len(lesson.evidence.splitlines()) == len(times)
    pilot = {"grade_safety": "allow", "whole_video_checked": True, "teaches_topic": True, "matches_language": True,
             "points": [{"seconds": i, "observation": f"The glacier advances {i} meters."} for i in range(len(times))]}
    reader.return_value = Obj(text=json.dumps(pilot))
    assert video._observe(ID, "glacier movement", "3").evidence is None


def test_known_duration_beats_estimate_and_incomplete_sections_are_labeled(reader):
    video.public_youtube_video.return_value = ("3", {"duration_seconds": 240})
    data = _reading("00:01", 212, "00:65", "01:20", "01:20", "01:45", "01:15", "04:00", "04:01")
    reader.return_value = Obj(text=json.dumps(data))
    _, lesson = _resolve()
    assert lesson.duration_seconds == 240 and lesson.partial
    assert sources.create_coverage(lesson) == "Beginning and middle only"
    assert [line[:5] for line in lesson.evidence.splitlines()] == ["00:01", "01:20", "01:45"]
    reader.return_value = Obj(text=json.dumps(_reading("00:05", "01:41", "03:33", whole=False)))
    _, lesson = _resolve()
    assert lesson.partial and "Only parts" in sources.create_coverage(lesson)


def test_no_evidence_and_provider_failure_have_separate_plain_replies(reader):
    reader.return_value = Obj(text=json.dumps(_reading()))
    with pytest.raises(video.VideoLessonUnavailable, match="enough details"):
        _resolve()
    reader.return_value = Obj(text=json.dumps(_reading("00:05", "01:41", "03:33", duration=445)))
    with pytest.raises(video.VideoLessonUnavailable, match="enough details") as unavailable:
        _resolve()
    assert unavailable.value.status == 422
    reader.return_value = Obj(candidates=[], prompt_feedback=Obj(block_reason="SAFETY"))
    with pytest.raises(video.VideoLessonUnavailable, match="another public") as blocked:
        _resolve()
    assert blocked.value.status == 422
    reader.side_effect = TimeoutError("raw response")
    with pytest.raises(video.VideoLessonUnavailable, match="try again") as failed:
        _resolve()
    assert failed.value.status == 503 and "raw response" not in str(failed.value)


def test_late_watch_link_requires_trusted_create_marker_and_saved_duration():
    evidence = "101:02 — The glacier leaves a valley behind."
    assert "seconds" not in sources.worksheet_sources(evidence, KIND)[0]
    result = sources.worksheet_sources(evidence, KIND, create=True, duration_seconds=6300)
    video_info = {"url": URL, "duration_seconds": 6300}
    material = {"video": video_info, "reference": {"sources": result, "evidence_kind": KIND}}
    assignment = {"work_order": {"browser_material": material},
                  "questions": [{"question_number": 1, "question_text": "What remains?", "answer": "A valley"}],
                  "answer_key": {"answer_key": [{"question_number": 1, "source_ref": "v1"}]}}
    assert "url" not in sources.video_answer_sources(assignment)[0]
    video_info["create_video"] = True
    assert sources.video_answer_sources(assignment)[0]["url"] == URL + "&t=6062s"
    for invalid in [6062, None, "6300", True]:
        video_info["duration_seconds"] = invalid
        assert "url" not in sources.video_answer_sources(assignment)[0]


def test_thirty_minute_video_keeps_the_decisive_last_observation(reader):
    data = _reading("00:15", "15:00", "29:25", duration="30:00")
    data["points"][-1]["observation"] = "Only at the end does the glacier uncover a hidden valley."
    reader.return_value = Obj(text=json.dumps(data))
    _, lesson = _resolve()
    assert lesson.duration_seconds == 1800 and not lesson.partial
    result = sources.worksheet_sources(lesson.evidence, KIND, create=True, duration_seconds=lesson.duration_seconds)
    assert [(s["section"], s["seconds"]) for s in result] == [
        ("beginning", 15), ("middle", 900), ("end", 1765)]
    assert "hidden valley" in result[-1]["text"]
