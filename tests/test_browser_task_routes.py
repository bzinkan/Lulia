"""Exercise the authenticated planner and material executor up to their provider boundaries."""
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.lms_agents.crews import assignment_crew
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.routers import browser_task as routes
from src.lms_agents.tools import auth, browser_task as planner, create_orchestrator as create
from src.lms_agents.tools import launch_limits
from src.lms_agents.tools.google_integration_sync import transaction


@pytest.fixture
def browser(monkeypatch):
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "1")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    app = FastAPI()
    app.include_router(routes.router)
    app.include_router(routes.assignments.router)
    teacher, other, classroom = (str(uuid4()) for _ in range(3))
    with transaction() as cur:
        for identity in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Pilot teacher')",
                        (identity, identity + "@test.example"))
        cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                    "VALUES (%s,%s,'Math','Math','5','2026-27')", (classroom, teacher))
    def headers(identity):
        return {"Authorization": "Bearer " + auth.make_token(identity, identity + "@test.example")}
    try:
        yield SimpleNamespace(client=TestClient(app), base=f"/lulia/browser-tasks/{classroom}", classroom=classroom,
                              teacher=teacher, headers=headers(teacher), other=headers(other))
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM grades USING submissions s, assignments a WHERE grades.submission_id=s.submission_id "
                        "AND s.assignment_id=a.assignment_id AND a.teacher_id=%s AND a.class_id=%s", (teacher, classroom))
            cur.execute("DELETE FROM submissions USING assignments a WHERE submissions.assignment_id=a.assignment_id "
                        "AND a.teacher_id=%s AND a.class_id=%s", (teacher, classroom))
            cur.execute("DELETE FROM assignments WHERE class_id=%s AND teacher_id=%s", (classroom, teacher))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))


def test_planning_checks_class_provider_and_quota_before_model(browser, monkeypatch):
    called = Mock(side_effect=AssertionError("Unexpected model call"))
    monkeypatch.setattr(planner, "get_client", called)
    monkeypatch.setattr(planner, "llm_api_key", lambda *_: True)
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: False)
    fact = dict(source="ixl", method="teacher", skill="Comparing fractions", numerator=3, denominator=8,
                target=80, dateFrom="2026-11-01", dateTo="2026-11-12")
    packet = {"message": "Make a warm-up", "fact": fact}
    def post(headers):
        return browser.client.post(browser.base + "/plan", json=packet, headers=headers)
    assert post({}).status_code == 401
    assert post(browser.other).status_code == 404
    monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "ixl")
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:grades")
    assert post(browser.headers).status_code == 404
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "ixl:lessons")
    assert post(browser.headers).status_code == 429
    called.assert_not_called()


