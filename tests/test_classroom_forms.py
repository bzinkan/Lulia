"""Google Forms quizzes graded from Google Classroom: which Form, whose response, what it earned (Phase 205)."""
from __future__ import annotations

import json
import uuid

import pytest
from psycopg2.extras import Json

pytest.importorskip("pptx")

from src.lms_agents.tools import classroom_work as work  # noqa: E402
from src.lms_agents.tools import form_answers as fa  # noqa: E402
from src.lms_agents.tools import google_integration_sync as sync  # noqa: E402
from src.lms_agents.tools import own_slides  # noqa: E402
from src.lms_agents.tools.google_exports import FORMS, form_plan  # noqa: E402
from tests.test_classroom_work import BASE, _review, _sql, no_judge, room  # noqa: E402,F401

QUIZ = {
    "title": "Rocks quiz",
    "questions": [
        {"question_number": 1, "question_text": "Which rock forms from cooled magma?", "question_type": "multiple_choice",
         "options": ["igneous", "sedimentary", "metamorphic"]},
        {"question_number": 2, "question_text": "Which of these are minerals? Pick all that apply.", "question_type": "multi_select",
         "options": ["quartz", "granite", "mica", "shale"]},
        {"question_number": 3, "question_text": "What breaks rock into small pieces?", "question_type": "short_answer"},
        {"question_number": 4, "question_text": "Explain how a sedimentary rock forms.", "question_type": "open_response"},
        {"question_number": 8, "question_text": "Match each rock with how it forms.", "question_type": "short_answer",
         "visual": {"type": "match_list", "items": ["granite", "sandstone", "marble"],
                    "choices": ["cooling", "pressing together", "heat and pressure", "weathering"]}},
    ],
}
QUIZ_KEY = {"answer_key": [
    {"question_number": 1, "correct_answer": "igneous", "points": 1},
    {"question_number": 2, "correct_answer": "quartz, mica", "points": 2},
    {"question_number": 3, "correct_answer": "weathering", "points": 1},
    {"question_number": 4, "correct_answer": "Layers of sediment are pressed and cemented together.", "points": 2},
    {"question_number": 8, "correct_answer": "a. cooling; b. pressing together; c. heat and pressure", "points": 3},
]}


def _quiz(content=QUIZ, key=QUIZ_KEY, **kw):
    return {"output_template_id": "quiz_test", "content_json": content, "answer_key": key, "title": content["title"],
            "work_order": {"subject": "Science", "grade_level": "5"}, "version": 1, **kw}


def _as_google(items, form_id="lulia-form-1", link="pub-lulia-1", title="Rocks quiz"):
    """What Google gives back for the items Lulia sent: every question with an id."""
    made = json.loads(json.dumps(items))
    for index, item in enumerate(made):
        item["itemId"] = f"i{index}"
        if "questionItem" in item:
            item["questionItem"]["question"]["questionId"] = f"q{index}"
    return {"formId": form_id, "info": {"title": title}, "responderUri": f"https://docs.google.com/forms/d/e/{link}/viewform",
            "settings": {"quizSettings": {"isQuiz": True}}, "items": made}


def _id(form, start):
    """The id of the question whose title starts with these words."""
    return next(item["questionItem"]["question"]["questionId"] for item in form["items"]
                if "questionItem" in item and item["title"].startswith(start))


def _response(form, rid, name, said=None, *, sent="2026-12-10T10:00:00.000Z", email=None, name_title="Your name"):
    answers = {} if name is None else {_id(form, name_title): name}
    answers.update({_id(form, start): value for start, value in (said or {}).items()})
    out = {"responseId": rid, "createTime": sent, "lastSubmittedTime": sent, "answers": {
        qid: {"questionId": qid, "textAnswers": {"answers": [{"value": v} for v in (value if isinstance(value, list) else [value])]}}
        for qid, value in answers.items()}}
    if email:
        out["respondentEmail"] = email
    return out


ALL_RIGHT = {"1.": "igneous", "2.": ["mica", "quartz"], "3.": "weathering", "4.": "Sediment gets pressed and cemented.",
             "8a.": "cooling", "8b.": "pressing together", "8c.": "heat and pressure"}


# ---------------------------------------------------------------------------
# Which Form an address names
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("url, want", [
    ("https://docs.google.com/forms/d/e/1FAIpQLSe_abc-12/viewform", "link:1FAIpQLSe_abc-12"),
    ("https://docs.google.com/forms/d/e/1FAIpQLSe_abc-12/viewform?usp=sf_link&hr_submission=xyz", "link:1FAIpQLSe_abc-12"),
    ("https://docs.google.com/forms/d/1AbCdEfG_hij/edit", "file:1AbCdEfG_hij"),
    ("https://docs.google.com/forms/d/1AbCdEfG_hij/edit#responses", "file:1AbCdEfG_hij"),
    ("https://docs.google.com/forms/d/1AbCdEfG_hij/viewform", "file:1AbCdEfG_hij"),
    ("https://docs.google.com/forms/d/1AbCdEfG_hij", "file:1AbCdEfG_hij"),
    ("https://docs.google.com/forms/u/0/d/1AbCdEfG_hij/edit", "file:1AbCdEfG_hij"),
    ("https://docs.google.com/a/school.org/forms/d/e/1FAIpQLSe_abc/viewform", "link:1FAIpQLSe_abc"),
    ("https://forms.gle/Ab12Cd34", "short:Ab12Cd34"),
    ("https://docs.google.com/spreadsheets/d/1AbCdEfG_hij/edit", None),
    ("https://docs.google.com/presentation/d/1AbCdEfG_hij/edit", None),
    ("http://docs.google.com/forms/d/1AbCdEfG_hij/edit", None),
    ("https://evil.example/forms/d/1AbCdEfG_hij/edit", None),
    ("not an address", None), ("", None), (None, None),
])
def test_what_an_address_names(url, want):
    assert fa.form_key(url) == want


