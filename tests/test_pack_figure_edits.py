"""A shared figure is one revision across the private kit, its class papers and their keys."""
import base64
from copy import deepcopy
import io
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZipFile

from docx import Document
import pytest
from psycopg2.extras import Json

from src.lms_agents.crews.planning_crew import _build_plan_work_orders
from src.lms_agents.tools import lesson_archive, lesson_downloads, pack_figure_edits as edits
from src.lms_agents.tools import db, week_diagrams, week_exports, week_figures
from tests.test_billing_isolation import accounts
from tests.test_database_isolation import isolated
from tests.test_lesson_downloads import _insert
from tests.test_package_request import outline
from tests.test_week_diagrams import _choice


@pytest.fixture
def unit(isolated, accounts):
    (owner, _, client), (_, _, other) = isolated
    plan = str(uuid4())
    admin = accounts[2]
    data = outline(2)
    data.update(subject="Science", grade_level="5",
                collection_versions={"mon": {"worksheet": ["ell_beginner"]}})
    data["figures"] = week_diagrams.checked(data, [
        _choice("plant_cell", "colour"), _choice("flowering_plant", "ink", ("mon", "tue"))])
    jobs = _build_plan_work_orders(plan, data, owner, owner, "Science", "5")
    entries, ids = [], {}

    def query(sql, *args):
        with admin, admin.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall() if cur.description else []

    def issue(cur, job, parent=None):
        order = job["work_order"]
        aid = _insert(cur, order, job["template"], parent)
        if order.get("figures"):
            cur.execute("SELECT content_json FROM assignments WHERE assignment_id=%s", (aid,))
            content = week_figures.attach(cur.fetchone()[0], order)
            for q in content["questions"]:
                q["question_text"] = "Look at Figure " + order["figures"][0]["letter"] + ". What do you notice?"
            cur.execute("UPDATE assignments SET content_json=%s,questions=%s WHERE assignment_id=%s",
                        (Json(content), Json(content["questions"]), aid))
        return aid

    with admin, admin.cursor() as cur:
        cur.execute("UPDATE classes SET subject='Science' WHERE class_id=%s", (owner,))
        cur.execute("""INSERT INTO lesson_plans(plan_id,teacher_id,class_id,week_start_date,duration_type,
                       status,approved_at,plan_data) VALUES (%s,%s,%s,'2027-01-11','week','complete',now(),%s)""",
                    (plan, owner, owner, Json(data)))
        for job in jobs:
            day, kind = job["day"], job["template"]
            aid = ids[day, kind] = issue(cur, job)
            entries.append(dict(day=day, assignment_id=aid, status="complete", template=kind))
            if day == "mon" and kind == "worksheet":
                ids["support"] = issue(cur, job, aid)
        data["generation_progress"] = dict(total=len(entries), completed=len(entries),
                                           assignments=entries, materials=deepcopy(entries))
        cur.execute("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", (Json(data), plan))
    base = f"/api/v1/next-week/{plan}"
    try:
        yield SimpleNamespace(teacher=owner, client=client, other=other, path=base+"/pack/diagrams", base=base,
                              plan=plan, ids=ids, query=query, data=data)
    finally:
        query("DELETE FROM assignments WHERE plan_id=%s", plan)
        query("DELETE FROM lesson_plans WHERE plan_id=%s", plan)


def _menu(unit):
    res = unit.client.get(unit.path, params={"class_id": unit.teacher})
    assert res.status_code == 200, res.text[:180]
    assert res.headers["cache-control"] == "private, no-store"
    assert "PRIVATE" not in res.text and "ell_beginner" not in res.text
    return res.json()["items"]


def _request(unit):
    a = _menu(unit)[0]
    return {"class_id": unit.teacher, "letter": "A", "display": "ink", "review": a["review"]}


def _data(unit):
    return unit.query("SELECT plan_data FROM lesson_plans WHERE plan_id=%s", unit.plan)[0][0]


def _ids(data):
    return {(entry["day"], entry["template"]): entry["assignment_id"]
            for entry in data["generation_progress"]["materials"]}