def test_material_retries_the_same_task_and_passes_reviewed_reference_to_writer(browser, monkeypatch):
    monkeypatch.setattr(create, "match_codes", lambda *a, **kw: [])
    events = []
    async def send(event):
        events.append(event)
        if len(events) == 1:
            raise RuntimeError("Temporary queue failure")
        return [event.id]
    monkeypatch.setattr(inngest_client, "send", send)
    packet = {"operation_id": str(uuid4()), "topic": "Comparing fractions", "format": "exit_ticket",
              "directions": "Use two equal-sized cakes in a ten-minute activity.", "minutes": 10,
              "resource": {"title": "Sharing cakes", "excerpt": "Cut each cake into four equal wedges.",
                           "host": "lessons.example", "reviewed": True}}
    def post(headers, data):
        return browser.client.post(browser.base + "/material", headers=headers, json=data)
    assert post(browser.other, packet).status_code == 404
    with monkeypatch.context() as limited:
        limited.setattr(launch_limits, "check_fresh_cap", Mock(side_effect=launch_limits.DailyCapReached(1, 1)))
        assert post(browser.headers, packet).status_code == 429
        assert not events
    assert post(browser.headers, packet).status_code == 503
    with transaction() as concurrent:
        concurrent.execute("SELECT * FROM create_threads WHERE thread_id=%s FOR UPDATE", (packet["operation_id"],))
        assert post(browser.headers, packet).status_code == 409
    made = post(browser.headers, packet)
    assert made.status_code == 200, made.text
    assert post(browser.headers, packet).json()["assignment_id"] == made.json()["assignment_id"]
    assert len(events) == 2
    status_url = "/assignments/" + made.json()["assignment_id"] + "/generation-status"
    params = {"class_id": browser.classroom}
    assert browser.client.get(status_url, params=params).status_code == 401
    assert browser.client.get(status_url, headers=browser.other, params=params).status_code == 404
    assert browser.client.get(status_url, headers=browser.headers, params={"class_id": str(uuid4())}).status_code == 404
    status = browser.client.get(status_url, headers=browser.headers, params=params)
    assert status.is_success and status.json()["status"] == "generating"
    assert status.json()["stage_label"] is None
    assert status.json()["created_at"].endswith("+00:00")
    assert events[0].id == events[1].id == "browser-material-" + made.json()["assignment_id"]
    assert events[0].data == events[1].data
    captured = Mock(return_value='{"title":"Cake fractions","questions":[]}')
    monkeypatch.setattr(assignment_crew, "_call_claude", captured)
    assignment_crew.run_content_agent(None, events[0].data["work_order"], {})
    writer_prompt = captured.call_args.args[3]
    assert packet["directions"] in writer_prompt
    assert packet["resource"]["excerpt"] in writer_prompt
    assert post(browser.headers, {**packet, "topic": "A different assignment"}).status_code == 409
    # Recover from the assignment committing before its Create thread was updated.
    with transaction() as cur:
        cur.execute("UPDATE create_threads SET context=context-'browser_assignment_id',artifact_ids='{}' "
                    "WHERE thread_id=%s", (packet["operation_id"],))
        cur.execute("UPDATE assignments SET stage='brief' WHERE assignment_id=%s", (made.json()["assignment_id"],))
    assert post(browser.headers, packet).json()["assignment_id"] == made.json()["assignment_id"]
    assert len(events) == 2
    with transaction() as cur:
        cur.execute("UPDATE classes SET archived_at=now() WHERE class_id=%s", (browser.classroom,))
    assert post(browser.headers, packet).status_code == 404


def test_new_review_can_replace_existing_source_and_refunds_invalid_plan(monkeypatch):
    from src.lms_agents.tools.roster_privacy import Roster
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: True)
    give = Mock()
    monkeypatch.setattr(planner.lulia_ask, "_give_call", give)
    resource = dict(title="Original passage", host="site.example", excerpt="Compare the two fractions.", reviewed=True)
    request = dict(resource=resource, message="Find another passage")
    raw = dict(steps=["find_resource"], topic="Fractions", directions="", format="worksheet",
               query="another passage", reply="Choose the new passage.")
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name="propose_task", input=raw)])))
    def plan(**fields):
        return planner.plan("teacher", planner.BrowserRequest(**request, **fields), Roster([]), "2026-11-25", client=client)
    assert plan().steps == ["find_resource"]
    assert plan(reviewed_for_request="find_resource").steps == []
    raw["steps"] = ["unknown"]
    with pytest.raises(planner.PlanningUnavailable) as exc:
        plan()
    assert exc.value.status == 502
    give.assert_called_once()


