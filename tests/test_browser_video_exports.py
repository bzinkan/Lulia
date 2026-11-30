"""An approved video worksheet becomes the same student activity in PowerPoint and Google Slides."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from pptx import Presentation

from test_browser_task_routes import browser
from test_office_exports import drive_on
from src.lms_agents.crews import assignment_crew
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.routers import google_exports as export_routes
from src.lms_agents.tools import create_orchestrator, google_exports, storage, youtube_worksheet
from src.lms_agents.tools.browser_video import YouTubeLesson
from src.lms_agents.tools.google_integration_sync import transaction


def test_saved_video_sheet_exports_its_prompts_and_source_without_keys(browser, drive_on, monkeypatch):
    with transaction() as cur:
        cur.execute("UPDATE classes SET name='Science', subject='Science' WHERE class_id=%s", (browser.classroom,))
    browser.client.app.include_router(export_routes.router)
    lesson = YouTubeLesson("tEsT12345Ab", "A forest food web",
                           "The film follows a beetle eating a fallen leaf. A robin then eats the beetle.",
                           "video_observations")
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", Mock(return_value=("5", lesson)))
    monkeypatch.setattr(create_orchestrator, "match_codes", lambda *a, **kw: [])
    enqueue = AsyncMock(return_value=["queued"])
    monkeypatch.setattr(inngest_client, "send", enqueue)
    made = browser.client.post(browser.base + "/material", headers=browser.headers, json={
        "operation_id": str(uuid4()), "topic": "Forest food webs", "directions": "Use two short questions.",
        "format": "worksheet", "youtube_video": True,
    })
    assert made.is_success, made.text
    aid = made.json()["assignment_id"]
    work = enqueue.await_args.args[0].data["work_order"]
    assert work["subject"] == "Science"
    path = f"/assignments/{aid}/student-slides"
    pending = browser.client.get(path, headers=browser.headers)
    assert pending.status_code == 409 and "ready" in pending.json()["error"]

    # Both stem shapes exist in native video worksheets; exports must preserve each one.
    prompts = ["What did the beetle eat?", "Which animal ate the beetle?"]
    answers = ["a fallen leaf", "a robin"]
    content = {"title": "Forest food webs", "questions": [
        {"question_number": 1, "type": "short_answer", "text": prompts[0], "answer": answers[0]},
        {"question_number": 2, "type": "short_answer", "question_text": prompts[1], "answer": answers[1]},
    ]}
    rubric = {"answer_key": [{"question_number": n, "correct_answer": answer, "source_ref": "v1", "points": 1}
                             for n, answer in enumerate(answers, 1)]}
    monkeypatch.setattr(assignment_crew, "_call_claude", Mock(return_value='{"defects":[],"verified_video_sources":{"1":"v1","2":"v1"}}'))
    qa = assignment_crew.run_qa_agent(None, work, {}, content, rubric)
    assignment_crew._store_assignment(work, content, rubric, qa, {}, assignment_id=aid)

    files = {}
    monkeypatch.setattr(storage, "exists", lambda bucket, key: key in files)
    monkeypatch.setattr(storage, "put_bytes", lambda bucket, key, data, **kwargs: files.update({key: data}))
    monkeypatch.setattr(storage, "get_to_fileobj", lambda bucket, key, fileobj: fileobj.write(files[key]))
    monkeypatch.setattr(storage, "presigned_get", lambda bucket, key, **kwargs: "https://files.example/" + key)
    assert browser.client.get(path, headers=browser.other).status_code == 403
    first = browser.client.get(path, headers=browser.headers)
    assert first.is_success, first.text
    native = first.json()
    assert native["version"] == 1 and native["cached"] is False
    assert browser.client.get(path, headers=browser.headers).json()["cached"] is True
    assert len(files) == 1
    key, data = next(iter(files.items()))
    assert key.startswith(f"assignments/{aid}/v1/") and ".s1." not in key
    deck = Presentation(BytesIO(data))
    assert len(deck.slides) == len(prompts) + 2
    for slide, prompt in zip(list(deck.slides)[1:-1], prompts, strict=True):
        texts = [shape.text for shape in slide.shapes if shape.has_text_frame]
        assert prompt in texts and "Type your answer here." in texts
    runs = [run for slide in deck.slides for shape in slide.shapes if shape.has_text_frame
            for para in shape.text_frame.paragraphs for run in para.runs]
    assert [r.hyperlink.address for r in runs if r.hyperlink.address] == [lesson.url]
    text = "\n".join(run.text for run in runs).casefold()
    assert all(answer not in text for answer in answers) and lesson.evidence.casefold() not in text

    monkeypatch.setattr(google_exports, "drive_subject", lambda teacher: "test-drive")
    # The old layout could have given this same worksheet a blank question. Preserve
    # its Drive file but generate a corrected student copy once for this version.
    google_exports._record(browser.teacher, "slides", "older", "https://docs.google.com/presentation/d/older/edit",
                           assignment_id=aid, subject="test-drive", variant="chromebook", version=1)
    packet = {"kind": "student_slides", "assignment_id": aid}
    assert browser.client.post("/google-exports", headers=browser.other, json=packet).status_code == 404
    # Exercise two browser tabs saving the same version while Drive is preparing the file.
    entered, release = Event(), Event()
    send = drive_on.json

    async def slow_upload(*args, **kwargs):
        entered.set()
        assert await asyncio.to_thread(release.wait, 15)
        return await send(*args, **kwargs)

    monkeypatch.setattr(drive_on, "json", slow_upload)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first_save = pool.submit(browser.client.post, "/google-exports", headers=browser.headers, json=packet)
        try:
            assert entered.wait(10)
            during_upload = browser.client.post("/google-exports", headers=browser.headers, json=packet)
            assert during_upload.status_code == 409
        finally:
            release.set()
        saved = first_save.result()
    assert saved.is_success, saved.text
    fresh = saved.json()
    assert fresh["kind"] == "slides" and not fresh["existing"]
    again = browser.client.post("/google-exports", headers=browser.headers, json=packet).json()
    assert again["existing"] and again["url"] == fresh["url"]
    upload, = drive_on.calls
    assert "upload/drive" in upload[1]
    assert b"application/vnd.google-apps.presentation" in upload[2]["content"]
    assert data in upload[2]["content"]