def test_a_form_is_found_however_classroom_holds_it():
    link = "https://docs.google.com/forms/d/e/pub-1234/viewform"
    made = fa.in_material({"form": {"formUrl": link, "title": "Quiz", "responseUrl": "https://docs.google.com/spreadsheets/d/zzzzz/edit"}})
    assert (made["keys"], made["id"], made["title"], made["url"]) == (["link:pub-1234"], None, "Quiz", link)
    assert fa.in_material({"link": {"url": link, "title": "Quiz"}})["keys"] == ["link:pub-1234"]
    drive = fa.in_material({"driveFile": {"driveFile": {"id": "abcdef", "alternateLink": "https://docs.google.com/forms/d/abcdef/edit"}}})
    assert (drive["keys"], drive["id"]) == (["file:abcdef"], "abcdef")
    for other in ({"link": {"url": "https://ixl.com/"}}, {"youtubeVideo": {"id": "x"}}, {}, None,
                  {"driveFile": {"driveFile": {"id": "a", "alternateLink": "https://docs.google.com/presentation/d/abcdef/edit"}}}):
        assert fa.in_material(other) is None


# ---------------------------------------------------------------------------
# A Form's questions and who sent a response
# ---------------------------------------------------------------------------
def _text(title, qid="q", **kw):
    return {"title": title, "questionItem": {"question": {"questionId": qid, "textQuestion": {}, **kw}}}


@pytest.mark.parametrize("title, want", [
    ("Your name", "full"), ("Name", "full"), ("Name:", "full"), ("First and Last Name", "full"), ("What is your full name?", "full"),
    ("Student's Name (First and Last)", "full"), ("First Name", "first"), ("Last name", "last"), ("Please type your first name.", "first"),
    ("Name the process that breaks down rock.", None), ("What is the name of this mineral?", None), ("Name two gases", None),
    ("Which rock?", None),
])
def test_which_question_asks_for_a_name(title, want):
    questions, _ = fa.read_form({"items": [_text(title)]})
    assert fa.asks_name(questions[0]) == want


def test_questions_about_the_student_are_never_the_quiz():
    form = {"items": [_text("Name", "n"), _text("Email address", "e"), _text("Class Period", "p"), _text("Today's date", "d"),
                      _text("Teacher", "t"), _text("Student ID number", "s"), _text("What grade are you in?", "g"),
                      _text("What is the atomic number of carbon?", "a"), _text("Number", "x"),
                      _text("Period", "y", grading={"pointValue": 1})]}
    questions, _ = fa.read_form(form)
    assert fa.about_student(questions) == {"n", "e", "p", "d", "t", "s", "g"}


def test_a_forms_sections_passages_and_grids_are_read():
    form = {"info": {"title": "Reading", "description": "Read first."}, "items": [
        {"title": "The Fox", "description": "A fox ran.", "textItem": {}},
        {"title": "Part 2", "pageBreakItem": {}},
        {"title": "Pick", "questionItem": {"image": {}, "question": {"questionId": "a", "choiceQuestion": {
            "type": "RADIO", "options": [{"value": "x"}, {"isOther": True}]}, "grading": {
                "pointValue": 2, "correctAnswers": {"answers": [{"value": "x"}]}}}}},
        {"title": "Match", "questionGroupItem": {"grid": {"columns": {"type": "RADIO", "options": [{"value": "hot"}, {"value": "cold"}]}},
                                                 "questions": [{"questionId": "r1", "rowQuestion": {"title": "ice"}},
                                                               {"questionId": "r2", "rowQuestion": {"title": "fire"}}]}},
        {"title": "", "imageItem": {}},
    ]}
    questions, sections = fa.read_form(form)
    assert [(q.id, q.title, q.kind, q.options, q.section) for q in questions] == [
        ("a", "Pick", "choice", ["x"], 1), ("r1", "Match — ice", "choice", ["hot", "cold"], 1),
        ("r2", "Match — fire", "choice", ["hot", "cold"], 1)]
    assert (questions[0].rights, questions[0].points, questions[0].picture) == (["x"], 2.0, True)
    assert sections == [{"title": "Reading", "lines": ["Read first.", "The Fox\nA fox ran."]}, {"title": "Part 2", "lines": []}]


