"""Checked video evidence becomes a native, private Lulia slide deck with a teacher key."""
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from pptx import Presentation

from test_browser_task_routes import browser
from src.lms_agents.tools import browser_pilot_costs, youtube_worksheet
from src.lms_agents.tools.browser_video import YouTubeLesson
from src.lms_agents.tools.google_integration_sync import transaction


LESSON = YouTubeLesson("v0000000001", "A pond food web",
                       "00:10 — Algae absorb sunlight to grow.\n00:28 — Snails eat algae and fish eat the snails.",
                       "video_observations")
DRAFT = {"title":"Who eats whom in the pond?", "objective":"I can explain how energy reaches a fish.",
         "teaching_points":[{"heading":"Energy enters the pond","explanation_quote":"Algae absorb sunlight to grow.","source_ref":"v1"}],
         "questions":[{"question":"What gives the algae energy?", "answer_quote":"sunlight", "source_ref":"v1"},
                      {"question":"What do the snails eat?", "answer_quote":"algae", "source_ref":"v2"}]}


def model(monkeypatch, draft):
    from src.lms_agents.tools import browser_video_slides
    generate = Mock(return_value=SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="video_slides", input=draft)]))
    monkeypatch.setattr(browser_video_slides, "get_client", lambda **_: SimpleNamespace(messages=SimpleNamespace(create=generate)))
    return generate


def test_video_deck_reopens_with_class_grade_evidence_questions_and_teacher_answers(browser, monkeypatch):
    task, lookup, deck = (str(uuid4()) for _ in range(3))
    with transaction() as cur:
        cur.execute("INSERT INTO browser_pilot_tasks(task_id,teacher_id,class_id,kind,last_step) "
                    "VALUES (%s,%s,%s,'make_video_slides','make_video_slides')", (task, browser.teacher, browser.classroom))
        cur.execute("UPDATE classes SET subject='Science' WHERE class_id=%s", (browser.classroom,))
    lookup_video = Mock(return_value=("5", LESSON))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", lookup_video)
    generate = model(monkeypatch, DRAFT)
    source = browser.client.post(browser.base+"/video", headers=browser.headers,
                                 json={"topic":"Food webs","operation_id":lookup}).json()
    headers = {**browser.headers, "X-Lulia-Browser-Task":task}
    packet = {"operation_id":deck,"video_id":LESSON.youtube_id,"topic":"Food webs","directions":"Ask two questions.",
              "video_source_token":source["video_source_token"]}
    def submit(**updates):
        return browser.client.post(browser.base+"/video-slides", headers=headers, json={**packet, **updates})
    assert submit(evidence=LESSON.evidence).status_code == 422
    made = submit()
    assert made.is_success, made.text
    result = made.json()
    assert result["video"] == source["video"] and result["assignment_id"] and result["slide_count"] >= 4
    assert submit().json() == result and submit(directions="A different deck").status_code == 409
    assert lookup_video.call_count == generate.call_count == 1
    assert "Snails eat algae" in generate.call_args.kwargs["messages"][0]["content"]
    detail = browser.client.get("/assignments/"+result["assignment_id"], headers=browser.headers)
    assert detail.is_success, detail.text
    row=detail.json()
    assert (row["output_template_id"],row["status"],row["class_id"]) == ("slide_deck","complete",browser.classroom)
    assert row["content_json"]["deck"]["meta"]["grade"] == "5" and row["content_json"]["deck"]["meta"]["subject"] == "Science"
    assert row["student_html"].count('class="slide-page"') == result["slide_count"] and "What gives the algae energy?" in row["student_html"]
    assert "answerbox teacher" not in row["student_html"] and "Answer: sunlight" in row["answer_key_html"]
    # The editable presentation is also the input for a Google Slides export.
    # A student can read presenter notes, so their exported notes must be clear of answers.
    from src.lms_agents.tools.assignment_pptx import build_editable_pptx_bytes
    student_file, slide_count = build_editable_pptx_bytes(row, "student", pictures=False)
    teacher_file, _ = build_editable_pptx_bytes(row, "teacher", pictures=False)
    assert slide_count == result["slide_count"]
    for data, teacher_copy in ((student_file,False),(teacher_file,True)):
        exported = Presentation(BytesIO(data))
        notes = " ".join(slide.notes_slide.notes_text_frame.text for slide in exported.slides)
        assert ("Pause at 0:10." in notes) == teacher_copy
        assert ("sunlight" in notes) == teacher_copy
    assert row["design_theme"] == "retro_earth"
    assert "Energy enters the pond" in row["student_html"] and 'data-kind="teach"' in row["student_html"]
    assert [(ref["source_text"],ref["seconds"]) for ref in row["video_answer_sources"]] == [
        ("Algae absorb sunlight to grow.",10), ("Snails eat algae and fish eat the snails.",28)]
    assert browser.client.get("/assignments/"+result["assignment_id"],headers=browser.other).status_code == 403
    costs, = browser_pilot_costs.tasks(datetime.now(timezone.utc).strftime("%Y-%m"), teacher_id=browser.teacher)
    assert costs["artifacts"] == 1 and costs["outcome"] == "completed" and costs["credits_used"] == costs["projected_credits"] == 0


def test_unapproved_video_and_unsupported_model_answers_create_no_deck(browser, monkeypatch):
    resolve = Mock(side_effect=youtube_worksheet.VideoReviewNeeded("5",LESSON))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", resolve)
    bad = {**DRAFT,"questions":[{**DRAFT["questions"][0],"answer_quote":"a cow ate the dragonfly"}]}
    generate=model(monkeypatch,bad)
    packet={"topic":"Food webs","operation_id":str(uuid4())}
    url=browser.base+"/video-slides"
    assert browser.client.post(url,json=packet,headers=browser.other).status_code == 404
    preview=browser.client.post(url,json=packet,headers=browser.headers).json()["video_review"]
    generate.assert_not_called()
    response=browser.client.post(url,json={**packet,"video_review_token":preview["token"]},headers=browser.headers)
    assert response.status_code == 422, response.text
    assert resolve.call_count == 1
    with transaction() as cur:
        cur.execute("SELECT COUNT(*) n FROM assignments WHERE teacher_id=%s",(browser.teacher,))
        assert cur.fetchone()["n"] == 0


def test_checked_source_token_is_bound_to_the_video_class_grade_and_language(browser, monkeypatch):
    lookup = Mock(return_value=("5", LESSON))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", lookup)
    generate = model(monkeypatch, DRAFT)
    found = browser.client.post(browser.base+"/video", headers=browser.headers, json={
        "topic":"Food webs","video_language":"English","operation_id":str(uuid4())}).json()
    packet = {"topic":"Food webs","operation_id":str(uuid4()),"video_id":LESSON.youtube_id,
              "video_language":"English","video_source_token":found["video_source_token"]}
    def post(**changes):
        return browser.client.post(browser.base+"/video-slides", headers=browser.headers,json={**packet,**changes})
    for changes in ({"video_id":"d0000000002"},{"video_language":"Spanish"},{"video_source_token":"wrong"}):
        assert post(**changes).status_code == 409
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='4' WHERE class_id=%s", (browser.classroom,))
    assert post().status_code == 409
    generate.assert_not_called()
    assert lookup.call_count == 1
