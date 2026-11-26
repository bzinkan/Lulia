"""General browser controls, visual input and bounded task recovery."""
import base64
import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from test_browser_task_routes import browser
from src.lms_agents.routers import site_work as routes
from src.lms_agents.tools import browser_task, lulia_ask, site_work
from src.lms_agents.tools.roster_privacy import Roster
from src.lms_agents.tools import browser_site_runs
from src.lms_agents.tools.google_integration_sync import transaction

ICONS = json.loads((Path(__file__).parents[1] / "src/lms_agents/config/browser_navigation_icons.json").read_text())


def observation(label="Navigation icon", **opts):
    control = {"ref": "g1234567890abcdef", "kind": "button", "label": label, "role": "disclosure",
               "enabled": True, "bbox": {"x": 2, "y": 1, "w": 1, "h": 2}, "relevance": 1, **opts}
    return {"host": "teaching.example", "revision": str(uuid4()), "controls": [control], "topicMatched": False}


def test_visual_mask_is_model_image_and_only_offered_targets_can_execute(monkeypatch):
    monkeypatch.setattr(lulia_ask, "_take_call", lambda *_: True)
    monkeypatch.setattr(lulia_ask, "_give_call", lambda *_: None)
    visual = {"width": 24, "height": 24, "mask": ICONS["menu"]}
    data = observation(visual=visual)
    req = site_work.StepRequest(message="Find a food web activity", observation=data)
    ref = req.observation.controls[0].ref
    proposed = {"kind": "click", "ref": ref}

    def create(**args):
        message = args["messages"][0]["content"]
        images = [b for b in message if b["type"] == "image"]
        assert len(images) == 1 and base64.b64decode(images[0]["source"]["data"]).startswith(b"\x89PNG")
        assert ref in str(message) and "teaching.example" not in str(message)
        assert visual["mask"] not in str(message)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use",name="choose_site_step",input={"action":proposed})])

    model = SimpleNamespace(messages=SimpleNamespace(create=create))
    assert site_work.decide("t", req, Roster([]), date.today(), client=model).action.ref == ref
    proposed["ref"] = "g0000000000000000"
    with pytest.raises(browser_task.PlanningUnavailable):
        site_work.decide("t", req, Roster([]), date.today(), client=model)
    for changed in ({"visual": {**visual,"mask":"f"*144}}, {"label":"Extra private instructions"},
                    {"bbox":{"x":99,"y":0,"w":1,"h":1}}, {"role":"submit"}):
        with pytest.raises(ValidationError):
            site_work.StepRequest(message="Find an activity", observation=observation(**changed))
    for host in ("teach.classdojo.com","nextgensms.optionc.com","quill.org","ixl.com","youtube.com"):
        with pytest.raises(ValidationError):
            site_work.StepRequest(message="Find an activity", observation={**data,"host":host})


def test_checkpoint_replay_pause_resume_stop_and_teacher_isolation(browser, monkeypatch):
    browser.client.app.include_router(routes.router)
    task, run = str(uuid4()), str(uuid4())
    hdr = {**browser.headers, "X-Lulia-Browser-Task": task}
    monkeypatch.setattr(browser_task, "plan", lambda *a, **kw: browser_task.Proposal(
        steps=["work_on_site"],topic="Food webs",format="worksheet",directions="",query="",reply="Finding an activity."))
    plan = browser.client.post(browser.base+"/plan",json={"message":"Find food webs","site_armed":True,
                              "has_site_attachment":True},headers=hdr)
    plan.raise_for_status()
    calls = []
    def act(*args):
        calls.append(1)
        return site_work.Decision(action=site_work.Action(kind="click",ref="g1234567890abcdef"))
    monkeypatch.setattr(site_work,"decide",act)
    base = browser.base + "/site-work"
    page = observation("Menu")
    history = []
    def step():
        return browser.client.post(base+"/step",headers=hdr,json={"run_id":run,"message":"Find food webs",
                                  "observation":page,"history":history})
    assert step().json()["action"]["kind"] == "click"
    assert step().json()["action"] is None and len(calls) == 1
    def transition(value):
        return browser.client.post(base+"/progress",headers=hdr,json={"run_id":run,"transition":value})
    assert transition("pause").json()["state"] == "paused"
    assert transition("resume").json()["state"] == "working"
    assert step().json()["action"] is None
    page = observation("Activities")
    history.append({"kind":"click","ref":"g1234567890abcdef","label":"Menu","outcome":"observed"})
    assert step().json()["action"]["kind"] == "click"
    assert browser.client.get(base+"/progress",headers=hdr).json()["activity"] == history
    assert transition("stop").json()["state"] == "stopped"
    assert transition("stop").json()["state"] == "stopped"
    page = observation("Topics")
    assert step().json()["action"] is None and len(calls) == 2
    assert browser.client.get(base+"/progress",headers={**browser.other,"X-Lulia-Browser-Task":task}).status_code == 404


