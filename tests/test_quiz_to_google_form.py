"""A quiz becomes a Google Form that Google takes, and an attached quiz is copied, not rewritten (Phase 196).

Brian, 2026-12-09: "i uploaded a quiz. I wanted to make it a google forms quiz. it wouldnt work". He attached his
quiz in Create's box with "create a google forms quiz. do not add the answer key.", Lulia wrote a new quiz like
it, and the Google Form button answered "Google declined this request. Review the item or attachment."

The quiz below is the one Lulia wrote for him that day, as it was stored (the names in it are the writer's own
made-up ones). Google is a stand-in here: the test stack has no Google connection. What is real is the Form
Lulia asks for, what it does when Google refuses, and where an attached quiz goes.

Run: docker compose exec api pytest tests/test_quiz_to_google_form.py -q
"""
from __future__ import annotations

import asyncio
import io
import json

import httpx
import pytest

from src.lms_agents.tools import chat_pictures as cp
from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import file_quiz as fq
from src.lms_agents.tools import google_exports as ge
from src.lms_agents.tools import google_integration_sync as sync
from src.lms_agents.tools.classroom_publication import student_question_text
from src.lms_agents.tools.sheet_text import lettered_choices, question_lines
from tests.test_chat_pictures import PIC, create, pictures  # noqa: F401 - create and pictures are fixtures
from tests.test_print_for_class import _sql
from tests.test_scan_batches import API, _auth, _new_class, _register

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401 - world is a fixture
except ImportError:  # pragma: no cover
    from tests.test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401

WORDS = "create a google forms quiz. do not add the answer key."      # what Brian typed beside his file

BANK = [
    "A. Test: compare results under different conditions",
    "B. Demonstration: show a process",
    "C. Model: represent something",
    "D. Evaporation: liquid water changes to water vapor",
    "E. Condensation: water vapor changes to liquid water",
    "F. Precipitation: water falls from clouds as rain, snow, or hail",
    "G. Igneous rock: forms when melted rock cools and hardens",
    "H. Sedimentary rock: forms when layers of sediment press and stick together",
    "I. Metamorphic rock: forms when existing rock changes under heat and pressure",
]
QUIZ = [
    ("Mei sees a white, shiny mineral sample. It scratches a penny. Name three properties she observed.",
     "Color, shininess (or luster), and hardness."),
    ("A natural, nonliving solid has its own set of properties. What might it be?\nA. A mineral\nB. A cloud\nC. A leaf\nD. A plastic bead",
     "A. A mineral"),
    ("Luis compares water loss from covered and uncovered cups. Which investigation type from A–C fits?", "A. Test"),
    ("A rock has layers of pressed sediment. Which description fits?\nA. Sedimentary rock: pressed layers\n"
     "B. Igneous rock: cooled melted rock\nC. Metamorphic rock: changed by heat and pressure", "A. Sedimentary rock: pressed layers"),
    ("Two cups start equally full. After a day, the uncovered cup has less water. Why?",
     "Water evaporated from the uncovered cup into the air."),
    ("Amara repeats her mineral scratch test. Why?\nA. To check whether the result happens again\n"
     "B. To change the sample's color\nC. To make the sample bigger", "A. To check whether the result happens again"),
    ("Drops form on a cool lid above a cup of warm water. Match the process to D–F.", "E. Condensation"),
    ("A rock formed when melted rock cooled. Match it to G–I and explain your choice.",
     "G. Igneous rock. Its formation matches melted rock cooling and hardening."),
]


def _row(quiz=QUIZ, bank=BANK, template="quiz_test", **content):
    questions = [{"question_number": n, "question_text": text} for n, (text, _) in enumerate(quiz, start=1)]
    key = [{"question_number": n, "correct_answer": answer, "points": 1} for n, (_, answer) in enumerate(quiz, start=1)]
    body = {"title": "Rocks, Minerals, Water, and Investigations Quiz",
            "instructions": "Enter your name. Answer each question using the choices or matching word bank.",
            "questions": questions, **({"word_bank": bank} if bank else {}), **content}
    return {"title": body["title"], "version": 1, "output_template_id": template, "content_json": body,
            "work_order": {"grade_level": "5", "subject": "Science", "output_template_id": template},
            "answer_key": {"answer_key": key}}


def _question(plan, number):
    item = next(i for i in plan["items"] if i["title"].startswith(f"{number}. "))
    return item, item["questionItem"]["question"]


def _values(question):
    return [o["value"] for o in question["choiceQuestion"]["options"]]


def _right(question):
    return [a["value"] for a in question["grading"]["correctAnswers"]["answers"]]


# ---------------------------------------------------------------------------
# 1. The Form Lulia asks Google for
# ---------------------------------------------------------------------------
def test_nothing_google_shows_on_one_line_leaves_with_a_line_break():
    plan = ge.form_plan(_row())
    assert "\n" not in plan["title"]
    for item in plan["items"]:
        assert item["title"] and "\n" not in item["title"] and "\r" not in item["title"]
        choices = ((item.get("questionItem") or {}).get("question") or {}).get("choiceQuestion") or {}
        assert all(o["value"] and "\n" not in o["value"] for o in choices.get("options") or [])
    # The same holds whatever a writer puts in a title or a choice.
    odd = _row(quiz=[("Read both lines.\r\nThen pick one.", "B")], bank=None, title="Rocks\nand Minerals")
    odd["content_json"]["questions"][0]["options"] = ["wet\nsand", "dry sand"]
    plan = ge.form_plan(odd)
    item, question = _question(plan, 1)
    assert plan["title"] == "Rocks and Minerals" and item["title"] == "1. Read both lines."
    assert item["description"] == "Then pick one." and _values(question) == ["wet sand", "dry sand"]
    assert _right(question) == ["dry sand"]


def test_choices_written_into_a_question_are_the_forms_choices():
    plan = ge.form_plan(_row())
    item, question = _question(plan, 2)
    assert item["title"] == "2. A natural, nonliving solid has its own set of properties. What might it be?"
    assert "description" not in item and question["choiceQuestion"]["type"] == "RADIO"
    assert _values(question) == ["A mineral", "A cloud", "A leaf", "A plastic bead"] and _right(question) == ["A mineral"]
    _, fourth = _question(plan, 4)
    assert _right(fourth) == ["Sedimentary rock: pressed layers"] and len(_values(fourth)) == 3
    _, sixth = _question(plan, 6)                           # "Why?" with choices is a pick, not an explanation
    assert _right(sixth) == ["To check whether the result happens again"]


