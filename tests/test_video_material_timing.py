"""The pilot clock follows one accepted video material through its actual save."""
from datetime import timezone
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from test_browser_task_routes import browser
from src.lms_agents.crews import assignment_crew
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.tools import browser_pilot_costs, browser_video_slides, create_orchestrator, youtube_worksheet
from src.lms_agents.tools.browser_video import YouTubeLesson
from src.lms_agents.tools.google_integration_sync import transaction


@pytest.mark.parametrize("route,kind", [("material", "make_video_worksheet"), ("video-slides", "make_video_slides")])
def test_duration_excludes_discovery_includes_generation_and_survives_replay(browser, monkeypatch, route, kind):
    task, operation = str(uuid4()), str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": task}
    lesson = YouTubeLesson("a0000000001", "Water cycle", "Condensation forms droplets on the lid.")
    resolve = Mock(return_value=("5", lesson))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", resolve)
    monkeypatch.setattr(create_orchestrator, "match_codes", lambda *args, **kw: [])
    dispatch = AsyncMock(return_value=["accepted"])
    monkeypatch.setattr(inngest_client, "send", dispatch)
    writer = Mock(return_value=({"title":"Drops", "questions":[], "deck":{"slide_count":3}}, {}, {}))
    monkeypatch.setattr(browser_video_slides, "make_video_slides", writer)
    with transaction() as cur:
        cur.execute("""INSERT INTO browser_pilot_tasks (task_id,teacher_id,class_id,kind,last_step,started_at)
                       VALUES (%s,%s,%s,'find_video','find_video',now()-interval '1 hour')""",
                    (task, browser.teacher, browser.classroom))
    found = browser.client.post(browser.base+"/video", headers=headers,
                                json={"operation_id":str(uuid4()), "topic":"Water cycle"})
    assert found.is_success, found.text
    def report():
        # Use the recorded command's month, including on the first UTC hour of a month.
        with transaction() as cur:
            cur.execute("SELECT started_at FROM browser_pilot_tasks WHERE task_id=%s", (task,))
            month = cur.fetchone()["started_at"].astimezone(timezone.utc).strftime("%Y-%m")
        return next(row for row in browser_pilot_costs.tasks(month, teacher_id=browser.teacher) if row["task_id"] == task)
    assert report()["outcome"] == "completed" and report()["generation_seconds"] is None

    packet = {"operation_id":operation, "topic":"Water cycle", "directions":"Use the selected video.",
              "video_id":lesson.youtube_id, "video_source_token":found.json()["video_source_token"]}
    if route == "material":
        packet.update(format="worksheet", youtube_video=True)
    def submit():
        result = browser.client.post(browser.base+"/"+route, headers=headers, json=packet)
        assert result.is_success, result.text
        return result.json()["assignment_id"]
    aid = submit()
    assert report()["kind"] == kind
    with transaction() as cur:
        cur.execute("""SELECT material_operation_id,material_selected_at,material_ready_at
                       FROM browser_pilot_tasks WHERE task_id=%s""", (task,))
        row = cur.fetchone()
        assert str(row["material_operation_id"]) == operation
        started = row["material_selected_at"]
        if route == "material":
            assert row["material_ready_at"] is None
            cur.execute("""UPDATE browser_pilot_tasks SET material_selected_at=clock_timestamp()-interval '4 minutes'
                           WHERE task_id=%s""", (task,))
            cur.execute("UPDATE assignments SET status='complete' WHERE assignment_id=%s", (aid,))
        else:
            assert row["material_ready_at"] >= started
    elapsed = report()["generation_seconds"]
    assert (239 <= elapsed <= 241) if route == "material" else (0 <= elapsed < 30)
    assert submit() == aid and report()["generation_seconds"] == elapsed
    assert (dispatch.await_count, writer.call_count) == ((1, 0) if route == "material" else (0, 1))
    # The other dashboard tab may have restored this candidate with a new operation.
    conflict = browser.client.post(browser.base+"/"+route, headers=headers,
                                   json={**packet, "operation_id": str(uuid4())})
    assert conflict.status_code == 409, conflict.text
    other_route = "video-slides" if route == "material" else "material"
    other_packet = {k: v for k, v in packet.items() if k not in ("youtube_video", "format")}
    if other_route == "material":
        other_packet.update(format="worksheet", youtube_video=True)
    assert browser.client.post(browser.base+"/"+other_route, headers=headers, json=other_packet).status_code == 409
    assert (dispatch.await_count, writer.call_count) == ((1, 0) if route == "material" else (0, 1))
    resolve.assert_called_once()


def test_a_source_awaiting_grade_review_does_not_lock_the_material_choice(browser, monkeypatch):
    task = str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": task}
    with transaction() as cur:
        cur.execute("""INSERT INTO browser_pilot_tasks(task_id,teacher_id,class_id,kind,last_step)
                       VALUES (%s,%s,%s,'find_video','find_video')""",
                    (task, browser.teacher, browser.classroom))
    first = YouTubeLesson("a0000000001", "Historical source", "A topic for teacher preview.")
    second = YouTubeLesson("a0000000002", "Water cycle", "Water condenses when it cools.")
    resolver = Mock(side_effect=[youtube_worksheet.VideoReviewNeeded("5", first), ("5", second)])
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", resolver)
    writer = Mock(return_value=({"title":"Cooling", "questions":[], "deck":{"slide_count":3}}, {}, {}))
    monkeypatch.setattr(browser_video_slides, "make_video_slides", writer)
    packet = {"operation_id":str(uuid4()), "topic":"Water cycle", "video_id":first.youtube_id}
    review = browser.client.post(browser.base+"/video-slides", headers=headers, json=packet)
    assert review.is_success and review.json()["video_review"]["url"] == first.url
    writer.assert_not_called()
    accepted = browser.client.post(browser.base+"/video-slides", headers=headers,
                                   json={**packet, "operation_id":str(uuid4()), "video_id":second.youtube_id})
    assert accepted.is_success and accepted.json()["video"]["url"] == second.url
    writer.assert_called_once()


def test_single_pass_video_rubric_uses_authored_citations_and_falls_back_for_incomplete_keys(monkeypatch):
    model = Mock(return_value='{"answer_key": [], "total_points": 0}')
    monkeypatch.setattr(assignment_crew, "_call_claude", model)
    material = {"video":{"title":"Droplets"}, "reference":{"sources":[{"id":"v1", "text":"Droplets form."}]}}
    question = {"question_number":1, "answer":"Droplets", "source_ref":"v1", "points":2,
                "acceptable_alternatives":["water drops"], "scoring_notes":"Accept equivalent wording."}
    work = {"browser_material": material}
    key = assignment_crew.run_rubric_agent(None, work, {"questions":[question]})
    assert key["answer_key"][0]["correct_answer"] == "Droplets" and key["total_points"] == 2
    assert key["answer_key"][0]["source_ref"] == "v1"
    model.assert_not_called()
    for change in ({"source_ref":"v2"}, {"answer":"answers will vary"}, {"scoring_notes":""}, {"points":-1}):
        assignment_crew.run_rubric_agent(None, work, {"questions":[{**question, **change}]})
    assert model.call_count == 4
    assignment_crew.run_rubric_agent(None, {}, {"questions":[question]})
    assert model.call_count == 5
