"""Reopen a source packet through the same teacher-facing routes used in class."""
import asyncio
import io
import json
from collections import deque
from email import policy
from email.parser import BytesParser
from uuid import uuid4

import pytest
from docx import Document
from pptx import Presentation

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.main import app
from src.lms_agents.tools import (
    assignment_docx, assignment_pdf, assignment_pptx, assignment_refiner,
    auth, create_orchestrator, deck_check, deck_generator, google_exports, student_slides,
)
from tests.test_account_state import _sql
from tests.test_humanities_create_routes import post, room  # noqa: F401

_MATCH_CODES = create_orchestrator.match_codes
_SHELF_CARDS = create_orchestrator.shelf_cards


ELA = {
    "grade": "8", "subject": "English Language Arts", "activity": "paired_texts",
    "title": "When the library reopened",
    "docs": [
        {"title": "Returning", "attribution": "Original classroom poem", "unit": "line",
         "text": "A waterline circled the emptied room.\nI carried one book to the door.\n\n    The shelves filled one hand at a time."},
        {"title": "The first Saturday", "attribution": "Original classroom narrative", "unit": "paragraph",
         "text": "The river had left a brown stripe on the library wall. When the doors opened again, only one shelf was ready.\n\n"
                 "At first people brought the books they had borrowed before the flood. Then they brought books of their own.\n\n"
                 "By noon the empty shelf held stories from every street."},
    ],
    "q1": "What does the speaker carry in Document A, line 2?",
    "a1": "The speaker carries a single book to the door.",
    "q2": "Compare how a single person's action in Document A, line 2, grows into a community response in Document B, paragraph 3.",
    "a2": "A single book arrives in the poem. Books from people throughout the neighborhood fill the shelf in the narrative.",
}

HISTORY = {
    "grade": "11", "subject": "U.S. History", "activity": "classroom_dbq",
    "title": "Federal responsibilities during Reconstruction",
    "docs": [
        {"title": "Citizenship clause", "attribution": "Fourteenth Amendment, section 1 (1868)", "unit": "paragraph",
         "text": "All persons born or naturalized in the United States, and subject to the jurisdiction thereof, "
                 "are citizens of the United States and of the State wherein they reside."},
        {"title": "Voting rights and enforcement", "attribution": "Fifteenth Amendment (1870)", "unit": "paragraph",
         "text": "The right of citizens of the United States to vote shall not be denied or abridged by the United States "
                 "or by any State on account of race, color, or previous condition of servitude.\n\n"
                 "The Congress shall have power to enforce this article by appropriate legislation."},
    ],
    "q1": "According to Document A, paragraph 1, what two levels of citizenship does the amendment identify?",
    "a1": "It identifies United States citizenship and citizenship of the state of residence.",
    "q2": "Write an argument about the federal government's role in Reconstruction, using Document A, paragraph 1, and Document B, paragraph 2.",
    "a2": "The federal Constitution defined citizenship, and Congress received explicit power to enforce the voting-rights amendment.",
}


CORROBORATION = {
    **HISTORY, "activity": "historical_corroboration", "title": "Testing a claim about federal power",
    "q2": "How far do Document A, paragraph 1, and Document B, paragraph 2, corroborate the claim that "
          "Reconstruction expanded federal responsibility for civil rights? Identify one limit of the evidence.",
    "a2": "The citizenship clause defines national as well as state citizenship. The voting-rights amendment "
          "gives Congress an enforcement role. The clauses establish legal authority but do not show how "
          "consistently officials exercised that authority.",
}


def reopen(client, aid):
    response = client.get(f"/api/v1/assignments/{aid}")
    assert response.status_code == 200, response.text
    row = response.json()
    assert row["assignment_id"] == str(aid)
    return row


def presentation_text(data):
    slides = Presentation(io.BytesIO(data)).slides
    return "\n".join(shape.text for slide in slides for shape in slide.shapes if shape.has_text_frame)


def assert_sources(text, case, *, check_anchors=True):
    doc_a, doc_b = case["docs"]
    for marker in ("Document A", "Document B", doc_a["attribution"], doc_b["attribution"],
                   doc_b["text"].split("\n\n")[-1]):
        assert marker in text, marker
    if check_anchors:
        unit_a, n_a = ("line", 2) if doc_a["unit"] == "line" else ("paragraph", 1)
        n_b = len(doc_b["text"].split("\n\n"))
        for citation in (f"Document A, {unit_a} {n_a}", f"Document B, paragraph {n_b}"):
            assert citation in text, citation


