import json
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import youtube_worksheet as video
from src.lms_agents.tools.browser_video import YouTubeLesson


def test_worker_meters_optional_render_and_embedding_without_recording_content(monkeypatch):
    from io import BytesIO
    from uuid import uuid4
    import google.generativeai as genai
    from src.lms_agents.inngest.functions.assignment_generation import _usage
    from src.lms_agents.tools import bedrock_embedding, gemini_worksheet_renderer, llm_usage

    task_id, teacher, assignment = (str(uuid4()) for _ in range(3))
    wo = {"teacher_id": teacher, "browser_material": {"pilot_task_id": task_id}}
    rows = []
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("GOOGLE_GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(llm_usage, "_insert", rows.append)
    model = Mock()
    monkeypatch.setattr(genai, "GenerativeModel", lambda *a, **kw: model)
    monkeypatch.setattr(genai, "configure", lambda **kw: None)
    model.generate_content.return_value = Obj(text="Generated sheet", response_id="render-1",
        usage_metadata=Obj(prompt_token_count=100, cached_content_token_count=10, candidates_token_count=12,
                           total_token_count=119))  # Older renderer SDK omits the 7 thinking tokens.
    bedrock = Mock()
    bedrock.invoke_model.return_value = {"body": BytesIO(b'{"inputTextTokenCount":10,"embedding":[1.0]}'),
                                         "ResponseMetadata": {"RequestId": "embedding-1"}}
    monkeypatch.setattr(bedrock_embedding, "_get_client", lambda: bedrock)
    monkeypatch.setenv("BEDROCK_EMBEDDING_MODEL", "amazon.titan-embed-text-v2:0")
    with _usage(wo, assignment):
        assert gemini_worksheet_renderer._call_gemini("private sample", "gemini-2.5-pro") == "Generated sheet"
        assert bedrock_embedding.embed_text("private sample") == [1.0]
        model.generate_content.side_effect = TimeoutError()
        with pytest.raises(TimeoutError):
            gemini_worksheet_renderer._call_gemini("private sample", "gemini-2.5-pro")
    rendered, embedded, interrupted = rows
    assert rendered["measured"] and rendered["agent"] == "worksheet_renderer" and rendered["output_tokens"] == 19
    assert rendered["cost_usd"] == pytest.approx((90 * 1.25 + 10 * 0.125 + 19 * 10) / 1_000_000)
    assert embedded["measured"] and embedded["cost_usd"] == 0.0000002 and embedded["provider_response_id"] == "embedding-1"
    assert not interrupted["measured"] and interrupted["agent"] == "worksheet_renderer"
    assert all(r["browser_task_id"] == task_id and r["assignment_id"] == assignment for r in rows)
    assert "private sample" not in str(rows) and "Generated sheet" not in str(rows)
    assert llm_usage.estimate_cost_usd("gemini-2.5-pro", 200001, 10) == pytest.approx((200001 * 2.50 + 150) / 1e6)
    assert llm_usage.estimate_cost_usd("gemini-2.5-pro-experimental-unknown", 500, 10) == 0


def test_search_uses_source_urls_and_ignores_uncited_model_text():
    cited = "https://www.youtube.com/watch?v=12345678abc&utm_source=openai"
    search = Obj(type="web_search_call", action=Obj(sources=[
        Obj(url="https://youtube.com.example/watch?v=bad00000000"), Obj(url=cited),
        Obj(url="https://www.youtube.com/watch?v=BBBBBBBBBBB")]))
    message = Obj(type="message", content=[Obj(text="https://youtu.be/FAKEvideo00",
        annotations=[Obj(type="url_citation",url=cited)])])
    assert video._source_ids([search, message]) == ["12345678abc", "BBBBBBBBBBB"]
    assert video._source_ids([search, message], ["12345678abc"]) == ["BBBBBBBBBBB"]


def test_answer_key_links_only_use_saved_observation_times_and_honor_teacher_corrections():
    from src.lms_agents.tools.browser_video import worksheet_sources, video_answer_sources

    url = "https://www.youtube.com/watch?v=12345678abc"
    observation = "Water droplets collect on the lid."
    sources = worksheet_sources("00:52 — " + observation, "video_observations")
    assert sources == [{"id": "v1", "text": observation, "seconds": 52}]
    source = {"video": {"url": url}, "reference": {"sources": sources, "evidence_kind": "video_observations"}}
    question = {"question_number": 1, "question_text": "What forms?", "answer": "Water droplets"}
    assignment = {"work_order": {"browser_material": source}, "questions": [question],
                  "answer_key": {"answer_key": [{"question_number": 1, "source_ref": "v1"}]}}
    row, = video_answer_sources(assignment)
    assert row["url"] == url + "&t=52s" and row["source_text"] == observation
    assert row["answer"] == "Water droplets" and row["question"] == question["question_text"]
    assignment["key_corrections"] = {"1": "Condensation"}
    row, = video_answer_sources(assignment)
    assert row["answer"] == "Condensation" and row["corrected"] and "url" not in row
    del assignment["key_corrections"]
    source["reference"] = {"sources": worksheet_sources("00:52 — " + observation, "transcript"), "evidence_kind": "transcript"}
    row, = video_answer_sources(assignment)
    assert row["source_text"].endswith(observation) and "url" not in row
    source["reference"] = {"excerpt": observation}
    assert video_answer_sources(assignment) == []


def test_changed_video_question_needs_a_checked_citation(monkeypatch):
    from src.lms_agents.tools import assignment_refiner as refiner
    question = {"question_number": 2, "question_text": "What forms?", "answer": "Droplets"}
    sources = [{"id": "v2", "text": "Droplets form on the cold surface."}]
    def check(result):
        monkeypatch.setattr(refiner, "_call_claude", Mock(return_value=json.dumps(result)))
        return refiner.check_changed_answers(None, [question], "3", "Science", sources)
    for result in ({}, {"results": []}, {"results": [{"question_number": 2, "correct": True, "source_ref": "fake"}]}):
        assert not check(result)["ok"]
    assert check({"results": [{"question_number": 2, "correct": True, "source_ref": "v2"}]})["source_refs"] == {2: "v2"}


def test_video_evidence_requires_relevance_and_distinct_observed_moments(monkeypatch):
    client = Mock()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(video, "gemini_client", lambda: client)
    facts = [
        {"seconds": 10, "observation": "The presenter heats a shallow pan and liquid water evaporates."},
        {"seconds": 52, "observation": "Small droplets form on a chilled lid as the water vapor cools."},
        {"seconds": 107, "observation": "Droplets collect and fall into the cup beneath the lid."}]
    def inspect(decision, points, whole=True, matches_language=True):
        client.models.generate_content.return_value = Obj(text=json.dumps({
            "grade_safety":decision,"whole_video_checked":whole,"teaches_topic":True,"points":points,
            "matches_language": matches_language}))
        return video._observe("12345678abc","water cycle","3")
    assert inspect("allow",facts,matches_language=False).evidence is None
    assert inspect("allow",facts,matches_language=None).evidence is None
    assert inspect("block",facts).evidence is None
    assert inspect("allow",[facts[0]] * 3).evidence is None
    assert inspect("allow",facts,False).decision == "review"
    assert inspect("unknown",facts).decision == "review"
    assert "00:52" in inspect("allow",facts).evidence
    call = client.models.generate_content.call_args.kwargs
    assert any(getattr(part,"file_data",None) and part.file_data.file_uri.endswith("12345678abc")
               for part in call["contents"])


def test_catalog_shortcut_and_live_miss_never_make_a_title_only_worksheet(monkeypatch):
    lesson = YouTubeLesson("12345678abc","Water in motion","Transcript from the selected video.")
    monkeypatch.setenv("GOOGLE_GEMINI_API_KEY","configured")
    monkeypatch.setattr(video,"_observe",lambda *args: video.Assessment("allow",True,None))
    monkeypatch.setattr(video,"_metadata",lambda vid: (lesson.title,None))
    monkeypatch.setattr(video,"find_youtube_lesson",lambda *args: ("3",lesson))
    assert video.resolve_youtube_lesson("teacher","class","water cycle") == ("3",lesson)
    monkeypatch.setattr(video,"find_youtube_lesson",lambda *args: ("7",None))
    monkeypatch.setenv("GOOGLE_GEMINI_API_KEY","configured")
    monkeypatch.setattr(video,"_search",lambda *args: ["12345678abc"])
    monkeypatch.setattr(video,"_metadata",lambda vid: ("Water in motion",None))
    monkeypatch.setattr(video,"_observe",lambda *args: video.Assessment("block",True,None))
    with pytest.raises(video.VideoLessonUnavailable) as failure:
        video.resolve_youtube_lesson("teacher","class","water cycle")
    assert failure.value.status == 422
    monkeypatch.setattr(video,"_observe",lambda *args: video.Assessment("allow",True,"00:52 Droplets formed on a chilled lid."))
    grade, found = video.resolve_youtube_lesson("teacher","class","water cycle")
    assert (grade,found.url,found.evidence_kind) == ("7",lesson.url,"video_observations")


def test_specific_catalog_video_without_full_media_check_needs_preview(monkeypatch):
    lesson = YouTubeLesson("12345678abc","Puberty and health","Educational source transcript.")
    monkeypatch.setattr(video,"_metadata",lambda vid: (lesson.title,None))
    monkeypatch.setattr(video,"find_youtube_lesson",lambda *args: ("7",lesson))
    monkeypatch.delenv("GOOGLE_GEMINI_API_KEY",raising=False)
    with pytest.raises(video.VideoReviewNeeded) as warning:
        video.resolve_youtube_lesson("teacher","class","health")
    assert warning.value.lesson == lesson and warning.value.grade == "7"
    monkeypatch.setattr(video,"_metadata",lambda vid: (None,None))
    with pytest.raises(video.VideoLessonUnavailable):
        video.resolve_youtube_lesson("teacher","class","health")


def test_explicit_provider_safety_block_cannot_be_approved(monkeypatch):
    client = Mock()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(video, "gemini_client", lambda: client)
    client.models.generate_content.return_value = Obj(candidates=[], prompt_feedback=Obj(block_reason="PROHIBITED_CONTENT"))
    assert video._observe("12345678abc","health","7") == video.Assessment("block", False, None)
    assert video._clearly_restricted("[18+] publisher trailer")
    assert video._clearly_restricted("Porn videos")
    assert not video._clearly_restricted("Media literacy: how platforms label NSFW adult videos")
    assert not video._clearly_restricted("Media literacy: online casino bonus advertising tactics")


def test_private_catalog_media_stays_out_of_the_external_video_model(monkeypatch):
    lesson = YouTubeLesson("12345678abc", "Our health lesson", "Reviewed class transcript.", private_catalog=True)
    monkeypatch.setenv("GOOGLE_GEMINI_API_KEY", "configured")
    monkeypatch.setattr(video, "find_youtube_lesson", lambda *args: ("7", lesson))
    monkeypatch.setattr(video, "_metadata", lambda vid: (lesson.title,None))
    observe = Mock(side_effect=AssertionError("A class-private video must not leave Lulia for media analysis"))
    monkeypatch.setattr(video, "_observe", observe)
    with pytest.raises(video.VideoReviewNeeded) as warning:
        video.resolve_youtube_lesson("teacher", "class", "health")
    assert warning.value.lesson == lesson
    observe.assert_not_called()
    denied = YouTubeLesson(lesson.youtube_id, lesson.title, "Place your bets now.", private_catalog=True)
    monkeypatch.setattr(video, "find_youtube_lesson", lambda *args: ("7", denied))
    monkeypatch.setattr(video, "_search", lambda *args: [])
    with pytest.raises(video.VideoLessonUnavailable):
        video.resolve_youtube_lesson("teacher", "class", "health")
    observe.assert_not_called()


def test_live_search_skips_blocked_then_prefers_clear_over_warning(monkeypatch):
    monkeypatch.setenv("GOOGLE_GEMINI_API_KEY","configured")
    monkeypatch.setattr(video,"find_youtube_lesson",lambda *args: ("4",None))
    candidates = ["bad00000000","mid00000000","yes00000000"]
    monkeypatch.setattr(video,"_search",lambda *args: candidates)
    monkeypatch.setattr(video,"_metadata",lambda vid: ("Classroom source",None))
    decisions = dict(zip(candidates,["block","review","allow"]))
    monkeypatch.setattr(video,"_observe",lambda vid,*args: video.Assessment(decisions[vid],True,"Observed facts"))
    assert video.resolve_youtube_lesson("teacher","class","history")[1].youtube_id == candidates[2]
    candidates.pop()
    with pytest.raises(video.VideoReviewNeeded) as review:
        video.resolve_youtube_lesson("teacher","class","history")
    assert review.value.lesson.youtube_id == candidates[1]


def test_linked_video_is_verified_in_the_requested_language_or_fails_without_substitution(monkeypatch):
    monkeypatch.setenv("GOOGLE_GEMINI_API_KEY", "configured")
    monkeypatch.setattr(video, "find_youtube_lesson", lambda *args: ("5", None))
    monkeypatch.setattr(video, "_metadata", lambda vid: ("The Water Cycle",None))
    requested = "Teach123abc"
    other = "Other123abc"
    search = Mock(return_value=[other, requested])
    observe = Mock(return_value=video.Assessment("allow", True, "Observed teaching"))
    monkeypatch.setattr(video, "_search", search)
    monkeypatch.setattr(video, "_observe", observe)
    _, lesson = video.resolve_youtube_lesson("teacher", "class", "water cycle", video_id=requested, language="Spanish")
    assert lesson.youtube_id == requested
    observe.assert_called_once_with(requested, "water cycle", "5", "Spanish")
    assert "Spanish" in search.call_args.args
    observe.reset_mock()
    search.return_value = [other]
    with pytest.raises(video.VideoLessonUnavailable, match="linked video"):
        video.resolve_youtube_lesson("teacher", "class", "water cycle", video_id=requested)
    observe.assert_not_called()


def test_alternative_skips_repeated_catalog_and_live_results_before_inspection(monkeypatch):
    rejected = YouTubeLesson("v0000000091", "First lesson", "First transcript.")
    alternative = "v0000000092"
    monkeypatch.setenv("GOOGLE_GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(video, "find_youtube_lesson", Mock(return_value=("5", rejected)))
    monkeypatch.setattr(video, "_search", Mock(return_value=[rejected.youtube_id, alternative]))
    title = Mock(return_value=("A different water cycle lesson","Science Studio"))
    observe = Mock(return_value=video.Assessment("allow", True, "Observed teaching."))
    monkeypatch.setattr(video, "_metadata", title)
    monkeypatch.setattr(video, "_observe", observe)
    _, chosen = video.resolve_youtube_lesson("teacher", "class", "water cycle", (rejected.youtube_id,))
    assert chosen.youtube_id == alternative and chosen.creator == "Science Studio"
    title.assert_called_once_with(alternative)
    observe.assert_called_once_with(alternative, "water cycle", "5", "English")

    with pytest.raises(video.VideoLessonUnavailable, match="different video"):
        video.resolve_youtube_lesson("teacher", "class", "water cycle", (rejected.youtube_id, alternative))
