"""The model proposes a bounded teacher workflow, never a provider mutation."""
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.lms_agents.routers import browser_task, lulia, student_practice
from src.lms_agents.tools import auth, browser_task as planner, lulia_ask
from src.lms_agents.tools.browser_task import BrowserRequest, Proposal, STEPS, plan, validated_steps
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.roster_privacy import Roster


def test_external_content_requires_explicit_review_and_rejects_extra_fields():
    base = {"message": "Make an exit ticket", "resource": {
        "title": "Comparing fractions", "excerpt": "Use identical wholes.", "host": "course.example"}}
    with pytest.raises(ValidationError):
        BrowserRequest(**base)
    base["resource"]["reviewed"] = True
    assert BrowserRequest(**base).resource.title == "Comparing fractions"
    base["resource"]["rows"] = [["Example Learner", "72"]]
    with pytest.raises(ValidationError):
        BrowserRequest(**base)


def test_browser_plan_preserves_requested_work_and_rejects_arbitrary_actions():
    # OpenAI needs the allowed strings in the tool schema as well as server validation.
    items = Proposal.model_json_schema()["properties"]["steps"]["items"]
    assert set(items["enum"]) == set(STEPS)
    assert validated_steps(["find_resource", "make_material", "prepare_classroom"]) == [
        "find_resource", "make_material", "prepare_classroom"]
    with pytest.raises(ValueError):
        validated_steps(["find_resource", "publish"])


def test_youtube_worksheet_uses_video_evidence_without_scraping_or_a_second_sheet(monkeypatch):
    request = BrowserRequest(message="Find a video on the water cycle and make a worksheet for it.",
                             attached_provider="youtube")
    raw = dict(steps=["find_resource", "make_video_worksheet", "make_material", "stage_next_week"],
               topic="Water cycle", format="worksheet", directions="", query="", reply="Finding a lesson.")
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: True)
    model = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name="propose_task", input=raw)])))
    assert plan("teacher", request, Roster([]), "2026-11-25", client=model).steps == [
        "make_video_worksheet", "stage_next_week"]


def test_provider_passages_and_direct_identifiers_are_rejected_before_planning():
    with pytest.raises(ValidationError):
        BrowserRequest(message="Read this", resource={"reviewed": True, "title": "Grid",
                       "excerpt": "Comparing fractions", "host": "au.ixl.com."})
    with pytest.raises(ValidationError):
        BrowserRequest(message="Make an exit ticket", conversation=[{"role": "user", "text": "Student ID: A103"}])
    with pytest.raises(ValidationError):
        BrowserRequest(message="Make a follow-up", reviewed_practice="Practice for (202) 555-0143")


def test_planner_redacts_roster_and_returns_no_execution_privileges(monkeypatch):
    from src.lms_agents.tools import browser_task as task
    roster = Roster([dict(class_id="c", class_number=2, display_name="Example Learner", student_id="s")])
    observed = {}
    def create(**kwargs):
        observed.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="propose_task", input={
            "steps": ["review_export", "make_material"], "topic": "Fractions", "format": "exit_ticket",
            "directions": "Use number lines.", "query": "", "reply": "Choose the report for this class."})])
    monkeypatch.setattr(task.lulia_ask, "_take_call", lambda *args: True)
    result = plan("t", BrowserRequest(message="Make Example Learner a fractions exit ticket"), roster,
                  "2026-11-25", client=SimpleNamespace(messages=SimpleNamespace(create=create)))
    assert "Example Learner" not in str(observed)
    assert "propose_task" == observed["tools"][0]["name"]
    assert result.steps == ["review_export", "make_material"]