class GoogleTransport:
    """Read what Lulia sends at the Drive/Forms API boundary."""

    def __init__(self):
        self.office_text = []
        self.form_items = []

    async def json(self, method, url, **options):
        if method == "GET":
            return self.draft.get()
        assert method == "POST"
        if url == google_exports.UPLOAD:
            content_type = options["headers"]["Content-Type"]
            multipart = BytesParser(policy=policy.default).parsebytes(
                f"Content-Type: {content_type}\r\n\r\n".encode() + options["content"]
            )
            metadata, document = list(multipart.iter_parts())
            mime = json.loads(metadata.get_content())["mimeType"]
            data = document.get_payload(decode=True)
            if mime == google_exports.GOOGLE_TYPES["doc"]:
                self.office_text.append("\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs))
            else:
                assert mime == google_exports.GOOGLE_TYPES["slides"]
                self.office_text.append(presentation_text(data))
            return {"id": str(uuid4())}
        if url == google_exports.FORMS:
            from tests.form_recorder import Draft
            self.draft = Draft(str(uuid4()), options["json"]["info"])
            return {"formId": self.draft.form["formId"]}
        if url.endswith(":batchUpdate"):
            self.draft.apply(options["json"]["requests"])
            self.form_items = [r["createItem"]["item"] for r in options["json"]["requests"] if "createItem" in r]
        else:
            pytest.fail("Saving a draft must not publish it.")
        return {}


def upload_office(row, kind, variant, data, transport, case):
    transport.office_text.clear()
    result = asyncio.run(google_exports.upload_office_file(
        row["teacher_id"], kind, row["title"], data, assignment_id=row["assignment_id"],
        variant=variant, version=row["version"], fingerprint=google_exports.source_export_fingerprint(row),
    ))
    assert not result["existing"] and len(transport.office_text) == 1
    assert_sources(transport.office_text[0], case)


def assert_sheet_outputs(row, case, refs, transport):
    content = row["content_json"]
    assert content["humanities_activity"] == case["activity"]
    assert [source["text"] for source in content["sources"]] == [doc["text"] for doc in case["docs"]]
    assert [q["evidence_refs"] for q in content["questions"]] == refs
    assert_sources(student_slides.student_slides_html(row)[0], case)
    slides, _ = student_slides.build_student_slides_bytes(row, pictures=False)
    assert_sources(presentation_text(slides), case)
    upload_office(row, "slides", "student_slides", slides, transport, case)
    form = asyncio.run(google_exports.make_form(row["teacher_id"], row["assignment_id"], row))
    assert form["draft"] and not form["verification_pending"] and form["responder_url"] is None
    assert_sources(json.dumps(transport.form_items, ensure_ascii=False), case)
    for variant, key in (("student", "student_html"), ("teacher", "answer_key_html")):
        assert_sources(row[key], case)
        assert_sources(assignment_pdf.html_for(row, variant), case)
        data = assignment_docx.build_docx_bytes(row, variant, pictures=False)
        doc = Document(io.BytesIO(data))
        upload_office(row, "doc", variant, data, transport, case)
        assert_sources("\n".join(p.text for p in doc.paragraphs), case)


def assert_pdf_text(html, case):
    import fitz

    with fitz.open(stream=assignment_pdf.html_to_pdf_bytes(html), filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text() for page in pdf).split())
    assert_sources(text, case)


