import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from test_browser_task_routes import browser
from src.lms_agents.routers import teacher_site_tasks as tasks
from src.lms_agents.tools.google_integration_sync import transaction


@pytest.fixture
def desk(browser):
    browser.client.app.include_router(tasks.router)
    aid, zero, draft = (str(uuid4()) for _ in range(3))
    with transaction() as cur:
        cur.execute("""INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,output_format)
                       VALUES (%s,%s,%s,'Adding decimals','worksheet','html')""", (aid,browser.teacher,browser.classroom))
        for number,sid,approved in ((1,zero,True),(2,draft,False)):
            cur.execute("INSERT INTO students(student_id,class_id,class_number,display_name) VALUES (%s,%s,%s,%s)",
                        (sid,browser.classroom,number,"Fictional learner " + str(number)))
            cur.execute("""INSERT INTO submissions(assignment_id,class_id,student_id,approved_at)
                           VALUES (%s,%s,%s,CASE WHEN %s THEN now() END) RETURNING submission_id""",
                        (aid,browser.classroom,sid,approved))
            submission=cur.fetchone()["submission_id"]
            cur.execute("INSERT INTO grades(submission_id,question_number,points_earned,points_possible) VALUES (%s,1,0,10)",
                        (submission,))
    def post(provider,path,body,tid,headers=None):
        return browser.client.post(browser.base+'/teacher-sites/'+provider+'/'+path,json=body,
            headers={**(headers or browser.headers),'X-Lulia-Browser-Task':tid})
    yield SimpleNamespace(b=browser,post=post,aid=aid,zero=zero,draft=draft)
    with transaction() as cur:
        cur.execute("DELETE FROM teacher_feature_overrides WHERE teacher_id=%s",(browser.teacher,))


def test_optionc_source_respects_renamed_hidden_and_excused_sheet_work(desk):
    task = str(uuid4())
    classroom, teacher = desk.b.classroom, desk.b.teacher
    with transaction() as cur:
        cur.execute("UPDATE submissions SET approved_at=now() WHERE assignment_id=%s", (desk.aid,))
        cur.execute("""INSERT INTO gradebook_columns(teacher_id,class_id,assignment_id,title)
                       VALUES (%s,%s,%s,'Decimal lab') RETURNING column_id""", (teacher,classroom,desk.aid))
        column = cur.fetchone()["column_id"]
        cur.execute("""INSERT INTO gradebook_marks(teacher_id,column_id,student_id,status) VALUES(%s,%s,%s,'excused')""",
                    (teacher,column,desk.zero))
        choice = tasks.matching_classes(cur, str(uuid4()), teacher, "find fifth grade decimal lab grades")
        assert [c["id"] for c in choice] == [classroom]
    found = desk.post("optionc","source",{"command":"put in decimal lab grades"},task)
    assert found.is_success, found.text
    source = found.json()["source"]
    assert source["title"] == "Decimal lab"
    assert {r["studentId"]:r["earned"] for r in source["rows"]} == {desk.zero:None,desk.draft:0}
    with transaction() as cur:
        cur.execute("UPDATE gradebook_columns SET hidden=true WHERE column_id=%s", (column,))
        assert tasks.matching_classes(cur,str(uuid4()),teacher,"put in fifth grade decimal lab grades") == []
    assert desk.post("optionc","source",{"assignmentId":desk.aid},task).status_code == 409


