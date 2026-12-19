"""Phase 90: Google Forms, Docs, Slides and Sheets where teachers make things.

A week of Next Week as a spreadsheet and as lesson plans (Excel and Word, and the same
files in Google Sheets and Google Docs), and Create reading "a Google Form quiz on ..."."""
from __future__ import annotations

import io
import json
import uuid
from datetime import date

import pytest

from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import google_exports, week_exports
from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401 (fixture)
from tests.test_office_exports import FakeGoogle, drive_on  # noqa: F401 (fixture)
from tests.test_print_for_class import _sql
from tests.test_scan_batches import _auth, _new_class, _register


def _plan_data(**extra):
    data = {
        "rationale": "From whole numbers to decimals.",
        "daily_plans": [
            {"day": "tue", "title": "Multiply by tenths", "standards": ["5.NBT.B.7"],
             "learning_objectives": ["I can multiply a decimal by a whole number."],
             "procedures": [{"phase": "Warm-up", "duration_minutes": 5, "description": "Count by 0.1",
                             "standards_addressed": ["5.NBT.B.7"]},
                            {"phase": "Guided Practice", "duration_minutes": "20", "description": "Area models",
                             "standards_addressed": ["5.NBT.B.7", "5.NBT.A.1"]}],
             "work_orders": [{"output_template_id": "worksheet"}]},
            {"day": "mon", "date": "2026-11-30", "title": "=Place value review", "topic": "place value to thousandths",
             "standards": ["5.NBT.A.1"], "procedures": [{"phase": "Exit Ticket", "duration_minutes": 5,
                                                          "description": "Two questions"}],
             "work_orders": [{"output_template_id": "exit_ticket"}]},
        ],
        "practice": [{"day": "tue", "site": "ixl", "site_name": "IXL", "what": "Multiply decimals by whole numbers",
                      "ref": "E.4"}],
        "generation_progress": {"assignments": [
            {"assignment_id": "a1", "day": "mon", "template": "exit_ticket", "title": "Place value check", "status": "complete"},
            {"assignment_id": "a2", "day": "tue", "template": "worksheet", "title": "Tenths", "status": "complete"},
            {"assignment_id": "a3", "day": "tue", "template": "worksheet", "title": "Tenths, easier", "status": "complete",
             "source_assignment_id": "a2"},
            {"assignment_id": "a4", "day": "tue", "template": "quiz_test", "title": "Broken", "status": "failed"},
        ]},
    }
    data.update(extra)
    return data


def _plan(**extra):
    return {"plan_id": "p1", "class_id": "c1", "week_start_date": date(2026, 11, 30), "plan_data": _plan_data(**extra)}


def _view():
    pdata = _plan_data()
    return week_exports.week_view(_plan(), {"name": "5th Math"}, pdata["generation_progress"]["assignments"],
                                  {"5.NBT.A.1": "Place value", "5.NBT.B.7": "Decimal operations"})


# ---------------------------------------------------------------------------
# The week's files
# ---------------------------------------------------------------------------
def test_the_week_holds_its_days_in_order_with_their_steps_materials_and_practice():
    view = _view()
    assert view["label"] == "Week of November 30, 2026" and view["title"] == "5th Math · Week of November 30, 2026"
    mon, tue = view["days"]
    assert (mon["day"], mon["date"], tue["day"], tue["date"]) == ("Monday", "2026-11-30", "Tuesday", "2026-12-01")
    assert tue["minutes"] == 25 and [s["minutes"] for s in tue["steps"]] == [5, 20]
    assert tue["materials"] == ["Worksheet: Tenths, easier"]          # the revision replaces its source; failed rows go
    assert mon["materials"] == ["Exit ticket: Place value check"]
    assert tue["practice"] == ["IXL: Multiply decimals by whole numbers (E.4)"]
    assert [s["code"] for s in view["standards"]] == ["5.NBT.A.1", "5.NBT.B.7"]
    assert view["standards"][1]["description"] == "Decimal operations"


def test_a_day_with_nothing_made_lists_what_is_planned():
    view = week_exports.week_view(_plan(), {"name": "5th Math"}, [])
    assert view["days"][0]["materials"] == ["Exit ticket (not made yet)"]