def test_video_worksheet_is_scoped_saved_once_and_grounds_writer_and_reviewer(browser, monkeypatch):
    from src.lms_agents.tools import youtube_worksheet
    from src.lms_agents.tools.browser_video import YouTubeLesson

    with transaction() as cur:
        cur.execute("UPDATE classes SET template_prefs=%s WHERE class_id=%s", ('{"print_look":"ink_saver"}', browser.classroom))
    lesson = YouTubeLesson(youtube_id="tEsT12345Ab", title="A water cycle experiment",
                           evidence="The narrator seals a warm jar. Drops form on the cold metal lid.",
                           evidence_kind="video_observations")
    resolve = Mock(return_value=("5", lesson))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", resolve)
    monkeypatch.setattr(create, "match_codes", lambda *a, **kw: [])
    events = []
    async def send(event):
        events.append(event)
        return [event.id]
    monkeypatch.setattr(inngest_client, "send", send)
    packet = dict(operation_id=str(uuid4()), topic="Water cycle", directions="Use short answers.",
                  format="worksheet", youtube_video=True)
    def post(data=packet, headers=browser.headers):
        return browser.client.post(browser.base + "/material", headers=headers, json=data)
    assert post(headers=browser.other).status_code == 404
    assert post({**packet, "youtube_video": False, "video_id": "Teach123abc"}).status_code == 422
    assert post({**packet, "resource": {"title": "Other", "host": "youtube.com", "excerpt": "Invented", "reviewed": True}}).status_code == 422
    resolve.assert_not_called()
    made = post()
    assert made.status_code == 200, made.text
    receipt = made.json()
    assert receipt["video"] == {"title": lesson.title, "url": lesson.url, "grade_level": "5",
                                "coverage": "First 12 minutes, or the full video if shorter"}
    assert post().json()["video"] == receipt["video"]
    resolve.assert_called_once_with(browser.teacher, browser.classroom, "Water cycle")
    assert len(events) == 1
    work = events[0].data["work_order"]
    assert work["output_template_id"] == "worksheet" and work["grade_level"] == "5"
    assert work["class_id"] == browser.classroom
    assert work["design_theme"] == "ink_saver"
    assert work["browser_material"]["video"] == receipt["video"]
    captured = Mock(return_value='{"title":"Water cycle","questions":[]}')
    monkeypatch.setattr(assignment_crew, "_call_claude", captured)
    obsolete_brief = {"template_recommendation": {"primary": "exit_ticket"},
                      "content_scope": {"out_of_scope_domains": ["FORBIDDEN_VIDEO_TOPIC"]},
                      "topic_scope": {"topic":"water cycle", "excludes":["FORBIDDEN_VIDEO_TOPIC"]}}
    assignment_crew.run_content_agent(None, work, {}, obsolete_brief)
    assert work["output_template_id"] == "worksheet"
    assert lesson.evidence in captured.call_args.args[3]
    assert "FORBIDDEN_VIDEO_TOPIC" not in captured.call_args.args[3]
    assert "enrichment" in captured.call_args.args[3]
    captured.return_value = '{"answer_key":[]}'
    assignment_crew.run_rubric_agent(None, work, {"questions":[]})
    assert lesson.evidence in captured.call_args.args[3]
    captured.return_value = '{"defects":[]}'
    assignment_crew.run_qa_agent(None, work, {}, {"questions":[]}, {}, obsolete_brief)
    assert lesson.evidence in captured.call_args.args[3]
    assert receipt["video"]["coverage"] in captured.call_args.args[3]
    assert "FORBIDDEN_VIDEO_TOPIC" not in captured.call_args.args[3]
    with transaction() as cur:
        cur.execute("SELECT context->'browser_video' AS video, messages FROM create_threads WHERE thread_id=%s", (receipt["thread_id"],))
        thread = cur.fetchone()
        assert thread["video"] == receipt["video"]
        creation = next(msg["text"] for msg in thread["messages"] if msg.get("kind") == "make")
        assert creation.startswith("Requested ") and "Water cycle" in creation and "questions." in creation
        assert "About a minute" not in creation
        cur.execute("UPDATE create_threads SET context=context-'browser_video'-'browser_assignment_id' WHERE thread_id=%s",
                    (receipt["thread_id"],))
        cur.execute("UPDATE assignments SET stage='brief' WHERE assignment_id=%s", (receipt["assignment_id"],))
    retry = post().json()
    assert retry["assignment_id"] == receipt["assignment_id"] and retry["video"] == receipt["video"]
    assert len(events) == 1 and resolve.call_count == 1
    # Complete the queued fixture through the native assignment store, then exercise the
    # same grader a real submission reaches. The teacher has not approved this grade.
    from src.lms_agents.crews.grading_crew import grade_digital_submission
    question = {"question_number": 1, "type": "short_answer", "text": "What forms on the lid?",
                "answer": "water drops", "points": 1}
    content = {"title": lesson.title, "questions": [question]}
    rubric = {"answer_key": [{"question_number": 1, "correct_answer": "water drops", "points": 1, "source_ref": "v1"}]}
    with pytest.raises(ValueError, match="Cite one supporting video source"):
        assignment_crew._store_assignment(work, content, {"answer_key": [dict(rubric["answer_key"][0], source_ref="fake")]}, {}, {})
    with pytest.raises(ValueError, match="video evidence"):
        assignment_crew._store_assignment(work, content, rubric, {}, {}, assignment_id=receipt["assignment_id"])
    captured.return_value = '{"defects":[],"verified_video_sources":{"1":"v1"}}'
    qa = assignment_crew.run_qa_agent(None, work, {}, content, rubric)
    assert qa["checks"]["video_evidence"]["pass"]
    assignment_crew._store_assignment(work, content, rubric, qa, {}, assignment_id=receipt["assignment_id"])
    assignment_path = "/assignments/" + receipt["assignment_id"]
    detail = browser.client.get(assignment_path, headers=browser.headers)
    assert detail.status_code == 200, detail.text
    answer, = detail.json()["video_answer_sources"]
    assert (answer["answer"], answer["source_text"]) == ("water drops", lesson.evidence)
    assert "url" not in answer  # Untimed evidence must not acquire an invented time.
    with transaction() as cur:
        cur.execute("UPDATE assignments SET visibility='public' WHERE assignment_id=%s", (receipt["assignment_id"],))
    shared = browser.client.get(assignment_path, headers=browser.other).json()
    assert "work_order" not in shared and "video_answer_sources" not in shared
    score = grade_digital_submission(receipt["assignment_id"], {"1": "water drops"})
    assert score["total_earned"] == score["total_possible"] == 1
    with transaction() as cur:
        cur.execute("SELECT approved_at FROM submissions WHERE submission_id=%s", (score["submission_id"],))
        assert cur.fetchone()["approved_at"] is None