def test_a_word_bank_is_shown_and_a_question_answered_from_it_picks_its_entry():
    plan = ge.form_plan(_row())
    titles = [i["title"] for i in plan["items"]]
    assert titles[:3] == ["Your name", "Word bank", "1. Mei sees a white, shiny mineral sample. It scratches a penny. "
                                                    "Name three properties she observed."]
    assert plan["items"][1]["description"].split("\n") == BANK and "textItem" in plan["items"][1]
    _, third = _question(plan, 3)                           # "from A–C": the three entries it names
    assert third["choiceQuestion"]["type"] == "RADIO" and _values(third) == BANK[:3] and _right(third) == [BANK[0]]
    _, seventh = _question(plan, 7)
    assert _values(seventh) == BANK[3:6] and _right(seventh) == [BANK[4]]
    # A key that says more than the entry ("...and explain your choice") is written, and the teacher marks it.
    _, eighth = _question(plan, 8)
    assert eighth["textQuestion"] == {"paragraph": True} and "correctAnswers" not in eighth["grading"]
    # A long key is never matched letter for letter against what a child types.
    _, first = _question(plan, 1)
    assert first["textQuestion"] == {"paragraph": True} and "correctAnswers" not in first["grading"]
    assert (plan["graded"], plan["manual"]) == (5, 3)
    assert plan["description"].startswith("Enter your name.")


@pytest.mark.parametrize("answer, entry", [
    ("E", 4), ("e.", 4), ("(E)", 4), ("E. Condensation", 4), ("Condensation", 4), ("condensation: water vapor changes to liquid water", 4),
    ("E. Condensation: water vapor changes to liquid water", 4), ("G) Igneous rock", 6),
    ("E. Evaporation", None),                               # the letter and the words disagree
    ("G. Igneous rock. It formed when melted rock cooled.", None),
    ("Rock", None), ("Z", None), ("", None), ("Condensation and precipitation", None),
])
def test_which_word_bank_entry_a_key_names(answer, entry):
    assert ge._bank_entry(BANK, answer) == (BANK[entry] if entry is not None else None)


def test_a_bank_without_letters_and_a_long_one():
    words = ["evaporation", "condensation", "precipitation", "runoff", "collection", "transpiration"]
    plan = ge.form_plan(_row(quiz=[("Water vapor cools into drops. Which word names this?", "condensation"),
                                    ("What is 6 + 6?", "12")], bank=words))
    _, first = _question(plan, 1)
    assert first["choiceQuestion"]["type"] == "DROP_DOWN" and _values(first) == words and _right(first) == ["condensation"]
    _, second = _question(plan, 2)                          # a key that is no entry of the bank is typed, as before
    assert second["textQuestion"] == {"paragraph": False} and _right(second) == ["12"]
    assert ge._bank_entry(["one word"], "one word") is None             # one entry is not a choice
    assert ge._bank({"word_bank": ["a\nb", "a b", "", 7, {"x": 1}]}) == ["a b", "7"]


@pytest.mark.parametrize("text, found", [
    ("Which is a mineral?\nA. Quartz\nB. A leaf", ("Which is a mineral?", ["Quartz", "A leaf"])),
    ("Which is a mineral? A. Quartz  B. A leaf  C. A cloud", ("Which is a mineral?", ["Quartz", "A leaf", "A cloud"])),
    ("Pick one:\nA. Quartz\nB. A leaf\nExplain your choice.", None),      # more than a pick
    ("Which is a mineral?\nA. Quartz", None), ("Name a mineral.", None), ("", None),
])
def test_choices_are_read_from_a_question_only_when_they_end_it(text, found):
    assert lettered_choices(text) == found
    if found:                                               # and the sheet still prints them as it did
        assert question_lines(text).split("\n")[0] == found[0]


def test_choices_in_a_question_are_used_only_when_the_key_names_one_of_them():
    stem = "Which is a mineral?\nA. Quartz\nB. A leaf\nC. A cloud"
    for answer, kind in (("A", "RADIO"), ("Quartz", "RADIO"), ("B. A leaf", "RADIO"), ("Quartz, because it is a solid", "RADIO"),
                         ("Quartz, never a leaf", None), ("B. Quartz", None), ("", None)):
        item, question = _question(ge.form_plan(_row(quiz=[(stem, answer)], bank=None)), 1)
        if kind:
            assert question["choiceQuestion"]["type"] == kind and item["title"] == "1. Which is a mineral?"
        else:                                               # the question stays whole, one line a choice, to be written
            assert "choiceQuestion" not in question and item["title"] == "1. Which is a mineral?"
            assert item["description"] == "A. Quartz\nB. A leaf\nC. A cloud"
    same = "Which is right?\nA. Quartz\nB. quartz"                        # two choices a Form would show as one
    assert "choiceQuestion" not in _question(ge.form_plan(_row(quiz=[(same, "A")], bank=None)), 1)[1]


def test_true_or_false_is_a_pick_and_never_a_word_to_spell():
    plan = ge.form_plan(_row(quiz=[("True or false: quartz is a mineral.", "True"),
                                    ("Is a leaf a mineral? Write true or false.", "false.")], bank=None))
    for number, right in ((1, "True"), (2, "False")):
        _, question = _question(plan, number)
        assert question["choiceQuestion"]["type"] == "RADIO" and _values(question) == ["True", "False"]
        assert _right(question) == [right]
    assert (plan["graded"], plan["manual"]) == (2, 0)


def test_a_sheets_parts_are_headings_once_and_classroom_text_still_reads():
    row = _row(quiz=[("What is 2 + 2?", "4"), ("What is 3 + 3?", "6"), ("Name the largest planet.", "Jupiter")],
               bank=["Jupiter", "Mars"], template="worksheet")
    for question, section in zip(row["content_json"]["questions"], ("Part A: Sums", "Part A: Sums", "Part B: Space")):
        question["section"] = section
    plan = ge.form_plan(row)
    assert [i["title"] for i in plan["items"]] == ["Your name", "Word bank", "Part A: Sums", "1. What is 2 + 2?",
                                                   "2. What is 3 + 3?", "Part B: Space", "3. Name the largest planet."]
    assert "description" not in plan["items"][2] and "textItem" in plan["items"][2]
    text = student_question_text(row)                       # a heading has no description: it must not stop the text
    assert "Part A: Sums\n\n1. What is 2 + 2?" in text and "Word bank\nJupiter\nMars" in text
    assert "3. Name the largest planet.\nJupiter\nMars" in text


