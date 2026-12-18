"""Private, reviewed visual edits preserve the problem and do not mutate other copies."""
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.tools import lesson_photos, specimen_photos, worksheet_visuals as visuals
from tests.test_create_layout import _source


def source(**fields):
    row = _source(teacher_id=str(uuid4()), standards_ids=[], class_id=None)
    row["content_json"]["questions"][0].update(fields)
    return row


def test_table_pictures_match_the_visible_cells_and_restore_without_changing_data():
    from src.lms_agents.tools.visual_images import drawing_description
    table = {"type": "data_table", "headers": ["Pack", "Pencils", "Cost"],
             "rows": [["A", "4", 160], {"Cost": 210, "Pencils": 6, "Pack": "B", "key": "HIDDEN"}]}
    row = source(visual=table, question_text="Compare both packs.")
    changed, views, _ = visuals.prepare(row, None, 1, "add_picture_counts")
    picture = changed["questions"][0]["visual"]
    assert picture == {**table, "picture_counts": True}
    assert drawing_description(picture) == drawing_description(table)
    for key in ("student_html", "answer_key_html"):
        rendered = views[key]
        assert rendered.count('class="pic-ink"') == 10
        assert rendered.count('class="table-count" aria-hidden="true"') == 2
        assert "HIDDEN" not in rendered and "160" in rendered and "210" in rendered
    plain, shown, _ = visuals.prepare({**row, "content_json": changed}, None, 1, "remove_picture_counts")
    assert shown["student_html"] == visuals.layout.render_copy(row, row["content_json"])["student_html"]
    assert plain["questions"][0]["visual"]["rows"] == table["rows"]


@pytest.mark.parametrize("heading, count", [("Pencils", "3.5"), ("Pencils", ""), ("Pencils", 11),
                                           ("Dogs", True), ("Pencils", "04"), ("Pencils per box", 3),
                                           ("Hours", 2), ("Total", 3), ("Pencils", "4 items")])
def test_do_not_guess_pictures_for_ambiguous_tables(heading, count):
    table = {"type": "data_table", "headers": ["Pack", heading], "rows": [["A", count], ["B", 6]]}
    assert not visuals.drawings.table_quantities(table)
    assert 'class="table-count"' not in visuals.drawings.render_visual({**table, "picture_counts": True})
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(source(visual=table), None, 1, "add_picture_counts")


def test_observation_table_keeps_sightings_distinct_from_population():
    from src.lms_agents.tools.lesson_collection import guidance
    table = {"type": "data_table", "headers": ["Day", "Butterfly sightings"], "picture_counts": True,
             "rows": [["Monday", 3], ["Tuesday", 5], ["Wednesday", 4]]}
    html = visuals.drawings.render_visual(table)
    assert "Butterfly sightings" in html
    assert [cell.count('class="pic-ink"') for cell in html.split("<tr>")[2:]] == [3, 5, 4]
    for label in ("Sightings", "Birds per hour", "Butterfly sightings per hour", "Butterfly population"):
        assert not visuals.drawings.table_quantities({**table, "headers": ["Day", label]})
    assert not visuals.drawings.table_quantities({**table, "headers": ["Bird sightings", "Butterfly sightings"]})
    assert "structured visual field" in guidance({"subject": "Science", "grade_level": "3", "illustrate_worksheet": True})