def _groups(names, emails=None):
    form = {"items": [_text("Name", "n")]}
    questions, _ = fa.read_form(form)
    rows = [{"responseId": f"r{i}", "lastSubmittedTime": f"2026-12-10T10:{i:02d}:00Z", "respondentEmail": (emails or {}).get(i),
             "answers": {"n": {"textAnswers": {"answers": [{"value": name}]}}}} for i, name in enumerate(names)]
    return fa.grouped(fa.read_responses(rows, questions), "t", "c")


def _who(names, people, known=None, emails=None):
    groups = _groups(names, emails)
    fa.match_people(groups, people, known or {})
    return {r.id: (g["person"], g["how"]) for g in groups for r in g["responses"]}


PEOPLE = {"u1": ["Ava Stone", "Ava Stone"], "u2": ["Benjamin Cole", "Ben Cole"], "u3": ["Cy Reed", ""], "u4": ["Emma Diaz", ""],
          "u5": ["Emma Fox", ""]}


def test_a_response_is_the_student_whose_name_is_on_it():
    got = _who(["stone, ava", "Ben Cole", "Cy J. Reed", "Emma", "Somebody Else", ""], PEOPLE)
    assert got == {"r0": ("u1", "same"), "r1": ("u2", "same"), "r2": ("u3", "close"), "r3": (None, None),
                   "r4": (None, None), "r5": (None, None)}


def test_a_first_name_alone_counts_only_when_one_student_has_it():
    assert _who(["Ava"], PEOPLE) == {"r0": ("u1", "first")}
    assert _who(["Ava", "ava stone"], PEOPLE) == {"r0": (None, None), "r1": ("u1", "same")}      # the full name wins
    assert _who(["Ava", "AVA"], PEOPLE) == {"r0": (None, None), "r1": (None, None)}              # two claim one student


def test_a_student_who_sent_the_form_twice_is_one_student():
    groups = _groups(["Ava Stone", "ava stone", "Ben Cole"])
    assert [[r.id for r in g["responses"]] for g in groups] == [["r2"], ["r1", "r0"]]           # newest first
    assert _who(["Ava Stone", "Ava Stone"], PEOPLE, emails={0: "a@x.org", 1: "b@x.org"}) == {"r0": ("u1", "same"), "r1": ("u1", "same")}


def test_a_name_the_teacher_placed_before_is_known_again():
    response = fa.read_responses([{"responseId": "r", "answers": {"n": {"textAnswers": {"answers": [{"value": "Em"}]}}}}],
                                 fa.read_form({"items": [_text("Name", "n")]})[0])[0]
    marks = fa.who_keys("t", "c", response)
    assert "Em" not in json.dumps(marks) and fa.who_keys("t", "other", response) != marks
    assert _who(["em"], PEOPLE, {marks["name"]: "u4"}) == {"r0": ("u4", "same")}
    emma = fa.who_keys("t", "c", fa.Response("r", "", "Emma", "", {}))
    assert _who(["Emma"], PEOPLE, {emma["name"]: "u4"}) == {"r0": (None, None)}                 # two students are Emma


# ---------------------------------------------------------------------------
# Lulia's Form: which question is which, and what each earned
# ---------------------------------------------------------------------------
def _read(form, response, row=None):
    asks, gone = fa.lulia_asks(form_plan(row or _quiz()), fa.read_form(form)[0])
    return (*fa.read_answers(response, asks), gone)


def test_every_question_of_the_sheet_is_found_in_its_form():
    form = _as_google(form_plan(_quiz())["items"])
    read, marks, gone = _read(form, _response(form, "r", "Ava Stone", ALL_RIGHT))
    assert gone == [] and read.notes == {}
    assert read.answers == {1: "igneous", 2: "quartz; mica", 3: "weathering", 4: "Sediment gets pressed and cemented.",
                            8: "a. cooling; b. pressing together; c. heat and pressure"}
    assert {n: (m["share"], m["needs_review"]) for n, m in marks.items()} == {1: (1.0, False), 2: (1.0, False), 8: (1.0, False)}
    assert "Ava" not in str(read)


def test_wrong_partly_right_and_blank_answers():
    form = _as_google(form_plan(_quiz())["items"])
    read, marks, _ = _read(form, _response(form, "r", "Ava", {"1.": "sedimentary", "2.": ["quartz", "shale"], "8a.": "cooling",
                                                              "8b.": "weathering"}))
    assert marks[1]["share"] == 0 and marks[1]["reason"] == 'Picked "sedimentary". The key is "igneous".' and not marks[1]["needs_review"]
    assert marks[2]["share"] == 0 and marks[2]["needs_review"] and "1 of the 2 right choices and 1 wrong" in marks[2]["reason"]
    assert round(marks[8]["share"], 2) == 0.33 and marks[8]["needs_review"]
    assert marks[8]["reason"] == ('1 of 3 parts right: b is "pressing together", not "weathering"; c was left blank ("heat and pressure").')
    assert read.answers[3] == "" and read.notes == {3: [fa.NOT_ANSWERED], 4: [fa.NOT_ANSWERED]}