# ---------------------------------------------------------------------------
# 2. When Google says no
# ---------------------------------------------------------------------------
class Google:
    """Stands in for Google. `refuses(requests)` returns Google's reason for refusing a batch, or nothing."""

    def __init__(self, refuses=lambda requests: None, status=400):
        self.calls, self.refuses, self.status, self.made = [], refuses, status, 0

    async def json(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if method == "POST" and url == ge.FORMS:
            from tests.form_recorder import Draft
            self.made += 1
            self.draft = Draft(f"form{self.made}", kwargs["json"]["info"])
            return {"formId": f"form{self.made}", "responderUri": f"https://docs.google.com/forms/d/e/form{self.made}/viewform"}
        if method == "GET":
            assert url == f"{ge.FORMS}/form{self.made}"
            return self.draft.get()
        if url.endswith(":batchUpdate"):
            why = self.refuses(kwargs["json"]["requests"])
            if why:
                error = sync._google_error(self.status)
                error.detail = why
                raise error
            self.draft.apply(kwargs["json"]["requests"])
        return {}

    def batches(self, form):
        return [k["json"]["requests"] for m, u, k in self.calls if u == f"{ge.FORMS}/{form}:batchUpdate"]

    def trashed(self):
        return [u.rsplit("/", 1)[-1] for m, u, k in self.calls if m == "PATCH" and k.get("json") == {"trashed": True}]


def _created(requests):
    return [r["createItem"]["item"] for r in requests if "createItem" in r]


@pytest.fixture
def saving(monkeypatch):
    kept = []
    monkeypatch.setattr(ge, "drive_subject", lambda teacher_id: "subject-1")
    monkeypatch.setattr(ge, "_record", lambda *args, **kwargs: kept.append((args, kwargs)))

    def with_google(google):
        async def api_for(*_args, **_kwargs):
            return google
        monkeypatch.setattr(ge, "api_for", api_for)
        return google

    with_google.kept = kept
    return with_google


def _no_line_breaks(requests):
    """Google as it treated the quiz that day, on the belief that a line break in a title is what it refused."""
    for item in _created(requests):
        choices = ((item.get("questionItem") or {}).get("question") or {}).get("choiceQuestion") or {}
        if "\n" in item["title"] or any("\n" in o["value"] for o in choices.get("options") or []):
            return "INVALID_ARGUMENT Displayed text cannot contain newlines"
    return None


def test_the_quiz_goes_to_google_in_one_request_and_nothing_is_trashed(saving):
    google = saving(Google(_no_line_breaks))
    result = asyncio.run(ge.make_form("teacher", "assignment", _row()))
    assert google.made == 1 and not google.trashed() and len(google.batches("form1")) == 1
    assert len(_created(google.batches("form1")[0])) == 10               # the name, the word bank and eight questions
    assert (result["graded"], result["manual"], result["plain"]) == (5, 3, 0)
    assert result["url"].endswith("/form1/edit") and result["responder_url"] is None
    assert result["draft"] and not result["verification_pending"]
    assert saving.kept[-1][0][:3] == ("teacher", "form", "form1")
    assert google.calls[-1][0:2] == ("GET", f"{ge.FORMS}/form1")
    assert not any(url.endswith(":setPublishSettings") for _, url, _ in google.calls)


def test_one_item_google_will_not_take_goes_in_plainly_and_the_rest_stay(saving, caplog):
    def refuses(requests):                                  # for a reason nobody foresaw, one choice question
        for item in _created(requests):
            question = (item.get("questionItem") or {}).get("question") or {}
            if any("mineral" in o["value"] for o in (question.get("choiceQuestion") or {}).get("options") or []):
                return "INVALID_ARGUMENT something about question 2"
        return None

    google = saving(Google(refuses))
    with caplog.at_level("WARNING"):
        result = asyncio.run(ge.make_form("teacher", "assignment", _row()))
    assert google.made == 2 and google.trashed() == ["form1"]            # the Form that stayed empty is not left behind
    sent = google.batches("form2")
    assert "updateSettings" in sent[0][0] and not _created(sent[0])      # settings first, then one item at a time
    places = [r["createItem"]["location"]["index"] for batch in sent[1:] for r in batch]
    assert places == [0, 1, 2, 3, 3, 4, 5, 6, 7, 8, 9]                   # question 2 twice: as written, then plainly
    plain = _created(sent[5])[0]
    assert plain["title"].startswith("2. A natural, nonliving solid") and plain["questionItem"]["question"] == {
        "required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": 1}}
    assert result["responder_url"] is None and result["review_questions"] == [2]
    assert not any(url.endswith(":setPublishSettings") for _, url, _ in google.calls)
    assert plain["description"] == "Choices: A mineral | A cloud | A leaf | A plastic bead"
    assert (result["graded"], result["manual"], result["plain"]) == (4, 4, 1)
    assert result["url"].endswith("/form2/edit") and saving.kept[-1][0][2] == "form2"
    # Google's own words are kept for Lulia's log, and nowhere a teacher reads.
    assert "something about question 2" in caplog.text and "something about" not in json.dumps(result)


def test_a_form_google_cannot_fill_is_trashed_and_the_teacher_is_told_plainly(saving):
    google = saving(Google(lambda requests: "INVALID_ARGUMENT no" if _created(requests) else None))
    with pytest.raises(sync.SyncError) as refused:
        asyncio.run(ge.make_form("teacher", "assignment", _row()))
    assert refused.value.code == "form_refused" and refused.value.status == 422
    assert "nothing was left in your Drive" in str(refused.value) and "INVALID" not in str(refused.value)
    assert google.trashed() == ["form1", "form2"] and not saving.kept

    # Google being away is not a quiz it refused: the empty Form goes, the error is Google's, nothing is tried again.
    away = saving(Google(lambda requests: "UNAVAILABLE", status=503))
    with pytest.raises(sync.SyncError) as failed:
        asyncio.run(ge.make_form("teacher", "assignment", _row()))
    assert failed.value.code == "google_unavailable" and away.made == 1 and away.trashed() == ["form1"]


