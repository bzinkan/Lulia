"""Create's worksheet layout review must never edit the underlying problem or its key."""
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.tools import worksheet_layout as layout
from tests.test_print_accommodation_layout import browser  # noqa: F401 - local Chromium fixture


def _source(**over):
    questions = [
        {"question_number": 1, "question_text": "What time does this clock show?", "answer": "3:00",
         "visual": {"type": "clock", "time": "3:00", "label": "Clock showing 3:00"}},
        {"question_number": 2, "question_text": "Explain the pattern.", "answer": "increases by 5",
         "explanation": "Teacher solution", "standard_code": "4.OA.C.5"},
    ]
    return {"assignment_id": str(uuid4()), "output_template_id": "worksheet", "version": 1, "status": "complete",
            "content_json": {"title": "Time", "questions": questions},
            "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "3:00", "points": 1},
                                           {"question_number": 2, "correct_answer": "increases by 5", "points": 2}]},
            "qa_report": {"approved": True, "key_check": {"ok": True}},
            "key_corrections": {"2": "increases by five minutes"},
            "work_order": {"grade_level": "4", "subject": "Mathematics"}, **over}


def test_changes_one_print_item_without_revealing_an_answer_or_editing_content():
    source = _source()
    original = deepcopy(source)
    options = layout.items(source)
    assert options[0]["sizes"] and options[0]["labels_available"]
    assert not options[1]["sizes"] and not options[1]["labels_available"]
    revised, views = layout.prepare(source, 1, {"size": "large", "labels": True, "space": "lines"})
    assert source == original
    first, second = revised["questions"]
    before = original["content_json"]["questions"]
    assert second == before[1]
    assert {**first, "visual": before[0]["visual"], "print_layout": {}} == {**before[0], "print_layout": {}}
    assert first["visual"] == {**before[0]["visual"], "size": "large"}
    student, key = views["student_html"], views["answer_key_html"]
    assert "3:00" not in student and "increases by" not in student and "Teacher solution" not in student
    assert "3:00" in key and "increases by five minutes" in key
    assert student.count('<div data-extra-space="lines"') == 1 and '<div data-extra-space="lines"' not in key
    assert 'class="question-visual" data-print-labels="strong"' in student
    restored, _ = layout.prepare({**source, "content_json": revised}, 1,
                                 {"size": "normal", "labels": False, "space": "normal"})
    assert restored == original["content_json"]


def test_print_art_changes_size_only_and_keeps_caption_and_grayscale():
    source = _source()
    source["work_order"]["subject"] = "English Language Arts"
    source["content_json"].update(worksheet_artwork="/9j/AAAA",
        instructional_image={"question_number": 2, "description": "An hourglass sitting beside an open book."})
    original = deepcopy(source["content_json"])
    assert layout.items(source)[1]["art_available"]
    revised, views = layout.prepare(source, 2, {"art": "larger", "space": "box"})
    assert revised["worksheet_artwork"] == original["worksheet_artwork"]
    assert revised["instructional_image"] == original["instructional_image"]
    assert '<div data-extra-space="box"' in views["student_html"]
    for name in ("student_html", "answer_key_html"):
        assert 'class="worksheet-artwork" data-print-art="larger"' in views[name]
        assert 'alt="Illustration for this question"' in views[name]
        assert original["instructional_image"]["description"] not in views[name]
        assert "filter:grayscale(1)" in views[name]


@pytest.mark.parametrize("number,changes", [(2, {"size": "full"}), (2, {"labels": True}), (1, {"art": "larger"}),
                                          (999, {"space": "lines"}), (2, {"space": "normal"})])
def test_reject_missing_or_unchanged_controls(number, changes):
    with pytest.raises(layout.LayoutError):
        layout.prepare(_source(), number, changes)


@pytest.mark.parametrize("over", [{"status": "generating"}, {"output_template_id": "quiz_test"},
                                  {"work_order": {"quarantined": True}}, {"file_paths": {"source": "worksheet_library"}}])
def test_reject_noneditable_sources(over):
    with pytest.raises(layout.LayoutError):
        layout.items(_source(**over))


