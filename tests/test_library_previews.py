"""The private Library previews a saved student question. No storage, QR codes, grading data or copied HTML."""
import base64
import io
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from psycopg2.extras import Json

from src.lms_agents.main import app
from src.lms_agents.tools import auth, library_previews
from src.lms_agents.tools.roster_privacy import Roster
from tests.test_created_library import _classes
from tests.test_print_for_class import _sql
from tests.test_scan_batches import _new_assignment

WORK = "/api/v1/library/work"
ROUTE = WORK + "/previews"


def _native(teacher, classroom, template="worksheet", *, prompt="Draw a line.", visual=None, **extra):
    aid = _new_assignment(teacher, classroom, template=template, html="<b>PRIVATE QR CODE</b>")
    order = {"teacher_id": teacher, "class_id": classroom, "output_template_id": template, **extra}
    first = {"question_number": 1, "question_text": prompt, "answer": "PRIVATE ANSWER", "visual": visual,
             "explanation": "PRIVATE STEP", "notes": "PRIVATE NOTE", "generated_image": "PRIVATE FILE"}
    content = {"questions": [first, {"question_number": 2, "question_text": "PRIVATE SECOND"}],
               "answer_key": ["PRIVATE ANSWER"], "deck": {"practice_notes": {"1": "PRIVATE NOTES"}}}
    _sql("UPDATE assignments SET renderer='python', status='complete', version=2, content_json=%s, work_order=%s "
         "WHERE assignment_id=%s", Json(content), Json(order), aid)
    return aid


def test_previews_are_private_to_original_owner_class_and_unfiled_scope(monkeypatch):
    teacher, other, room, second, foreign = _classes()
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: teacher)
    client = TestClient(app)
    quiz = _native(teacher, room, "quiz_test", prompt="3 + 4 = ____")
    reused = _native(teacher, second)
    unfiled = _native(teacher, None)
    outside = _native(other, foreign)
    _sql("INSERT INTO assignment_reuses (assignment_id, class_id) VALUES (%s, %s)", reused, room)
    items = client.get(WORK, params={"class_id": room}).json()["items"]
    assert {r["id"]: r["preview_candidate"] for r in items} == {quiz: True, reused: False}
    ids = [quiz, reused, unfiled, outside, str(uuid4()), quiz]
    response = client.get(ROUTE, params={"class_id": room, "ids": ids})
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    assert response.json() == {"items": [{"id": quiz, "version": 2, "prompt": "3 + 4 = ____"}]}
    assert client.get(ROUTE, params={"ids": ids}).json()["items"] == [
        {"id": unfiled, "version": 2, "prompt": "Draw a line."}]
    assert client.get(ROUTE, params={"class_id": foreign, "ids": ids}).status_code in (403, 404)
    assert client.get(ROUTE, params={"ids": [quiz] * (library_previews.BATCH + 1)}).status_code == 422
    assert client.get(ROUTE, params={"class_id": room}).status_code == 422
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: other)
    assert client.get(ROUTE, params={"class_id": foreign, "ids": [quiz, unfiled]}).json() == {"items": []}
    assert client.get(ROUTE, params={"ids": [unfiled]}).json() == {"items": []}