def test_review_descriptions_track_visible_changes_without_key_labels_or_private_inputs():
    def compare(row, action):
        editions, _ = visuals.proposed(row, None, 1, action)
        pages = editions[0].student_pages(action)
        assert all("answer_key" not in key for key in pages)
        before, after = pages["original_student_description"], pages["student_description"]
        assert before and after and before != after
        assert all(word not in before + after for word in ("PRIVATE", "3:00", "Teacher solution"))
        return before, after

    row = source(visual={"type": "counting_objects", "icon": "star", "groups": [2, 1], "alt": "PRIVATE"},
                 question_text="How many objects are there?", answer="3", notes="PRIVATE")
    row["answer_key"]["answer_key"][0]["correct_answer"] = "3"
    before, after = compare(row, "count_circle")
    assert "star, star. Gap. star." in before and "circle, circle. Gap. circle." in after
    assert "3" not in before + after

    grid = {"type": "coordinate_grid", "show_axis_labels": False,
            "answer_points": [{"x": 3, "y": 4, "label": "PRIVATE"}]}
    before, after = compare(source(visual=grid, question_text="Plot the point."), "add_show_axis_labels")
    assert "without axis numbers" in before and "with axis numbers" in after
    assert "3" not in before + after and "4" not in before + after

    diagram = {"type": "diagram", "subject": "plant cell", "labels": ["nucleus", "cell wall"]}
    before, after = compare(source(visual=diagram, question_text="Name each part."), "remove_student_word_bank")
    assert "Word bank below" in before and "No word bank" in after
    assert all(label not in before + after for label in diagram["labels"])

    shapes = {"type": "shapes", "shapes": ["triangle", "square"]}
    before, after = compare(source(visual=shapes, question_text="Which has four sides?"), "add_letters")
    assert "without reference letters" in before and "with reference letters" in after
    assert all(name not in before + after for name in shapes["shapes"])

    before, after = compare(source(visual={"type": "clock", "time": "3:00", "hands": "none",
                                           "label": "PRIVATE", "reveal": True}), "add_minute_labels")
    assert all("No short hand. No long hand." in side for side in (before, after))
    assert "Outer ring" not in before and "Outer ring" in after


def test_clock_does_not_disclose_time_or_change_key():
    row = source()
    before = deepcopy(row)
    assert visuals.items(row)[0]["actions"][0]["id"] == "add_minute_labels"
    content, views, token = visuals.prepare(row, None, 1, "add_minute_labels")
    assert row == before
    assert "3:00" not in views["student_html"] and ">55</text>" in views["student_html"]
    assert "3:00" in views["answer_key_html"] and "increases by five minutes" in views["answer_key_html"]
    assert content["questions"][1] == row["content_json"]["questions"][1]
    for wrong in ("remove_minute_labels", "add_show_axis_labels", "photo", "reveal"):
        with pytest.raises(visuals.LayoutError):
            visuals.prepare(row, None, 1, wrong, token)
    for field in ("answer_key", "key_corrections", "work_order", "qa_report"):
        with pytest.raises(visuals.LayoutError):
            visuals.prepare({**row, field: {}}, None, 1, "add_minute_labels", token)
    with pytest.raises(visuals.LayoutError):
        visuals.prepare({**row, "teacher_id": str(uuid4())}, None, 1, "add_minute_labels", token)
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(row, None, 1, "add_minute_labels", token[:-8] + "abcdefgh")


def test_axis_and_reference_labels_do_not_reveal_answers():
    grid = {"type": "coordinate_grid", "answer_points": [{"x": 3, "y": 4, "label": "SECRET"}],
            "show_axis_labels": False}
    row = source(visual=grid, question_text="Plot the point.")
    _, views, _ = visuals.prepare(row, None, 1, "add_show_axis_labels")
    assert "SECRET" not in views["student_html"] and "SECRET" in views["answer_key_html"]
    row = source(visual={"type": "pictures", "items": ["apple", "cat"]}, question_text="Which starts with /k/?")
    changed, views, _ = visuals.prepare(row, None, 1, "add_letters")
    assert ">A</text>" in views["student_html"] and ">cat</text>" not in views["student_html"]
    visuals.prepare({**row, "content_json": changed}, None, 1, "remove_letters")
    row["content_json"]["questions"][0]["question_text"] = "Which is picture B?"
    assert not visuals.items(row)


@pytest.mark.parametrize("bounds", [
    {"x_min": 10, "x_max": 20, "y_min": 30, "y_max": 40},
    {"x_min": -20, "x_max": 21},
    {"y_min": -15, "y_max": -1},
])
def test_do_not_remove_the_only_scale_from_offset_or_sparse_grids(bounds):
    v = {"type": "coordinate_grid", "show_axis_labels": True, "points": [{"x": 12, "y": 34, "label": "P"}]}
    row = source(visual={**v, **bounds}, question_text="What are the coordinates of P?")
    assert not visuals.items(row)
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(row, None, 1, "remove_show_axis_labels")


def test_reference_letters_do_not_name_the_shapes():
    row = source(visual={"type": "shapes", "shapes": ["triangle", "square"]},
                 question_text="Which has four sides?")
    content, views, _ = visuals.prepare(row, None, 1, "add_letters")
    assert ">A</text>" in views["student_html"] and ">B</text>" in views["student_html"]
    assert ">triangle" not in views["student_html"] and "triangle" in views["answer_key_html"]
    assert content["questions"][0]["visual"]["shapes"] == ["triangle", "square"]