def test_a_form_the_teacher_changed_still_lines_up():
    form = _as_google(form_plan(_quiz())["items"])
    for item in form["items"]:
        if item["title"].startswith("3."):
            item["title"] = "3. What wears rock down into pieces?"             # the words were fixed
    form["items"] = [i for i in form["items"] if not i["title"].startswith(("1.", "8b."))] + [_text("5. An extra one", "extra")]
    read, marks, gone = _read(form, _response(form, "r", "Ava", {"3.": "weathering"}))
    assert gone == [1, 8] and set(read.answers) == {2, 3, 4} and read.answers[3] == "weathering"


def test_an_answer_typed_under_other_is_not_marked_by_code():
    question = fa.Question("q", "Pick", kind="choice", options=["a", "b"])
    assert fa.mark_pick(question, ["something else"], ["a"]) is None
    assert fa.mark_pick(question, ["a"], []) is None


def test_options_that_differ_only_in_a_sign_are_told_apart():
    assert fa.option_named(["-5", "5"], "-5") == "-5" and fa.option_named(["-5", "5"], "5") == "5"
    assert fa.option_named(["-5", "5"], "+5") is None
    assert fa.option_named(["Igneous", "Other rock"], "a") == "Igneous" and fa.option_named(["Igneous"], "gneiss") is None


# ---------------------------------------------------------------------------
# A stand-in Google with one Form
# ---------------------------------------------------------------------------
class FakeForms:
    """One course, one assignment that holds a Form, and the responses to it."""

    def __init__(self, form, students, *, material, points=9, from_lulia=True):
        self.form, self.students, self.material, self.points = form, students, material, points
        self.from_lulia, self.open, self.responses = from_lulia, True, []
        self.patched, self.check_current, self.others = [], None, {}

    def submission(self, s):
        out = {"id": s["id"], "userId": s["user"], "state": s.get("state", "CREATED"), "late": s.get("late", False)}
        return {**out, **{k: s[k] for k in ("draftGrade", "assignedGrade") if s.get(k) is not None}}

    def coursework(self):
        return {"id": "work1", "title": "Rocks quiz", "state": "PUBLISHED", "maxPoints": self.points,
                "alternateLink": "https://classroom.google.com/c/1/a/2", "associatedWithDeveloper": self.from_lulia,
                "materials": [self.material]}

    async def pages(self, url, key, params):
        if key == "courseWork":
            return [self.coursework(), {"id": "other", "title": "Reading log", "materials": [{"link": {"url": "https://ixl.com"}}]}]
        if key == "students":
            return [{"userId": s["user"], "profile": {"name": {"fullName": s["name"]}}} for s in self.students]
        if key == "responses":
            form_id = url.removeprefix(f"{FORMS}/").removesuffix("/responses")
            if not self.open or form_id != self.form["formId"]:
                raise sync.SyncError("permission", "no", 403)
            return self.responses
        assert key == "studentSubmissions"
        return [self.submission(s) for s in self.students]

    async def json(self, method, url, params=None, json=None):
        if method == "PATCH":
            self.patched.append((url.rsplit("/", 1)[1], params, json))
            return {}
        if url.startswith(FORMS):
            form_id = url.rsplit("/", 1)[1]
            if form_id in self.others:
                return self.others[form_id]
            if not self.open or form_id != self.form["formId"]:
                raise sync.SyncError("not_found", "This Google item is unavailable.", 404)
            return self.form
        if "studentSubmissions/" in url:
            return self.submission(next(s for s in self.students if s["id"] == url.rsplit("/", 1)[1]))
        return self.coursework()


CLASS = [{"id": "sub1", "user": "user1", "name": "Ava Stone"}, {"id": "sub2", "user": "user2", "name": "Ben Cole", "state": "TURNED_IN"},
         {"id": "sub3", "user": "user3", "name": "Cy Reed"}]


def _connect(room, google):
    async def api_for(_teacher, provider, **options):
        return google

    room["monkeypatch"].setattr(work, "api_for", api_for)
    return google


def _lulia_form(room, *, row=None, material=None, responder=True, responses=(), students=CLASS):
    """A quiz of Lulia's saved as a Form and given in Classroom."""
    row = row or _quiz()
    aid = _sql("""INSERT INTO assignments (class_id,teacher_id,title,output_template_id,output_format,status,work_order,
                                           content_json,questions,answer_key,version)
                  VALUES (%s,%s,%s,'quiz_test','html','complete',%s,%s,%s,%s,1) RETURNING assignment_id::text""",
               room["class_id"], room["teacher"]["teacher_id"], row["title"], Json(row["work_order"]), Json(row["content_json"]),
               Json(row["content_json"]["questions"]), Json(row["answer_key"]))[0][0]
    form_id, link = f"form{uuid.uuid4().hex[:12]}", f"pub{uuid.uuid4().hex[:12]}"
    form = _as_google(form_plan(row)["items"], form_id, link)
    _sql("""INSERT INTO google_exports (teacher_id,assignment_id,kind,variant,version,google_subject,google_file_id,url,responder_url)
            VALUES (%s,%s,'form','student',1,'subject',%s,%s,%s)""", room["teacher"]["teacher_id"], aid, form_id,
         f"https://docs.google.com/forms/d/{form_id}/edit", form["responderUri"] if responder else None)
    google = _connect(room, FakeForms(form, students, material=material or {"form": {"formUrl": form["responderUri"], "title": "Rocks quiz"}}))
    google.responses = [_response(form, *args) if isinstance(args, tuple) else args for args in responses]
    google.assignment_id = aid
    return google


