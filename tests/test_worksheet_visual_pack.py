"""A pack visual update changes only the current approved worksheet and remains undoable."""
import io
from copy import deepcopy
from uuid import uuid4
from zipfile import ZipFile

import fitz
import pytest
from psycopg2.extras import Json

from tests.test_billing_isolation import accounts  # noqa: F401
from tests.test_database_isolation import isolated  # noqa: F401
from tests.test_lesson_downloads import built  # noqa: F401


def _worksheet(built, *, linked=False):
    aid, plan = built.ids["worksheet"], built.plan
    if not linked:
        built.update("DELETE FROM assignments WHERE assignment_id=%s", built.ids["support"])
        data = deepcopy(built.data)
        data.pop("collection_versions", None)
        built.update("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(data), plan)
        built.update("""UPDATE assignments SET work_order=work_order - 'week_versions' - 'accommodation_versions'
                        WHERE assignment_id=%s""", aid)
    q = {"question_number": 1, "question_text": "What time is it?", "points": 1, "answer": "3:00",
         "visual": {"type": "clock", "time": "3:00"}}
    built.update("""UPDATE assignments SET questions=%s, content_json=%s, title='Clock practice', version=1,
                  answer_key=%s, key_corrections=%s, design_theme='retro_earth' WHERE assignment_id=%s""",
                 Json([q]), Json({"title": "Clock practice", "questions": [q]}),
                 Json({"answer_key": [{"question_number": 1, "correct_answer": "3:00", "points": 1}]}),
                 Json({"1": "three o'clock"}), aid)
    return "/api/v1/assignments/" + aid, {"number": 1, "class_id": built.owner, "plan_id": plan,
                                         "action": "add_minute_labels"}


def _read(accounts, query, *args):
    with accounts[2] as conn, conn.cursor() as cur:
        cur.execute(query, args)
        return cur.fetchall()


def test_pack_visual_revises_only_one_slot_and_export_then_undo(built, isolated, accounts):
    client = isolated[0][2]
    url, action = _worksheet(built)
    source = client.get(url).json()
    assert source["editor"]["visual_scope"] == "pack", source.get("editor")
    assert source["editor"]["visual_items"][0]["actions"][0]["id"] == "add_minute_labels"
    old = built.get().json()["revision"]
    before = _read(accounts, "SELECT assignment_id, xmin::text FROM assignments WHERE plan_id=%s ORDER BY 1", built.plan)
    visual = url + "/visuals"
    assert built.other.post(visual, json=action).status_code == 404
    for wrong in ({"class_id": built.group}, {"plan_id": None}, {"plan_id": str(uuid4())}):
        assert client.post(visual, json={**action, **wrong}).status_code == 404
    preview = client.post(visual, json=action)
    assert preview.status_code == 200, preview.text
    assert ">55</text>" in preview.json()["student_html"]
    assert "three o'clock" not in preview.json()["student_html"]
    save = {**action, "review": preview.json()["review"]}
    changed = client.post(visual, json=save)
    assert changed.status_code == 200, changed.text
    new_id = changed.json()["assignment_id"]
    assert client.post(visual, json=save).status_code == 409
    new = client.get("/api/v1/assignments/" + new_id).json()
    assert new["student_html"] == preview.json()["student_html"]
    assert new["version"] == 2 and new["source_assignment_id"] == built.ids["worksheet"]
    assert new["plan_id"] == built.plan and new["answer_key"] == source["answer_key"]
    assert "three o'clock" in new["answer_key_html"]
    assert new["editor"]["visual_items"][0]["actions"][0]["id"] == "remove_minute_labels"
    assert not client.get(url).json()["editor"].get("visual_items")
    assert before == _read(accounts, """SELECT assignment_id, xmin::text FROM assignments WHERE plan_id=%s
                                        AND assignment_id<>%s ORDER BY 1""", built.plan, new_id)
    data = _read(accounts, "SELECT plan_data FROM lesson_plans WHERE plan_id=%s", built.plan)[0][0]
    assert data["daily_plans"] == built.data["daily_plans"]
    for key in ("materials", "assignments"):
        ids = [m["assignment_id"] for m in data["generation_progress"][key]]
        assert new_id in ids and built.ids["worksheet"] not in ids
        assert len(ids) == len(before)
    current = built.get().json()
    assert current["ready"] and current["revision"] != old
    assert built.get("/class.zip", revision=old).status_code == 409
    response = built.get("/class.zip", revision=current["revision"])
    assert response.status_code == 200, response.content[:220]
    with ZipFile(io.BytesIO(response.content)) as archive:
        target = next(name for name in archive.namelist() if "worksheet" in name.lower())
        with fitz.open(stream=archive.read(target), filetype="pdf") as pdf:
            text = " ".join(page.get_text() for page in pdf)
            assert "55" in text and "Clock practice" in text and "three o'clock" not in text
    undo = client.post(f"/api/v1/next-week/{built.plan}/pack/undo")
    assert undo.status_code == 200, undo.text
    restored = _read(accounts, "SELECT plan_data FROM lesson_plans WHERE plan_id=%s", built.plan)[0][0]
    assert restored["generation_progress"]["materials"] == built.data["generation_progress"]["materials"]
    assert built.get().json()["ready"]
    assert client.get(url).json()["editor"]["visual_scope"] == "pack"


def test_reject_support_issued_graded_and_reused(built, isolated, accounts):
    client = isolated[0][2]
    url, action = _worksheet(built, linked=True)
    assert not client.get(url).json()["editor"].get("visual_items")
    assert client.post(url + "/visuals", json=action).status_code == 409
    url, action = _worksheet(built)
    query = "SELECT count(*) FROM assignments WHERE plan_id=%s"
    total = _read(accounts, query, built.plan)
    preview = client.post(url + "/visuals", json=action).json()
    save = {**action, "review": preview["review"]}
    sibling = next(a for kind, a in built.ids.items() if kind not in ("worksheet", "support"))
    built.update("UPDATE assignments SET title='Another material changed' WHERE assignment_id=%s", sibling)
    assert client.post(url + "/visuals", json=save).status_code == 409
    fresh = client.post(url + "/visuals", json=action).json()
    built.update("INSERT INTO assignment_events(assignment_id, teacher_id, kind) VALUES (%s,%s,'send')", sibling, built.owner)
    try:
        assert client.post(url + "/visuals", json={**action, "review": fresh["review"]}).status_code == 409
        assert not client.get(url).json()["editor"].get("visual_items")
    finally:
        built.update("DELETE FROM assignment_events WHERE assignment_id=%s", sibling)
    built.update("INSERT INTO assignment_reuses (assignment_id,class_id) VALUES (%s,%s)", sibling, built.group)
    try:
        assert client.post(url + "/visuals", json=action).status_code == 409
    finally:
        built.update("DELETE FROM assignment_reuses WHERE assignment_id=%s", sibling)
    built.update("""INSERT INTO gradebook_columns(teacher_id,class_id,assignment_id) VALUES (%s,%s,%s)""",
                 built.owner, built.owner, built.ids["worksheet"])
    try:
        assert client.post(url + "/visuals", json=action).status_code == 409
        assert not client.get(url).json()["editor"].get("visual_items")
    finally:
        built.update("DELETE FROM gradebook_columns WHERE assignment_id=%s", built.ids["worksheet"])
    built.update("UPDATE lesson_plans SET approved_at=NULL WHERE plan_id=%s", built.plan)
    assert client.post(url + "/visuals", json=action).status_code == 409
    assert _read(accounts, query, built.plan) == total


def test_post_insert_pack_failure_is_atomic(built, isolated, accounts, monkeypatch):
    from src.lms_agents.tools import worksheet_visual_pack as pack
    client = isolated[0][2]
    url, action = _worksheet(built)
    visual = url + "/visuals"
    old = built.get().json()["revision"]
    preview = client.post(visual, json=action).json()
    original = pack._checked_kit
    calls = []
    def reject_revision(*args):
        calls.append(1)
        if len(calls) > 1:
            raise pack.LayoutError("Revised pack cannot be downloaded.")
        return original(*args)
    monkeypatch.setattr(pack, "_checked_kit", reject_revision)
    assert client.post(visual, json={**action, "review": preview["review"]}).status_code == 409
    assert len(calls) == 2 and built.get().json()["revision"] == old
    assert not _read(accounts, "SELECT 1 FROM assignments WHERE source_assignment_id=%s", built.ids["worksheet"])


@pytest.mark.parametrize("built", ["unit"], indirect=True)
def test_unit_revises_only_a_local_drawing_and_keeps_other_days_supports(built, isolated, accounts):
    client = isolated[0][2]
    aid = built.ids["worksheet"]
    data = deepcopy(built.data)
    day = next(m["day"] for m in data["generation_progress"]["materials"] if m["assignment_id"] == aid)
    # Model an otherwise complete unit with selected copies on all earlier days.
    data["collection_versions"].pop(day)
    built.update("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(data), built.plan)
    built.update("DELETE FROM assignments WHERE assignment_id=%s", built.ids["support"])
    order, content, rubric = _read(accounts, """SELECT work_order,content_json,answer_key FROM assignments
                                               WHERE assignment_id=%s""", aid)[0]
    for k in ("week_versions", "accommodation_versions"):
        order.pop(k, None)
    content["questions"][0].update(question_text="What time does the rabbit feed?", answer="3:00",
                                    visual={"type": "clock", "time": "3:00"})
    rubric["answer_key"][0]["correct_answer"] = "3:00"
    built.update("""UPDATE assignments SET work_order=%s, questions=%s, content_json=%s, answer_key=%s
                    WHERE assignment_id=%s""", Json(order), Json(content["questions"]), Json(content), Json(rubric), aid)
    path = f"/api/v1/assignments/{aid}/visuals"
    action = {"number": 1, "class_id": built.owner, "plan_id": built.plan, "action": "add_minute_labels"}
    view = client.post(path, json=action)
    assert view.status_code == 200, view.text
    saved = client.post(path, json={**action, "review": view.json()["review"]})
    assert saved.status_code == 200, saved.text
    change, new = _read(accounts, "SELECT work_order, content_json FROM assignments WHERE assignment_id=%s",
                        saved.json()["assignment_id"])[0]
    assert change["lesson_collection"] == order["lesson_collection"] and change["package_mode"] == "unit"
    assert new["questions"][1:] == content["questions"][1:]
    assert built.get().json()["support_copies"] == len(data["collection_versions"]) == 4


def test_signed_answer_space_preview_and_save_preserve_the_pack_key_and_undo(built, isolated):
    client = isolated[0][2]
    url, action = _worksheet(built)
    source = client.get(url).json()
    choices = source["editor"]["visual_items"][0]["actions"]
    assert [a["id"] for a in choices if a["id"].startswith("space_")] == ["space_lines", "space_box"]
    assert not any(a["uses_ai"] for a in choices if a["id"].startswith("space_"))
    action["action"] = "space_lines"
    preview = client.post(url + "/visuals", json=action)
    assert preview.status_code == 200, preview.text
    mark = '<div data-extra-space="lines">'
    assert mark in preview.json()["student_html"] and "three o'clock" not in preview.json()["student_html"]
    save = {**action, "review": preview.json()["review"]}
    assert client.post(url + "/visuals", json={**save, "action": "space_box"}).status_code == 409
    saved = client.post(url + "/visuals", json=save)
    assert saved.status_code == 200, saved.text
    new = client.get("/api/v1/assignments/" + saved.json()["assignment_id"]).json()
    assert new["student_html"] == preview.json()["student_html"]
    assert new["answer_key"] == source["answer_key"] and "three o'clock" in new["answer_key_html"]
    assert mark not in new["answer_key_html"] and built.get().json()["ready"]
    assert client.post(f"/api/v1/next-week/{built.plan}/pack/undo").status_code == 200
    restored = client.get(url).json()
    assert restored["editor"]["visual_scope"] == "pack" and restored["student_html"] == source["student_html"]


def test_answer_space_restores_the_exact_question_without_changing_other_print_settings():
    from src.lms_agents.tools import worksheet_visuals as visuals
    from tests.test_worksheet_visuals import source
    row = source()
    assert not any(a["id"].startswith("space_") for item in visuals.items(row) for a in item["actions"])
    row["plan_id"] = str(uuid4())
    row["content_json"]["questions"][1]["print_layout"] = {"labels": True}
    original = deepcopy(row)
    lined, views, review = visuals.prepare(row, None, 2, "space_lines", package_revision="approved")
    assert row == original and lined["questions"][0] == original["content_json"]["questions"][0]
    assert "increases by five minutes" in views["answer_key_html"]
    assert "increases by five minutes" not in views["student_html"]
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(row, None, 2, "space_lines", review, package_revision="different")
    updated = {**row, "content_json": lined}
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(updated, None, 2, "space_lines", package_revision="approved")
    boxed, shown, _ = visuals.prepare(updated, None, 2, "space_box", package_revision="approved")
    assert '<div data-extra-space="box">' in shown["student_html"]
    assert '<div data-extra-space="lines">' not in shown["student_html"]
    restored, _, _ = visuals.prepare({**row, "content_json": boxed}, None, 2, "space_normal",
                                     package_revision="approved")
    assert restored == original["content_json"]


@pytest.mark.parametrize("shared", [False, True])
def test_no_space_options_on_shared_art_or_answers_already_on_the_picture(shared):
    from src.lms_agents.tools import worksheet_visuals as visuals
    from tests.test_worksheet_visuals import source
    row = source()
    row["plan_id"] = str(uuid4())
    if shared:
        row["work_order"]["figures"] = [{"letter": "A"}]
    else:
        row["content_json"]["questions"][0]["visual"]["answer_box"] = True
        row["content_json"]["questions"][1]["options"] = ["A", "B"]
    assert not any(a["id"].startswith("space_") for item in visuals.items(row, approved_pack=True)
                   for a in item["actions"])
    for number in (1, 2):
        with pytest.raises(visuals.LayoutError):
            visuals.prepare(row, None, number, "space_lines", package_revision="approved")


def test_referenced_figures_and_their_wording_are_out_of_scope():
    from src.lms_agents.tools import worksheet_visuals
    from tests.test_worksheet_visuals import source
    row = source(question_text="What time is shown in Figure A?")
    row["plan_id"] = str(uuid4())
    assert worksheet_visuals.items(row, approved_pack=True) == []
    with pytest.raises(worksheet_visuals.LayoutError):
        worksheet_visuals.prepare(row, None, 1, "add_minute_labels", package_revision="approved")
    with pytest.raises(worksheet_visuals.LayoutError):
        worksheet_visuals.prepare(row, None, 1, "add_minute_labels")