def test_simpler_line_preserves_endpoints_every_tick_and_highlights():
    v = {"type": "number_line", "min": 0, "max": 5, "highlights": [3]}
    row = source(visual=v, question_text="What number does the dot show?")
    changed, _, _ = visuals.prepare(row, None, 1, "simple_ticks")
    sparse = changed["questions"][0]["visual"]
    before = visuals.drawings.render_visual(v)
    after = visuals.drawings.render_visual(sparse)
    assert after.count("<text ") == 2 and ">0</text>" in after and ">5</text>" in after
    assert before.count("<line ") == after.count("<line ") == 7
    assert before.count("<circle ") == after.count("<circle ") == 1
    restored, _, _ = visuals.prepare({**row, "content_json": changed}, None, 1, "full_ticks")
    assert visuals.drawings.render_visual(restored["questions"][0]["visual"]) == before
    assert not visuals.items(source(visual={**v, "show_labels": False}))


def test_verified_diagram_bank_changes_never_move_anchors_or_put_answers_on_student_copy():
    row = source(visual={"type": "diagram", "subject": "plant cell", "labels": ["nucleus", "cell wall"]},
                 question_text="Name each numbered part.")
    changed, views, _ = visuals.prepare(row, None, 1, "remove_student_word_bank")
    assert 'class="diagram-word-bank"' not in views["student_html"]
    assert 'class="diagram-key-label"' not in views["student_html"]
    assert 'class="diagram-key-label"' in views["answer_key_html"]
    assert '<line x1=' in views["student_html"]
    restored, restored_views, _ = visuals.prepare({**row, "content_json": changed}, None, 1, "add_student_word_bank")
    assert 'class="diagram-word-bank"' in restored_views["student_html"]
    assert restored["questions"][0]["visual"]["labels"] == ["nucleus", "cell wall"]
    _, simple, _ = visuals.prepare(row, None, 1, "simple_diagram")
    assert 'class="diagram-colour"' not in simple["student_html"] and 'class="diagram-ink"' in simple["student_html"]
    row["content_json"]["instructions"] = "Use the word bank."
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(row, None, 1, "remove_student_word_bank")


def test_counter_replacement_requires_generic_stem_and_preserves_groups():
    row = source(visual={"type": "counting_objects", "icon": "star", "groups": [2, 1]},
                 question_text="How many objects are there?", answer="3")
    row["answer_key"]["answer_key"][0]["correct_answer"] = "3"
    changed, views, _ = visuals.prepare(row, None, 1, "count_circle")
    assert changed["questions"][0]["visual"] == {"type": "counting_objects", "icon": "circle", "groups": [2, 1]}
    assert views["student_html"].count("<circle ") == 3
    assert not visuals.items({**row, "key_corrections": {"1": "3 stars"}})
    assert not visuals.items({**row, "key_corrections": {"1": "4"}})
    row["content_json"]["questions"][0]["question_text"] = "How many stars are there?"
    assert not visuals.items(row)


def test_original_real_specimen_only_when_explicit_in_stem(monkeypatch):
    from src.lms_agents.tools.visual_images import drawing_description
    monkeypatch.setattr(lesson_photos, "paint", lambda *a, **kw: pytest.fail("unexpected call"))
    row = source(visual=None, question_text="Describe the outline of cheek cells.")
    row["work_order"]["subject"] = "Science"
    changed, views, token = visuals.prepare(row, None, 1, "photo")
    assert changed["questions"][0]["visual"]["specimen"] == "cheek_cells"
    assert "cheek cells" in drawing_description(changed["questions"][0]["visual"]).lower()
    for name in ("student_html", "answer_key_html"):
        assert specimen_photos.credit("cheek_cells") in views[name] and "data:image/jpeg;base64," in views[name]
    assert visuals.prepare(row, None, 1, "photo", token)[0] == changed
    row["content_json"]["questions"][0]["question_text"] = "Compare cheek cells with blood cells."
    assert not visuals.items(row)


