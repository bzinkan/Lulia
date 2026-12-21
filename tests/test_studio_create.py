"""A Studio assignment can assess an earlier skill while staying in its period."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.main import app
from src.lms_agents.routers import assignments
from src.lms_agents.tools import assignment_refiner, auth, course_standards, create_orchestrator as orch
from src.lms_agents.tools import sheet_looks, topic_standards
from tests.test_account_state import _sql


@pytest.fixture
def studio(monkeypatch):
    owner, course, section, other_period = (str(uuid4()) for _ in range(4))
    code = "7.RP." + uuid4().hex[:12]
    framework_rows = []
    _sql("INSERT INTO teachers(teacher_id,email,name,state_code,workspace_environment) "
         "VALUES (%s,%s,'Studio teacher','OH','high_school')", (owner, f"{owner}@example.test"))
    try:
        _sql("INSERT INTO teacher_courses(course_id,teacher_id,name,subject) VALUES (%s,%s,'Algebra 1','Math')",
             (course, owner))
        for cid, period in ((section, "Period 2"), (other_period, "Period 4")):
            _sql("INSERT INTO classes(class_id,teacher_id,course_id,name,grade_level,subject,period,school_year) "
                 "VALUES (%s,%s,%s,%s,'9','Algebra class',%s,'2026-2027')", (cid, owner, course, period, period))
        for tier, state, subject, grade in (("state", "OH", "Math", "7"), ("custom", None, "Math", "7"),
                                            ("state", "MA", "Math", "7"), ("state", "OH", "Science", "7"),
                                            ("state", "OH", "Math", "K-2")):
            fid, sid = str(uuid4()), str(uuid4())
            _sql("INSERT INTO standards_frameworks(framework_id,name,tier,state_code,priority,uploaded_by) "
                 "VALUES (%s,%s,%s,%s,%s,%s)", (fid, f"{state or 'Custom'} {subject} Framework", tier, state,
                                                 1 if tier == "custom" else 2, owner if tier == "custom" else None))
            framework_rows.append((fid, sid))
            desc = "Represent proportional relationships with equations." if len(framework_rows) == 1 else "Another skill."
            _sql("INSERT INTO standards(standard_id,framework_id,code,description,grade_level,subject) "
                 "VALUES (%s,%s,%s,%s,%s,%s)", (sid, fid, code, desc, grade, subject))
        monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: owner)
        yield TestClient(app), owner, section, other_period, code, framework_rows
    finally:
        _sql("DELETE FROM create_threads WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM assignments WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM classes WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM teacher_courses WHERE teacher_id=%s", (owner,))
        for fid, _ in framework_rows:
            _sql("DELETE FROM standards WHERE framework_id=%s", (fid,))
            _sql("DELETE FROM standards_frameworks WHERE framework_id=%s", (fid,))
        _sql("DELETE FROM teachers WHERE teacher_id=%s", (owner,))


def test_grade_picker_uses_national_only_for_an_absent_list_and_keeps_saved_selection(studio, monkeypatch):
    client, owner, section, _, code, rows = studio
    fid, sid = rows[0]
    _sql("UPDATE teachers SET state_code='MN' WHERE teacher_id=%s", (owner,))
    _sql("UPDATE standards_frameworks SET tier='national', state_code=NULL WHERE framework_id=%s", (fid,))
    _sql("UPDATE standards SET grade_level='8' WHERE standard_id=%s", (sid,))
    params = dict(state_code="MN", subject="Math", grade="8", tier="state", curriculum_view="true")
    body = dict(class_id=section, action="from_catalog", catalog_grade="8", template_id="worksheet",
                catalog_standard_id=sid)
    sent = []

    async def capture(assignment_id, work_order):
        sent.append(work_order)

    monkeypatch.setattr(assignments, "dispatch_generation", capture)
    monkeypatch.setattr(orch, "shelf_cards", lambda *args: [])
    picker = client.get("/api/v1/standards", params={**params, "search": code}).json()
    assert picker["coverage"]["status"] == "national_fallback"
    assert [(r["standard_id"], r["tier"]) for r in picker["standards"]] == [(sid, "national")]
    assert client.post("/api/v1/create/turns", json=body).status_code == 200
    saved, = sent
    ref, = saved["catalog_standards"]
    assert (ref["standard_id"], ref["framework_id"], ref["tier"]) == (sid, fid, "national")

    # A disputed state code is held from new work. Even an entirely held
    # state list is present, so never substitute the national list for it.
    state_fid, held = rows[2]
    _sql("UPDATE standards_frameworks SET state_code='MN' WHERE framework_id=%s", (state_fid,))
    _sql("UPDATE standards SET grade_level='8', code='8.2.4.7' WHERE standard_id=%s", (held,))
    blocked = client.get("/api/v1/standards", params=params).json()
    assert blocked["coverage"]["code_checks"]["8.2.4.7"] == "review"
    assert blocked["coverage"]["status"] == "unverified" and blocked["total"] == 0
    for unavailable in (held, sid):
        assert client.post("/api/v1/create/turns", json={**body, "catalog_standard_id": unavailable}).status_code == 400
    assert crew.run_curriculum_agent(None, saved)["standards"][0]["standard_id"] == sid

    # Safe unchecked entries remain selectable. No national substitution on a search miss.
    _sql("UPDATE standards SET code='8.2.4.6' WHERE standard_id=%s", (held,))
    assert client.get("/api/v1/standards", params={**params, "search": code}).json()["total"] == 0
    safe = client.get("/api/v1/standards", params=params).json()
    assert safe["coverage"]["status"] == "unverified"
    assert [s["standard_id"] for s in safe["standards"]] == [held]
    assert client.post("/api/v1/create/turns", json={**body, "catalog_standard_id": held}).status_code == 200
    assert len(sent) == 2


def test_grade_7_catalog_pick_keeps_period_2_audience_key_and_exact_alignment(studio, monkeypatch):
    client, owner, section, other_period, code, rows = studio
    fid, sid = rows[0]
    sent = []

    async def capture(assignment_id, work_order):
        sent.append(work_order)

    monkeypatch.setattr(assignments, "dispatch_generation", capture)
    monkeypatch.setattr(orch, "shelf_cards", lambda *args: [])
    response = client.get("/api/v1/standards", params={"state_code": "OH", "subject": "Mathematics",
                                                       "grade": "7", "tier": "state", "search": code})
    assert response.status_code == 200, response.text
    assert [s["standard_id"] for s in response.json()["standards"]] == [sid]
    band = client.get("/api/v1/standards", params={"state_code": "OH", "subject": "Math", "grade": "1",
                                                   "tier": "state", "search": code})
    assert [s["standard_id"] for s in band.json()["standards"]] == [rows[-1][1]]

    body = {"class_id": section, "action": "from_catalog", "catalog_grade": "7", "template_id": "worksheet",
            "student_support": "questions_only"}
    for _, wrong in rows[1:]:
        denied = client.post("/api/v1/create/turns", json={**body, "catalog_standard_id": wrong})
        assert denied.status_code == 400, denied.text
    assert not sent
    response = client.post("/api/v1/create/turns", json={**body, "catalog_standard_id": sid})
    assert response.status_code == 200, response.text
    aid = response.json()["message"]["artifact_id"]
    work = sent[0]
    assert work["student_support"] == "questions_only"
    assert (work["class_id"], work["course_name"], work["period"], work["grade_level"]) == (section, "Algebra 1", "Period 2", "9")
    assert _sql("SELECT class_id::text, work_order FROM assignments WHERE assignment_id=%s", (aid,)) == (section, work)
    assert _sql("SELECT COUNT(*) FROM assignments WHERE class_id=%s", (other_period,))[0] == 0
    assert work["subject"] == "Math"  # a linked class may still have an imported subject label
    assert work["standards_origin"] == "catalog" and work["standards_ids"] == [code]

    aligned = crew.run_curriculum_agent(None, work)
    assert aligned["standards_source"] == "selected"
    ref, = aligned["standards"]
    assert (ref["standard_id"], ref["framework_id"], ref["grade_level"]) == (sid, fid, "7")
    assert ref["description"] == work["catalog_standards"][0]["description"]
    assert "proportional relationships" in ref["description"]
    swapped = {**work, "catalog_standards": [{**work["catalog_standards"][0], "framework_id": rows[1][0]}]}
    with pytest.raises(ValueError, match="no longer available"):
        crew.run_curriculum_agent(None, swapped)

    content = {"title": "Ticket sales", "questions": [{"question_number": 1, "standard_code": code,
               "question_text": "Three concert tickets cost $24. How much do five tickets cost?", "answer": "$40"}]}
    for key in (False, True):
        view = crew.render_python_view("worksheet", content, {}, "retro_earth", key, work)
        assert "Grade 9" in view and "Algebra 1" in view and "Ticket sales" in view
        if key:
            assert f"Grade 7 standard {code}" in view and "$40" in view
    source = {"assignment_id": aid, "teacher_id": owner, "class_id": section, "work_order": work,
              "class_grade": "9", "class_subject": "Math", "standards_ids": [code]}
    for edited in (assignment_refiner._work_order_from_row(source),
                   assignments.build_revision_work_order(source, "make_shorter")):
        assert edited["catalog_standards"] == work["catalog_standards"]
        assert edited["standards_origin"] == "catalog" and edited["class_id"] == section
        assert "grade 9 section" in crew.create_catalog.teaching_direction(edited)
    assert sheet_looks.meta_from(work)["grade"] == "9"

    _sql("UPDATE teachers SET workspace_environment='k8' WHERE teacher_id=%s", (owner,))
    denied = client.post("/api/v1/create/turns", json={**body, "catalog_standard_id": sid})
    assert denied.status_code == 400


def test_new_topic_only_ranks_the_course_catalog(monkeypatch):
    row = {"standard_id": str(uuid4()), "framework_id": str(uuid4()), "code": "A.REI.3",
           "description": "Solve linear equations.", "grade_level": "9-12", "tier": "state", "state_code": "OH",
           "subject": "Math", "framework_name": "Ohio Math"}
    rows = [row]
    monkeypatch.setattr(course_standards, "course_catalog", lambda *_: {"standards": rows})
    monkeypatch.setattr(topic_standards, "_pick", lambda *args, **kw: [])
    monkeypatch.setattr(topic_standards, "catalog", lambda **kw: pytest.fail("broader catalog used for a Studio course"))
    ctx = {"grade": "9", "subject": "Mathematics", "state_code": "OH", "studio_course": True, "class_id": "period"}
    found = orch.match_codes(None, "solve linear equations", ctx, "teacher")
    assert len(found) == 1 and found[0]["standard_id"] == row["standard_id"]
    assert "catalog_selected" not in found[0]
    assert orch.match_codes(None, "matrix multiplication", ctx, "teacher") == []
    rows.clear()
    assert orch.match_codes(None, "solve linear equations", ctx, "teacher") == []


def test_history_and_direct_turns_follow_the_linked_periods(studio):
    client, owner, period2, period4, _, _ = studio
    saved, old_class, unfiled = (str(uuid4()) for _ in range(3))
    _sql("INSERT INTO classes (class_id, teacher_id, name, grade_level, subject, school_year) "
         "VALUES (%s, %s, 'Earlier class', '5', 'Math', '2026-2027')", (old_class, owner))
    _sql("INSERT INTO create_threads(thread_id,teacher_id,class_id,title) VALUES (%s,%s,%s,'Earlier class thread')",
         (saved, owner, old_class))
    _sql("INSERT INTO create_threads(thread_id,teacher_id,title) VALUES (%s,%s,'Unfiled thread')", (unfiled, owner))
    visible = {}
    for period in (period2, period4):
        thread = str(uuid4())
        _sql("INSERT INTO create_threads(thread_id,teacher_id,class_id,title) VALUES (%s,%s,%s,'Studio thread')",
             (thread, owner, period))
        visible[period] = thread
    library = "/api/v1/library/work"
    assert client.get(library, params={"class_id": old_class}).status_code == 404
    assert client.get(library, params={"class_id": period2}).status_code == 200
    assert client.get(library).json() == {"items": []}
    path = "/api/v1/create/threads"
    assert {t["thread_id"] for t in client.get(path).json()["threads"]} == set(visible.values())
    assert [t["thread_id"] for t in client.get(path, params={"class_id": period2}).json()["threads"]] == [visible[period2]]
    for cid in ("none", old_class):
        assert client.get(path, params={"class_id": cid}).json()["threads"] == []
    for hidden in (unfiled, saved):
        assert client.get(f"{path}/{hidden}").status_code == 404
        assert client.delete(f"{path}/{hidden}").status_code == 404
        assert client.post("/api/v1/create/turns", json={"thread_id": hidden, "class_id": period2,
                           "action": "refine", "message": "Change the title"}).status_code == 404
        assert client.post(f"{path}/{hidden}/send", json={"assignment_id": str(uuid4()),
                           "class_id": period2}).status_code == 404
    assert client.get(f"{path}/{visible[period2]}").json()["class_id"] == period2
    assert client.post("/api/v1/create/turns", json={"thread_id": visible[period2], "class_id": period4}).status_code == 400
    assert client.post("/api/v1/create/turns", json={"class_id": old_class, "message": "Make a sheet"}).status_code == 404
    assert client.post("/api/v1/create/turns", json={"message": "Make a sheet"}).status_code == 400
    _sql("UPDATE classes SET archived_at=NOW() WHERE class_id=%s", (period4,))
    assert client.get(f"{path}/{visible[period4]}").status_code == 404

    _sql("UPDATE teachers SET workspace_environment='k8' WHERE teacher_id=%s", (owner,))
    assert client.get(f"{path}/{saved}").json()["class_id"] == old_class
    assert [t["thread_id"] for t in client.get(path, params={"class_id": "none"}).json()["threads"]] == [unfiled]