def test_the_spreadsheet_has_the_week_the_steps_and_the_standards():
    from openpyxl import load_workbook
    book = load_workbook(io.BytesIO(week_exports.week_xlsx(_view())))
    assert book.sheetnames == ["Week of November 30, 2026", "Lesson steps", "Standards"]
    week = book.worksheets[0]
    assert [c.value for c in week[1]][:4] == ["Day", "Date", "Lesson", "Topic"]
    assert week["A2"].value == "Monday" and week["C2"].value == "=Place value review"
    assert week["C2"].data_type == "s"                             # a title that starts like a formula stays text
    assert week["B2"].value.date() == date(2026, 11, 30) and week["G3"].value == 25
    steps = book["Lesson steps"]
    assert steps.max_row == 4 and steps["B3"].value == "Warm-up" and steps["C4"].value == 20
    assert book["Standards"]["B2"].value == "Place value"


def test_printed_days_start_together_and_unused_standard_columns_are_omitted():
    from docx import Document
    from docx.oxml.ns import qn
    view = _view()
    for day in view["days"]:
        day["standards"] = []
        for step in day["steps"]:
            step["standards"] = []
    view["standards"] = []
    doc = Document(io.BytesIO(week_exports.week_docx(view)))
    assert sum(bool(p.paragraph_format.page_break_before) for p in doc.paragraphs) == len(view["days"])
    for table in doc.tables:
        assert len(table.columns) == 3
        assert table.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None
        assert all(row._tr.trPr.find(qn("w:cantSplit")) is not None for row in table.rows)
    view["days"] = view["days"][:1]
    view["days"][0]["steps"][0]["standards"] = ["TEST-101"]
    doc = Document(io.BytesIO(week_exports.week_docx(view)))
    assert doc.tables[1].cell(1, 3).text == "TEST-101"
    assert not any(p.paragraph_format.page_break_before for p in doc.paragraphs)


def test_the_lesson_plans_are_a_document_with_a_heading_for_each_day():
    from docx import Document
    doc = Document(io.BytesIO(week_exports.week_docx(_view())))
    headings = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    assert headings[:3] == ["Week of November 30, 2026", "The week at a glance", "Monday, November 30, 2026"]
    assert "Tuesday, December 1, 2026" in headings and "Standards this week" in headings
    cells = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
    assert "Guided Practice" in cells and "Area models" in cells
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "I can multiply a decimal by a whole number." in text and "IXL: Multiply decimals" in text


def test_a_changed_week_has_a_new_fingerprint_and_file_names_are_safe():
    before = week_exports.fingerprint(_view())
    assert before == week_exports.fingerprint(_view())
    changed = week_exports.week_view(_plan(rationale="Another arc."), {"name": "5th Math"}, [])
    assert week_exports.fingerprint(changed) != before
    view = {**_view(), "class_name": 'Math: 5/6 "A"'}
    assert week_exports.file_name(view, "week") == "Math  5 6  A  - Week of Nov 30, 2026 - week"


# ---------------------------------------------------------------------------
# Downloads and Google, through the API
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def teachers():
    a, b = _register("weeka"), _register("weekb")
    return {"a": a, "b": b, "class_id": _new_class(a)}


def _stored_plan(teacher_id: str, class_id: str, data: dict) -> str:
    plan_id = str(uuid.uuid4())
    _sql("INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data) "
         "VALUES (%s::uuid, %s::uuid, %s::uuid, 'week', '2026-11-30', 'suggested', %s)",
         plan_id, class_id, teacher_id, json.dumps(data))
    return plan_id


def test_the_week_downloads_for_its_owner_only(teachers):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    a, b = teachers["a"], teachers["b"]
    plan_id = _stored_plan(a["teacher_id"], teachers["class_id"], _plan_data())
    client = TestClient(app)
    sheet = client.get(f"/api/v1/next-week/{plan_id}/week.xlsx", headers=_auth(a))
    assert sheet.status_code == 200 and sheet.headers["content-type"] == week_exports.XLSX_MIME
    assert "lesson plans" not in sheet.headers["content-disposition"] and ".xlsx" in sheet.headers["content-disposition"]
    word = client.get(f"/api/v1/next-week/{plan_id}/week.docx", headers=_auth(a))
    assert word.status_code == 200 and word.headers["content-type"] == week_exports.DOCX_MIME
    assert client.get(f"/api/v1/next-week/{plan_id}/week.xlsx", headers=_auth(b)).status_code == 404


