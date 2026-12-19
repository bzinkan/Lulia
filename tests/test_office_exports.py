"""Word, Excel and PowerPoint files, and saving them (or a Form) to Google Drive."""
from __future__ import annotations

import io
import json
import uuid

import httpx
import pytest
from cryptography.fernet import Fernet

from src.lms_agents.tools import assignment_docx, assignment_pptx, google_exports, office_sheets
from src.lms_agents.tools.assignment_docx import DocxUnavailable, build_docx_bytes, sheet_parts
from src.lms_agents.tools.google_exports import _choice_answer, form_plan
from src.lms_agents.tools.slide_html_builder import deck_slides
from tests.test_print_for_class import _sql
from tests.test_scan_batches import API, _auth, _new_class, _register


def _questions():
    return [
        {"question_number": 1, "question_text": "Which word starts with /m/?", "options": ["dog", "map"], "answer": "map"},
        {"question_number": 2, "question_text": "Circle the cat.",
         "visual": {"type": "picture_choice", "options": ["cat", "sun"], "words": False}, "answer": "cat"},
        {"question_number": 3, "question_text": "Explain why the sun looks small.", "answer": "It is far away from Earth, so it looks small."},
        {"question_number": 4, "question_text": "What is 6 + 6?", "answer": "12"},
    ]


def _row(template="worksheet", questions=None, **extra):
    key = {"answer_key": [
        {"question_number": 1, "correct_answer": "B", "points": 1},
        {"question_number": 4, "correct_answer": "12", "points": 2, "acceptable_alternatives": ["twelve"]},
    ]}
    content = {"title": "Sounds and Sums", "instructions": "Do your best.", "questions": questions or _questions(),
               "scaffolds": {"self_check_prompt": "Did I check my work?"}}
    content.update(extra.pop("content", {}))
    return {"title": "Sounds and Sums", "version": 2, "output_template_id": template, "design_theme": "retro_earth",
            "content_json": content, "work_order": {"grade_level": "7", "subject": "Math", "output_template_id": template},
            "answer_key": key, "key_corrections": {"4": "13"}, **extra}