def test_optionc_source_leaves_out_a_paper_the_teacher_typed_over_or_marked_missing(desk):
    """Phase 149: a mark the teacher made after the paper came in covers it; an older mark does not."""
    task = str(uuid4())
    with transaction() as cur:
        cur.execute("UPDATE submissions SET approved_at=now() WHERE assignment_id=%s", (desk.aid,))
        cur.execute("""INSERT INTO gradebook_columns(teacher_id,class_id,assignment_id) VALUES (%s,%s,%s) RETURNING column_id""",
                    (desk.b.teacher,desk.b.classroom,desk.aid))
        column = cur.fetchone()["column_id"]
        cur.execute("""INSERT INTO gradebook_marks(teacher_id,column_id,student_id,status,points,updated_at)
                       VALUES (%s,%s,%s,'score',7,now()+interval '1 minute')""", (desk.b.teacher,column,desk.zero))
        cur.execute("""INSERT INTO gradebook_marks(teacher_id,column_id,student_id,status,updated_at)
                       VALUES (%s,%s,%s,'missing',now()-interval '1 day')""", (desk.b.teacher,column,desk.draft))
    found = desk.post("optionc","source",{"assignmentId":desk.aid},task)
    assert found.is_success, found.text
    assert {r["studentId"]:r["earned"] for r in found.json()["source"]["rows"]} == {desk.zero:None,desk.draft:0}


def test_points_approved_zero_retry_and_new_student(desk):
    tid=str(uuid4())
    args={'command':'give my fifth graders a dojo point for completed work'}
    lookup=desk.post('classdojo','source',args,tid)
    assert lookup.is_success,lookup.text
    source=lookup.json()['source']
    assert source['assignmentId']==desk.aid
    assert [(r['approved'],'earned' in r) for r in source['rows']]==[(True,False),(False,False)]
    confirmation=dict(assignmentId=desk.aid,revision=source['revision'],studentIds=[desk.zero])
    assert desk.post('optionc','navigate',{'controls':['gradebook']},tid).status_code==409
    assert desk.post('classdojo','confirm',{**confirmation,'studentIds':[desk.draft]},tid).status_code==409
    for _ in range(2):
        assert desk.post('classdojo','confirm',confirmation,tid).json()=={'awarded':[desk.zero]}
    with transaction() as cur:
        cur.execute("UPDATE submissions SET approved_at=now() WHERE assignment_id=%s AND student_id=%s",(desk.aid,desk.draft))
    assert desk.post('classdojo','confirm',confirmation,tid).status_code==409
    refreshed=desk.post('classdojo','source',args,str(uuid4())).json()
    assert refreshed['awarded']==[desk.zero] and all(r['approved'] for r in refreshed['source']['rows'])
    results=desk.b.client.get(desk.b.base+'/teacher-sites/results',headers=desk.b.headers).json()['results']
    assert len(results)==1 and results[0]['outcome']=='Teacher confirmed'
    assert desk.post('classdojo','source',args,str(uuid4()),desk.b.other).status_code==404


