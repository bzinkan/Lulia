"""Create's real HTTP, class, quota, encrypted handoff and artifact paths, without paid calls."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.lms_agents.config.feature_flags import create_video_enabled
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.routers import create
from src.lms_agents.tools import auth, browser_video_slides, create_orchestrator, create_video, llm_usage
from src.lms_agents.tools import video_review, youtube_worksheet as yt
from src.lms_agents.tools.google_integration_sync import transaction

VID = "Acde_fG9-12"
URL = "https://www.youtube.com/watch?v=" + VID
EVIDENCE = ("00:19 — The film opens with a plant absorbing sunlight.\n"
            "21:11 — The narrator describes how plants use water.\n"
            "42:15 — The final experiment shows how a plant produces sugar.")


@pytest.mark.parametrize("link", [URL + "&list=abc&t=23s", f"https://youtu.be/{VID}?si=abc",
                                  f"https://m.youtube.com/watch?v={VID}"])
def test_parse_video_request(link):
    req = create_video.parse(f"Make a 15-question worksheet on photosynthesis {link} with an answer key.")
    assert req.video_id == VID and req.kind == "worksheet" and req.count == 15
    assert req.topic == "photosynthesis" and VID not in req.directions
    assert create_video.parse(f"{link} make a worksheet").topic == ""
    assert create_video.parse(f"Make slides with questions {link}").kind == "slide_deck"
    assert create_video.parse(f"{link} Focus on the causes of the Civil War").topic == "the causes of the Civil War"
    assert create_video.parse(f"Make a worksheet about plant life from {link}").topic == "plant life"
    with pytest.raises(create_video.VideoProblem, match="1 and 50"):
        create_video.parse(f"100 questions {link}")


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    monkeypatch.setenv("LULIA_CREATE_VIDEO", "public")
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "off")
    monkeypatch.setenv("CREATE_VIDEO_DAILY_CHECKS", "20")
    app = FastAPI()
    app.include_router(create.router)
    teacher, other, classroom = (str(uuid4()) for _ in range(3))
    with transaction() as cur:
        for tid in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES(%s,%s,'Teacher')",
                        (tid, f"{tid}@test.example"))
        cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                    "VALUES (%s,%s,'Lab','Science','5','2026-2027')", (classroom, teacher))
        cur.execute("INSERT INTO students(class_id,class_number,display_name) VALUES (%s,1,'Rowan Sparks')",
                    (classroom,))
    def headers(tid):
        return {"Authorization": "Bearer " + auth.make_token(tid, f"{tid}@test.example")}
    client = TestClient(app, headers=headers(teacher))
    send = AsyncMock(return_value=["queued"])
    monkeypatch.setattr(inngest_client, "send", send)
    monkeypatch.setattr(create_orchestrator, "match_codes", Mock(return_value=[]))
    monkeypatch.setattr(create_orchestrator, "_read_topic", AsyncMock(side_effect=AssertionError("Unexpected intent")))
    metadata = Mock(return_value=("Photosynthesis", "Botany"))
    search = Mock(return_value=[VID])
    observe = Mock(return_value=yt.Assessment("allow", True, EVIDENCE, False, 2700))
    monkeypatch.setattr(yt, "_metadata", metadata)
    monkeypatch.setattr(yt, "_search", search)
    monkeypatch.setattr(yt, "_observe", observe)
    deck = Mock(return_value=({"title": "Plants", "questions": [], "deck": {"slide_count": 4}}, {}, {}))
    monkeypatch.setattr(browser_video_slides, "make_video_slides", deck)

    def post(message="", *, class_id=classroom, **kw):
        response = client.post("/create/turns", json=dict(class_id=class_id, message=message, **kw))
        assert response.status_code == 200, response.text
        assert "video_review" not in response.text
        return response.json()

    def click(result, choice):
        button = next(b for b in result["message"]["actions"] if b["video_choice"] == choice)
        return post(action="from_video", thread_id=result["thread_id"], class_id=None,
                    **{k: v for k, v in button.items() if k.startswith("video_")})
    try:
        yield SimpleNamespace(**locals())
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM teacher_feature_overrides WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))


def choices(result):
    return [b["video_choice"] for b in result["message"].get("actions", [])]


def test_link_only_reuses_checked_source_for_both_materials_and_reload(lab, monkeypatch):
    monkeypatch.setenv("CREATE_VIDEO_DAILY_CHECKS", "1")
    first = lab.post(URL)
    assert choices(first) == ["worksheet", "slide_deck"]
    assert first["message"]["video"]["creator"] == "Botany"
    assert lab.observe.call_args.args[1] == "Photosynthesis"
    sheet = lab.click(first, "worksheet")
    assert sheet["message"]["kind"] == "make" and sheet["artifact"]["status"] == "generating"
    payload = lab.send.call_args.args[0].data["work_order"]
    assert payload["output_template_id"] == "worksheet" and payload["topic"] == "Photosynthesis"
    assert payload["browser_material"]["reference"]["sources"][-1]["seconds"] == 2535
    detail = lab.client.get("/create/threads/" + first["thread_id"])
    assert detail.status_code == 200 and "video_review" not in detail.text
    slides = lab.click(sheet, "slide_deck")
    assert slides["message"]["kind"] == "slides" and len(slides["artifacts"]) == 2
    assert slides["artifact"]["output_template_id"] == "slide_deck"
    assert lab.deck.call_args.args[1] == payload["browser_material"]["reference"]["sources"]
    assert "video checks" in lab.post(URL)["message"]["text"]
    assert lab.metadata.call_count == lab.search.call_count == lab.observe.call_count == 1


def test_nasa_captioned_video_retains_its_own_source_for_both_formats(lab, monkeypatch):
    from src.lms_agents.tools import reader_nasa

    link = "https://svs.gsfc.nasa.gov/14527/"
    lesson = reader_nasa.NasaLesson("14527", "An eclipse", "The Moon orbits Earth. " * 90, "transcript", False)
    read = Mock(return_value=lesson)
    monkeypatch.setattr(reader_nasa, "read", read)
    sheet = lab.post(link, template_id="worksheet")
    assert sheet["message"]["kind"] == "make"
    assert sheet["message"]["actions"][0]["video_id"] == "nasa:14527"
    material = lab.send.call_args.args[0].data["work_order"]["browser_material"]
    assert material["video"]["url"] == link and "NASA" in material["video"]["coverage"]
    sources = material["reference"]["sources"]
    assert {s["section"] for s in sources} == {"beginning", "middle", "end"}
    assert all("seconds" not in s for s in sources)
    slides = lab.click(sheet, "slide_deck")
    assert slides["message"]["kind"] == "slides" and slides["message"]["video"]["url"] == link
    assert lab.deck.call_args.args[1] == sources
    assert read.call_count == 1
    assert not lab.metadata.called and not lab.search.called and not lab.observe.called


def test_nasa_unavailable_never_substitutes_another_video(lab, monkeypatch):
    from src.lms_agents.tools import reader_nasa

    monkeypatch.setattr(reader_nasa, "_get", Mock(return_value="{}"))
    reply = lab.post("https://svs.gsfc.nasa.gov/14527/", template_id="slide_deck")
    assert "caption" in reply["message"]["text"] and not choices(reply)
    assert not lab.deck.called and not lab.send.called and not lab.search.called


def test_teacher_can_proceed_after_warning_without_rechecking(lab):
    lab.observe.return_value = yt.Assessment("warn", True, EVIDENCE, False, 2700, "This video contains graphic scenes.")
    warning = lab.post(f"Make a worksheet {URL}")
    assert choices(warning) == ["approve", "cancel"] and "graphic" in warning["message"]["text"]
    lab.send.assert_not_called()
    button = warning["message"]["actions"][0]
    spoof = lab.post(action="from_video", thread_id=warning["thread_id"], video_choice="worksheet",
                     video_id=VID, video_request_id=button["video_request_id"])
    assert "no longer" in spoof["message"]["text"]
    lab.send.assert_not_called()
    assert lab.click(warning, "approve")["message"]["kind"] == "make"
    assert lab.observe.call_count == 1
    assert "no longer" in lab.click(warning, "approve")["message"]["text"]
    assert lab.send.call_count == 1


def test_partial_requires_a_separate_choice_and_can_retry_or_cancel(lab):
    lab.observe.return_value = yt.Assessment("warn", True, EVIDENCE, True, 2700, "This video contains graphic scenes.")
    review = lab.post(f"{URL} Make a PowerPoint")
    partial = lab.click(review, "approve")
    assert choices(partial) == ["partial", "retry", "cancel"]
    lab.deck.assert_not_called()
    assert lab.click(partial, "partial")["message"]["kind"] == "slides"
    assert lab.deck.call_args.args[0]["partial"] and lab.observe.call_count == 1
    lab.observe.return_value = yt.Assessment("allow", True, EVIDENCE, True, 2700)
    partial = lab.post(URL)
    again = lab.click(partial, "retry")
    assert lab.observe.call_count == 3
    assert not choices(lab.click(again, "cancel"))
    assert "no longer" in lab.click(again, "partial")["message"]["text"]
    assert lab.deck.call_count == 1


def test_expired_check_never_confirms_a_new_warning(lab, monkeypatch):
    first = lab.post(URL)
    monkeypatch.setattr(video_review, "redeem", Mock(side_effect=ValueError("expired")))
    lab.observe.return_value = yt.Assessment("warn", True, EVIDENCE, False, 2700, "Preview this scene.")
    new = lab.click(first, "slide_deck")
    assert lab.observe.call_count == 2 and choices(new) == ["approve", "cancel"]
    lab.deck.assert_not_called()


def test_no_class_two_links_other_site_and_unverifiable_video(lab):
    assert "Open a class" in lab.post(URL, class_id=None)["message"]["text"]
    assert "Which video" in lab.post(URL + " " + URL)["message"]["text"]
    assert "YouTube" in lab.post("https://example.org/movie")["message"]["text"]
    assert "YouTube" in lab.post("https://youtube.com/watch?v=bad")["message"]["text"]
    lab.metadata.assert_not_called()
    lab.search.return_value = []
    refused = lab.post(URL)
    assert "public" in refused["message"]["text"] and not choices(refused)
    assert "no longer" in lab.post(thread_id=refused["thread_id"], action="from_video", video_id=VID,
                                    video_choice="approve", video_request_id=str(uuid4()))["message"]["text"]
    lab.observe.assert_not_called()
    lab.send.assert_not_called()


def test_caps_and_plain_failures(lab, monkeypatch):
    monkeypatch.setattr("src.lms_agents.tools.launch_limits.fresh_cap", lambda: 1)
    monkeypatch.setattr("src.lms_agents.tools.launch_limits.fresh_drafts_today", lambda *a, **k: 1)
    assert "fresh drafts" in lab.post("make a worksheet " + URL)["message"]["text"]
    lab.metadata.assert_not_called()
    lab.search.side_effect = RuntimeError("provider exception details")
    message = lab.post("make slides " + URL)["message"]
    assert "provider" not in message["text"] and not message.get("actions")
    lab.deck.assert_not_called()


def test_names_are_hidden_before_any_model_and_before_saving_evidence(lab):
    lab.metadata.return_value = ("Rowan and the plants", "Rowan Sparks")
    def observe(*args, **kwargs):
        assert llm_usage.current_context()["agent"] == "create_video"
        return yt.Assessment("allow", True, EVIDENCE.replace("film", "Rowan Sparks film"), False, 2700)
    lab.observe.side_effect = observe
    result = lab.post(f"Rowan Sparks needs a worksheet on roots {URL}&t=5")
    assert result["message"]["kind"] == "make"
    for call in (lab.search, lab.observe, lab.send, create_orchestrator.match_codes):
        assert call.called and "Rowan" not in str(call.call_args)
    assert "Sparks" not in json.dumps(lab.send.call_args.args[0].data)
    assert lab.send.call_args.args[0].data["work_order"]["topic"] == "roots"


def test_grade_change_and_another_teacher_cannot_reuse(lab):
    first = lab.post(URL)
    assert lab.client.get("/create/threads/" + first["thread_id"], headers=lab.headers(lab.other)).status_code == 404
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='7' WHERE class_id=%s", (lab.classroom,))
    assert "no longer" in lab.click(first, "worksheet")["message"]["text"]
    lab.send.assert_not_called()


def test_disabled_and_pilot(lab, monkeypatch):
    monkeypatch.delenv("LULIA_CREATE_VIDEO")
    assert not create_video_enabled(lab.teacher)
    create_orchestrator._read_topic.side_effect = None
    create_orchestrator._read_topic.return_value = {"action": "none"}
    monkeypatch.setattr(create_orchestrator, "_get_client", lambda: None)
    lab.post(URL)
    assert create_orchestrator._read_topic.await_args.args[1] == URL
    assert lab.client.post("/create/turns", json={"action": "from_video"}).status_code == 403
    lab.metadata.assert_not_called()
    monkeypatch.setenv("LULIA_CREATE_VIDEO", "pilot")
    with transaction() as cur:
        cur.execute("INSERT INTO teacher_feature_overrides VALUES (%s,'create_video',true)", (lab.teacher,))
    assert not create_video_enabled(lab.other)
    assert choices(lab.post(URL)) == ["worksheet", "slide_deck"]


@pytest.mark.parametrize("n", [1, 2])
def test_sparse_sources_offer_a_shorter_material_and_keep_the_limit_for_both_formats(lab, n):
    evidence = "\n".join(EVIDENCE.splitlines()[:n])
    lab.observe.return_value = yt.Assessment("allow", True, evidence, True, 2700)
    partial = lab.post(f"Make a 6-question worksheet {URL}")
    assert f"enough for {n} question" in partial["message"]["text"]
    lab.send.assert_not_called()
    sheet = lab.click(partial, "partial")
    work = lab.send.call_args.args[0].data["work_order"]
    assert work["question_count"] == n and "6-question" not in work["browser_material"]["directions"]
    assert lab.click(sheet, "slide_deck")["message"]["kind"] == "slides"
    assert lab.deck.call_args.args[0]["question_count"] == n
    assert lab.observe.call_count == 1


def test_link_from_selected_standard_and_teaching_slide_shortcut_use_the_checked_reading(lab):
    first = lab.post(URL, action="from_catalog", catalog_standard_id=str(uuid4()), catalog_grade="5")
    assert choices(first) == ["worksheet", "slide_deck"]
    sheet = lab.click(first, "worksheet")
    deck = lab.post("Make slides for this", thread_id=first["thread_id"], class_id=None,
                    action="slides", google="slides", artifact_id=sheet["artifact"]["assignment_id"])
    assert deck["message"]["kind"] == "slides"
    assert lab.observe.call_count == lab.deck.call_count == 1
    assert lab.deck.call_args.args[1] == lab.send.call_args.args[0].data["work_order"]["browser_material"]["reference"]["sources"]


def test_writer_failure_has_a_plain_retry_without_spending_a_second_check(lab):
    lab.deck.side_effect = RuntimeError("provider exception details")
    failed = lab.post(f"Make slides {URL}")
    assert "provider" not in failed["message"]["text"] and "slide_deck" in choices(failed)
    lab.deck.side_effect = None
    assert lab.click(failed, "slide_deck")["message"]["kind"] == "slides"
    assert lab.observe.call_count == 1


def test_failed_queue_does_not_leave_a_generating_assignment(lab):
    lab.send.side_effect = RuntimeError("dispatch details")
    failed = lab.post(f"Make a worksheet {URL}")
    assert "dispatch" not in failed["message"]["text"] and "worksheet" in choices(failed)
    with transaction() as cur:
        cur.execute("SELECT status FROM assignments WHERE teacher_id=%s", (lab.teacher,))
        assert [r["status"] for r in cur.fetchall()] == ["failed"]
    lab.send.side_effect = None
    assert lab.click(failed, "worksheet")["message"]["kind"] == "make"
    assert lab.observe.call_count == 1