def _text_of(data: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts += [cell.text for cell in row.cells]
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------
def test_word_drawing_response_keeps_space_above_the_footer():
    from docx import Document
    row = _row(questions=[dict(question_number=1, question_type="short_answer",
                               question_text="Sketch a garden of 21 square meters.")],
               content={"scaffolds": {}}, key_corrections={})
    assert sheet_parts(row, "student")["groups"][0]["questions"][0]["write_lines"] >= 4
    doc = Document(io.BytesIO(assignment_docx.build_docx_bytes(row, "student", pictures=False)))
    section = doc.sections[0]
    assert section.bottom_margin.inches - section.footer_distance.inches >= 0.49
    start = next(i for i, p in enumerate(doc.paragraphs) if "Sketch a garden" in p.text)
    assert [p.paragraph_format.keep_with_next for p in doc.paragraphs[start:start + 5]] == [
        True, True, True, True, None]
    assert ".w3" in assignment_docx.docx_key("garden", row, "student")


def test_the_word_file_holds_the_sheet_and_the_key_only_on_the_key():
    student = sheet_parts(_row(), "student")
    questions = student["groups"][0]["questions"]
    assert [q["write_lines"] for q in questions] == [1, 0, 4, 1]        # pictures to circle, then a written explanation
    assert all(q["answer"] == "" for q in questions)
    key = sheet_parts(_row(), "teacher")
    answers = [q["answer"] for q in key["groups"][0]["questions"]]
    assert answers[0] == "B" and answers[3] == "13"                     # the teacher's key fix wins
    assert key["kicker"] == "Answer Key"

    text = _text_of(build_docx_bytes(_row(), "student", pictures=False))
    assert "Sounds and Sums" in text and "Name" in text and "Answer:" not in text and "Did I check my work?" in text
    keyed = _text_of(build_docx_bytes(_row(), "teacher", pictures=False))
    assert "Answer: 13" in keyed and "Answer: 12" not in keyed
    assert "Sounds and Sums - Answer Key" in keyed


@pytest.mark.parametrize("mode", ["questions_only", "tutorial", "reading"])
def test_student_support_in_word_and_forms_keeps_the_questions_source(mode):
    intro = "Three equal groups of four make twelve."
    source = "The garden has five rows of six plants."
    row = _row(content={"student_support": mode, "student_intro": intro, "passage": {"text": source}})
    document = _text_of(build_docx_bytes(row, "student", pictures=False))
    plan = form_plan(row)
    descriptions = [item.get("description", "") for item in plan["items"]]
    expected = 0 if mode == "questions_only" else 1
    assert document.count(intro) == descriptions.count(intro) == expected
    assert source in document and any(source in text for text in descriptions)
    assert plan["graded"] + plan["manual"] == len(row["content_json"]["questions"])


def test_a_quiz_carries_points_and_a_score_line():
    parts = sheet_parts(_row("quiz_test"), "student")
    assert [q["points"] for q in parts["groups"][0]["questions"]] == [1.0, 1.0, 1.0, 2.0]
    assert parts["score_total"] == 5
    assert "/ 5" in _text_of(build_docx_bytes(_row("quiz_test"), "student", pictures=False))


def test_a_packet_deals_its_nights_and_a_study_guide_keeps_its_sections():
    questions = [{"question_number": n, "question_text": f"Question {n}", "answer": str(n),
                  "standard_code": "6.RP.A.1" if n <= 5 else "6.RP.A.3"} for n in range(1, 11)]
    glossary = {"6.RP.A.1": "Ratios compare two amounts.", "6.RP.A.3": "Use ratios to solve problems."}
    packet = sheet_parts(_row("homework_packet", questions, content={"standards_glossary": glossary}), "student")
    assert [g["heading"] for g in packet["groups"]] == ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday Review"]
    assert packet["signature"] and packet["before"][0]["title"] == "This week we are learning"

    scaffolds = {"vocabulary_box": [{"term": "ratio", "definition": "a comparison", "standard_code": "6.RP.A.1"}],
                 "worked_examples": [{"standard_code": "6.RP.A.3", "problem": "2:3 = 4:?", "steps": ["Double"], "answer": "6"}]}
    guide = sheet_parts(_row("study_guide", questions, content={"standards_glossary": glossary, "scaffolds": scaffolds}), "student")
    first, second = guide["groups"]
    assert first["heading"] == "6.RP.A.1: Ratios compare two amounts." and first["boxes"][0]["title"] == "Words to Know"
    assert second["boxes"][0]["title"] == "How to" and len(second["questions"]) == 5


def test_task_cards_end_with_a_recording_sheet_for_students():
    text = _text_of(build_docx_bytes(_row("task_cards"), "student", pictures=False))
    assert "Card 1" in text and "Recording Sheet" in text and "My answer" in text
    assert "Recording Sheet" not in _text_of(build_docx_bytes(_row("task_cards"), "teacher", pictures=False))


def test_a_fixed_copy_a_deck_or_an_activity_has_no_word_file():
    with pytest.raises(DocxUnavailable):
        sheet_parts({**_row(), "content_json": {"title": "Shelf copy"}})
    for template in ("slide_deck", "label_diagram"):
        with pytest.raises(DocxUnavailable):
            sheet_parts(_row(template))


def test_a_key_fix_gets_its_own_cached_file():
    plain = assignment_docx.docx_key("a1", {**_row(), "key_corrections": {}}, "teacher")
    fixed = assignment_docx.docx_key("a1", _row(), "teacher")
    assert plain != fixed and plain.startswith("assignments/a1/v2/teacher.w")


# ---------------------------------------------------------------------------
# PowerPoint you can edit
# ---------------------------------------------------------------------------
def _deck_row():
    content = {
        "title": "Food Webs", "questions": [
            {"question_number": 1, "question_text": "Which is the producer?", "answer": "Grass"},
            {"question_number": 2, "question_text": "Which way does the arrow point?", "answer": "To the eater"}],
        "scaffolds": {"vocabulary_box": [{"term": "producer"}], "self_check_prompt": "Trace one food to the sun."},
        "deck": {"title": "Food Webs", "objective": "I can follow energy in a food web.", "meta": {"grade": "5"},
                 "teach": [{"title": "Producers", "bullets": ["Plants make food."], "notes": "Point at the grass."},
                           {"title": "Arrows", "bullets": ["Arrows show energy."]}],
                 "worked_example": {"problem": "Trace a carrot.", "steps": ["Sun", "Carrot"], "answer": "Sun -> carrot"},
                 "practice_notes": {"1": "Ask why."}},
    }
    return {"title": "Food Webs - Slides", "version": 1, "output_template_id": "slide_deck", "design_theme": "retro_earth",
            "content_json": content, "work_order": {"grade_level": "5", "subject": "Science"}}


@pytest.mark.parametrize("teacher", [False, True])
def test_the_editable_deck_has_the_picture_decks_slides_in_the_same_order(teacher):
    row = _deck_row()
    work_order = assignment_pptx.deck_work_order(row)
    outline = assignment_pptx.deck_outline(row["content_json"], work_order, teacher=teacher)
    pictures = deck_slides(row["content_json"], work_order, teacher=teacher)
    assert [s["kind"] for s in outline] == [s["kind"] for s in pictures]
    assert [s["notes"] for s in outline] == [s["notes"] for s in pictures]

    from pptx import Presentation
    data, count = assignment_pptx.build_editable_pptx_bytes(row, "teacher" if teacher else "student", pictures=False)
    deck = Presentation(io.BytesIO(data))
    assert count == len(deck.slides) == len(outline)
    words = " ".join(shape.text_frame.text for slide in deck.slides for shape in slide.shapes if shape.has_text_frame)
    assert "I can follow energy in a food web." in words and "Which is the producer?" in words
    assert ("Answer: Grass" in words) is teacher and ("Your answer" in words) is not teacher
    notes = [s.notes_slide.notes_text_frame.text for s in deck.slides if s.has_notes_slide]
    assert ("Point at the grass." in notes) is teacher


def test_only_a_deck_has_a_powerpoint():
    with pytest.raises(assignment_pptx.PptxUnavailable):
        assignment_pptx.build_editable_pptx_bytes(_row(), "student", pictures=False)


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
def test_the_gradebook_workbook_keeps_numbers_as_numbers_and_names_as_text():
    from openpyxl import load_workbook
    head = ["Class number", "Student", "Quiz (Nov 3, 4 pts)", "Total earned", "Total possible", "Percent"]
    rows = [[1, "=HYPERLINK(\"x\")", 3.0, 3.0, 4.0, 75.0], [2, "Ben", None, None, None, None]]
    ws = load_workbook(io.BytesIO(office_sheets.gradebook_xlsx("5th: Math?", head, rows))).active
    assert ws.title == "5th Math"
    assert [c.value for c in ws[1]] == head
    assert ws["B2"].value == "=HYPERLINK(\"x\")" and ws["B2"].data_type == "s"
    assert ws["C2"].value == 3 and ws["F2"].value == 75 and ws["C3"].value is None


def test_the_class_list_workbook_is_in_class_number_order():
    from openpyxl import load_workbook
    roster = [{"class_number": 12, "display_name": "Sam"}, {"class_number": 3, "display_name": "Ava"},
              {"class_number": 7, "display_name": ""}]
    ws = load_workbook(io.BytesIO(office_sheets.class_list_xlsx("Science", roster))).active
    assert [(r[0].value, r[1].value) for r in ws.iter_rows(min_row=2)] == [(3, "Ava"), (7, None), (12, "Sam")]


def test_the_csv_gradebook_reads_as_it_did():
    from datetime import datetime
    from src.lms_agents.routers.class_folder import gradebook_csv
    roster = [{"student_id": "s1", "class_number": 1, "display_name": "Ava"},
              {"student_id": "s2", "class_number": 2, "display_name": "=cmd"}]
    papers = [{"student_id": "s1", "assignment_id": "a", "title": "Adding", "created_at": datetime(2026, 11, 3),
               "earned": 3, "possible": 4}]
    lines = gradebook_csv(roster, papers).lstrip("﻿").splitlines()
    assert lines == ["Class number,Student,\"Adding (Nov 3, 4 pts)\",Total earned,Total possible,Percent",
                     "1,Ava,3,3,4,75.0", "2,'=cmd,,,,"]


# ---------------------------------------------------------------------------
# A quiz as a Google Form, without Google
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("answer,expected", [
    ("B", "government"), ("b) government", "government"), ("government", "government"),
    ("The answer is government.", "government"), ("C. courts", "courts"),
    ("C. laws", None),                     # the letter and the words disagree: the teacher decides
    ("", None),
])
def test_the_key_names_one_choice_or_none(answer, expected):
    assert _choice_answer(["laws", "government", "courts"], answer) == expected


def test_the_form_plan_marks_what_it_can_and_leaves_the_rest_to_the_teacher():
    passage = {"title": "The Sun", "text": "The sun is a star.\n\nIt is far away.", "source": "Lulia"}
    plan = form_plan(_row(content={"passage": passage}, key_corrections={}))
    items = plan["items"]
    assert items[0]["title"] == "Your name"
    assert items[1]["title"] == "The Sun" and "1. The sun is a star." in items[1]["description"]
    choice = items[2]["questionItem"]["question"]
    assert choice["grading"]["correctAnswers"]["answers"] == [{"value": "map"}]
    hidden_words = items[3]["questionItem"]["question"]                  # pictures whose words the sheet hides
    assert "choiceQuestion" not in hidden_words
    explain = items[4]["questionItem"]["question"]
    assert explain["textQuestion"]["paragraph"] is True and "correctAnswers" not in explain["grading"]
    short = items[5]["questionItem"]["question"]["grading"]
    assert short["pointValue"] == 2 and short["correctAnswers"]["answers"] == [{"value": "12"}, {"value": "twelve"}]
    assert plan["pictures"] == [(3, _questions()[1]["visual"])]
    assert (plan["graded"], plan["manual"]) == (3, 1)
    # A key the teacher fixed: only the fixed answer counts, never the old alternatives.
    fixed = form_plan(_row())["items"][4]["questionItem"]["question"]["grading"]["correctAnswers"]["answers"]
    assert fixed == [{"value": "13"}]


# ---------------------------------------------------------------------------
# Through the API
# ---------------------------------------------------------------------------
def _stored(teacher_id: str, row: dict, class_id: str | None = None) -> str:
    aid = str(uuid.uuid4())
    _sql("INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, "
         "content_json, work_order, answer_key, status, version) VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, 'print', "
         "%s, %s, %s, 'complete', %s)",
         aid, teacher_id, class_id, row["title"], row["output_template_id"], json.dumps(row["content_json"]),
         json.dumps(row["work_order"]), json.dumps(row.get("answer_key") or {}), row["version"])
    return aid


@pytest.fixture(scope="module")
def owner():
    a, b = _register("officea"), _register("officeb")
    return {"a": a, "b": b, "class_id": _new_class(a)}


def test_the_word_file_downloads_for_its_owner_only(owner):
    a, b = owner["a"], owner["b"]
    aid = _stored(a["teacher_id"], {**_row(), "answer_key": {"answer_key": []}}, owner["class_id"])
    r = httpx.get(f"{API}/api/v1/assignments/{aid}/docx", params={"variant": "teacher", "download": 1}, headers=_auth(a), timeout=60)
    assert r.status_code == 200, r.text
    url = r.json()["docx_url"]
    assert "/api/v1/assignments/files/" in url and aid not in url
    downloaded = httpx.get(url, headers=_auth(a), timeout=30)
    assert downloaded.status_code == 200 and downloaded.content.startswith(b"PK")
    assert ".docx" in downloaded.headers["content-disposition"]
    assert httpx.get(url, headers=_auth(b), timeout=15).status_code in (403, 404)
    assert httpx.get(url, timeout=15).status_code in (401, 403, 404)
    assert httpx.get(f"{API}/api/v1/assignments/{aid}/docx", headers=_auth(b), timeout=30).status_code == 403
    deck = _stored(a["teacher_id"], _deck_row())
    assert httpx.get(f"{API}/api/v1/assignments/{deck}/docx", headers=_auth(a), timeout=30).status_code == 409


def test_the_class_workbooks_download_for_the_owner_only(owner):
    from openpyxl import load_workbook
    a, b, cid = owner["a"], owner["b"], owner["class_id"]
    for path in ("gradebook.xlsx", "class-list.xlsx"):
        r = httpx.get(f"{API}/api/v1/class-folders/{cid}/{path}", headers=_auth(a), timeout=30)
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
        assert load_workbook(io.BytesIO(r.content)).active.max_row >= 1
        assert httpx.get(f"{API}/api/v1/class-folders/{cid}/{path}", headers=_auth(b), timeout=30).status_code == 403


def test_google_exports_are_hidden_while_drive_is_switched_off(owner):
    r = httpx.post(f"{API}/api/v1/google-exports", headers=_auth(owner["a"]), timeout=15,
                   json={"kind": "doc", "assignment_id": str(uuid.uuid4())})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "disabled"


class FakeGoogle:
    def __init__(self):
        self.calls = []

    async def json(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if "upload/drive" in url:
            return {"id": f"file{len(self.calls)}", "webViewLink": f"https://docs.google.com/document/d/file{len(self.calls)}/edit"}
        if url.endswith("/forms"):
            from tests.form_recorder import Draft
            self.draft = Draft("form1", kwargs["json"]["info"])
            return {"formId": "form1", "responderUri": "https://docs.google.com/forms/d/e/form1/viewform"}
        if method == "GET":
            return self.draft.get()
        if url.endswith(":batchUpdate"):
            self.draft.apply(kwargs["json"]["requests"])
        return {}


@pytest.fixture
def drive_on(monkeypatch):
    monkeypatch.setenv("API_URL", "https://api.lulia.test")
    monkeypatch.setenv("GOOGLE_INTEGRATION_ENCRYPTION_KEY", Fernet.generate_key().decode())
    for provider in ("DRIVE", "CLASSROOM"):
        monkeypatch.setenv(f"GOOGLE_{provider}_INTEGRATION_ENABLED", "true")
        monkeypatch.setenv(f"GOOGLE_{provider}_INTEGRATION_CLIENT_ID", f"mock-client-{provider}")
        monkeypatch.setenv(f"GOOGLE_{provider}_INTEGRATION_CLIENT_SECRET", "mock-secret")
    fake = FakeGoogle()

    async def api(_teacher, _provider, **_kwargs):
        return fake
    monkeypatch.setattr(google_exports, "api_for", api)
    monkeypatch.setattr(google_exports, "_picture_urls",
                        lambda assignment_id, row, visuals: ["https://example.test/image.png"] * len(visuals))
    return fake


def test_a_teacher_without_drive_is_asked_to_connect(owner, drive_on):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    aid = _stored(owner["a"]["teacher_id"], _row())
    r = TestClient(app).post("/api/v1/google-exports", headers=_auth(owner["a"]), json={"kind": "doc", "assignment_id": aid})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "disconnected"


def test_saving_a_doc_and_a_form_lands_in_drive_once_and_keeps_the_draft_out_of_classroom(owner, drive_on, monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.tools import google_integration_sync as sync
    monkeypatch.setattr(google_exports, "drive_subject", lambda _teacher: "subject-1")
    a, b = owner["a"], owner["b"]
    aid = _stored(a["teacher_id"], _row(), owner["class_id"])
    client = TestClient(app)

    saved = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "doc", "assignment_id": aid})
    assert saved.status_code == 200, saved.text
    assert saved.json()["existing"] is False and saved.json()["url"].startswith("https://docs.google.com/")
    method, url, kwargs = drive_on.calls[-1]
    assert "uploadType" in kwargs["params"] and b"application/vnd.google-apps.document" in kwargs["content"]
    again = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "doc", "assignment_id": aid})
    assert again.json()["existing"] is True and again.json()["url"] == saved.json()["url"]

    form = client.post("/api/v1/google-exports", headers=_auth(a), json={"kind": "form", "assignment_id": aid})
    assert form.status_code == 200, form.text
    assert (form.json()["graded"], form.json()["manual"]) == (3, 1)
    batch = next(k["json"]["requests"] for m, u, k in drive_on.calls if u.endswith(":batchUpdate"))
    assert batch[0]["updateSettings"]["settings"]["quizSettings"]["isQuiz"] is True
    with sync.transaction() as cur:
        material = sync._load_material(cur, a["teacher_id"], aid)
    assert form.json()["draft"] and not form.json()["verification_pending"]
    assert sync._student_link(material) is None
    assert not any(u.endswith(":setPublishSettings") for _, u, _ in drive_on.calls)

    stranger = client.post("/api/v1/google-exports", headers=_auth(b), json={"kind": "doc", "assignment_id": aid})
    assert stranger.status_code == 404
    sheet = client.post("/api/v1/google-exports", headers=_auth(a),
                        json={"kind": "sheet", "class_id": owner["class_id"], "sheet": "class_list"})
    assert sheet.status_code == 200, sheet.text
    assert b"application/vnd.google-apps.spreadsheet" in drive_on.calls[-1][2]["content"]
    kinds = _sql("SELECT kind, variant FROM google_exports WHERE teacher_id = %s::uuid ORDER BY created_at", a["teacher_id"])
    assert [tuple(r) for r in kinds] == [("doc", "student"), ("form", "student"), ("sheet", "class_list")]