def test_private_plan_preview_requires_current_approval_even_after_completion(monkeypatch):
    teacher, _, room, _, _ = _classes()
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: teacher)
    client = TestClient(app)
    aid = _native(teacher, room)
    plan = str(uuid4())
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, status, plan_data)
            VALUES (%s, %s, %s, 'week', 'complete', '{}')""", plan, room, teacher)
    _sql("UPDATE assignments SET plan_id=%s WHERE assignment_id=%s", plan, aid)
    params = {"ids": [aid], "class_id": room}
    assert client.get(ROUTE, params=params).json() == {"items": []}
    _sql("UPDATE lesson_plans SET approved_at=NOW() WHERE plan_id=%s", plan)
    assert client.get(ROUTE, params=params).json()["items"] == [
        {"id": aid, "version": 2, "prompt": "Draw a line."}]
    _sql("UPDATE lesson_plans SET approved_at=NULL WHERE plan_id=%s", plan)
    assert client.get(ROUTE, params=params).json() == {"items": []}


def test_native_print_and_slides_show_only_student_visible_marks(monkeypatch):
    teacher, _, room, _, _ = _classes()
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: teacher)
    client = TestClient(app)
    def clock(time):
        return _native(teacher, room, "slide_deck", prompt="Draw both hands.", visual={
            "type": "clock", "time": time, "hands": "none", "reveal": True, "label": "PRIVATE CLOCK"})
    a, b = clock("2:43"), clock("9:15")
    table = _native(teacher, room, delivery="student_slides", prompt="Which pot is heavier?", visual={
        "type": "data_table", "headers": ["Pot", "Mass (g)"],
        "rows": [{"Pot": "A", "Mass (g)": 30, "answer": "PRIVATE COLUMN"}, ["B", 31]]})
    response = client.get(ROUTE, params={"ids": [a, b, table], "class_id": room})
    assert "PRIVATE" not in response.text and "9:15" not in response.text and "2:43" not in response.text
    items = {r["id"]: r for r in response.json()["items"]}
    assert items[table]["table"] == [["Pot", "Mass (g)"], ["A", "30"], ["B", "31"]]
    assert "No short hand. No long hand." in items[a]["alt"]
    assert items[a]["png"] == items[b]["png"]
    with Image.open(io.BytesIO(base64.b64decode(items[a]["png"], validate=True))) as image:
        assert image.format == "PNG" and image.width <= 480 and image.height <= 240
        assert image.convert("L").getextrema()[0] < 125


def test_unknown_personal_incomplete_or_non_native_materials_keep_icons(monkeypatch):
    teacher, _, room, second, _ = _classes()
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: teacher)
    client = TestClient(app)
    ids = [_native(teacher, room, **kw) for kw in (
        {"week_version_profile": "support"}, {"student_id": str(uuid4())}, {"template": "teacher_guide"},
        {"qr_code": "private"}, {"source": "unknown"}, {"class_game_id": "game"},
    )]
    for fragment in ("status='generating'", "renderer='other'", "work_order_id='ACCOM-profile'",
                     "visibility='public'", """file_paths='{"source":"custom","student_html":"hidden"}'::jsonb"""):
        aid = _native(teacher, room)
        _sql(f"UPDATE assignments SET {fragment} WHERE assignment_id=%s", aid)
        ids.append(aid)
    aid = _native(teacher, room)
    _sql("UPDATE assignments SET work_order=jsonb_set(work_order,'{class_id}',%s::jsonb) WHERE assignment_id=%s",
         Json(second), aid)
    ids.append(aid)
    response = client.get(ROUTE, params={"ids": ids, "class_id": room})
    assert response.status_code == 200 and response.json() == {"items": []}


def test_preview_declines_names_markup_answer_lines_and_untrusted_visual_sources():
    roster = Roster([{"student_id": "mock", "class_id": "room", "display_name": "Fictional Larston"}])
    row = {"id": "sheet", "version": 1, "visual": None, "prompt": "How many equal parts?"}
    for prompt in ("What did Larston see?", "STUDENT_1_3", "student_1_3", "Teacher only", "Answer: 8",
                   "answer_key", "correct_answer", "Teacher’s key",
                   "student@example.test", "https://example.test", "<b>word</b>", {"answer": "hidden"}):
        assert library_previews._sample({**row, "prompt": prompt}, roster) is None
    for visual in (
        {"type": "data_table", "headers": ["Label"], "rows": [["Larston"]]},
        {"type": "data_table", "headers": ["Label"], "rows": [[{"answer": "hidden"}]]},
        {"type": "data_table", "headers": ["Label"], "rows": [["A", "hidden"]]},
        {"type": "word_box", "word": "Larston"}, {"type": "fraction_bar", "numerator": {"answer": "hidden"}},
        {"type": "file_picture", "data": "hidden"}, {"type": "science_drawing", "image": "hidden"},
        {"type": "unknown"}, {"type": "clock", "hide_labels": True}, {"type": "flowchart"},
    ):
        assert library_previews._sample({**row, "visual": visual}, roster) is None


def test_first_teaching_slide_needs_no_practice_questions_or_extra_request(monkeypatch):
    teacher, other, room, second, foreign = _classes()
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: teacher)
    client = TestClient(app)
    title = "Reading a row"
    bullets = ["Find the garden name.", "Read across to the width."]
    table = dict(type="data_table", headers=["Garden", "Width"], rows=[["Oak", 5]])

    def deck(owner=teacher, scope=room, *, approved=True, **changes):
        aid = _native(owner, scope, "slide_deck", deck_from="topic")
        intro = dict(title=title, bullets=bullets, visual=table, notes="PRIVATE NOTES")
        intro.update(changes)
        content = dict(questions=[], deck=dict(meta={"from": "topic"}, teach=[intro, {"title": "PRIVATE LATER"}],
                                               worked_example={"solution": "PRIVATE SOLUTION"}))
        _sql("UPDATE assignments SET content_json=%s,qa_report=%s WHERE assignment_id=%s",
             Json(content), Json({"approved": approved}), aid)
        return aid

    sample = deck()
    response = _native(teacher, room, prompt="Trace both paths.", delivery="student_slides",
                       visual=dict(type="rectangle_grid", columns=7, rows=5, name="Oak", boundary_arrows=True,
                                   notes="PRIVATE GRID NOTE"))
    ids = [sample, response, deck(teacher, second), deck(other, foreign), deck(approved=False),
           deck(teacher_only=True), deck(student_name="PRIVATE"), deck(bullets=["Step", "Answer: 5"]),
           deck(bullets=["Look", {"notes": "PRIVATE"}]), deck(title="PRIVATE <script>"),
           deck(visual={"type": "file_picture"}), deck(bullets=["Word"] * 5)]
    result = client.get(ROUTE, params={"class_id": room, "ids": ids})
    assert result.status_code == 200 and "PRIVATE" not in result.text
    found = {row["id"]: row for row in result.json()["items"]}
    assert set(found) == {sample, response}
    assert found[sample] == dict(id=sample, prompt=title, bullets=bullets, version=2,
                                 table=[["Garden", "Width"], ["Oak", "5"]])
    assert "Arrows point right" in found[response]["alt"]
    with Image.open(io.BytesIO(base64.b64decode(found[response]["png"], validate=True))) as img:
        assert img.format == "PNG" and img.width <= 480 and img.height <= 240
    # Presence of a teaching excerpt must never bypass the exclusions for personal copies.
    _sql("UPDATE assignments SET content_json=jsonb_set(content_json,'{questions}',%s::jsonb) WHERE assignment_id=%s",
         Json([{"student_name": "PRIVATE", "question_text": "Who am I?"}]), sample)
    assert client.get(ROUTE, params={"class_id": room, "ids": [sample]}).json() == {"items": []}


def test_diagram_marks_and_teaching_bullets_are_scoped_to_students():
    roster = Roster([{"student_id": "mock", "class_id": "room", "display_name": "Fictional Larston"}])
    grid = dict(type="rectangle_grid", columns=6, rows=3, name="Oak", unmarked=True)
    row = dict(id="sheet", version=1, visual=grid, prompt="Compare the rows.")
    assert "unmarked" in library_previews._sample(row, roster)["alt"]
    count = library_previews._sample({**row, "visual": {**grid, "count_rows": True}}, roster)
    assert "4 horizontal" in count["alt"] and "3 rows" not in count["alt"]
    for change in (dict(name="Larston"), dict(compare="Larston", other_columns=5, other_rows=3),
                   dict(unmarked="true"), dict(edge_dots=True), dict(teacher_only=True)):
        assert library_previews._sample({**row, "visual": {**grid, **change}}, roster) is None
    for bullets in (None, [], ["Larston", "Other"], ["Text", "x" * 181], ["Text", "Teacher notes"]):
        assert library_previews._sample({**row, "teaching": True, "bullets": bullets}, roster) is None
    table = {"type": "data_table", "headers": ["Prompt", "Answers"], "rows": [["A", "PRIVATE"]]}
    assert library_previews._sample({**row, "visual": table}, roster) is None