def _list(room):
    r = room["client"].get(BASE, params={"class_id": room["class_id"]})
    assert r.status_code == 200, r.text
    return r.json()["work"]


def _detail(room):
    r = room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]})
    assert r.status_code == 200, r.text
    return r.json()


def _rows(room):
    return {p["id"]: p for p in _detail(room)["papers"]}


def _grade(room, sub, **more):
    return room["client"].post(f"{BASE}/{room['course']}/work1/papers/{sub}/grade", json={"class_id": room["class_id"], **more})


# ---------------------------------------------------------------------------
# Lulia's quiz, from the list to the score sent back
# ---------------------------------------------------------------------------
def test_a_form_quiz_is_listed_with_its_responses(room):
    google = _lulia_form(room, responses=[("r1", "Ava Stone", ALL_RIGHT)])
    [item] = _list(room)
    assert (item["kind"], item["own"], item["setup"], item["responses"], item["total"], item["turned_in"], item["started"]) == \
        ("form", False, None, 1, 3, 1, 0)
    assert item["assignment_id"] == google.assignment_id


@pytest.mark.parametrize("material", ["link", "edit", "drive"])
def test_the_same_form_is_known_by_its_other_addresses(room, material):
    google = _lulia_form(room)
    edit = f"https://docs.google.com/forms/d/{google.form['formId']}/edit"
    google.material = {"link": {"link": {"url": google.form["responderUri"]}}, "edit": {"form": {"formUrl": edit}},
                       "drive": {"driveFile": {"driveFile": {"id": google.form["formId"], "alternateLink": edit}, "shareMode": "VIEW"}}}[material]
    [item] = _list(room)
    assert (item["kind"], item["assignment_id"], item["setup"]) == ("form", google.assignment_id, None)


def test_a_form_saved_without_its_link_is_still_lulias(room):
    google = _lulia_form(room, responder=False)
    [item] = _list(room)
    assert (item["assignment_id"], item["own"], item["setup"]) == (google.assignment_id, False, None)
    assert _detail(room)["papers"]


def test_who_sent_it_is_read_from_the_form_not_from_classroom(room):
    _lulia_form(room, responses=[("r1", "ava stone", ALL_RIGHT), ("r2", "Somebody Else", {}), ("r3", "Cy", {})])
    detail = _detail(room)
    rows = {p["id"]: p for p in detail["papers"]}
    assert detail["kind"] == "form" and detail["form"]["opened"] and detail["form"]["responses"] == 3
    assert (rows["sub1"]["status"], rows["sub1"]["turned_in"], rows["sub1"]["typed"]) == ("ready", True, None)   # never marked as done
    assert rows["sub1"]["url"].endswith("/edit#response=r1")
    assert (rows["sub2"]["status"], rows["sub2"]["turned_in"]) == ("no_response", True)
    assert (rows["sub3"]["status"], rows["sub3"]["typed"]) == ("ready", "Cy")
    assert [(r["response_id"], r["name"]) for r in detail["form"]["loose"]] == [("r2", "Somebody Else")]


def test_a_response_is_graded_as_a_draft_with_code_marking_the_picks(room, no_judge):
    _lulia_form(room, responses=[("r1", "Ava Stone", {**ALL_RIGHT, "2.": ["quartz"]})])
    done = _grade(room, "sub1")
    assert done.status_code == 200, done.text
    paper = _rows(room)["sub1"]["paper"]
    review = _review(room, paper["submission_id"])
    marks = {g["question_number"]: (float(g["points_earned"]), float(g["points_possible"])) for g in review["grades"]}
    assert marks[1] == (1, 1) and marks[2] == (0, 2) and marks[3] == (1, 1) and marks[8] == (3, 3)
    assert paper["possible"] == 9 and review["approved_at"] is None
    assert [item["n"] for items, _ in no_judge for item in items] == [4]          # only the explanation was judged
    assert "Ava" not in json.dumps([items for items, _ in no_judge], default=str)
    assert review["classroom"]["kind"] == "form" and review["classroom"]["url"].endswith("#response=r1")


def test_the_same_response_is_not_graded_twice_and_a_new_one_is(room):
    google = _lulia_form(room, responses=[("r1", "Ava Stone", {"1.": "sedimentary"})])
    first = _grade(room, "sub1").json()
    assert _rows(room)["sub1"]["status"] == "graded"
    assert _grade(room, "sub1").json()["status"] == "unchanged"
    google.responses.append(_response(google.form, "r9", "Ava Stone", ALL_RIGHT, sent="2026-12-11T09:00:00Z"))
    assert _rows(room)["sub1"]["status"] == "changed"
    again = _grade(room, "sub1").json()
    assert again["status"] == "graded" and again["submission_id"] != first["submission_id"]
    assert "sent the Form 2 times" in again["paper"]["note"] and again["paper"]["review_state"] == "needs_you"