def test_linked_figure_change_and_restore_with_previous_lesson_review(unit):
    client = unit.client
    first, second = _menu(unit)
    assert first["display"] == "colour" and first["colour"] != first["ink"]
    assert second["display"] == "ink"
    assert {"day": "tue", "material": "warm-up", "support": False} in first["affected"]
    assert sum(m["support"] for m in first["affected"]) == 1
    req = _request(unit)
    res = client.post(unit.path, json=req)
    assert res.status_code == 200, res.text[:220]
    assert res.headers["cache-control"] == "private, no-store"
    assert res.json()["applied"] and "pack_changes" not in res.json()["pack"]["plan_data"]
    data = _data(unit)
    assert data["figures"]["items"][0]["display"] == "ink"
    assert data["figures"]["items"][1] == unit.data["figures"]["items"][1]
    ids = _ids(data)
    assert ids["mon", "slide_deck"] == unit.ids["mon", "slide_deck"]
    assert ids["tue", "worksheet"] == unit.ids["tue", "worksheet"]
    assert ids["tue", "warm_up"] != unit.ids["tue", "warm_up"]
    ids["support"] = unit.query("SELECT assignment_id::text FROM assignments WHERE source_assignment_id=%s",
                                ids["mon", "worksheet"])[0][0]
    for slot, aid in ids.items():
        old = unit.ids[slot]
        if old == aid:
            continue
        views, content, order, same = unit.query(
            """SELECT n.file_paths,n.content_json,n.work_order,
                      n.answer_key=o.answer_key AND n.qa_report=o.qa_report AND n.questions=o.questions
                      AND n.key_corrections IS NOT DISTINCT FROM o.key_corrections
                      AND (n.content_json - 'figures') = (o.content_json - 'figures')
               FROM assignments n,assignments o WHERE n.assignment_id=%s AND o.assignment_id=%s""",
            aid, old)[0]
        assert same and content["figures"][0]["display"] == order["figures"][0]["display"] == "ink"
        assert "Figure A" in views["answer_key_html"]
        if slot != ("mon", "teacher_guide"):
            assert "Figure A" in views["student_html"] and "PRIVATEKEY" not in views["student_html"]
    assert client.post(unit.path, json=req).status_code == 409
    assert client.get(unit.base+"/downloads", params={"class_id":unit.teacher}).json()["ready"]
    assert client.post(unit.base+"/pack/undo").status_code == 200
    assert _data(unit)["figures"] == unit.data["figures"]
    assert _ids(_data(unit)) == _ids(unit.data)


def test_isolation_review_binding_and_stale_key(unit):
    req = _request(unit)
    assert unit.other.get(unit.path, params={"class_id":unit.teacher}).status_code == 404
    assert unit.other.post(unit.path, json=req).status_code == 404
    assert unit.client.post(unit.path, json={**req,"class_id":str(uuid4())}).status_code == 404
    assert unit.client.post(unit.path, json={**req,"letter":"B","display":"colour"}).status_code == 409
    assert unit.client.post(unit.path, json={**req,"diagram":"plant_cell"}).status_code == 422
    assert unit.client.post(unit.path, json={**req,"display":"colour"}).status_code == 409
    unit.query("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s",
               Json({"1":"A correction"}), unit.ids["support"])
    assert unit.client.post(unit.path, json=req).status_code == 409
    assert _data(unit) == unit.data


@pytest.mark.parametrize("action", ["approved", "used", "changed", "missing", "failed_check", "masked"])
def test_unused_and_complete_linked_copies_only(unit, action):
    req = _request(unit)
    if action == "approved":
        unit.query("UPDATE lesson_plans SET approved_at=NULL WHERE plan_id=%s", unit.plan)
    if action == "used":
        unit.query("UPDATE assignments SET use_count=1 WHERE assignment_id=%s", unit.ids["support"])
    if action == "changed":
        unit.query("""UPDATE assignments SET content_json=jsonb_set(content_json,'{figures,0,display}','"ink"')
                      WHERE assignment_id=%s""", unit.ids["support"])
    if action == "missing":
        unit.query("UPDATE assignments SET content_json=content_json - 'figures' WHERE assignment_id=%s",
                   unit.ids["mon", "teacher_guide"])
    if action == "failed_check":
        unit.query("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s",
                   Json({"approved":False}), unit.ids["mon", "student_slides"])
    if action == "masked":
        unit.query("""UPDATE assignments SET content_json=jsonb_set(content_json,'{questions,0,visual}',%s)
                      WHERE assignment_id=%s""", Json({"type": "data_table"}), unit.ids["mon", "student_slides"])
    assert unit.client.get(unit.path, params={"class_id":unit.teacher}).status_code == 409
    assert unit.client.post(unit.path, json=req).status_code == 409
    assert _data(unit) == unit.data