def test_the_week_saves_to_google_once_and_again_when_it_changes(teachers, drive_on, monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    monkeypatch.setattr(google_exports, "drive_subject", lambda _teacher: "subject-week")
    a, b = teachers["a"], teachers["b"]
    plan_id = _stored_plan(a["teacher_id"], teachers["class_id"], _plan_data())
    client = TestClient(app)

    sheet = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "sheet", "plan_id": plan_id})
    assert sheet.status_code == 200, sheet.text
    assert sheet.json()["existing"] is False
    assert b"application/vnd.google-apps.spreadsheet" in drive_on.calls[-1][2]["content"]
    again = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "sheet", "plan_id": plan_id})
    assert again.json()["existing"] is True and again.json()["url"] == sheet.json()["url"]

    doc = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "doc", "plan_id": plan_id})
    assert doc.status_code == 200 and doc.json()["existing"] is False
    assert b"application/vnd.google-apps.document" in drive_on.calls[-1][2]["content"]

    _sql("UPDATE lesson_plans SET plan_data = jsonb_set(plan_data, '{rationale}', '\"A new arc\"') WHERE plan_id = %s::uuid",
         plan_id)
    changed = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "sheet", "plan_id": plan_id})
    assert changed.json()["existing"] is False and changed.json()["url"] != sheet.json()["url"]

    rows = _sql("SELECT kind, variant, class_id::text FROM google_exports WHERE plan_id = %s::uuid ORDER BY created_at", plan_id)
    assert [tuple(r) for r in rows] == [("sheet", "week", teachers["class_id"]), ("doc", "week", teachers["class_id"]),
                                        ("sheet", "week", teachers["class_id"])]
    stranger = client.post("/api/v1/google-exports", headers=_auth(b), json={"kind": "sheet", "plan_id": plan_id})
    assert stranger.status_code == 404
    form = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "form", "plan_id": plan_id})
    assert form.status_code == 409 and form.json()["detail"]["code"] == "unavailable"