def test_a_first_name_alone_is_graded_with_a_note(room):
    _lulia_form(room, responses=[("r1", "Cy", ALL_RIGHT)])
    paper = _grade(room, "sub3").json()["paper"]
    assert paper["note"] == work.FIRST_NAME_ONLY and paper["review_state"] == "needs_you"


def test_the_teacher_says_whose_a_response_is_and_lulia_remembers(room):
    google = _lulia_form(room, responses=[("r1", "A-Dawg", ALL_RIGHT), ("r2", "Ben Cole", ALL_RIGHT)])
    assert _grade(room, "sub1").status_code == 409                                  # nobody by that name yet
    assert _grade(room, "sub1", response_id="r2").status_code == 409                # Ben's
    assert _grade(room, "sub1", response_id="nope").status_code == 409
    done = _grade(room, "sub1", response_id="r1")
    assert done.status_code == 200, done.text
    detail = _detail(room)
    assert detail["form"]["loose"] == []
    sid = {p["id"]: p for p in detail["papers"]}["sub1"]["paper"]["submission_id"]
    _sql("UPDATE grades SET needs_review=FALSE WHERE submission_id=%s", sid)
    _sql("UPDATE submissions SET status='graded', approved_at=NOW() WHERE submission_id=%s", sid)
    # The next quiz: the same nickname, a new Form.
    google.form = _as_google(form_plan(_quiz())["items"], google.form["formId"], "pub-next")
    _sql("DELETE FROM classroom_papers WHERE submission_id IS NULL")
    google.responses = [_response(google.form, "n1", "a-dawg", ALL_RIGHT, sent="2026-12-14T10:00:00Z")]
    detail = _detail(room)
    assert {p["id"]: p["status"] for p in detail["papers"]}["sub1"] == "changed" and detail["form"]["loose"] == []


def test_responses_from_another_class_are_counted_not_listed(room):
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _new_class

    other = _new_class(room["teacher"])
    _roster(room["teacher"], other, [(1, "Dee Lowe"), (2, "Ed Marsh")])
    _lulia_form(room, responses=[("r1", "Dee Lowe", {}), ("r2", "Lowe, Dee", {}), ("r3", "Zed", {})])
    form = _detail(room)["form"]
    assert [r["name"] for r in form["loose"]] == ["Zed"]
    assert [e["count"] for e in form["elsewhere"]] == [1]


def test_nobody_is_missing_the_quiz_while_a_response_has_no_student(room):
    """Two students called Emma in a real class: the response signed "Emma" is one of theirs."""
    google = _lulia_form(room, responses=[("r1", "Ava Stone", ALL_RIGHT), ("r2", "Nickname", ALL_RIGHT)])
    _grade(room, "sub1")

    def cells():
        book = room["client"].get(f"/api/v1/gradebook/classes/{room['class_id']}", params={"term_id": "all"}).json()
        column = next(c for c in book["columns"] if c.get("assignment_id") == google.assignment_id)
        return {s["class_number"]: s["cells"][column["key"]]["state"] for s in book["students"]}

    def ask(number):
        return room["client"].get(f"{BASE}/student-copy", params={
            "class_id": room["class_id"], "assignment_id": google.assignment_id, "student_id": room["kids"][number]}).json()

    _detail(room)
    assert cells()[3] == "empty" and ask(3)["status"] == "unplaced" and cells()[3] == "empty"
    assert _grade(room, "sub2", response_id="r2").status_code == 200           # the teacher says it is Ben's
    _detail(room)
    assert cells()[3] == "missing" and ask(3)["status"] == "no_copy"
    google.open = False                                                        # and then Lulia cannot look
    assert ask(3)["status"] == "unplaced" and cells()[3] == "empty"


def test_a_form_lulia_cannot_open_says_so(room):
    google = _lulia_form(room, responses=[("r1", "Ava Stone", ALL_RIGHT)])
    google.open = False
    assert _list(room)[0]["responses"] is None
    detail = _detail(room)
    assert not detail["form"]["opened"]
    assert {(p["status"], *p["file_ids"]) for p in detail["papers"]} == {("needs_file", google.form["formId"])}
    r = _grade(room, "sub1")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "needs_file"


def test_approved_scores_go_back_as_draft_grades(room):
    google = _lulia_form(room, responses=[("r1", "Ava Stone", {**ALL_RIGHT, "4.": ""})])
    sid = _grade(room, "sub1").json()["submission_id"]
    _sql("UPDATE grades SET needs_review=FALSE WHERE submission_id=%s", sid)
    _sql("UPDATE submissions SET status='graded', approved_at=NOW() WHERE submission_id=%s", sid)
    r = room["client"].post(f"{BASE}/{room['course']}/work1/scores", json={"class_id": room["class_id"]})
    assert r.status_code == 200, r.text
    assert [(sub, body) for sub, _, body in google.patched] == [("sub1", {"draftGrade": 7})]