def test_failure_in_last_copy_rolls_back_group(unit, monkeypatch):
    request = _request(unit)
    before = unit.query("SELECT assignment_id FROM assignments WHERE plan_id=%s ORDER BY 1", unit.plan)
    render = edits._render
    def fail_linked(material, *args):
        if material.profile:
            raise edits.LayoutError("Failed to draw the linked copy.")
        return render(material, *args)
    monkeypatch.setattr(edits, "_render", fail_linked)
    res = unit.client.post(unit.path, json=request)
    assert res.status_code == 409 and "linked copy" in res.text
    assert _data(unit) == unit.data
    assert unit.query("SELECT assignment_id FROM assignments WHERE plan_id=%s ORDER BY 1", unit.plan) == before


def test_preserves_colour_evidence(unit):
    unit.query("""UPDATE assignments SET content_json=jsonb_set(content_json,'{instructions}',%s)
                  WHERE assignment_id=%s""", Json("Look at the green part in Figure A."), unit.ids["support"])
    assert not _menu(unit)


def _check_exports(unit):
    with db.teacher_scope(unit.teacher):
        kit = lesson_downloads.load(unit.plan, unit.teacher, unit.teacher)
    figures = kit.plan["plan_data"]["figures"]["items"]
    raw = {base64.b64decode(week_diagrams.uri(f).split(",", 1)[1]) for f in figures}
    response = unit.client.get(unit.base + "/week.docx")
    assert response.status_code == 200
    for doc in (response.content, lesson_archive._teacher_plan(kit)):
        with ZipFile(io.BytesIO(doc)) as package:
            assert {package.read(n) for n in package.namelist() if n.startswith("word/media/")} == raw
            xml = package.read("word/document.xml").decode()
            assert "Monday, Tuesday" in xml and "PRIVATEKEY" not in xml and "library:" not in xml
        shapes = Document(io.BytesIO(doc)).inline_shapes
        assert len(shapes) == 2
        for shape, letter in zip(shapes, "AB"):
            assert shape.height.inches <= 2.71 and shape.width.inches <= 5.81
            assert shape._inline.docPr.get("descr").startswith(f"Figure {letter}")
    item = next(f for f in lesson_archive.files(kit, False)
                if f.material.day == "mon" and f.material.template == "student_slides")
    content = item.material.row["content_json"]
    image = base64.b64decode(week_figures.question_art(content, "Look at Figure A."))
    with ZipFile(io.BytesIO(lesson_archive._slides(item))) as slides:
        assert image in [slides.read(n) for n in slides.namelist() if n.startswith("ppt/media/")]
        assert not any(b"PRIVATEKEY" in slides.read(n) for n in slides.namelist() if n.endswith(".xml"))
    return image, week_exports.fingerprint(week_exports.week_view(kit.plan, {}))


def test_repeated_change_reaches_word_and_response_slides_and_undo(unit):
    original = _check_exports(unit)
    assert unit.client.post(unit.path, json=_request(unit)).status_code == 200
    middle = _data(unit)
    revised = _check_exports(unit)
    assert revised[0] != original[0] and revised[1] != original[1]
    assert unit.client.post(unit.path, json={**_request(unit), "display": "colour"}).status_code == 200
    assert _check_exports(unit) == original
    for previous in (middle, unit.data):
        assert unit.client.post(unit.base + "/pack/undo").status_code == 200
        assert _data(unit)["figures"] == previous["figures"]
        assert _ids(_data(unit)) == _ids(previous)


@pytest.mark.parametrize("changed", ["used", "diagram"])
def test_refuse_undo_after_use_or_diagram_mismatch(unit, changed):
    assert unit.client.post(unit.path, json=_request(unit)).status_code == 200
    if changed == "used":
        unit.query("UPDATE assignments SET use_count=1 WHERE assignment_id=%s", unit.ids["support"])
    else:
        unit.query("""UPDATE lesson_plans SET plan_data=jsonb_set(plan_data,'{figures,items,0,key}','"stale"')
                      WHERE plan_id=%s""", unit.plan)
        assert unit.client.get(unit.base + "/week.docx").status_code == 409
    before = _data(unit)
    assert unit.client.post(unit.base + "/pack/undo").status_code == 409
    assert _data(unit) == before