def test_an_empty_week_is_not_saved(teachers, drive_on, monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    monkeypatch.setattr(google_exports, "drive_subject", lambda _teacher: "subject-week")
    a = teachers["a"]
    plan_id = _stored_plan(a["teacher_id"], teachers["class_id"], {"daily_plans": []})
    r = TestClient(app).post("/api/v1/google-exports", headers=_auth(a), json={"kind": "doc", "plan_id": plan_id})
    assert r.status_code == 409 and "no lessons" in r.json()["detail"]["message"]


# ---------------------------------------------------------------------------
# Create reads a Google request
# ---------------------------------------------------------------------------
def test_google_words_are_read_and_taken_off_the_message():
    assert orch.google_target_from_text("A Google Form quiz on fractions") == "form"
    assert orch.google_target_from_text("put it in google slides") == "slides"
    assert orch.google_target_from_text("as a Google Doc") == "doc"
    assert orch.google_target_from_text("a form for my class") is None
    assert orch.strip_google_words("Google Form quiz on fractions") == "quiz on fractions"
    assert orch.strip_google_words("multiply decimals as a Google Doc") == "multiply decimals"
    assert orch.only_google_request("make this a Google Form") is True
    assert orch.only_google_request("save it to google docs please") is True
    assert orch.only_google_request("Google Form quiz on fractions") is False


@pytest.fixture
def google_on(monkeypatch):
    from src.lms_agents.tools import google_connections
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")


def test_create_enqueues_worksheet_artwork_only_when_chosen(world):
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    choice = next(a for a in first["message"]["actions"] if a.get("illustrate_worksheet"))
    turn(thread_id=first["thread_id"], action="make", template_id=choice["template_id"], illustrate_worksheet=True)
    order = world["enqueued"][-1][1]
    assert order["output_template_id"] == "worksheet" and order["illustrate_worksheet"] is True
    turn(thread_id=first["thread_id"], action="make", template_id="worksheet")
    assert "illustrate_worksheet" not in world["enqueued"][-1][1]


def test_a_google_form_quiz_request_finds_a_quiz_and_remembers_google(world, google_on):
    out = turn(message="Google Form quiz on comparing fractions", class_id=CLASS_ID)
    msg = out["message"]
    assert msg["kind"] == "make" and world["enqueued"][0][1]["output_template_id"] == "quiz_test"
    assert "tap Google Form above the sheet" in msg["text"]
    ctx = world["threads"][out["thread_id"]]["context"]
    assert ctx["google"] == "form" and ctx["topic"] == "comparing fractions"
    made = turn(thread_id=out["thread_id"], action="make")
    assert made["message"]["kind"] == "make" and "tap Google Form" in made["message"]["text"]
    assert world["enqueued"][1][1]["output_template_id"] == "quiz_test"


def test_the_page_choice_rides_along_and_a_named_format_still_wins(world, google_on):
    out = turn(message="exit ticket on comparing fractions", class_id=CLASS_ID, google="form")
    assert world["enqueued"][0][1]["output_template_id"] == "exit_ticket"
    assert world["threads"][out["thread_id"]]["context"]["google"] == "form"
    # Google Slides means slides, never a worksheet first (Phase 130): Lulia asks which kind
    slides = turn(message="comparing fractions", class_id=CLASS_ID, google="slides")
    assert [a["template_id"] for a in slides["message"]["actions"]] == ["slide_deck", "student_slides"]
    made = turn(thread_id=slides["thread_id"], action="make", template_id="slide_deck")
    assert "tap Google Slides above them" in made["message"]["text"]


def test_a_new_topic_without_google_leaves_the_google_choice_behind(world, google_on):
    first = turn(message="Google Form quiz on comparing fractions", class_id=CLASS_ID)
    later = turn(thread_id=first["thread_id"], message="adding decimals")
    assert "google" not in world["threads"][later["thread_id"]]["context"]
    assert "Google" not in later["message"]["text"]


def test_make_this_a_google_form_is_one_button_and_never_an_edit(world, google_on):
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    tid = first["thread_id"]
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    world["threads"][tid]["artifact_ids"].append(ARTIFACT_ID)
    world["threads"][tid]["context"]["artifact_id"] = ARTIFACT_ID
    out = turn(thread_id=tid, message="make this a Google Form")
    msg = out["message"]
    assert msg["kind"] == "google" and world["refined"] == []
    assert msg["actions"] == [{"type": "google", "kind": "form", "assignment_id": ARTIFACT_ID,
                               "label": "Make the Google Form", "primary": True}]
    still = turn(thread_id=tid, message="put it in google docs")
    assert still["message"]["actions"][0]["kind"] == "doc"


def test_google_slides_of_a_sheet_makes_the_slides_first(world, google_on, monkeypatch):
    from src.lms_agents.tools import deck_generator
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    tid = first["thread_id"]
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    world["threads"][tid]["artifact_ids"].append(ARTIFACT_ID)
    world["threads"][tid]["context"]["artifact_id"] = ARTIFACT_ID
    deck_id = str(uuid.uuid4())

    def _deck(source, teacher, client=None, student_support=None):
        world["artifacts"][deck_id] = _artifact("complete", assignment_id=deck_id, output_template_id="slide_deck")
        return {"applied": True, "assignment_id": deck_id, "version": 2, "summary": "6 slides."}
    monkeypatch.setattr(deck_generator, "make_deck", _deck)
    saved = turn(thread_id=tid, message="save this to Google Slides")
    assert saved["message"]["kind"] == "google"
    assert saved["message"]["actions"][0]["kind"] == "student_slides"
    assert saved["message"]["actions"][0]["assignment_id"] == ARTIFACT_ID
    asked = turn(thread_id=tid, message="google slides")
    assert asked["message"]["kind"] == "clarify" and [a["type"] for a in asked["message"]["actions"]] == ["slides", "student_slides"]
    out = turn(thread_id=tid, message="make a google slides presentation of this")
    assert out["message"]["kind"] == "slides" and out["message"]["artifact_id"] == deck_id
    assert "Google Slides above them puts them in your Drive" in out["message"]["text"]
    on_deck = turn(thread_id=tid, message="make this a google doc")
    assert on_deck["message"]["kind"] == "info" and on_deck["message"]["actions"][0]["kind"] == "slides"


def test_without_a_topic_lulia_asks_for_one(world, google_on):
    out = turn(message="a google form", class_id=CLASS_ID)
    assert out["message"]["kind"] == "clarify" and "Google Form quiz" in out["message"]["text"]
    assert world["threads"][out["thread_id"]]["context"]["google"] == "form"


def test_with_google_switched_off_lulia_says_so(world, monkeypatch):
    from src.lms_agents.tools import google_connections
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: False)
    out = turn(message="Google Form quiz on comparing fractions", class_id=CLASS_ID)
    assert "Google is not switched on here" in out["message"]["text"]
    assert "google" not in world["threads"][out["thread_id"]]["context"]
