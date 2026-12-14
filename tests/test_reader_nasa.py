"""NASA public captions, never arbitrary browser URLs or other players on the page."""
import json
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import create_video, reader_nasa as nasa

URL = "https://svs.gsfc.nasa.gov/14527/"
PATH = "/vis/a010000/a014500/a014527/14527_Moonand2024TSE_CAPTIONS.en_US.vtt"
TRACK = {"media_type": "Captions", "label": "English", "url": "http://svs.gsfc.nasa.gov" + PATH}
VTT = """WEBVTT FILE

NOTE skip this comment
not a question

﻿1
00:00:00.900 --> 00:00:04.466
The <i>Moon</i> orbits Earth. Rowan Sparks
watches it pass.

2
00:00:04.466 --> 00:00:07.733
The Moon moves between Earth &amp; the Sun.

3
00:00:07.733 --> 00:00:10.755
The eclipse ends and sunlight returns.
"""


def record(*tracks):
    return dict(id=14527, title="Rowan Sparks and the Moon", media_groups=[
        dict(widget="Video player", items=[dict(type="media", instance=i) for i in
                                          ({"media_type": "Movie"}, *tracks)]),
        dict(widget="Basic text with HTML", items=[])])


@pytest.mark.parametrize("link", [URL + "?foo=bar", URL + "video", URL.replace("gov/", "gov.example/"),
                                  URL.replace("gov/", "gov:8000/"), URL.replace("14527", "014527"),
                                  URL.replace("https", "http"), URL.replace("svs", "me@svs")])
def test_only_canonical_product_urls(link):
    with pytest.raises(create_video.VideoProblem):
        create_video.parse(link)
    assert create_video.parse(URL).video_id == "nasa:14527"


def test_caption_scope_and_ambiguity():
    assert nasa._caption_path(record(TRACK), 14527) == PATH
    other = dict(TRACK, url=TRACK["url"].replace("14527_", "second_"))
    multiple = record(TRACK)
    multiple["media_groups"].append(multiple["media_groups"][0])
    for doc in (multiple, record(), record(TRACK, other), dict(record(TRACK), id=14528)):
        with pytest.raises(create_video.VideoProblem):
            nasa._caption_path(doc, 14527)
    for url in ("https://example.org/movie.vtt", TRACK["url"] + "?key=1",
                TRACK["url"].replace("/a014527/", "/a014528/"), TRACK["url"].replace("/a014527/", "/a014527/../")):
        with pytest.raises(create_video.VideoProblem):
            nasa._caption_path(record(dict(TRACK, url=url)), 14527)


def test_only_saved_create_captions_supply_key_evidence_and_never_a_youtube_time():
    from src.lms_agents.tools.browser_video import video_answer_sources

    video = {"url": URL}
    material = {"video": video, "reference": {"evidence_kind": "transcript", "sources": [
        {"id": "v1", "text": "A solar eclipse.", "seconds": 22}]}}
    assignment = {"work_order": {"browser_material": material},
                  "questions": [{"question_number": 1, "question_text": "What happens?", "answer": "An eclipse"}],
                  "answer_key": {"answer_key": [{"question_number": 1, "source_ref": "v1"}]}}
    assert video_answer_sources(assignment) == []
    video["create_video"] = True
    row = video_answer_sources(assignment)[0]
    assert row["source_text"] == "A solar eclipse." and "url" not in row and "seconds" not in row
    video["url"] += "?query=bad"
    assert video_answer_sources(assignment) == []


def test_public_record_only_and_whole_track(monkeypatch):
    get = Mock(side_effect=[json.dumps(record(TRACK)), VTT])
    monkeypatch.setattr(nasa, "_get", get)
    roster = Mock()
    roster.hide.side_effect = lambda s: s.replace("Rowan Sparks", "someone")
    lesson = nasa.read("14527", roster, "")
    assert [c.args[0] for c in get.call_args_list] == ["/api/14527/", PATH]
    assert lesson.url == URL and "Rowan" not in str(lesson)
    assert "The Moon" in lesson.evidence and "returns" in lesson.evidence and "& the" in lesson.evidence
    assert not lesson.partial and not any(text in lesson.evidence for text in ("NOTE", "-->", "<i>"))
    assert nasa._transcript(VTT.replace("00:00:07.733 --> 00:00:10", "00:25:07.733 --> 00:25:10"))[1]
    for data in ("<html>login</html>", "WEBVTT\n\n1\nbad", VTT.replace("00:00:10", "00:00:02")):
        with pytest.raises(create_video.VideoProblem):
            nasa._transcript(data)


@pytest.mark.parametrize("status,mime,size", [(301, "text/vtt", 10), (200, "text/html", 10), (200, "text/vtt", 11)])
def test_no_redirects_wrong_type_or_oversized_download(monkeypatch, status, mime, size):
    from contextlib import nullcontext

    response = Mock(status_code=status, headers={"content-type": mime})
    response.iter_bytes.return_value = [b"x" * size]
    stream = Mock(return_value=nullcontext(response))
    monkeypatch.setattr(nasa.httpx, "stream", stream)
    with pytest.raises(create_video.VideoProblem):
        nasa._get(PATH, "text/vtt", 10)
    assert stream.call_args.args == ("GET", nasa.ORIGIN + PATH)
    assert stream.call_args.kwargs["follow_redirects"] is False
