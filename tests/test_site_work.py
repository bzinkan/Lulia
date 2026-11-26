"""Bounded model actions and class-scoped, receipt-backed teaching-site memory."""
import json
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.lms_agents.routers import browser_task as browser_routes, site_work as routes
from src.lms_agents.tools import auth, browser_task as planner, lulia_ask, practice_history, site_work
from src.lms_agents.tools.browser_task import PlanningUnavailable
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.roster_privacy import Roster, load_roster


def input_page(**updates):
    fields = {"host": "course.example", "revision": str(uuid4()), "controls": [
        {"ref": "c1", "kind": "select", "label": "Subject", "options": [{"ref":"o1", "label":"Math"}]},
        {"ref": "c2", "kind": "text", "label": "Practice directions"},
        {"ref": "c3", "kind": "button", "label": "Change password"},
        {"ref": "c4", "kind": "link", "label": "For Fictional Learner"},
        {"ref": "c5", "kind": "select", "label": "Choose recipient or class privately"},
        {"ref": "c6", "kind": "select", "label": "Recipients", "options":[{"ref":"o2","label":"Another Person"}]}],
        "capabilities": ["select","fill","finish"], "evidence": "Fractions are easier to compare with the same unit."}
    return {**fields, **updates}


def test_source_and_action_binding(monkeypatch):
    roster = Roster([{"class_id":"test", "class_name":"Math", "class_number":1, "display_name":"Fictional Learner"}])
    monkeypatch.setattr(lulia_ask, "_take_call", lambda *_: True)
    monkeypatch.setattr(lulia_ask, "_give_call", lambda *_: None)
    args = {"message":"Find a practice activity for Fictional Learner.", "observation":input_page()}
    for field in ({"host":"ixl.com"}, {"host":"class.quill.org"}, {"html":"<body>"}, {"url":"https://example.test"}):
        with pytest.raises(ValidationError):
            site_work.StepRequest(**{**args, "observation":input_page(**field)})
    for requested, valid in (({"kind":"select","ref":"c1","option":"o1"},True),
                             ({"kind":"select","ref":"c5"}, True), ({"kind":"select","ref":"c5","option":"o1"},False),
                             ({"kind":"select","ref":"c6","option":"o2"}, False),
                             ({"kind":"click","ref":"c3"},False), ({"kind":"open","ref":"c4"},False),
                             ({"kind":"select","ref":"c1","option":"o9"},False),
                             ({"kind":"fill","ref":"c2","value":"Fictional Learner"},False)):
        def create(**kwargs):
            payload = kwargs["messages"][0]["content"]
            assert not any(x in payload for x in ("course.example","Change password","Fictional Learner","Another Person","c3","c4","c6"))
            return SimpleNamespace(content=[SimpleNamespace(type="tool_use",name="choose_site_step",
                                                            input={"action":requested})])
        client = SimpleNamespace(messages=SimpleNamespace(create=create))
        if valid:
            decision = site_work.decide("teacher",site_work.StepRequest(**args),roster,date.today(),client=client)
            assert decision.action.model_dump(exclude_none=True) == requested
        else:
            with pytest.raises(PlanningUnavailable):
                site_work.decide("teacher",site_work.StepRequest(**args),roster,date.today(),client=client)
    empty = site_work.StepRequest(message="Find a resource",observation=input_page(controls=[],evidence=None))
    assert site_work.decide("teacher",empty,roster,date.today()).action.outcome == "blocked"


def test_planner_routes_ordinary_and_hosted_work(monkeypatch):
    proposal = {"steps":["work_on_site","make_material"], "topic":"Ratios","directions":"","format":"worksheet",
                "query":"","requested_provider":"ixl","reply":"Review the work."}
    def create(**kwargs):
        context = json.loads(kwargs["messages"][0]["content"])
        assert "site_work_run_id" not in context
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="propose_task",
                               input={**proposal,"has_site_attachment":context["has_site_attachment"]})])
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    monkeypatch.setattr(lulia_ask, "_take_call",lambda *_:True)
    for message, expected in (("Find lessons on my teaching site.",["work_on_site","make_material"]),
                              ("Assign class practice inside IXL.",["review_class_growth"]),
                              ("Apply a plan in Quill.",["review_student_practice"]),
                              ("Use evidence from IXL to find practice on my LMS.",["work_on_site","make_material"])):
        result = planner.plan("teacher",planner.BrowserRequest(message=message),Roster([]),date.today(),client=client)
        assert result.steps == expected
    reused = planner.BrowserRequest(message="Make a task from this report",site_work_run_id=uuid4(),reviewed_for_request="work_on_site")
    assert planner.plan("teacher",reused,Roster([]),date.today(),client=client).steps == ["make_material"]