def test_a_refused_item_is_as_plain_as_a_form_can_hold():
    choice = {"title": "2. Which\none?", "description": "Look at\nthe list.", "questionItem": {"question": {
        "required": True, "choiceQuestion": {"type": "RADIO", "options": [{"value": "a"}, {"value": "b"}]},
        "grading": {"pointValue": 1, "correctAnswers": {"answers": [{"value": "a"}]}}}}}
    assert ge._plain_item(choice) == {"title": "2. Which one?", "description": "Look at the list. Choices: a | b",
                                     "questionItem": {"question": {"required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": 1}}}}
    assert ge._plain_item({"title": "Word bank", "description": "a\nb", "textItem": {}}) == {
        "title": "Word bank", "description": "a b", "textItem": {}}
    assert ge._plain_item({"title": "", "textItem": {}}) == {"title": "Question", "textItem": {}}


def test_googles_reason_is_kept_on_the_error_and_never_shown(monkeypatch):
    reason = "Invalid requests[3].createItem: Displayed text cannot\ncontain newlines"
    answers = iter([httpx.Response(400, json={"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": reason}}),
                    httpx.Response(400, content=b"<html>Bad Request</html>"),
                    httpx.Response(403, json={"error": "denied"})])
    real = httpx.AsyncClient
    monkeypatch.setattr(sync.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(lambda request: next(answers)), **kw))
    api = sync.GoogleAPI("token")
    details = []
    for code in ("google_invalid_request", "google_invalid_request", "permission"):
        with pytest.raises(sync.SyncError) as refused:
            asyncio.run(api.json("POST", f"{ge.FORMS}/form1:batchUpdate", json={"requests": []}))
        assert refused.value.code == code and "newlines" not in str(refused.value)
        details.append(refused.value.detail)
    assert details == ["INVALID_ARGUMENT Invalid requests[3].createItem: Displayed text cannot contain newlines", "", ""]
    assert sync.SyncError("x", "y").detail == ""


# ---------------------------------------------------------------------------
# 3. A quiz attached in Create's box and asked for as a Google Form
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    WORDS, "make this a google form", "turn this into a Google Form", "google form please", "Google Forms quiz",
    "Make a Google Form quiz from this", "convert my quiz to a google form", "can you make this quiz a google form?",
    "create a google form quiz without the answers", "google form quiz. leave the answer key out",
])
def test_words_that_ask_for_the_attached_quiz_itself_as_a_form(text):
    assert orch.attached_quiz_wanted(text) is True


@pytest.mark.parametrize("text", [
    "a google form quiz like this", "make a Google Form quiz similar to this one", "a Google Form quiz on fractions",
    "google form quiz on the water cycle like this", "make a quiz", "put it in a google doc", "turn this into Google Slides", "",
])
def test_words_that_ask_for_a_new_one_or_for_something_else(text):
    assert orch.attached_quiz_wanted(text) is False


@pytest.fixture
def drive(monkeypatch):
    from src.lms_agents.tools import google_connections
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: True)


def test_an_attached_quiz_asked_for_as_a_form_is_copied_and_never_written_again(world, drive, monkeypatch):  # noqa: F811
    new_id, seen = "11111111-2222-3333-4444-555555555555", {}
    pages = [(cp.ATTACHED, b"page 1"), (cp.ATTACHED, b"page 2")]
    monkeypatch.setattr(cp, "as_pages", lambda teacher_id, ids: pages if list(ids) == [PIC] else pytest.fail("another file"))
    monkeypatch.setattr(cp, "read", lambda *a, **k: pytest.fail("the quiz is copied, not described"))
    monkeypatch.setattr(orch, "intent_llm", lambda *a, **k: pytest.fail("no model call decides this"))

    def create_quiz(conn, **kw):
        seen.update(kw)
        world["artifacts"][new_id] = {"assignment_id": new_id, "status": "complete", "output_template_id": "quiz_test"}
        return {"assignment_id": new_id, "title": "Earth Science Quiz", "questions": 8, "key_from": "file",
                "check_these": [], "pictures": 0, "file_name": cp.ATTACHED}

    monkeypatch.setattr(fq, "create", create_quiz)
    out = turn(message=WORDS, pictures=[PIC], class_id=CLASS_ID)
    msg = out["message"]
    assert msg["kind"] == "from_file" and msg["artifact_id"] == new_id and out["artifact"]["assignment_id"] == new_id
    assert seen["files"] == pages and seen["key_files"] == [] and seen["class_id"] == CLASS_ID
    assert msg["text"].startswith("I read 8 questions from your file and kept them as printed.")
    assert "The answers are the ones in your file." in msg["text"]
    assert msg["actions"] == [{"type": "google", "kind": "form", "assignment_id": new_id,
                               "label": orch.GOOGLE_BUTTONS["form"], "primary": True}]
    assert out["context"]["google"] == "form" and out["context"]["artifact_id"] == new_id and not world["enqueued"]
    thread = world["threads"][out["thread_id"]]
    assert [(m["role"], m["text"]) for m in thread["messages"]][0] == ("teacher", WORDS)      # said once, never "Uploaded"
    assert [m["role"] for m in thread["messages"]] == ["teacher", "lulia"] and thread["artifact_ids"] == [new_id]


def test_a_file_kept_only_in_part_is_sent_to_the_upload_window(world, drive, monkeypatch):  # noqa: F811
    def part(teacher_id, ids):
        raise cp.PictureProblem(cp.PART_KEPT)

    monkeypatch.setattr(cp, "as_pages", part)
    monkeypatch.setattr(cp, "read", lambda *a, **k: pytest.fail("nothing is read"))
    monkeypatch.setattr(fq, "create", lambda *a, **k: pytest.fail("a part of a quiz is never copied as the quiz"))
    out = turn(message="turn this into a google form", pictures=[PIC], class_id=CLASS_ID)
    assert out["message"]["text"] == cp.PART_KEPT and out["message"]["actions"] == [orch.FILE_QUIZ_ACTION]
    assert out["artifact"] is None and not world["enqueued"]


def test_a_form_quiz_like_the_attached_one_is_still_written_fresh(create, drive, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cp, "as_pages", lambda *a, **k: pytest.fail("a new quiz was asked for"))
    monkeypatch.setattr(fq, "create", lambda *a, **k: pytest.fail("a new quiz was asked for"))
    out = turn(message="make a google form quiz like this", pictures=[PIC], class_id=CLASS_ID)
    ((made, order),) = create["enqueued"]
    assert order["output_template_id"] == "quiz_test" and order["picture_notes"] and out["context"]["google"] == "form"


def _png(size=(850, 1100)) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, "white").save(buf, "PNG")
    return buf.getvalue()