def test_paid_preview_never_repeats_on_save_or_silently_swaps_generated_for_photo(monkeypatch):
    row = source(visual=None, question_text="Describe the outline of cheek cells.")
    row["work_order"]["subject"] = "Science"
    row["content_json"].update(instructional_image={"question_number": 1, "description": "Cheek cells under a microscope."},
                               worksheet_artwork="/9j/AAAA", question_artwork="/9j/BBBA")
    calls = []
    made = {"key": lesson_photos.store_key("test"), "w": 300, "h": 200}
    def paint(shows, **kwargs):
        calls.append((shows, kwargs))
        return {shows[0]: made}
    monkeypatch.setattr(lesson_photos, "image_enabled", lambda: True)
    monkeypatch.setattr(lesson_photos, "paint", paint)
    monkeypatch.setattr(lesson_photos, "art", lambda m: "/9j/CCCC")
    changed, views, token = visuals.prepare(row, None, 1, "illustration")
    assert "/9j/CCCC" in views["student_html"] and "question_artwork" not in changed
    assert visuals.prepare(row, None, 1, "illustration", token)[0] == changed
    assert len(calls) == 1 and calls[0][1]["teacher_id"] == row["teacher_id"]
    assert "3:00" not in calls[0][0][0] and "Describe" not in calls[0][0][0]
    monkeypatch.setattr(lesson_photos, "art", lambda m: "/9j/DDDD")
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(row, None, 1, "illustration", token)
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(row, None, 1, "photo")
    assert calls[-1][1]["library_only"] is True
    assert len(calls) == 2


def test_linked_illustration_is_checked_once_and_review_covers_every_render(monkeypatch):
    row = source(visual=None, question_text="Describe the outline of cheek cells.")
    row["plan_id"] = str(uuid4())
    row["work_order"]["subject"] = "Science"
    row["content_json"].update(instructional_image={"question_number": 1, "description": "Cheek cells under a microscope."},
                               worksheet_artwork="/9j/AAAA")
    linked = deepcopy(row)
    linked["assignment_id"] = str(uuid4())
    linked["content_json"]["instructions"] = "Start with the edge."
    linked["work_order"]["week_version_profile"] = "ell_beginner"
    group = {"package_revision": "current", "support": [linked]}
    calls = []
    def paint(shows, **kwargs):
        calls.append(shows)
        return {shows[0]: {"key": lesson_photos.store_key("test"), "w": 300, "h": 200}}
    monkeypatch.setattr(lesson_photos, "image_enabled", lambda: True)
    monkeypatch.setattr(lesson_photos, "paint", paint)
    monkeypatch.setattr(lesson_photos, "art", lambda _: "/9j/CCCC")
    editions, token = visuals.proposed(row, None, 1, "illustration", **group)
    assert len(editions) == 2 and all("/9j/CCCC" in ed.views["student_html"] for ed in editions)
    assert "Start with the edge." in editions[1].views["student_html"]
    assert "Start with the edge." not in editions[0].views["student_html"]
    assert visuals.proposed(row, None, 1, "illustration", token, **group)[0] == editions
    linked["key_corrections"] = {"2": "five more minutes"}
    with pytest.raises(visuals.LayoutError):
        visuals.proposed(row, None, 1, "illustration", token, **group)
    linked["content_json"]["instructional_image"]["description"] = "A different specimen under the microscope."
    with pytest.raises(visuals.LayoutError):
        visuals.proposed(row, None, 1, "illustration", **group)
    assert len(calls) == 1 and "Start with" not in calls[0][0]


def test_library_only_cannot_paint_even_on_unmatched_check(monkeypatch):
    monkeypatch.setattr(lesson_photos, "make", lambda *a, **kw: pytest.fail("an illustration was substituted"))
    monkeypatch.setattr(lesson_photos, "library_photo", lambda *a, **kw: None)
    assert lesson_photos.paint(["Cheek cells under a microscope."], teacher_id=None, subject="science",
                               image_client=object(), client=object(), library_only=True) == {}


def test_generated_alternative_to_named_photo_preserves_other_art(monkeypatch):
    row = source(visual={"type": "specimen_photo", "specimen": "cheek_cells"},
                 question_text="Describe the outline of cheek cells.")
    row["work_order"]["subject"] = "Science"
    monkeypatch.setattr(lesson_photos, "image_enabled", lambda: True)
    monkeypatch.setattr(lesson_photos, "art", lambda m: "/9j/CCCC")
    def paint(shows, **kwargs):
        assert "cheek cells" in shows[0].lower() and "Describe" not in shows[0]
        return {shows[0]: {"key": lesson_photos.store_key("test"), "w": 300, "h": 200}}
    monkeypatch.setattr(lesson_photos, "paint", paint)
    changed, views, _ = visuals.prepare(row, None, 1, "illustration")
    assert changed["instructional_image"]["question_number"] == 1
    assert "/9j/CCCC" in views["student_html"] and "visual" not in changed["questions"][0]
    row["content_json"].update(instructional_image={"question_number": 2, "description": "A school day in a small town."},
                               worksheet_artwork="/9j/AAAA")
    with pytest.raises(visuals.LayoutError):
        visuals.prepare(row, None, 1, "illustration")