def test_the_gradebook_opens_a_students_response(room):
    google = _lulia_form(room, responses=[("r1", "Ava Stone", ALL_RIGHT)])
    _grade(room, "sub1")
    ava = _sql("SELECT student_id::text FROM students WHERE class_id=%s AND display_name='Ava Stone'", room["class_id"])[0][0]
    ben = _sql("SELECT student_id::text FROM students WHERE class_id=%s AND display_name='Ben Cole'", room["class_id"])[0][0]
    for student, want in ((ava, "/edit#response=r1"), (ben, None)):
        r = room["client"].get(f"{BASE}/student-copy", params={
            "class_id": room["class_id"], "assignment_id": google.assignment_id, "student_id": student})
        assert r.status_code == 200, r.text
        assert r.json()["kind"] == "form" and (r.json()["url"] or "").endswith(want or "") and bool(r.json()["url"]) == bool(want)


# ---------------------------------------------------------------------------
# A Form the teacher made
# ---------------------------------------------------------------------------
def _graded(qid, title, kind, rights, points=1):
    question = {"questionId": qid, **kind, "grading": {"pointValue": points, "correctAnswers": {"answers": [{"value": r} for r in rights]}}}
    return {"title": title, "questionItem": {"question": question}}


def _pick(options, kind="RADIO"):
    return {"choiceQuestion": {"type": kind, "options": [{"value": o} for o in options]}}


def _own_form(form_id="own-form-1", link="pub-own-1"):
    return {"formId": form_id, "info": {"title": "Cells quiz", "documentTitle": "Cells quiz"},
            "responderUri": f"https://docs.google.com/forms/d/e/{link}/viewform", "settings": {"quizSettings": {"isQuiz": True}}, "items": [
        _text("First and Last Name", "name"),
        _text("Class Period", "period"),
        _graded("o1", "Which part makes energy?", _pick(["mitochondria", "nucleus"]), ["mitochondria"], 2),
        _graded("o2", "Which are in a plant cell?", _pick(["cell wall", "chloroplast", "tail"], "CHECKBOX"), ["cell wall", "chloroplast"], 2),
        _graded("o3", "What controls the cell?", {"textQuestion": {}}, ["nucleus", "the nucleus"]),
        {"title": "Explain why plants need light.", "questionItem": {"question": {
            "questionId": "o4", "textQuestion": {"paragraph": True}, "grading": {"pointValue": 3}}}},
        {"title": "How did you feel about this quiz?", "questionItem": {"question": {"questionId": "o5", "scaleQuestion": {"low": 1, "high": 5}}}},
    ]}


class _Model:
    """A stand-in for the model that drafts a key."""

    def __init__(self, answers):
        self.sent, self.answers = [], answers
        self.messages = self

    def create(self, **kw):
        self.sent.append(kw)

        class Block:
            type, text = "text", json.dumps({"answers": self.answers})

        class Reply:
            content, stop_reason, usage = [Block], "end_turn", None
        return Reply


@pytest.fixture
def own(room, monkeypatch):
    form = _own_form(f"own{uuid.uuid4().hex[:10]}", f"pub{uuid.uuid4().hex[:10]}")
    google = _connect(room, FakeForms(form, CLASS, material={"form": {"formUrl": form["responderUri"], "title": "Cells quiz"}}, from_lulia=False))
    google.model = _Model([{"n": 4, "answer": "Light gives the energy for photosynthesis.", "kind": "open", "alternatives": [], "unsure": None}])
    monkeypatch.setattr(fa, "draft_key", lambda layout, real=fa.draft_key, **kw: real(layout, **{**kw, "client": google.model}))
    return google


def _own(room, method="get", **body):
    path = f"{BASE}/{room['course']}/work1/own"
    if method == "get":
        return room["client"].get(path, params={"class_id": room["class_id"]})
    return getattr(room["client"], method)(path, json={"class_id": room["class_id"], **body})


def _boxes(setup):
    return {b["number"]: b for s in setup["slides"] for b in s["boxes"]}


def _as_saved(setup, **changes):
    keep = ("number", "answer", "alternatives", "points", "graded", "kind", "answers")
    return [{k: {**b, **changes.get(f"q{n}", {})}[k] for k in keep} for n, b in _boxes(setup).items()]


def test_a_teachers_own_form_waits_for_its_setup(room, own):
    [item] = _list(room)
    assert (item["kind"], item["own"], item["setup"], item["file_id"], item["responses"]) == ("form", True, "needed", None, None)
    r = room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "setup_needed"
    state = _own(room).json()
    assert (state["kind"], state["opened"], state["setup"], state["file"]["id"]) == ("form", False, None, None)


def test_the_form_the_teacher_chooses_has_to_be_this_one(room, own):
    r = _own(room, "post")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "needs_file"
    own.others["another-form"] = _own_form("another-form", "pub-another")
    r = _own(room, "post", file_ids=["another-form"])
    assert r.status_code == 409 and r.json()["detail"]["code"] == "different_form" and "Cells quiz" in r.text
    r = _own(room, "post", file_ids=["another-form", own.form["formId"]])
    assert r.status_code == 200, r.text
    assert r.json()["setup"]["kind"] == "form" and _list(room)[0]["setup"] == "key"