def test_checkpoint_and_recovery_do_not_reissue_a_superseded_action(browser, monkeypatch):
    from types import SimpleNamespace as Reply
    monkeypatch.setattr(browser_site_runs,"CHECKPOINT",4)
    monkeypatch.setattr(browser_site_runs,"MAX_STEPS",12)
    task,run = str(uuid4()),str(uuid4())
    scope=(browser.teacher,browser.classroom)
    with transaction() as cur:
        cur.execute("INSERT INTO browser_pilot_tasks(task_id,teacher_id,class_id,kind,site_planned) VALUES(%s,%s,%s,'work_on_site',true)",(task,*scope))
    def reserve(label):
        data=site_work.StepRequest(run_id=run,message="Find food webs",observation=observation(label))
        with transaction() as cur:
            reserved,progress=browser_site_runs.reserve(cur,scope,task,data)
        return reserved,progress,data.observation.revision
    def release(revision):
        with transaction() as cur:
            return browser_site_runs.released(cur,task,revision)
    def change(transition, **kwargs):
        with transaction() as cur:
            return browser_site_runs.transition(cur,scope,task,Reply(**{"run_id":run,"transition":transition,
                       "expected_revision":None,"extend_allowance":False,**kwargs}))
    assert change("wait")["state"] == "waiting"
    assert change("continue")["state"] == "working"
    for label in ("Menu","Subjects","Activities","Filters","Library","Library","Library","Library"):
        reserved,p,rev=reserve(label)
        assert reserved and release(rev)[0]
    reserved,p,rev=reserve("Library")
    assert not reserved and p["reason"] == "no_progress" and p["checkpoint"] == 2
    change("resume")
    reserved,p,rev=reserve("Next page")
    assert reserved
    change("pause")
    assert not release(rev)[0]
    change("resume")
    for label in ("Activities","Topics","Subjects"):
        reserved,p,rev=reserve(label)
        assert reserved and release(rev)[0]
    assert change("pause")["reason"] == "teacher_paused"
    assert change("resume")["reason"] == "step_limit"
    extended = change("resume",expected_revision=rev,extend_allowance=True)
    assert extended["state"] == "working" and extended["steps"] == 12 and extended["allowance"] == 24
    again = change("resume",expected_revision=rev,extend_allowance=True)
    assert again["allowance"] == 24
    reserved,p,in_flight=reserve("Instructions")
    assert reserved
    headers={**browser.headers,"X-Lulia-Browser-Task":task}
    browser.client.post(browser.base+"/outcome",headers=headers,json={"outcome":"stopped"}).raise_for_status()
    with transaction() as cur:
        assert browser_site_runs.read(cur,task)["state"] == "stopped"
    accepted,p=release(in_flight)
    assert not accepted and p["state"] == "stopped"


def test_timing_uses_server_clock_and_ignores_replayed_events(browser, monkeypatch):
    from src.lms_agents.routers import billing
    browser.client.app.include_router(billing.router)
    task=str(uuid4())
    hdr={**browser.headers,"X-Lulia-Browser-Task":task}
    monkeypatch.setattr(browser_task,"plan",lambda *a,**kw: browser_task.Proposal(
        steps=["find_video"],topic="Food webs",format="worksheet",directions="",query="",reply="Checking."))
    browser.client.post(browser.base+"/plan",headers=hdr,json={"message":"Find a video"}).raise_for_status()
    def event(seq,phase):
        return browser.client.post(browser.base+"/timing",headers=hdr,json={"sequence":seq,"phase":phase})
    assert event(10,"waiting").json()["phase"] == "waiting"
    with transaction() as cur:
        cur.execute("UPDATE browser_task_timing SET changed_at=clock_timestamp()-interval '12 seconds' WHERE task_id=%s",(task,))
    assert event(9,"finished").json()["phase"] == "waiting"
    assert event(11,"finished").json()["phase"] == "finished"
    assert event(12,"working").json()["phase"] == "working"
    browser.client.post(browser.base+"/outcome",headers=hdr,json={"outcome":"stopped"}).raise_for_status()
    assert event(13,"waiting").json()["phase"] == "finished"
    row,=browser.client.get("/billing/browser-tasks",headers=browser.headers).json()["tasks"]
    assert row["waiting_seconds"] >= 12 and row["active_seconds"] is not None