def test_create_layout_api_scopes_reviews_preserves_and_versions(monkeypatch):
    from src.lms_agents.main import app
    from src.lms_agents.crews import assignment_crew as crew
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register
    monkeypatch.setattr(crew, "_get_client", lambda: pytest.fail("a layout edit called a model"))
    teacher, other = _register("visual-layout"), _register("visual-layout-other")
    owner, stranger = TestClient(app, headers=_auth(teacher)), TestClient(app, headers=_auth(other))
    room, tid, thread = _new_class(teacher), teacher["teacher_id"], str(uuid4())
    source = _source()
    aid = source["assignment_id"]
    _sql("""INSERT INTO assignments (assignment_id,class_id,teacher_id,title,output_template_id,output_format,
            status,version,content_json,questions,answer_key,work_order,qa_report,design_theme,key_corrections,standards_ids)
            VALUES (%s,%s,%s,'Time','worksheet','html','complete',1,%s,%s,%s,%s,%s,'retro_earth',%s,%s)""",
         aid, room, tid, Json(source["content_json"]), Json(source["content_json"]["questions"]),
         Json(source["answer_key"]), Json(source["work_order"]), Json(source["qa_report"]),
         Json(source["key_corrections"]), Json(["4.OA.C.5"]))
    _sql("""INSERT INTO create_threads (thread_id,teacher_id,class_id,title,artifact_ids,context)
            VALUES (%s,%s,%s,'Clock',%s::uuid[],%s)""", thread, tid, room, [aid], Json({"artifact_id": aid}))
    thread_url = f"/api/v1/create/threads/{thread}"
    url = thread_url + f"/worksheet-layout/{aid}"
    assert stranger.get(url).status_code == 404
    assert owner.get(thread_url + f"/worksheet-layout/{uuid4()}").status_code == 404
    assert owner.get(url).json()["items"][0]["number"] == 1
    change = {"class_id": room, "number": 1, "settings": {"space": "lines", "size": "large"}}
    assert stranger.post(url, json=change).status_code == 404
    assert owner.post(url, json={**change, "class_id": str(uuid4())}).status_code == 404
    for patch in ({"answer": "other"}, {"label": "<b>secret</b>"}, {"space": "bad"}, {"size": 99}):
        assert owner.post(url, json={**change, "settings": patch}).status_code == 422
    preview = owner.post(url, json=change)
    assert preview.status_code == 200, preview.text
    result = preview.json()
    assert "answer_key_html" not in result and "3:00" not in result["student_html"]
    commit = {**change, "review": result["review"]}
    assert owner.post(url, json={**commit, "settings": {"space": "box"}}).status_code == 409
    assert owner.get(thread_url).json()["artifact_ids"] == [aid]
    saved = owner.post(url, json=commit)
    assert saved.status_code == 200, saved.text
    new_id = saved.json()["message"]["artifact_id"]
    assert saved.json()["context"]["artifact_id"] == new_id and new_id != aid
    assert owner.post(url, json=commit).status_code == 409
    assert owner.get(thread_url).json()["artifact_ids"] == [aid, new_id]
    changed = owner.get(f"/api/v1/assignments/{new_id}").json()
    original = owner.get(f"/api/v1/assignments/{aid}").json()
    assert changed["version"] == 2 and changed["source_assignment_id"] == aid
    assert changed["student_html"] == result["student_html"] and "increases by five minutes" in changed["answer_key_html"]
    for field in ("class_id", "teacher_id", "standards_ids", "answer_key"):
        assert changed[field] == original[field]
    assert _sql("SELECT key_corrections FROM assignments WHERE assignment_id=%s", new_id) == [(source["key_corrections"],)]
    assert changed["qa_report"]["key_check"] == original["qa_report"]["key_check"]
    assert original["content_json"] == source["content_json"] and original["version"] == 1
    assert "print_layout" not in original["questions"][0]
    # A changed teacher key after preview must be reviewed again.
    another = {**change, "number": 2, "settings": {"space": "box"}}
    reviewed = owner.post(url, json=another).json()["review"]
    _sql("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", Json({"2": "new correction"}), aid)
    assert owner.post(url, json={**another, "review": reviewed}).status_code == 409
    # Membership alone is insufficient if an artifact moves to another class.
    _sql("UPDATE assignments SET class_id=%s WHERE assignment_id=%s", _new_class(teacher), aid)
    assert owner.get(url).status_code == 404
    assert owner.post(url, json=another).status_code == 404


def test_proposed_layout_in_print_and_pdf_preserves_original_content_and_answer_space(browser):
    from src.lms_agents.tools.template_renderer import render_template
    fitz = pytest.importorskip("fitz")
    source = _source()
    source["content_json"]["_extra_answer_space"] = True
    _, views = layout.prepare(source, 1, {"size": "large", "labels": True, "space": "lines"})
    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.abort())
        page.emulate_media(media="print")
        page.set_content(render_template("worksheet", source["content_json"], meta={"grade": "4"}))
        drawing = page.locator(".question-visual svg").first
        before = drawing.bounding_box()["width"]
        answer_height = page.locator(".answer-line").last.bounding_box()["height"]
        page.set_content(views["student_html"])
        assert drawing.bounding_box()["width"] > before
        assert page.locator(".answer-line").last.bounding_box()["height"] >= answer_height
        assert page.locator(".question-visual svg text").first.evaluate("el => getComputedStyle(el).fontWeight") == "900"
        assert page.locator("[data-extra-space] .line").count() == 3
        assert page.locator("[data-extra-space]").bounding_box()["height"] >= 90
        with fitz.open(stream=page.pdf(format="Letter"), filetype="pdf") as pdf:
            text = " ".join(p.get_text() for p in pdf)
        assert "What time" in text and "Explain the pattern" in text
        assert "3:00" not in text and "increases by five" not in text
    finally:
        page.close()


def test_placeholder_visual_stops_review_instead_of_saving_broken_graphics():
    source = _source()
    source["content_json"]["questions"][0]["visual"] = {"type": "unknown_drawing"}
    with pytest.raises(layout.LayoutError, match="drawing"):
        layout.prepare(source, 2, {"space": "lines"})