def _pdf(pages: int) -> bytes:
    import fitz
    doc = fitz.open()
    for n in range(pages):
        doc.new_page(width=612, height=792).insert_text((40, 60), f"{n + 1}. What is {n} + {n}? Write the sum on the line.", fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def _docx() -> bytes:
    from docx import Document
    doc = Document()
    doc.add_paragraph("1. What is it called when water turns into vapor?")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_what_was_attached_is_handed_over_as_pages_only_when_all_of_it_was_kept():
    owner, other = _register("formpages")["teacher_id"], _register("formpages-other")["teacher_id"]
    photo = cp.save(owner, _png())["picture_id"]
    short = cp.save_file(owner, _pdf(2), "quiz.pdf")["picture_id"]
    pages = cp.as_pages(owner, [photo, short])
    assert [name for name, _ in pages] == [cp.ATTACHED] * 3 and all(data[:3] == b"\xff\xd8\xff" for _, data in pages)
    assert fq.load(pages).kind == "pages"                   # what the reader of a teacher's own quiz takes
    long = cp.save_file(owner, _pdf(cp.DOC_PAGES + 1), "long quiz.pdf")["picture_id"]
    word = cp.save_file(owner, _docx(), "quiz.docx")["picture_id"]
    for kept in (long, word):
        with pytest.raises(cp.PictureProblem) as part:
            cp.as_pages(owner, [kept])
        assert str(part.value) == cp.PART_KEPT
    with pytest.raises(cp.PictureProblem, match="no longer here"):      # another teacher's file is nobody's here
        cp.as_pages(other, [photo])


def test_through_the_api_an_attached_quiz_reaches_the_reader_that_copies_it():
    teacher = _register("formroute")
    class_id = _new_class(teacher)

    def attach(pdf):
        kept = httpx.post(f"{API}/api/v1/chat-pictures", headers=_auth(teacher), timeout=30,
                          files={"file": ("quiz.pdf", pdf, "application/pdf")})
        assert kept.status_code == 200, kept.text
        return kept.json()["picture_id"]

    def say(pictures):
        r = httpx.post(f"{API}/api/v1/create/turns", headers=_auth(teacher), timeout=60,
                       json={"message": WORDS, "class_id": class_id, "pictures": pictures})
        assert r.status_code == 200, r.text
        return r.json()

    out = say([attach(_pdf(2))])                           # the test stack has no model key, and the copier says so
    assert out["message"]["kind"] == "info" and out["message"]["text"] in (fq.NO_READER, fq.CANNOT_READ)
    assert out["message"]["actions"][0]["type"] == "file_quiz" and out["artifact"] is None
    long = say([attach(_pdf(cp.DOC_PAGES + 1))])           # only part of it was kept: the upload window takes it whole
    assert long["message"]["text"] == cp.PART_KEPT and long["message"]["actions"] == [orch.FILE_QUIZ_ACTION]
    made = _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", teacher["teacher_id"])[0][0]
    assert made == 0                                       # nothing was written in its place


# ---------------------------------------------------------------------------
# 4. From his pages to a Form, with only the reader and Google stood in
# ---------------------------------------------------------------------------
def _reading():
    """A quiz built like the one he attached, in made-up words, as the reader of a teacher's file hands it over:
    eight questions, as his paper numbers them. Three have choices, three are matching exercises of three items
    (each ONE question, Phase 201), and two are to write, with every answer from the file's own key pages."""
    def ask(text, kind, answer, choices=(), items=()):
        return {"text": text, "kind": kind, "choices": list(choices), "items": [{"text": t, "answer": a} for t, a in items],
                "answer": answer, "alternatives": [], "from_key": True, "points": 1, "picture": None, "unsure": None}

    def match(lead, pairs, choices):
        return ask(lead, "match", "", choices, pairs)

    questions = [
        ask("List three properties used to describe a mineral.", "open", "Any three of color, luster, hardness and streak."),
        ask("What is a natural, nonliving solid with its own properties called?", "choice", "a mineral", ["a mineral", "a cloud", "a leaf"]),
        match("Write whether each project is an experiment, a demonstration or a model.",
              [("A clay volcano that shows the parts of a volcano", "a model"), ("Testing which soil holds the most water", "an experiment"),
               ("Showing the class how vinegar fizzes on chalk", "a demonstration")], KINDS),
        ask("What is the dark part of soil made from rotted plants and animals?", "choice", "humus", ["humus", "sand", "clay", "gravel"]),
        ask("Explain what the words inorganic and abiotic have in common.", "open", "Both describe things that are not living."),
        ask("Why do scientists repeat an experiment?", "choice", "to check that the result happens again",
            ["to check that the result happens again", "to make it take longer", "to use more supplies"]),
        match("Match each word to what it describes.", [("Water falls from clouds", "precipitation"),
              ("Liquid water becomes water vapor", "evaporation"), ("Water vapor becomes drops of liquid", "condensation")], CYCLE),
        match("Match each rock to how it forms.", [("Melted rock cools and hardens", "igneous"),
              ("Layers of sediment press together", "sedimentary"), ("Heat and pressure change a rock", "metamorphic")], ROCKS),
    ]
    return {"title": "Earth Science Quiz", "subject": "Science", "grade": "5", "instructions": "Answer every question.",
            "passage": None, "about": "rocks, minerals and the water cycle", "questions": questions}


KINDS, CYCLE, ROCKS = (["an experiment", "a demonstration", "a model"], ["evaporation", "condensation", "precipitation"],
                       ["igneous", "sedimentary", "metamorphic"])
# The Form of that quiz: his paper's own numbers, with each part of a matching exercise under its question.
NUMBERS = ["1", "2", "3", "3a", "3b", "3c", "4", "5", "6", "7", "7a", "7b", "7c", "8", "8a", "8b", "8c"]


def _copied(reading=None):
    """The quiz of `_reading` as `file_quiz.create` stores it, as a row."""
    from src.lms_agents.crews import assignment_crew as crew

    source = fq.load([(cp.ATTACHED, _png())] * 4)           # two pages of quiz and two of key, as page pictures
    built = fq.build(reading or _reading(), source)
    crew.fold_unprinted_options(built["content"])
    content = built["content"]
    return built, {"title": content["title"], "version": 1, "output_template_id": "quiz_test", "content_json": content,
                   "answer_key": built["rubric"],
                   "work_order": {"source": "teacher_file", "grade_level": "5", "subject": "Science"}}


def _numbers(items):
    return [i["title"].split(".")[0] for i in items]


def test_a_quiz_like_his_goes_from_attached_pages_to_a_form_that_marks_itself(saving):
    built, row = _copied()
    content = built["content"]
    assert (content["title"], built["key_from"], len(content["questions"])) == ("Earth Science Quiz", "file", 8)
    assert built["rubric"]["total_points"] == 14 and not built["notes"]

    google = saving(Google(_no_line_breaks))
    result = asyncio.run(ge.make_form("teacher", "assignment", row))
    assert google.made == 1 and not google.trashed() and result["url"].endswith("/form1/edit")
    # Eight questions, as on his paper: six mark themselves and the two to write are his to mark.
    assert (result["graded"], result["manual"], result["plain"], result["pictures_missing"]) == (6, 2, 0, 0)
    items = _created(google.batches("form1")[0])
    assert items[0]["title"] == "Your name" and _numbers(items[1:]) == NUMBERS
    volcano = next(i for i in items if "A clay volcano" in i["title"])
    assert volcano["title"] == "3a. A clay volcano that shows the parts of a volcano"
    assert volcano["questionItem"]["question"]["choiceQuestion"]["type"] == "RADIO"
    assert _values(volcano["questionItem"]["question"]) == KINDS and _right(volcano["questionItem"]["question"]) == ["a model"]
    asked = [i["questionItem"]["question"] for i in items[1:] if "questionItem" in i]
    assert sum(q["grading"]["pointValue"] for q in asked) == 14                     # the Form's total is the quiz's
    written = [i for i in items[1:] if "textQuestion" in i.get("questionItem", {}).get("question", {})]
    assert [i["title"][:3] for i in written] == ["1. ", "5. "]                     # the two to write are the teacher's to mark
    assert all("correctAnswers" not in i["questionItem"]["question"]["grading"] for i in written)
    assert all("Choose one" not in i["title"] and "\n" not in i["title"] for i in items)


# ---------------------------------------------------------------------------
# 5. Google Form quiz picked on the first screen, and a Form made with no second press (Phase 200)
#
# Brian, 2026-12-12: "it doesnt seem like this is being created as a "Google Forms" quiz. its just a pdf. I need
# Lulia to turn the PDF i uploaded into a Google Forms quiz". He picked Google Form quiz, attached his PDF and
# typed nothing: the page's choice was not read as asking for the file itself, so a new quiz was written, and no
# Form was made because that waited for a second press he never knew to make.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text, chosen, wanted", [
    ("", "form", True),                                     # Google Form quiz picked, the file attached, nothing typed
    ("do not add the answer key", "form", True),
    ("8 questions like this", "form", False),               # a new one shaped like it
    ("on the water cycle", "form", False),                  # a topic of the teacher's own
    ("", None, False), ("", "doc", False), ("", "slides", False),
    ("make this a google form", "slides", False),           # the page's choice wins, as it does for the save
    ("make this a google form", None, True),
])
def test_the_pages_own_choice_asks_for_the_attached_quiz_too(text, chosen, wanted):
    assert orch.attached_quiz_wanted(text, chosen) is wanted