def test_grade_entry_gate_revision_receipt_and_structural_model_input(desk,monkeypatch):
    tid=str(uuid4())
    lookup=desk.post('optionc','source',{'command':'put 5th grade decimal assignment grades in'},tid).json()
    assert lookup['writesEnabled'] is False
    source=lookup['source']
    assert [r['earned'] for r in source['rows']]==[0,None]
    approval={'assignmentId':desk.aid,'revision':source['revision'],'destinationKey':'f'*64}
    assert desk.post('optionc','authorize',approval,tid).status_code==403
    assert desk.post('optionc','navigate',{'controls':['Fictional learner 1']},tid).status_code==422
    create=Mock(return_value=SimpleNamespace(content=[SimpleNamespace(type='tool_use',name='choose',input={'kind':'section'})]))
    monkeypatch.setattr(tasks,'get_client',lambda **kw:SimpleNamespace(messages=SimpleNamespace(create=create)))
    monkeypatch.setattr(tasks,'llm_api_key',lambda *_:True)
    monkeypatch.setattr(tasks.lulia_ask,'_take_call',lambda *_:True)
    assert desk.post('optionc','navigate',{'controls':['section','classes']},tid).json()=={'kind':'section'}
    assert create.call_args.kwargs['messages']==[{'role':'user','content':'["section", "classes"]'}]
    with transaction() as cur:
        cur.execute("INSERT INTO teacher_feature_overrides VALUES (%s,'browser_assistant',true)",(desk.b.teacher,))
        cur.execute("INSERT INTO teacher_feature_overrides VALUES (%s,'optionc_grade_entry',true)",(desk.b.teacher,))
    assert desk.post('optionc','authorize',approval,tid).json()['writesEnabled']
    with transaction() as cur:
        cur.execute("""UPDATE grades SET points_earned=6 FROM submissions s
                       WHERE s.submission_id=grades.submission_id AND s.student_id=%s""",(desk.zero,))
    assert desk.post('optionc','authorize',approval,tid).status_code==409
    receipt={'assignmentId':desk.aid,'destinationKey':'f'*64,'rows':[{'studentId':desk.zero,'status':'verified'}],'outcome':'verified'}
    assert desk.post('optionc','receipt',{**receipt,'rows':[{'studentId':desk.zero,'status':'unresolved'}]},tid).status_code==422
    for _ in range(2):
        assert desk.post('optionc','receipt',receipt,tid).is_success
    saved=desk.post('optionc','history',{'assignmentId':desk.aid},tid).json()
    assert saved['rows']==receipt['rows'] and saved['outcome']=='verified'
    assert desk.post('optionc','receipt',{**receipt,'destinationKey':'b'*64},tid).status_code==409
    assert desk.post('optionc','history',{'assignmentId':desk.aid},tid,desk.b.other).status_code==404
    assert desk.post('optionc','stop',{},tid).json()=={'outcome':'completed'}


def test_navigation_can_choose_an_observed_menu_without_receiving_the_page(desk, monkeypatch):
    tid = str(uuid4())
    assert desk.post('optionc', 'source', {'assignmentId': desk.aid}, tid).is_success
    kind = 'link_0123456789abcdef'
    links = [{'kind': kind, 'label': 'academic workspace'}]
    payload = {'controls': ['classes', kind], 'links': links, 'objective': 'find_section'}
    answer = SimpleNamespace(type='tool_use', name='choose', input={'kind': kind})
    create = Mock(return_value=SimpleNamespace(content=[answer]))
    monkeypatch.setattr(tasks, 'get_client', lambda **kw: SimpleNamespace(messages=SimpleNamespace(create=create)))
    monkeypatch.setattr(tasks, 'llm_api_key', lambda *_: True)
    monkeypatch.setattr(tasks.lulia_ask, '_take_call', lambda *_: True)
    for invalid in ([], links * 2, [{'kind': kind, 'label': 'learner name'}],
                    [{'kind': kind, 'label': 'https://school.example'}]):
        assert desk.post('optionc', 'navigate', {**payload, 'links': invalid}, tid).status_code == 422
    create.assert_not_called()
    assert desk.post('optionc', 'navigate', payload, tid).json() == {'kind': kind}
    model_input = json.loads(create.call_args.kwargs['messages'][0]['content'])
    assert model_input == {'objective': 'find_section', 'controls': [{'kind': 'classes', 'label': 'classes'}, *links]}
    answer.input = {'kind': 'link_ffffffffffffffff'}
    assert desk.post('optionc', 'navigate', payload, tid).status_code == 503