def test_the_key_comes_from_the_form_and_only_the_rest_is_drafted(room, own):
    setup = _own(room, "post", file_ids=[own.form["formId"]]).json()["setup"]
    boxes = _boxes(setup)
    assert [b["label"] for b in boxes.values()] == ["Which part makes energy?", "Which are in a plant cell?", "What controls the cell?",
                                                    "Explain why plants need light.", "How did you feel about this quiz?"]
    assert (boxes[1]["answers"], boxes[1]["points"], boxes[1]["from_form"], boxes[1]["options"]) == \
        (["mitochondria"], 2, True, ["mitochondria", "nucleus"])
    assert boxes[2]["answers"] == ["cell wall", "chloroplast"] and boxes[2]["type"] == "multi"
    assert (boxes[3]["answer"], boxes[3]["alternatives"]) == ("nucleus", ["the nucleus"])
    assert (boxes[4]["answer"], boxes[4]["kind"], boxes[4]["points"]) == ("Light gives the energy for photosynthesis.", "open", 3)
    assert not boxes[5]["graded"] and boxes[5]["why_off"] == fa.NOT_IN_QUIZ
    [sent] = own.model.sent
    asked = json.loads(sent["messages"][0]["content"])
    assert [q["n"] for s in asked["sections"] for q in s["questions"]] == [4]


def test_a_saved_key_grades_the_class(room, own, no_judge):
    setup = _own(room, "post", file_ids=[own.form["formId"]]).json()["setup"]
    assert _own(room, "put", boxes=_as_saved(setup, q1={"answers": []})).status_code == 422           # nothing ticked
    saved = _own(room, "put", boxes=_as_saved(setup))
    assert saved.status_code == 200, saved.text
    own.responses = [_response(own.form, "r1", "Ava Stone", {"Which part": "mitochondria", "Which are": ["chloroplast", "cell wall"],
                                                             "What controls": "The nucleus", "Explain": "Because Ava Stone said so",
                                                             "Class Period": "3"}, name_title="First and Last")]
    assert _rows(room)["sub1"]["status"] == "ready" and _list(room)[0]["responses"] == 1
    paper = _grade(room, "sub1").json()["paper"]
    marks = {g["question_number"]: (float(g["points_earned"]), float(g["points_possible"])) for g in _review(room, paper["submission_id"])["grades"]}
    assert marks == {1: (2, 2), 2: (2, 2), 3: (1, 1), 4: (0, 3)}
    book = room["client"].get(f"/api/v1/gradebook/classes/{room['class_id']}", params={"term_id": "all"}).json()
    assert [c["category"] for c in book["columns"]] == ["quiz"]
    judged = json.dumps([items for items, _ in no_judge], default=str)
    assert "Because" in judged and "Ava" not in judged
    # The teacher changes the key: the paper is marked again when it is graded next.
    now = _own(room).json()["setup"]
    assert _own(room, "put", boxes=_as_saved(now, q1={"answers": ["nucleus"]})).status_code == 200
    assert _rows(room)["sub1"]["status"] == "key_changed"
    paper = _grade(room, "sub1").json()["paper"]
    marks = {g["question_number"]: float(g["points_earned"]) for g in _review(room, paper["submission_id"])["grades"]}
    assert marks[1] == 0 and marks[2] == 2


def test_a_question_added_after_the_key_was_saved_is_not_graded(room, own):
    setup = _own(room, "post", file_ids=[own.form["formId"]]).json()["setup"]
    _own(room, "put", boxes=_as_saved(setup))
    own.form["items"].insert(2, _text("A new question", "new"))
    own.form["items"] = [i for i in own.form["items"] if i["title"] != "What controls the cell?"]
    own.responses = [_response(own.form, "r1", "Ava Stone", {"Which part": "mitochondria"}, name_title="First and Last")]
    sid = _grade(room, "sub1").json()["submission_id"]
    assert sorted(g["question_number"] for g in _review(room, sid)["grades"]) == [1, 2, 4]


def test_names_on_the_class_list_never_reach_the_model(room, own):
    own.form["items"].append({"title": "What did Ava Stone find in the pond?", "questionItem": {"question": {
        "questionId": "o6", "textQuestion": {}, "grading": {"pointValue": 1}}}})
    _own(room, "post", file_ids=[own.form["formId"]])
    assert "find in the pond" in str(own.model.sent) and "Ava" not in str(own.model.sent)


def test_another_teacher_sees_nothing_of_a_form_setup(room, own):
    from fastapi.testclient import TestClient
    from tests.test_scan_batches import _auth, _register

    _own(room, "post", file_ids=[own.form["formId"]])
    stranger = TestClient(room["app"], headers=_auth(_register("forms-stranger")))
    r = stranger.get(f"{BASE}/{room['course']}/work1/own", params={"class_id": room["class_id"]})
    assert r.status_code in (403, 404)


def test_own_form_rows_stay_out_of_the_lists_of_sheets(room, own):
    _own(room, "post", file_ids=[own.form["formId"]])
    row = _sql("SELECT status, output_template_id, output_format FROM assignments WHERE class_id=%s", room["class_id"])
    assert row == [(own_slides.STATUS, own_slides.TEMPLATE, "google_form")]