def _copier(world, monkeypatch, new_id, title="Earth Science Quiz"):  # noqa: F811
    """The reader that copies a teacher's quiz, stood in: it stores a finished quiz and says what it read."""
    seen = {}

    def create_quiz(conn, **kw):
        seen.update(kw)
        world["artifacts"][new_id] = {"assignment_id": new_id, "status": "complete", "output_template_id": "quiz_test"}
        return {"assignment_id": new_id, "title": title, "questions": 8, "key_from": "file", "check_these": [],
                "pictures": 0, "file_name": cp.ATTACHED}

    monkeypatch.setattr(fq, "create", create_quiz)
    monkeypatch.setattr(cp, "read", lambda *a, **k: pytest.fail("the quiz is copied, not described"))
    monkeypatch.setattr(orch, "intent_llm", lambda *a, **k: pytest.fail("no model call decides this"))
    return seen


def test_google_form_quiz_picked_with_a_file_and_no_words_copies_the_file_and_makes_the_form(world, drive, monkeypatch):  # noqa: F811
    new_id, pages = "11111111-2222-3333-4444-555555555555", [(cp.ATTACHED, b"page 1"), (cp.ATTACHED, b"page 2")]
    monkeypatch.setattr(cp, "as_pages", lambda teacher_id, ids: pages)
    monkeypatch.setattr(ge, "drive_subject", lambda teacher_id: "google-account-1")      # Drive is connected
    seen = _copier(world, monkeypatch, new_id)
    out = turn(message="", pictures=[PIC], class_id=CLASS_ID, google="form", template_id="quiz_test")   # as the page sends it
    msg = out["message"]
    assert msg["kind"] == "from_file" and msg["artifact_id"] == new_id and seen["files"] == pages and not world["enqueued"]
    assert msg["save_now"] == "form"                         # the page presses Google Form itself
    assert "I am making the Google Form now, and its link shows above the quiz." in msg["text"]
    assert "press Google Form and it goes" not in msg["text"]
    assert out["title"] == "Earth Science Quiz"              # a thread started with no words is named for its quiz
    assert out["context"]["google"] == "form" and out["context"]["artifact_id"] == new_id


def test_a_teacher_google_has_to_ask_first_keeps_the_button_and_nothing_is_started(world, drive, monkeypatch):  # noqa: F811
    new_id = "11111111-2222-3333-4444-555555555556"
    monkeypatch.setattr(cp, "as_pages", lambda teacher_id, ids: [(cp.ATTACHED, b"page 1")])
    monkeypatch.setattr(ge, "drive_subject", lambda teacher_id: None)                     # Drive is not connected
    _copier(world, monkeypatch, new_id)
    msg = turn(message="", pictures=[PIC], class_id=CLASS_ID, google="form", template_id="quiz_test")["message"]
    assert msg["kind"] == "from_file" and "save_now" not in msg
    assert msg["text"].endswith("press Google Form and it goes into your Google Drive as a quiz that marks itself.")
    assert msg["actions"][0]["type"] == "google" and msg["actions"][0]["kind"] == "form"


def test_a_drive_connection_that_cannot_be_read_is_never_a_failed_turn(world, drive, monkeypatch):  # noqa: F811
    def down(teacher_id):
        raise RuntimeError("database away")

    monkeypatch.setattr(cp, "as_pages", lambda teacher_id, ids: [(cp.ATTACHED, b"page 1")])
    monkeypatch.setattr(ge, "drive_subject", down)
    _copier(world, monkeypatch, "11111111-2222-3333-4444-555555555557")
    msg = turn(message=WORDS, pictures=[PIC], class_id=CLASS_ID)["message"]
    assert msg["kind"] == "from_file" and "save_now" not in msg