def test_youtube_preview_channel_is_from_provider_metadata(monkeypatch):
    from src.lms_agents.tools import youtube_worksheet as video
    response=SimpleNamespace(status_code=200,raise_for_status=lambda:None,
                             json=lambda:{"title":"Water in motion","author_name":"Science Lab"})
    monkeypatch.setattr(video.httpx,"get",lambda *a,**k:response)
    assert video._metadata("v0000000091") == ("Water in motion","Science Lab")


def test_first_site_command_replay_does_not_spend_again(browser, monkeypatch):
    task = str(uuid4())
    hdr = {**browser.headers,"X-Lulia-Browser-Task":task}
    body = {"message":"Find a water cycle activity here","site_armed":True,"has_site_attachment":True}
    calls=[]
    def propose(*a,**kw):
        calls.append(1)
        return browser_task.Proposal(steps=["work_on_site"],topic="Water cycle",format="worksheet",
                                     directions="",query="",reply="Finding the activity.")
    monkeypatch.setattr(browser_task,"plan",propose)
    first=browser.client.post(browser.base+"/plan",headers=hdr,json=body)
    second=browser.client.post(browser.base+"/plan",headers=hdr,json=body)
    assert first.status_code == second.status_code == 200
    assert first.json()==second.json() and calls==[1]


def test_compound_task_requires_a_reviewed_source_from_the_attached_site(browser, monkeypatch):
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.tools import create_orchestrator
    browser.client.app.include_router(routes.router)
    task = str(uuid4())
    headers={**browser.headers,"X-Lulia-Browser-Task":task}
    monkeypatch.setattr(browser_task,"plan",lambda *a,**kw: browser_task.Proposal(
        steps=["work_on_site","make_material"],topic="Food webs",directions="",format="worksheet",
        query="",reply="Finding a source."))
    browser.client.post(browser.base+"/plan",headers=headers,json={"site_armed":True,"has_site_attachment":True,
                        "message":"Find a food-web activity here and make a worksheet."}).raise_for_status()
    body={"operation_id":str(uuid4()),"topic":"Food webs","format":"worksheet","directions":""}
    denied=browser.client.post(browser.base+"/material",headers=headers,json=body)
    assert denied.status_code == 409 and "passage" in denied.json()["detail"]
    run=str(uuid4())
    sample="The arrows in a food web point from a food source to the organism that consumes it."
    command="Find a food-web activity here and make a worksheet."
    monkeypatch.setattr(site_work,"decide",lambda *_:site_work.Decision(
        action=site_work.Action(kind="finish",outcome="complete"),summary="Arrows show energy transfer."))
    finished=browser.client.post(browser.base+"/site-work/step",headers=headers,json={"message":command,
                "run_id":run,"observation":{**observation("Activities"),"evidence":sample}})
    finished.raise_for_status()
    receipt={"status":"complete","host":"teaching.example","detail":"Reviewed the activity."}
    saved=browser.client.post(browser.base+"/site-work/results",headers=headers,json={
        "status":"complete","host":"teaching.example","receipt":receipt,"run_id":run,
        "summary":"Arrows show energy transfer.","summary_token":finished.json()["summary_token"]})
    saved.raise_for_status()
    source={"reviewed":True,"title":"Energy in a food web","host":"another.example","excerpt":sample}
    assert browser.client.post(browser.base+"/material",headers=headers,json={**body,"resource":source}).status_code == 409
    source["host"]="teaching.example"
    events=[]
    async def send(event):
        events.append(event)
        return [event.id]
    monkeypatch.setattr(inngest_client,"send",send)
    monkeypatch.setattr(create_orchestrator,"match_codes",lambda *_:[])
    made=browser.client.post(browser.base+"/material",headers=headers,json={**body,"resource":source})
    made.raise_for_status()
    assert events[0].data["work_order"]["browser_material"]["reference"]["excerpt"]==sample


def test_armed_command_finds_source_before_generating_material(monkeypatch):
    monkeypatch.setattr(lulia_ask,"_take_call",lambda *_:True)
    proposal = dict(steps=["find_resource","make_material"],topic="Waves",format="worksheet",
                    directions="",query="",reply="Finding the activity.")
    def propose(**kwargs):
        assert json.loads(kwargs["messages"][0]["content"])["site_armed"]
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use",name="propose_task",input=proposal)])
    client=SimpleNamespace(messages=SimpleNamespace(create=propose))
    request=browser_task.BrowserRequest(message="Find a waves activity here and make a worksheet",
                                        has_site_attachment=True,site_armed=True)
    assert browser_task.plan("teacher",request,Roster([]),date.today(),client=client).steps == ["work_on_site","make_material"]
