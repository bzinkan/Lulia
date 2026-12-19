"""Shared science artwork chosen in a reviewed preview. No network, model or image service."""
import base64
from copy import deepcopy
import io
import json
from uuid import uuid4

from PIL import Image
import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import week_diagrams as library, week_figures as figures
from src.lms_agents.tools.google_integration_sync import transaction
from tests import test_reader_lesson
from tests.test_package_preview import _preview

lesson = test_reader_lesson.lesson


def _choice(name="plant_cell", display="ink", days=("mon",)):
    return library.DiagramChoice(diagram=name, digest=library._art(name)["digest"], display=display, days=list(days))


def _week():
    days = [{"day": d, "title": title, "topic": title, "package_request": {"mode": "unit"},
             "work_orders": [{"output_template_id": kind} for kind in ("warm_up", "worksheet", "student_slides")]}
            for d, title in (("mon", "Plant cells"), ("tue", "Parts of a flowering plant"))]
    days[1]["warm_up_review"] = {"topic": days[0]["topic"]}
    return {"subject": "Science", "daily_plans": days, "day_shape": {"package_request": {"mode": "unit"}}}


def test_diagrams_reach_the_right_day_and_review_with_the_same_letter_and_no_model_keys():
    data = _week()
    data["figures"] = library.checked(data, [_choice(), _choice("flowering_plant", "colour", ("mon", "tue"))])
    targets = library.targets(data)
    assert "Tuesday warm-up" in targets["mon"]["materials"]
    assert "warm-up" not in targets["tue"]["materials"]
    assert [f["letter"] for f in figures.for_day(data, "tue")] == ["B"]
    assert [f["letter"] for f in figures.for_day(data, "mon")] == ["A", "B"]
    first = figures.for_day(data, "mon")[0]
    text = figures.writer_block({"figures": [first]})
    assert "Figure A" in text and "nucleus" in text and first["key"] not in text
    first["key"] = "library:untrusted"
    assert not library.uri(first) and not figures.of_content({"figures": [first]})
    data["figures"]["items"][0]["key"] = first["key"]
    with pytest.raises(ValueError, match="unavailable"):
        figures.for_day(data, "mon")


def test_shared_drawings_have_readable_print_and_screen_copies_and_no_labels(monkeypatch):
    from src.lms_agents.tools import science_drawings

    monkeypatch.setattr(science_drawings, "_read", lambda *a, **kw: pytest.fail("No storage service"))
    data = _week()
    data["figures"] = library.checked(data, [_choice("water_cycle", "colour")])
    order = {"figures": figures.for_day(data, "mon")}
    content = figures.attach({}, order)
    f = content["figures"][0]
    assert library.uri(f) != library.uri(f, ink=True)
    html = figures.content_plates(content)
    assert "Figure A" in html and html.count("data:image/png;base64,") == 2
    assert "precipitation" not in html and f["key"] not in html
    assert figures.carry(content, {}) == content
    assert not figures.question_art(content, "Study Figure B.")
    digital = base64.b64decode(figures.question_art(content, "Observe Figure A."))
    printed = figures.sheet_art(content)
    assert printed and printed != digital
    with Image.open(io.BytesIO(printed)) as sheet:
        # Black-on-transparent PNGs must not become black rectangles in a Word or slide copy.
        levels = sheet.convert("L").histogram()
        assert sum(levels[240:]) > sheet.width * sheet.height / 2
        assert sum(levels[:80]) > 100
    line = figures.for_day({**data, "figures": library.checked(_week(), [_choice("water_cycle")])}, "mon")[0]
    assert library.uri(line) == library.uri(line, ink=True)


def test_diagram_choices_refuse_duplicates_out_of_scope_materials_and_modified_art():
    data = _week()
    a = _choice()
    for choices in ([a, a], [_choice(days=("fri",))], [_choice(days=("mon", "mon"))],
                    [a.model_copy(update={"digest": "a" * 64})], [a.model_copy(update={"diagram": "unknown"})]):
        with pytest.raises(ValueError):
            library.checked(data, choices)
    for extra in ({"subject": "ELA"}, {"reader_lesson_date": "2026-12-14"}, {"humanities_days": {"mon": {}}},
                  {"generation_progress": {"total": 1}}, {"figures": {"drawn": True}}):
        with pytest.raises(ValueError):
            library.checked({**data, **extra}, [a])
    data["daily_plans"][0]["work_orders"] = [{"output_template_id": "slide_deck"}]
    data["daily_plans"][1].pop("warm_up_review")
    with pytest.raises(ValueError):
        library.checked(data, [a])
    assert not library.targets({**data, "daily_plans": []})


def _paths(plan, lesson):
    base = f"/next-week/{plan['plan_id']}"
    query = {"revision": plan.get("revision", 0), "class_id": lesson.cid}
    return base + "/shared-diagrams", base + "/approve", query