def test_google_form_quiz_picked_with_a_topic_still_writes_a_new_quiz(create, drive, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cp, "as_pages", lambda *a, **k: pytest.fail("a new quiz was asked for"))
    monkeypatch.setattr(fq, "create", lambda *a, **k: pytest.fail("a new quiz was asked for"))
    out = turn(message="on the water cycle, like this", pictures=[PIC], class_id=CLASS_ID, google="form", template_id="quiz_test")
    ((made, order),) = create["enqueued"]
    assert order["output_template_id"] == "quiz_test" and order["picture_notes"] and out["context"]["google"] == "form"


def test_a_quiz_asked_for_as_a_form_is_made_into_one_when_it_is_ready(world, drive, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ge, "drive_subject", lambda teacher_id: "google-account-1")
    out = turn(message="Google Form quiz on comparing fractions", class_id=CLASS_ID)
    msg = out["message"]
    assert msg["kind"] == "make" and world["enqueued"][0][1]["output_template_id"] == "quiz_test"
    assert msg["save_now"] == "form" and orch.FORM_NOW.strip() in msg["text"] and "tap Google Form" not in msg["text"]
    # a changed version waits for the teacher's own press: a second Form is never made behind their back
    world["artifacts"][msg["artifact_id"]]["status"] = "complete"
    changed = turn(thread_id=out["thread_id"], message="make question 2 easier", artifact_id=msg["artifact_id"])["message"]
    assert changed["kind"] == "refine" and "save_now" not in changed
    # and the page's own choice does the same for any sheet a Form can be made from
    ticket = turn(message="exit ticket on comparing fractions", class_id=CLASS_ID, google="form")["message"]
    assert ticket["kind"] == "make" and ticket["save_now"] == "form"


def test_only_a_form_is_made_unasked_and_only_with_drive_connected(world, drive, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ge, "drive_subject", lambda teacher_id: "google-account-1")
    doc = turn(message="a Google Doc worksheet on comparing fractions", class_id=CLASS_ID)["message"]
    assert doc["kind"] == "make" and "save_now" not in doc and "tap Google Doc above the sheet" in doc["text"]
    slides = turn(message="comparing fractions", class_id=CLASS_ID, google="slides", template_id="slide_deck")["message"]
    assert slides["kind"] == "make" and "save_now" not in slides
    monkeypatch.setattr(ge, "drive_subject", lambda teacher_id: None)
    form = turn(message="Google Form quiz on comparing fractions", class_id=CLASS_ID)["message"]
    assert form["kind"] == "make" and "save_now" not in form
    assert "tap Google Form above the sheet. The first time, Google asks you to allow Lulia" in form["text"]


# ---------------------------------------------------------------------------
# 6. A matching exercise is one question, and its parts are numbered like the paper (Phase 201)
#
# Brian, 2026-12-12: "If i upload a pdf like this one and aske for a google forms quiz I want lulia to replicate
# the pdf as much as possible. the pdf has 8 questions, the Google Forms Lulia made has 14". Each item of his
# three matching exercises had been made a question of its own, so question 8 of his paper was 12, 13 and 14 of
# the Form. Asked whether each match should still mark itself: "Yes, number like PDF".
# ---------------------------------------------------------------------------
def test_a_matching_exercise_has_its_directions_once_and_a_pick_for_each_part():
    _, row = _copied()
    plan = ge.form_plan(row)
    items = plan["items"]
    assert _numbers(items[1:]) == NUMBERS and (plan["graded"], plan["manual"]) == (6, 2)
    lead, first, second, third = items[14:18]
    assert lead == {"title": "8. Match each rock to how it forms.", "textItem": {}}      # the directions, once, and no box
    assert [i["title"] for i in (first, second, third)] == [
        "8a. Melted rock cools and hardens", "8b. Layers of sediment press together", "8c. Heat and pressure change a rock"]
    for part, right in zip((first, second, third), ROCKS):
        question = part["questionItem"]["question"]
        assert question["required"] and question["choiceQuestion"]["type"] == "RADIO" and _values(question) == ROCKS
        assert question["grading"] == {"pointValue": 1, "correctAnswers": {"answers": [{"value": right}]}}
    # Which items are one question, so a part Google refuses is counted once (`make_form`).
    assert plan["parts"] == {4: [3, True], 5: [3, True], 6: [3, True], 11: [10, True], 12: [10, True], 13: [10, True],
                             15: [14, True], 16: [14, True], 17: [14, True]}
    assert not plan["pictures"]                                 # the list itself is never sent as a picture of words


def test_the_keys_own_line_marks_each_part_and_a_key_the_teacher_fixed_travels():
    _, row = _copied()
    assert row["answer_key"]["answer_key"][7]["correct_answer"] == "a. igneous; b. sedimentary; c. metamorphic"
    fixed = ge.form_plan({**row, "key_corrections": {"8": "a) sedimentary b) igneous c) metamorphic"}})
    assert [_right(i["questionItem"]["question"]) for i in fixed["items"][15:18]] == [["sedimentary"], ["igneous"], ["metamorphic"]]
    assert (fixed["graded"], fixed["manual"]) == (6, 2)
    # A key that names no choice for a part leaves that part to the teacher, and the question is theirs to mark.
    half = ge.form_plan({**row, "key_corrections": {"8": "a. igneous; b. the layered one; c. metamorphic"}})
    marked = ["correctAnswers" in i["questionItem"]["question"]["grading"] for i in half["items"][15:18]]
    assert marked == [True, False, True] and (half["graded"], half["manual"]) == (5, 3)
    assert half["parts"][15] == [14, False]
    # One not written a part at a time marks none of them: a part is never marked by a guess.
    loose = ge.form_plan({**row, "key_corrections": {"8": "igneous, sedimentary, metamorphic"}})
    assert not any("correctAnswers" in i["questionItem"]["question"]["grading"] for i in loose["items"][15:18])
    assert (loose["graded"], loose["manual"]) == (5, 3)


def test_points_printed_for_an_exercise_are_shared_by_its_parts_and_a_long_list_is_a_dropdown():
    reading = _reading()
    reading["questions"][7]["points"] = 6                                             # "(6 points)" on the paper
    reading["questions"][6]["choices"] = CYCLE + ["runoff", "infiltration", "transpiration"]
    built, row = _copied(reading)
    assert built["rubric"]["answer_key"][7]["points"] == 6
    items = ge.form_plan(row)["items"]
    assert [i["questionItem"]["question"]["grading"]["pointValue"] for i in items[15:18]] == [2, 2, 2]
    assert {i["questionItem"]["question"]["choiceQuestion"]["type"] for i in items[11:14]} == {"DROP_DOWN"}     # six choices