def test_personal_optionc_pilot_requires_enrollment_and_active_identity(desk, monkeypatch):
    teacher = desk.b.teacher
    normalized = teacher + "@test.example"
    digest = hashlib.sha256(normalized.encode()).hexdigest()
    monkeypatch.setenv("LULIA_OPTIONC_PILOT_ACCOUNT_SHA256", digest)
    task = str(uuid4())

    def lookup():
        response = desk.post("optionc", "source", {"assignmentId": desk.aid}, task)
        assert response.is_success, response.text
        return response.json()

    # Even when a development host offers the extension to everyone, live
    # OptionC entry requires membership in the browser pilot.
    assert lookup()["writesEnabled"] is False
    with transaction() as cur:
        cur.execute("UPDATE teachers SET email=%s WHERE teacher_id=%s", (" " + normalized.upper() + " ", teacher))
        cur.execute("INSERT INTO teacher_feature_overrides VALUES (%s,'browser_assistant',true)", (teacher,))
    monkeypatch.setenv("LULIA_BROWSER_ASSISTANT_ENABLED", "pilot")
    result = lookup()
    assert result["writesEnabled"] is True
    approval = {"assignmentId": desk.aid, "revision": result["source"]["revision"], "destinationKey": "a" * 64}
    assert desk.post("optionc", "authorize", approval, task).is_success
    monkeypatch.setenv("LULIA_OPTIONC_PILOT_ACCOUNT_SHA256", "0" * 64)
    assert lookup()["writesEnabled"] is False
    assert desk.post("optionc", "authorize", approval, task).status_code == 403
    with transaction() as cur:
        cur.execute("INSERT INTO teacher_feature_overrides VALUES (%s,'optionc_grade_entry',true)", (teacher,))
    assert lookup()["writesEnabled"] is True
    monkeypatch.setenv("LULIA_OPTIONC_PILOT_ACCOUNT_SHA256", digest)
    with transaction() as cur:
        cur.execute("UPDATE teacher_feature_overrides SET enabled=false WHERE teacher_id=%s AND flag_key='optionc_grade_entry'", (teacher,))
    assert lookup()["writesEnabled"] is False
    assert desk.post("optionc", "authorize", approval, task).status_code == 403
    with transaction() as cur:
        cur.execute("UPDATE teacher_feature_overrides SET enabled=true WHERE teacher_id=%s AND flag_key='optionc_grade_entry'", (teacher,))
        cur.execute("UPDATE teachers SET account_status='suspended' WHERE teacher_id=%s", (teacher,))
        assert tasks.optionc_entry_enabled(cur, teacher) is False


def test_stopping_before_entry_does_not_record_a_grade_write(desk):
    tid=str(uuid4())
    source=desk.post('optionc','source',{},tid).json()['source']
    confirmation=dict(assignmentId=desk.aid,revision=source['revision'],studentIds=[desk.zero])
    assert desk.post('classdojo','confirm',confirmation,tid).status_code==409
    assert desk.post('optionc','stop',{},tid).json()=={'outcome':'stopped'}
    assert desk.post('optionc','navigate',{'controls':['gradebook']},tid).status_code==409


def test_find_other_section_without_moving_grades_or_task_charges(desk):
    current = str(uuid4())
    with transaction() as cur:
        cur.execute("""INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year)
                       VALUES (%s,%s,'Other section','Science','6','2026-27')""",(current, desk.b.teacher))
    task = str(uuid4())
    path = '/lulia/browser-tasks/' + current + '/teacher-sites/optionc/source'
    args = {'command':'put my fifth-grade decimals assignment grades in'}
    answer = desk.b.client.post(path,json=args,headers={**desk.b.headers,'X-Lulia-Browser-Task':task})
    assert answer.is_success, answer.text
    assert answer.json()['classChoices'] == [{'id':desk.b.classroom,'label':'Math'}]
    assert answer.json()['source'] is None
    assert desk.post('optionc','source',args,task).json()['source']['assignmentId'] == desk.aid
    with transaction() as cur:
        cur.execute('SELECT class_id::text FROM browser_pilot_tasks WHERE task_id=%s',(task,))
        assert [r['class_id'] for r in cur.fetchall()] == [desk.b.classroom]


def test_similar_assignment_and_non_numeric_quarter_require_choice():
    options = [{'id':'a','title':'Adding decimals'},{'id':'b','title':'Dividing decimals'}]
    assert tasks.choose_assignment(options,'put my sixth grade decimal assignment grades in') is None
    assert tasks.choose_assignment(options,'put sixth grade multiplying decimals grades in') is None
    assert tasks.choose_assignment(options,'put sixth grade dividing decimals grades in') == 'b'