@pytest.fixture
def practice_desk(monkeypatch):
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "1")
    monkeypatch.setenv("LULIA_REPORT_SHARE_PROVIDERS", "quill")
    monkeypatch.setenv("LULIA_REPORT_SHARE_MODES", "quill:growth")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    app = FastAPI()
    for router in (student_practice.router, browser_task.router, lulia.router):
        app.include_router(router, prefix="/api/v1")
    teacher, other, classroom, first, second = (str(uuid4()) for _ in range(5))
    with transaction() as cur:
        for identity in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Fictional teacher')",
                        (identity, identity + "@test.example"))
        cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                    "VALUES (%s,%s,'Section','English','5','2026-27')", (classroom, teacher))
        for number, student, name in ((1, first, "Jules Norton"), (2, second, "Kim Lopez")):
            cur.execute("INSERT INTO students(student_id,class_id,class_number,display_name) VALUES (%s,%s,%s,%s)",
                        (student, classroom, number, name))
    headers = {"Authorization": "Bearer " + auth.make_token(teacher, teacher + "@test.example")}
    try:
        with TestClient(app, headers=headers) as client:
            for student, skill, title in ((first, "Verb tense", "Consistent verb tense"),
                                          (second, "Capitalization", "Capitalizing proper names")):
                saved = client.post("/api/v1/lulia/practice/" + classroom + "/plans", json={
                    "operation_id": str(uuid4()), "student_id": student, "provider": "quill",
                    "skill": skill, "practice_ref": title, "evidence_kind": "diagnostic"})
                assert saved.status_code == 200, saved.text
            yield SimpleNamespace(client=client, classroom=classroom, teacher=teacher, other=other, first=first)
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM chat_sessions WHERE teacher_id IN (%s,%s)", (teacher, other))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))


def test_saved_growth_report_is_scoped_before_planning(practice_desk, monkeypatch):
    desk = practice_desk
    report_id = str(uuid4())
    request = {"message": "Make a worksheet using this class report", "growth_report_id": report_id}
    url = "/api/v1/lulia/browser-tasks/" + desk.classroom + "/plan"
    generate = Mock(return_value=SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="propose_task",
        input={"steps": ["make_material"], "source": "growth_report", "topic": "Comparing fractions",
               "format": "worksheet", "directions": "Use a number line.", "query": "", "reply": "Use a number line."})]))
    monkeypatch.setattr(planner, "llm_api_key", lambda *_: "fictional")
    monkeypatch.setattr(planner, "get_client", lambda **_: SimpleNamespace(messages=SimpleNamespace(create=generate)))
    assert desk.client.post(url, json=request).status_code == 404
    generate.assert_not_called()
    aggregate = {"provider": "ixl", "subject": "Math", "grade": "5", "target": 80,
                 "skills": [{"skill": "Comparing fractions", "scored": 6, "below": 4}]}
    lookup = Mock(return_value=aggregate)
    monkeypatch.setattr(browser_task, "class_growth_context", lookup)
    planned = desk.client.post(url, json=request)
    assert planned.status_code == 200, planned.text
    assert tuple(map(str, lookup.call_args.args[1:])) == (desk.teacher, desk.classroom, report_id)
    assert planned.json()["source"] == "growth_report"
    content = json.loads(generate.call_args.kwargs["messages"][0]["content"])
    assert content["saved_class_practice"]["reviewed_class_growth"] == aggregate
    assert all(value not in str(content) for value in [report_id, desk.first, desk.teacher, "Jules Norton"])