@pytest.mark.parametrize("manual", [True, False])
def test_teacher_previews_and_approves_a_unit_once(lesson, monkeypatch, manual):
    plan = _preview(lesson, monkeypatch, 3)
    path, approve, query = _paths(plan, lesson)
    before = lesson.stored()
    response = lesson.client.get(path, params=query)
    assert response.status_code == 200, response.text[:180]
    assert response.headers["cache-control"] == "private, no-store"
    menu = response.json()
    assert [d["day"] for d in menu["days"]] == ["wed", "thu", "fri"]
    art = next(o for o in menu["choices"] if o["diagram"] == "flowering_plant")
    assert all(art[key].startswith("data:image/jpeg;base64,") for key in ("colour", "ink"))
    assert lesson.stored() == before and "Rowan Sparks" not in response.text
    lesson.send.assert_not_awaited()
    selected = dict(diagram=art["diagram"], digest=art["digest"], display="ink", days=["wed", "thu"])
    body = {"revision": query["revision"], "shared_diagrams": {
        "class_id": lesson.cid, "items": [selected] if manual else []}}
    response = lesson.client.put(approve, json=body)
    assert response.status_code == 200, response.text[:140]
    lesson.send.assert_awaited_once()
    data = lesson.stored()[-1]["plan_data"]
    assert data["figures"]["drawn"] and "base64," not in json.dumps(data)
    monkeypatch.setattr(figures, "choose_for", lambda *a, **kw: pytest.fail("Unexpected automatic choice"))
    monkeypatch.setattr(figures, "draw", lambda *a, **kw: pytest.fail("Unexpected image call"))
    assert figures.ensure_for_plan(plan["plan_id"]) == {"figures": int(manual), "kept": True}
    built = planning_crew._build_plan_work_orders(plan["plan_id"], data, lesson.cid, lesson.teacher, "Science", "6")
    linked = {(row["day"], row["template"]) for row in built if row["work_order"].get("figures")}
    if manual:
        assert {("wed", "worksheet"), ("thu", "student_slides"), ("wed", "teacher_guide")} <= linked
        assert not any(template in ("slide_deck", "key_terms", "task_cards") for _, template in linked)
        for row in built:
            if row["work_order"].get("figures"):
                assert row["work_order"]["figures"] == figures.for_day(data, "wed")
    else:
        assert not linked
    assert lesson.client.get(path, params=query).status_code == 409
    assert lesson.client.put(approve, json=body).status_code == 409
    lesson.send.assert_awaited_once()


def test_diagram_preview_is_scoped_and_rejects_stale_or_unsafe_approvals(lesson, monkeypatch):
    plan = _preview(lesson, monkeypatch, 1)
    path, approve, query = _paths(plan, lesson)
    body = {"revision": query["revision"], "shared_diagrams": {
        "class_id": lesson.cid, "items": [_choice(days=("wed",)).model_dump()]}}
    before = lesson.stored()
    assert lesson.client.get(path, params={**query, "revision": 9}).status_code == 409
    assert lesson.client.get(path, params={**query, "class_id": str(uuid4())}).status_code == 404
    from src.lms_agents.tools.auth import require_teacher
    with monkeypatch.context() as patch:
        patch.setitem(lesson.app.dependency_overrides, require_teacher, lambda: str(uuid4()))
        assert lesson.client.get(path, params=query).status_code == 404
        assert lesson.client.put(approve, json=body).status_code in (403, 404)
    for key, value, status in (("digest", "a" * 64, 409), ("days", ["mon"], 409), ("key", "private", 422),
                               ("caption", "untrusted", 422), ("display", "raw", 422)):
        request = deepcopy(body)
        request["shared_diagrams"]["items"][0][key] = value
        assert lesson.client.put(approve, json=request).status_code == status
    wrong = {**body["shared_diagrams"], "class_id": str(uuid4())}
    for changes in ({"revision": 1}, {"shared_diagrams": wrong}, {"revision": None}, {"sync_to_classroom": True}):
        assert lesson.client.put(approve, json={**body, **changes}).status_code in (409, 422)
    assert lesson.stored() == before
    with transaction() as cur:
        cur.execute("UPDATE lesson_plans SET approved_at=now() WHERE plan_id=%s", (plan["plan_id"],))
    assert lesson.client.put(approve, json=body).status_code == 409
    assert lesson.client.get(path, params=query).status_code == 409
    lesson.send.assert_not_awaited()


def test_preexisting_assignment_locks_even_an_inconsistent_suggested_preview(lesson, monkeypatch):
    from src.lms_agents.crews.assignment_crew import create_pending_assignment

    plan = _preview(lesson, monkeypatch, 1)
    path, approve, query = _paths(plan, lesson)
    body = {"revision": query["revision"], "shared_diagrams": {"class_id": lesson.cid, "items": []}}
    order = {"plan_id": plan["plan_id"], "teacher_id": lesson.teacher, "class_id": lesson.cid,
             "work_order_id": str(uuid4()), "output_template_id": "worksheet"}
    aid = create_pending_assignment(order)
    try:
        with transaction() as cur:
            cur.execute("UPDATE assignments SET status='complete', title='Keep this sheet' WHERE assignment_id=%s",
                        (aid,))
        before = lesson.stored()
        assert lesson.client.get(path, params=query).status_code == 409
        assert lesson.client.put(approve, json=body).status_code == 409
        assert lesson.stored() == before
        lesson.send.assert_not_awaited()
        with transaction() as cur:
            cur.execute("SELECT title FROM assignments WHERE assignment_id=%s AND teacher_id=%s", (aid, lesson.teacher))
            assert cur.fetchone()["title"] == "Keep this sheet"
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM assignments WHERE assignment_id=%s AND teacher_id=%s", (aid, lesson.teacher))


def test_failed_queue_discards_unapproved_selections_and_allows_fresh_review(lesson, monkeypatch):
    plan = _preview(lesson, monkeypatch, 1)
    path, approve, query = _paths(plan, lesson)
    body = {"revision": query["revision"], "shared_diagrams": {
        "class_id": lesson.cid, "items": [_choice(days=("wed",)).model_dump()]}}
    before = lesson.stored()
    lesson.send.side_effect = RuntimeError("Synthetic queue failure")
    assert lesson.client.put(approve, json=body).status_code == 500
    assert lesson.stored() == before
    assert lesson.client.get(path, params=query).status_code == 200