def test_video_worksheet_without_evidence_never_starts_a_generic_assignment(browser, monkeypatch):
    from src.lms_agents.tools import youtube_worksheet
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson",
                        Mock(side_effect=youtube_worksheet.VideoLessonUnavailable(422, "No suitable video evidence.")))
    queued = Mock(side_effect=AssertionError("A title is insufficient to create the worksheet"))
    monkeypatch.setattr(inngest_client, "send", queued)
    response = browser.client.post(browser.base + "/material", headers=browser.headers, json={
        "operation_id": str(uuid4()), "topic":"Water cycle", "format": "worksheet", "directions":"", "youtube_video": True})
    assert response.status_code == 422
    assert "evidence" in response.json()["detail"]
    queued.assert_not_called()


def test_video_worksheet_requires_a_scorable_key_for_every_question(monkeypatch):
    work = {"topic": "Water cycle", "grade_level": "3", "subject": "Science",
            "output_template_id": "worksheet", "question_count": 2,
            "browser_material": {"video": {"title": "A warm jar"}, "reference": {"excerpt": "Drops form on the lid."}}}
    content = {"questions": [{"question_number": 1, "text": "What formed on the lid?", "answer": "water drops"},
                             {"question_number": 2, "text": "Why did droplets form?"}]}
    monkeypatch.setattr(assignment_crew, "_call_claude", Mock(return_value='{"defects":[]}'))
    verdict = assignment_crew.run_qa_agent(None, work, {}, content, {})
    assert verdict["checks"]["video_answer_key"]["pass"] is False
    assert not assignment_crew.qa_verdict_passes(verdict)
    with pytest.raises(ValueError, match="answer key"):
        assignment_crew._store_assignment(work, content, {}, verdict, {})

    content["questions"][1]["answer"] = "water vapor cooled"
    grounding = {"defects":[{"kind":"off_topic", "severity":"blocking", "question":2,
                             "what":"Question 2 relies on an experiment absent from the evidence."}]}
    with pytest.raises(ValueError, match="video evidence"):
        assignment_crew._store_assignment(work, content, {}, grounding, {})