def test_private_preview_and_assignment_and_create_save():
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register
    teacher, other = _register("visual-pilot"), _register("visual-pilot-other")
    owner, stranger = TestClient(app, headers=_auth(teacher)), TestClient(app, headers=_auth(other))
    room, tid, thread = _new_class(teacher), teacher["teacher_id"], str(uuid4())
    row = _source()
    aid = row["assignment_id"]
    _sql("""INSERT INTO assignments (assignment_id,class_id,teacher_id,title,output_template_id,output_format,
            status,version,content_json,questions,answer_key,work_order,qa_report,design_theme,key_corrections,standards_ids)
            VALUES (%s,%s,%s,'Time','worksheet','html','complete',1,%s,%s,%s,%s,%s,'retro_earth',%s,%s)""",
         aid, room, tid, Json(row["content_json"]), Json(row["content_json"]["questions"]),
         Json(row["answer_key"]), Json(row["work_order"]), Json(row["qa_report"]),
         Json(row["key_corrections"]), Json(["4.OA.C.5"]))
    _sql("""INSERT INTO create_threads (thread_id,teacher_id,class_id,title,artifact_ids,context)
            VALUES (%s,%s,%s,'Clock',%s::uuid[],%s)""", thread, tid, room, [aid], Json({"artifact_id": aid}))
    base = "/api/v1/assignments/"
    url = base + aid + "/visuals"
    assert owner.get(base + aid).json()["editor"]["visual_items"][0]["number"] == 1
    body = {"number": 1, "class_id": room, "action": "add_minute_labels"}
    assert stranger.post(url, json=body).status_code == 404
    assert owner.post(url, json={**body, "class_id": None}).status_code == 404
    assert owner.post(url, json={**body, "thread_id": str(uuid4())}).status_code == 404
    assert owner.post(url, json={**body, "action": "illustration"}).json()["detail"].startswith("Confirm the AI")
    for inject in ({"number": True}, {"key": "foo"}, {"answers": []}, {"review": ""}):
        assert owner.post(url, json={**body, **inject}).status_code == 422
    preview = owner.post(url, json=body)
    assert preview.status_code == 200, preview.text
    proposal = preview.json()
    assert set(proposal) == {"review", "student_html", "original_student_html", "support_previews",
                             "original_student_description", "student_description"}
    assert "Outer ring" not in proposal["original_student_description"]
    assert "Outer ring" in proposal["student_description"]
    assert "3:00" not in proposal["original_student_description"] + proposal["student_description"]
    assert not proposal["support_previews"] and proposal["original_student_html"] != proposal["student_html"]
    assert all("3:00" not in proposal[field] for field in ("student_html", "original_student_html"))
    commit = {**body, "review": proposal["review"]}
    assert owner.post(url, json={**commit, "thread_id": thread}).status_code == 409
    saved = owner.post(url, json=commit)
    assert saved.status_code == 200, saved.text
    assert owner.post(url, json=commit).status_code == 409
    updated_id = saved.json()["assignment_id"]
    updated = owner.get(base + updated_id).json()
    assert updated["source_assignment_id"] == aid and updated["version"] == 2
    assert updated["student_html"] == proposal["student_html"] and "increases by five minutes" in updated["answer_key_html"]
    assert _sql("SELECT key_corrections FROM assignments WHERE assignment_id=%s", updated_id) == [(row["key_corrections"],)]
    assert owner.get(base + aid).json()["content_json"] == row["content_json"]
    assert updated["answer_key"] == owner.get(base + aid).json()["answer_key"]
    body["thread_id"] = thread
    review = owner.post(url, json=body).json()["review"]
    result = owner.post(url, json={**body, "review": review})
    assert result.status_code == 200, result.text
    new_id = result.json()["message"]["artifact_id"]
    assert new_id not in (aid, updated_id)
    assert result.json()["context"]["artifact_id"] == new_id
    assert owner.post(url, json={**body, "review": review}).status_code == 409
