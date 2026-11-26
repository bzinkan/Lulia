"""A checked video lookup returns only its source, without starting a worksheet."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from test_browser_task_routes import browser
from src.lms_agents.tools import browser_pilot_costs, llm_usage, youtube_worksheet
from src.lms_agents.tools.browser_video import YouTubeLesson
from src.lms_agents.tools.google_integration_sync import transaction


def test_video_only_returns_a_watch_link_and_accounts_for_search_without_worksheet(browser, monkeypatch):
    operation, task = str(uuid4()), str(uuid4())
    packet = {"operation_id": operation, "topic": "Water cycle", "video_language": "Spanish"}
    lesson = YouTubeLesson("v0000000001", "El ciclo del agua", "The water evaporates.", "video_observations")
    with transaction() as cur:
        cur.execute("INSERT INTO browser_pilot_tasks (task_id, teacher_id, class_id, kind, last_step) "
                    "VALUES (%s,%s,%s,'find_video','find_video')", (task, browser.teacher, browser.classroom))
    headers = {**browser.headers, "X-Lulia-Browser-Task": task}
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")

    def find(teacher_id, class_id, topic, **options):
        assert (teacher_id, class_id, topic) == (browser.teacher, browser.classroom, "Water cycle")
        assert options == {"language": "Spanish"}
        llm_usage.record(SimpleNamespace(id=operation, usage=SimpleNamespace(input_tokens=200, output_tokens=50)),
                         "gpt-5.5", web_search_calls=1)
        return "5", lesson

    resolve = Mock(side_effect=find)
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", resolve)
    post = browser.client.post
    assert post(browser.base + "/video", json=packet).status_code == 401
    assert post(browser.base + "/video", json=packet, headers=browser.other).status_code == 404
    assert post(browser.base + "/video", json={**packet, "video_id":"https://example.org"}, headers=headers).status_code == 422
    resolve.assert_not_called()
    response = post(browser.base + "/video", json=packet, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["video_source_token"]
    assert response.json()["video"] == {"title": lesson.title, "url": lesson.url, "grade_level": "5",
                                          "language": "Spanish", "coverage": "First 12 minutes, or the full video if shorter"}
    row, = browser_pilot_costs.tasks(datetime.now(timezone.utc).strftime("%Y-%m"), teacher_id=browser.teacher)
    assert row["outcome"] == "completed" and row["artifacts"] == row["credits_used"] == row["projected_credits"] == 0
    assert row["calls"] == row["web_search_calls"] == 1 and row["known_metered_usd"] > 0
    with transaction() as cur:
        cur.execute("""SELECT (SELECT count(*) FROM create_threads WHERE teacher_id=%s) AS threads,
                              (SELECT count(*) FROM assignments WHERE teacher_id=%s) AS worksheets,
                              (SELECT count(*) FROM credit_transactions_v2 WHERE teacher_id=%s) AS ledger""",
                    (browser.teacher, browser.teacher, browser.teacher))
        assert cur.fetchone() == {"threads": 0, "worksheets": 0, "ledger": 0}


@pytest.mark.parametrize("last_step", ["make_video_slides", "make_video_worksheet", "prepare_classroom"])
def test_lookup_for_class_material_keeps_command_open(browser, monkeypatch, last_step):
    task = str(uuid4())
    with transaction() as cur:
        cur.execute("INSERT INTO browser_pilot_tasks(task_id,teacher_id,class_id,kind,last_step) VALUES(%s,%s,%s,%s,%s)",
                    (task, browser.teacher, browser.classroom, "make_video_worksheet", last_step))
    lesson = YouTubeLesson("v0000000002", "Condensation", "Warm air cools above the water.")
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", Mock(return_value=("5", lesson)))
    response = browser.client.post(browser.base + "/video", headers={**browser.headers, "X-Lulia-Browser-Task": task},
                                   json={"operation_id": str(uuid4()), "topic": "Water cycle"})
    assert response.is_success and response.json()["video_source_token"]
    with transaction() as cur:
        cur.execute("SELECT outcome FROM browser_pilot_tasks WHERE task_id=%s", (task,))
        assert cur.fetchone()["outcome"] != "completed"


def test_sensitive_video_lookup_requires_same_class_grade_and_search_on_approval(browser, monkeypatch):
    lesson = YouTubeLesson("v0000000002", "History in the classroom", "The narrator compares historical sources.")
    packet = {"operation_id": str(uuid4()), "topic": "Comparing historical sources",
              "video_id": lesson.youtube_id, "excluded_video_ids": ["s0000000001"]}
    resolve = Mock(side_effect=youtube_worksheet.VideoReviewNeeded("5", lesson))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", resolve)

    def post(**changes):
        return browser.client.post(browser.base + "/video", json={**packet, **changes}, headers=browser.headers)

    preview = post()
    assert preview.is_success, preview.text
    assert "no-store" in preview.headers["cache-control"]
    review = preview.json()["video_review"]
    assert set(review) == {"title", "url", "grade_level", "reason", "token"}
    assert review["url"] == lesson.url
    token = review["token"]
    resolve.assert_called_once_with(browser.teacher, browser.classroom, packet["topic"],
                                    video_id=lesson.youtube_id, excluded_ids=("s0000000001",))
    assert post(video_review_token=token, operation_id=str(uuid4())).status_code == 409
    assert post(video_review_token=token, video_language="Spanish").status_code == 409
    assert post(video_review_token=token, excluded_video_ids=[]).status_code == 409
    assert post(video_review_token=token, video_id="v0000000003").status_code == 409
    assert post(video_review_token=token).json()["video"]["url"] == lesson.url
    assert resolve.call_count == 1
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='4' WHERE class_id=%s", (browser.classroom,))
    assert post(video_review_token=token).status_code == 409


@pytest.mark.parametrize("grade,status", [("7",409), ("ungraded",422)])
def test_lookup_discards_video_when_grade_has_changed(browser, monkeypatch, grade, status):
    lesson = YouTubeLesson("v0000000003", "Water in the air", "The narrator demonstrates condensation.")
    def find(*_args, **_kwargs):
        with transaction() as cur:
            cur.execute("UPDATE classes SET grade_level=%s WHERE class_id=%s", (grade, browser.classroom))
        return "5", lesson
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", find)
    response = browser.client.post(browser.base + "/video", headers=browser.headers,
                                   json={"topic": "Water cycle", "operation_id": str(uuid4())})
    assert response.status_code == status and "video" not in response.json()


@pytest.mark.parametrize("outcome", ["clear", "needs_review"])
def test_rejected_candidate_returned_by_resolver_is_never_offered_or_approved(browser, monkeypatch, outcome):
    lesson = YouTubeLesson("v0000000099", "Previously rejected", "Evidence from the rejected lesson.")
    resolver = (Mock(return_value=("5", lesson)) if outcome == "clear"
                else Mock(side_effect=youtube_worksheet.VideoReviewNeeded("5", lesson)))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", resolver)
    response = browser.client.post(browser.base + "/video", headers=browser.headers,
                                   json={"topic": "Water cycle", "operation_id": str(uuid4()),
                                         "excluded_video_ids": [lesson.youtube_id]})
    assert response.status_code == 422
    assert "different video" in response.json()["detail"]
    assert lesson.youtube_id not in response.text and lesson.title not in response.text