def test_site_work_read_write_and_recall(monkeypatch):
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED","1")
    monkeypatch.setenv("DEV_AUTH_BYPASS","0")
    teacher, cid, student, other = (str(uuid4()) for _ in range(4))
    with transaction() as cur:
        for t in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Example')",(t,t+"@test.example"))
        cur.execute("""INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year)
                    VALUES (%s,%s,'Science','Science','5','2026')""",(cid,teacher))
        cur.execute("INSERT INTO students(student_id,class_id,class_number,display_name) VALUES(%s,%s,1,'Fictional Learner')",
                    (student,cid))
    base = "/api/v1/lulia/browser-tasks/"+cid+"/site-work"
    app = FastAPI()
    app.include_router(routes.router,prefix="/api/v1")
    app.include_router(browser_routes.router,prefix="/api/v1")
    headers = {"Authorization":"Bearer "+auth.make_token(teacher,teacher+"@test.example")}
    observation = input_page()
    finding = "The activity compares fractions with the same unit."
    rec = "Use fraction strips to check the comparison."
    try:
        with TestClient(app) as client:
            assert client.get(base+"/results").status_code == 401
            assert client.get(base+"/results",headers={"Authorization":"Bearer "+auth.make_token(other,"other@test.example")}).status_code == 404
            def finish(*_):
                return site_work.Decision(action=site_work.Action(kind="finish"),summary=finding,recommendation=rec)
            monkeypatch.setattr(site_work,"decide",finish)
            step = client.post(base+"/step",json={"message":"Review fractions","observation":observation},headers=headers)
            assert step.status_code == 200
            run = str(uuid4())
            body = {"run_id":run,"host":"course.example","status":"complete","summary":finding,
                    "recommendation":rec,"summary_token":step.json()["summary_token"],
                    "receipt":{"host":"course.example","status":"complete","detail":"Finished."}}
            saved = client.post(base+"/results",json=body,headers=headers).json()
            assert saved["summary"] == finding and saved["recommendation"] == rec
            assert client.post(base+"/results",json=body,headers=headers).json() == saved
            assert client.post(base+"/results",json={**body,"recommendation":"Other review"},headers=headers).status_code == 409
            for unsafe in ({"receipt":None},{"status":"verified"},{"host":"other.example"}):
                assert client.post(base+"/results",json={**body,**unsafe},headers=headers).status_code == 422
            forged = client.post(base+"/results",json={**body,"run_id":str(uuid4()),"summary":"A change was made"},headers=headers)
            assert forged.json()["summary"] == routes._SUMMARIES["complete"]
            verified = {**body,"run_id":str(uuid4()),"status":"verified","recommendation":None,
                        "receipt":{"status":"verified","host":"course.example","detail":"Activity assigned."}}
            assert "completion" in client.post(base+"/results",json=verified,headers=headers).json()["recommendation"]
            stopped = {**body,"run_id":str(uuid4()),"status":"stopped","receipt":{**body["receipt"],"status":"stopped"}}
            client.post(base+"/results",json=stopped,headers=headers).raise_for_status()
            with transaction() as cur:
                roster = load_roster(cur, teacher)
                context = practice_history.site_work_context(cur,(teacher,cid),run)
                assert context == [{"status":"complete","summary":finding,"recommendation":rec}]
                assert not practice_history.site_work_context(cur,(other,cid),run)
            observed = json.loads(lulia_ask.run_tool(teacher,roster,"practice_context",{"class_id":cid}))["site_work"]
            assert context[0] in observed and all(row["status"] != "stopped" for row in observed)
            for invalid in (stopped["run_id"],str(uuid4())):
                assert client.post(base.rsplit("/",1)[0]+"/plan",headers=headers,
                    json={"message":"Use that finding","site_work_run_id":invalid}).status_code == 404
            monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED","0")
            assert client.get(base+"/results",headers=headers).status_code == 404
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)",(teacher,other))