def test_sensitive_video_waits_without_a_draft_and_requires_its_class_grade_and_request(browser, monkeypatch):
    from src.lms_agents.tools import video_review, youtube_worksheet
    from src.lms_agents.tools.browser_video import YouTubeLesson

    lesson = YouTubeLesson("v0000000001", "Examining historical sources", "A narrator compares two museum photographs.")
    lookup = Mock(side_effect=youtube_worksheet.VideoReviewNeeded("5", lesson))
    monkeypatch.setattr(youtube_worksheet, "resolve_youtube_lesson", lookup)
    monkeypatch.setattr(create, "match_codes", lambda *a, **kw: [])
    events = []
    async def send(event):
        events.append(event)
        return [event.id]
    monkeypatch.setattr(inngest_client, "send", send)
    packet = dict(operation_id=str(uuid4()), topic="Primary sources", format="worksheet", directions="", youtube_video=True)
    def post(**changes):
        return browser.client.post(browser.base + "/material", headers=browser.headers, json={**packet, **changes})
    def saved_counts():
        with transaction() as cur:
            cur.execute("""SELECT (SELECT count(*) FROM create_threads WHERE class_id=%s) AS threads,
                                  (SELECT count(*) FROM assignments WHERE class_id=%s) AS assignments""",
                        (browser.classroom, browser.classroom))
            return dict(cur.fetchone())
    preview = post()
    assert preview.status_code == 200, preview.text
    assert "no-store" in preview.headers["cache-control"]
    review = preview.json()["video_review"]
    assert review["url"] == lesson.url and review["grade_level"] == "5" and review["reason"]
    assert "evidence" not in review
    token = review["token"]
    assert post(video_review_token="invalid-token").status_code == 409
    assert post(video_review_token=token, operation_id=str(uuid4())).status_code == 409
    assert post(video_review_token=token, topic="Ancient cities").status_code == 409
    assert post(video_review_token=token, excluded_video_ids=[lesson.youtube_id]).status_code == 409
    assert post(excluded_video_ids=["not a video"]).status_code == 422
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='3' WHERE class_id=%s", (browser.classroom,))
    assert post(video_review_token=token).status_code == 409
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='5' WHERE class_id=%s", (browser.classroom,))
    import time
    cipher = video_review._cipher()
    expired = cipher.encrypt_at_time(cipher.decrypt(token.encode()), int(time.time()) - 601)
    assert post(video_review_token=expired.decode()).status_code == 409
    assert saved_counts() == {"threads": 0, "assignments": 0} and not events
    next_lesson = YouTubeLesson("v0000000002", "Reading museum labels", "Two labels give dates and origins.")
    lookup.side_effect = youtube_worksheet.VideoReviewNeeded("5", next_lesson)
    skipped = {"excluded_video_ids": [lesson.youtube_id]}
    replacement = post(**skipped).json()["video_review"]
    lookup.assert_called_with(browser.teacher, browser.classroom, "Primary sources", excluded_ids=(lesson.youtube_id,))
    assert replacement["url"] == next_lesson.url and saved_counts() == {"threads": 0, "assignments": 0}
    approval = dict(**skipped, video_review_token=replacement["token"])
    approved = post(**approval)
    assert approved.status_code == 200, approved.text
    assert approved.json()["video"]["url"] == next_lesson.url
    assert post(**approval).json()["assignment_id"] == approved.json()["assignment_id"]
    assert post(video_review_token=token).status_code == 409
    assert saved_counts() == {"threads": 1, "assignments": 1} and len(events) == 1 and lookup.call_count == 2


@pytest.mark.parametrize("host", ["lesson.example.xxx", "study.bet365.com"])
def test_denied_hosts_never_become_planner_evidence_or_practice_history(host):
    from pydantic import ValidationError
    from src.lms_agents.tools.site_work import Observation
    from src.lms_agents.routers.student_practice import Activity

    with pytest.raises(ValidationError):
        planner.Resource(host=host, reviewed=True, title="Lesson", excerpt="Teacher selected this passage.")
    with pytest.raises(ValidationError):
        Observation(host=host, revision=uuid4(), controls=[])
    with pytest.raises(ValidationError):
        Activity(provider="site", host=host, event_id=uuid4(), kind="practice_verified")


def test_video_plan_response_includes_teacher_link_without_leaking_share_parameters(browser, monkeypatch):
    raw = dict(steps=["make_material"], topic="Water cycle", format="worksheet", directions="", query="", reply="Preparing a worksheet.")
    generate = Mock(return_value=SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="propose_task", input=raw)]))
    monkeypatch.setattr(planner, "llm_api_key", lambda *_: True)
    monkeypatch.setattr(planner, "get_client", lambda **_: SimpleNamespace(messages=SimpleNamespace(create=generate)))
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: True)
    response = browser.client.post(browser.base + "/plan", headers=browser.headers, json={
        "message": "Make a water cycle worksheet using https://www.youtube.com/watch?v=Teach123abc&si=private-share"
    })
    assert response.is_success, response.text
    assert response.json()["steps"] == ["make_video_worksheet"]
    assert response.json()["video_id"] == "Teach123abc"
    assert "private-share" not in generate.call_args.kwargs["messages"][0]["content"]