def assert_teaching_deck(client, case, source, owner, monkeypatch, transport):
    from src.lms_agents.tools import slide_artwork

    response = {
        "title": case["title"], "objective": "I can compare two documents and cite evidence.",
        "teach": [
            {"title": "Read the first document", "bullets": ["Identify the author", "Locate the cited passage"],
             "notes": "Ask students to point to the numbered passage."},
            {"title": "Read the second document", "bullets": ["Read it through", "Trace the final paragraph"],
             "notes": "Give students time to read before discussing."},
            {"title": "Connect the sources", "bullets": ["Compare the passages", "Support a claim"],
             "notes": "Have partners read their evidence aloud."},
        ],
        "worked_example": {"title": "Work with Document A", "problem": case["q1"],
                           "steps": ["Locate the passage.", "Read its precise wording."], "answer": case["a1"]},
        "closing": {"title": "Exit ticket", "prompt": "Which detail best supports your claim?"},
    }
    monkeypatch.setattr(deck_generator, "_call_claude", lambda *args, **kwargs: json.dumps(response))
    monkeypatch.setattr(deck_check, "_ask", lambda *args, **kwargs: {"problems": []})
    monkeypatch.setattr(slide_artwork, "make_cover_art", lambda *args, **kwargs: None)
    made = deck_generator.make_deck(source, owner)
    assert made["applied"], made
    rendered = reopen(client, made["assignment_id"])
    for variant in ("student", "teacher"):
        html = assignment_pdf.html_for(rendered, variant)
        assert_sources(html, case)
        data, _ = assignment_pptx.build_editable_pptx_bytes(rendered, variant, pictures=False)
        assert_sources(presentation_text(data), case)
        upload_office(rendered, "slides", variant, data, transport, case)
    assert_pdf_text(assignment_pdf.html_for(rendered, "student"), case)


@pytest.fixture
def classroom(room):
    _, owner, *_ = room
    try:
        yield room
    finally:
        _sql("DELETE FROM google_exports WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM generation_history WHERE teacher_id=%s", (owner,))
        _sql("DELETE FROM credit_transactions_v2 WHERE teacher_id=%s", (owner,))