def test_authenticated_planner_reads_only_named_target_and_redirects_hosted_action(practice_desk, monkeypatch):
    desk = practice_desk
    raw = {"steps": ["assign_site_practice"], "topic": "Verb tense", "directions": "", "query": "",
           "format": "worksheet", "reply": "Apply this on the site."}
    create = Mock(return_value=SimpleNamespace(content=[
        SimpleNamespace(type="tool_use", name="propose_task", input=raw)]))
    monkeypatch.setattr(planner, "llm_api_key", lambda *_: "fictional")
    monkeypatch.setattr(planner, "get_client", lambda **_: SimpleNamespace(messages=SimpleNamespace(create=create)))
    post = desk.client.post("/api/v1/lulia/browser-tasks/" + desk.classroom + "/plan", json={
        "message": "Apply Jules Norton's Quill growth plan", "attached_provider": "quill"})
    assert post.status_code == 200, post.text
    assert post.json()["steps"] == ["review_student_practice"]
    assert "teacher applies" in post.json()["reply"]
    content = json.loads(create.call_args.kwargs["messages"][0]["content"])
    assert content["saved_class_practice"]["plans"] == [{"student": "STUDENT_1_1", "provider": "quill",
             "skill": "Verb tense", "evidence_kind": "diagnostic", "status": "prepared"}]
    for private in ("Jules", "Norton", "Kim", "Lopez", desk.first, "Consistent verb tense", "Capitalization"):
        assert private not in str(content)
    request_url = "/api/v1/lulia/browser-tasks/" + desk.classroom + "/plan"
    res = desk.client.post(request_url, json={"message": "Assign this practice inside Quill."}).json()
    assert res["steps"] == ["review_student_practice"] and res["requested_provider"] == "quill"
    permitted = desk.client.post(request_url, json={"message": "Use the report from Quill to assign practice on the attached LMS."})
    assert permitted.json()["steps"] == ["assign_site_practice"]


def test_class_questions_can_read_reviewed_practice_after_returning(practice_desk, monkeypatch):
    desk = practice_desk
    replies = iter([SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="practice_context",
                               id="read", input={"student": "STUDENT_1_1"})]),
                    SimpleNamespace(content=[SimpleNamespace(type="text", text="STUDENT_1_1 has a saved verb tense target.")])])
    create = Mock(side_effect=lambda **_: next(replies))
    monkeypatch.setattr(lulia_ask, "llm_api_key", lambda *_: "fictional")
    monkeypatch.setattr(lulia_ask, "get_client", lambda **_: SimpleNamespace(messages=SimpleNamespace(create=create)))
    result = desk.client.post("/api/v1/lulia/ask", json={"message": "What Quill target did I save for Jules Norton?"})
    assert result.status_code == 200, result.text
    assert result.json()["answer"] == "Jules Norton has a saved verb tense target."
    assert "practice_context" in {tool["name"] for tool in create.call_args_list[0].kwargs["tools"]}
    sent = create.call_args_list[1].kwargs["messages"]
    evidence = json.loads(sent[-1]["content"][0]["content"])
    assert evidence["plans"][0]["skill"] == "Verb tense" and evidence["plans"][0]["status"] == "prepared"
    assert len(evidence["plans"]) == 1
    for private in ("Jules", "Norton", "Kim", "Lopez", desk.first, "Consistent verb tense", "Capitalization"):
        assert private not in str(sent)
    foreign = json.loads(lulia_ask.run_tool(desk.other, Roster([]), "practice_context", {"class_id": desk.classroom}))
    assert foreign == {"plans": [], "insights": []}
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "0")
    assert "error" in json.loads(lulia_ask.run_tool(desk.teacher, Roster([]), "practice_context", {"class_id": desk.classroom}))


@pytest.mark.parametrize("message,attached,pinned,language", [
    ("Find a water cycle video on YouTube. Use it for a short, gradable worksheet.", None, None, None),
    ("Use this water cycle video in Spanish and English for a worksheet: https://youtu.be/Teach123abc?t=40",
     None, "Teach123abc", "Spanish and English"),
    ("Make a worksheet about this water cycle video.", "youtube", None, None),
])
def test_generic_video_worksheet_plans_keep_the_source(monkeypatch, message, attached, pinned, language):
    raw = dict(steps=["make_material", "stage_next_week"], topic="Water cycle", format="worksheet",
               directions="", query="", reply="Creating a sheet.", video_language="Spanish and English")
    generate = Mock(return_value=SimpleNamespace(content=[
        SimpleNamespace(type="tool_use", name="propose_task", input=raw)]))
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: True)
    request = BrowserRequest(message=message, attached_provider=attached)
    result = plan("teacher", request, Roster([]), "2026-11-25",
                  client=SimpleNamespace(messages=SimpleNamespace(create=generate)))
    assert result.steps == ["make_video_worksheet", "stage_next_week"]
    assert result.video_id == pinned
    assert result.video_language == language
    if pinned:
        assert pinned not in generate.call_args.kwargs["messages"][0]["content"]