def test_a_part_google_refuses_goes_in_plainly_and_its_question_is_counted_once(saving):
    def refuses(requests):                                    # for a reason nobody foresaw, two parts of question 7
        return next(("INVALID_ARGUMENT something about a part" for item in _created(requests)
                     if item["title"].startswith(("7a.", "7b.")) and "choiceQuestion" in item["questionItem"]["question"]), None)

    _, row = _copied()
    google = saving(Google(refuses))
    result = asyncio.run(ge.make_form("teacher", "assignment", row))
    assert google.made == 2 and google.trashed() == ["form1"]
    assert (result["graded"], result["manual"], result["plain"]) == (5, 3, 2)          # one question, two of its items
    sent = [item for batch in google.batches("form2")[1:] for item in _created(batch)]
    plain = [i for i in sent if i["title"].startswith("7a.")][-1]
    assert plain == {"title": "7a. Water falls from clouds", "description": "Choices: evaporation | condensation | precipitation",
                     "questionItem": {"question": {"required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": 1}}}}


def test_choices_a_form_cannot_tell_apart_leave_the_exercise_as_one_question_to_write():
    reading = _reading()
    reading["questions"][7]["choices"] = ["igneous", "Igneous!", "metamorphic"]         # the same words on a Form
    _, row = _copied(reading)
    plan = ge.form_plan(row)
    assert _numbers(plan["items"][1:]) == NUMBERS[:13] + ["8"] and (plan["graded"], plan["manual"]) == (5, 3)
    whole = plan["items"][-1]
    assert whole["questionItem"]["question"]["textQuestion"] == {"paragraph": True}
    assert plan["pictures"] == [(len(plan["items"]) - 1, row["content_json"]["questions"][7]["visual"])]     # its list, as drawn


def test_a_quiz_stored_before_keeps_the_form_it_had():
    """A quiz copied before Phase 201 holds a question for each item, and nothing here regroups it."""
    def ask(number, text, answer, options):
        return ({"question_number": number, "question_text": text, "question_type": "multiple_choice", "answer": answer,
                 "options": options}, {"question_number": number, "correct_answer": answer, "points": 1})

    pairs = [ask(n, f"Match each rock to how it forms: {words}", rock, ROCKS) for n, (words, rock) in enumerate(
        zip(("Melted rock cools and hardens", "Layers of sediment press together"), ROCKS), start=1)]
    row = {"title": "Old", "output_template_id": "quiz_test", "work_order": {"source": "teacher_file"},
           "content_json": {"title": "Old", "questions": [q for q, _ in pairs]}, "answer_key": {"answer_key": [k for _, k in pairs]}}
    plan = ge.form_plan(row)
    assert _numbers(plan["items"][1:]) == ["1", "2"] and plan["parts"] == {} and (plan["graded"], plan["manual"]) == (2, 0)


@pytest.mark.parametrize("points", [0, -1, 1.5, "broken", True])
def test_bad_points_do_not_create_a_rounded_form(saving, points):
    from src.lms_agents.tools.assignment_docx import DocxUnavailable
    google = saving(Google())
    row = _row()
    row["answer_key"]["answer_key"][1]["points"] = points
    with pytest.raises(DocxUnavailable, match="whole-number"):
        asyncio.run(ge.make_form("teacher", "assignment", row))
    assert not google.calls


def test_failed_context_artwork_and_uncertain_readback_never_offer_a_response_link(saving, monkeypatch):
    plan = ge.form_plan(_row())
    plan["pictures"] = [(2, {"artwork": "test"})]
    monkeypatch.setattr(ge, "form_plan", lambda row: plan)
    monkeypatch.setattr(ge, "_picture_urls", lambda *a: [])
    google = saving(Google())
    result = asyncio.run(ge.make_form("teacher", "assignment", _row()))
    assert result["drawings_pending"] and result["responder_url"] is None
    assert google.calls[0][2]["params"] == {"unpublished": "true"}
    assert not any(url.endswith(":setPublishSettings") for _, url, _ in google.calls)

    class Uncertain(Google):
        async def json(self, method, url, **kwargs):
            if method == "GET":
                raise sync._google_error(503)
            return await super().json(method, url, **kwargs)

    plan["pictures"] = []
    saving(Uncertain())
    result = asyncio.run(ge.make_form("teacher", "assignment", _row()))
    assert result["verification_pending"] and result["responder_url"] is None


@pytest.mark.parametrize("damaged", ["key", "points", "options", "text", "count", "settings", "image", "id", "malformed"])
def test_form_readback_does_not_release_a_changed_draft_or_private_content(damaged, saving, monkeypatch):
    class Changed(Google):
        async def json(self, method, url, **kwargs):
            saved = await super().json(method, url, **kwargs)
            if method != "GET":
                return saved
            first = saved["items"][1]
            question = first["questionItem"]["question"]
            if damaged == "key":
                question["grading"]["correctAnswers"]["answers"][0]["value"] = "PRIVATE"
            elif damaged == "points":
                question["grading"]["pointValue"] = True
            elif damaged == "options":
                question["choiceQuestion"]["options"].reverse()
            elif damaged == "text":
                first["title"] = "PRIVATE"
            elif damaged == "count":
                saved["items"].pop(0)
            elif damaged == "settings":
                saved["settings"] = {}
            elif damaged == "image":
                del first["questionItem"]["image"]
            elif damaged == "id":
                saved["formId"] = "PRIVATE"
            else:
                saved["items"][1] = None
            return saved

    row = _row(quiz=[("Which?\nA. Red\nB. Blue", "A")], bank=None)
    row["content_json"]["questions"][0]["visual"] = {"type": "shapes", "shapes": ["square"]}
    monkeypatch.setattr(ge, "_picture_urls", lambda *args: ["https://example.test/shape.png"])
    google = saving(Changed())
    result = asyncio.run(ge.make_form("teacher", "assignment", row))
    assert result["verification_pending"] and result["draft"]
    assert result["responder_url"] is None and saving.kept[-1][1]["responder_url"] is None
    assert "PRIVATE" not in str(result) and "PRIVATE" not in str(saving.kept)
    assert not any(url.endswith(":setPublishSettings") for _, url, _ in google.calls)