@pytest.mark.parametrize("case", [ELA, HISTORY, CORROBORATION], ids=[
    "grade-8-paired-texts", "grade-11-dbq", "grade-11-historical-corroboration",
])
def test_teach_from_a_reopened_source_packet(case, classroom, monkeypatch):
    client, owner, other, section, _, sent = classroom
    monkeypatch.delitem(app.dependency_overrides, auth.require_teacher)
    transport = GoogleTransport()

    async def google_api(teacher_id, provider):
        assert teacher_id == owner and provider == "drive"
        return transport

    monkeypatch.setattr(google_exports, "api_for", google_api)
    client.headers["Authorization"] = f"Bearer {auth.make_token(owner, f'{owner}@example.test')}"
    monkeypatch.setattr(create_orchestrator, "match_codes", _MATCH_CODES)
    monkeypatch.setattr(create_orchestrator, "shelf_cards", _SHELF_CARDS)
    monkeypatch.setenv("CREDITS_ENFORCED", "1")
    monkeypatch.setattr("src.lms_agents.tools.topic_standards.llm_api_key", lambda: None)
    monkeypatch.setattr("src.lms_agents.tools.bedrock_embedding.embed_text", lambda text: None)
    _sql("UPDATE teachers SET credit_balance=60 WHERE teacher_id=%s", (owner,))
    _sql("UPDATE classes SET grade_level=%s,subject=%s WHERE class_id=%s",
         (case["grade"], case["subject"], section))

    sources = [post(client, "create/sources", doc)["source"] for doc in case["docs"]]
    ids = [s["id"] for s in sources]
    made = post(client, "create/turns", {
        "action": "make", "class_id": section, "template_id": "worksheet", "source_ids": ids,
        "humanities_activity": case["activity"], "message": case["title"], "question_count": 2,
    })
    assert len(sent) == 1, made
    aid, work = sent[0]
    assert work["teacher_id"] == owner and work["class_id"] == section
    assert [s["id"] for s in work["humanities_sources"]] == ids
    assert work["humanities_activity"] == case["activity"]
    start_a = 2 if case["docs"][0]["unit"] == "line" else 1
    last_b = len(case["docs"][1]["text"].split("\n\n"))
    a = {"source_id": ids[0], "start": start_a, "end": start_a}
    b = {"source_id": ids[1], "start": last_b, "end": last_b}
    refs = [[a], [a, b]]
    questions = [{"question_number": n, "question_text": case[f"q{n}"], "answer": case[f"a{n}"],
                  "question_type": "short_answer", "points": 2, "evidence_refs": refs[n - 1]}
                 for n in (1, 2)]
    key = [{"question_number": n, "correct_answer": case[f"a{n}"], "points": 2,
            "evidence_refs": refs[n - 1]} for n in (1, 2)]
    responses = deque([
        {"title": case["title"], "instructions": "Read each document and cite the numbered evidence.", "questions": questions},
        {"answer_key": key},
        {"defects": [], "verified_document_questions": [1, 2]},
    ])
    calls = []

    def generation_model(client, model, system, user, **kwargs):
        calls.append(user)
        return json.dumps(responses.popleft())

    monkeypatch.setattr(crew, "_get_client", object)
    monkeypatch.setattr(crew, "_call_claude", generation_model)
    curriculum = {"standards": [], "standards_source": "none"}
    attempt = crew.run_one_attempt(work, curriculum, None, {}, assignment_id=aid)
    assert len(calls) == 3 and not responses
    assert attempt["qa"]["approved"], attempt["qa"]
    for prompt in calls:
        assert_sources(prompt, case, check_anchors=False)

    work, content, rubric = attempt["work_order"], attempt["content"], attempt["rubric"]
    views = {}
    for answer_key in (False, True):
        views.update(crew.render_format_view(work, content, rubric, None, answer_key))
    balances = []
    for _ in range(2):
        result = crew.finalize_assignment(work, curriculum, content, rubric, attempt["qa"], views, aid)
        assert str(result["assignment_id"]) == str(aid)
        balances.append(_sql("SELECT credit_balance FROM teachers WHERE teacher_id=%s", (owner,))[0])
    assert balances[0] == balances[1] < 60
    assert _sql("SELECT count(*) FROM assignments WHERE teacher_id=%s", (owner,))[0] == 1
    original = reopen(client, aid)
    assert original["status"] == "complete" and original["qa_approved"]
    assert_sheet_outputs(original, case, refs, transport)
    assert_pdf_text(original["student_html"], case)
    assert_teaching_deck(client, case, original, owner, monkeypatch, transport)
    assert client.get(f"/api/v1/assignments/{aid}", headers={
        "Authorization": f"Bearer {auth.make_token(other, f'{other}@example.test')}"
    }).status_code == 403

    edit_checks = []

    def check_edit(client, model, system, user, **kwargs):
        edit_checks.append(user)
        return json.dumps({"results": [{"question_number": 1, "correct": True}]})

    monkeypatch.setattr(assignment_refiner, "_call_claude", check_edit)
    edited_question = case["q1"] + " Answer in one complete sentence."
    edits = [{"from": 1, "question_text": edited_question, "answer": case["a1"]},
             {"from": 2, "question_text": case["q2"], "answer": case["a2"]}]
    saved = post(client, f"assignments/{aid}/edit", {"questions": edits})
    edited_id = saved["assignment_id"]
    assert edited_id != aid
    edited = reopen(client, edited_id)
    assert edited["content_json"]["questions"][0]["question_text"] == edited_question
    assert reopen(client, aid)["content_json"]["questions"][0]["question_text"] == case["q1"]
    assert_sheet_outputs(edited, case, refs, transport)
    assert len(edit_checks) == 1
    assert_pdf_text(edited["student_html"], case)
    assert_teaching_deck(client, case, edited, owner, monkeypatch, transport)

    profile = post(client, "accommodations/profiles", {"name": "Large print", "type": "custom",
                   "modifications": {"larger_font": True, "font_size_min": 18}})
    try:
        result = post(client, "accommodations/generate", {"assignment_id": edited_id, "profiles": [profile["profile_id"]]})
        modified, = result["accommodation_versions"]
        assert "error" not in modified, modified
        accessible = reopen(client, modified["assignment_id"])
        assert accessible["content_json"]["_font_size_min"] == 18
        assert accessible["content_json"]["questions"][0]["question_text"] == edited_question
        assert accessible["output_template_id"] == original["output_template_id"]
        assert_sheet_outputs(accessible, case, refs, transport)
        assert_pdf_text(accessible["student_html"], case)
        assert_teaching_deck(client, case, accessible, owner, monkeypatch, transport)
    finally:
        client.delete(f"/api/v1/accommodations/profiles/{profile['profile_id']}")

    second = str(uuid4())
    _sql("INSERT INTO classes(class_id,teacher_id,name,grade_level,subject,school_year) "
         "VALUES (%s,%s,'Second period',%s,%s,'2026-2027')", (second, owner, case["grade"], case["subject"]))
    for _ in range(2):
        used = post(client, f"assignments/{edited_id}/use-in-class", {"class_id": second})
        assert used["assignment_id"] == edited_id
    assert set(reopen(client, edited_id)["used_class_ids"]) == {section, second}