@pytest.mark.parametrize("message,attached,model_steps,expected", [
    ("Find a water cycle video.", "youtube", ["find_resource"], ["find_video"]),
    ("Find a water cycle video.", "youtube", ["make_video_worksheet"], ["find_video"]),
    ("Find a video presentation on food webs.", "youtube", ["find_video"], ["find_video"]),
    ("Find a water cycle video on YouTube.", None, [], ["find_video"]),
    ("Can you find a water cycle video?", None, ["work_on_site"], ["find_video"]),
    ("Find a video on Vimeo about geometry.", "youtube", ["find_resource"], ["find_resource"]),
    ("Make a worksheet on plants.", "youtube", ["make_material"], ["make_material"]),
    ("Find the video link in this news article.", None, ["work_on_site"], ["work_on_site"]),
])
def test_discovery_only_returns_a_watchable_source_without_creating_a_sheet(monkeypatch, message, attached, model_steps, expected):
    raw = dict(steps=model_steps, topic="Water cycle", format="worksheet", directions="", query="", reply="I can help.")
    generate = Mock(return_value=SimpleNamespace(content=[
        SimpleNamespace(type="tool_use", name="propose_task", input=raw)]))
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: True)
    result = plan("teacher", BrowserRequest(message=message, attached_provider=attached), Roster([]), "2026-11-25",
                  client=SimpleNamespace(messages=SimpleNamespace(create=generate)))
    assert result.steps == expected


@pytest.mark.parametrize("message,attached,initial,expected,pin", [
    ("Find a food webs video and make slides with questions about it.", None, ["find_resource", "make_material"], ["make_video_slides"], None),
    ("Make student slides for Chromebooks from a food webs video.", None, ["make_video_slides"], ["make_video_worksheet"], None),
    ("Use this video for student-fillable Google Slides: https://youtu.be/FoodWeb5abc", None, ["make_material"], ["make_video_worksheet"], "FoodWeb5abc"),
    ("Use this video for a presentation with questions: https://youtu.be/FoodWeb5abc", None, ["make_video_worksheet"], ["make_video_slides"], "FoodWeb5abc"),
    ("Make a presentation with questions about this video.", "youtube", ["make_material"], [], None),
    ("Now find me a video on foodweb.", "youtube", ["make_video_slides"], ["find_video"], None),
])
def test_video_slide_requests_preserve_the_requested_output_and_source(monkeypatch, message, attached, initial, expected, pin):
    raw = dict(steps=initial, topic="Food webs", format="worksheet", directions="Include questions.", query="", reply="Finding a lesson.")
    generate = Mock(return_value=SimpleNamespace(content=[
        SimpleNamespace(type="tool_use", name="propose_task", input=raw)]))
    monkeypatch.setattr(planner.lulia_ask, "_take_call", lambda *_: True)
    monkeypatch.setattr(planner.lulia_ask, "_give_call", lambda *_: None)
    result = plan("teacher", BrowserRequest(message=message, attached_provider=attached), Roster([]), "2026-11-26",
                  client=SimpleNamespace(messages=SimpleNamespace(create=generate)))
    assert result.steps == expected
    assert result.video_id == pin
    assert result.student_slides is (expected == ["make_video_worksheet"])
    if expected == ["make_video_slides"]:
        assert result.format == "slides"
        assert "questions" in result.directions
    if not expected:
        assert result.reply_kind == "clarification" and "link" in result.reply
