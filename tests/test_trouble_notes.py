"""What a student had trouble with, and the report comment Lulia suggests (Phase 102).

Both are for the teacher only. The note is written by code from the marks and the key; the
comment's model call never sees the student's name.

Run: docker compose exec api pytest tests/test_trouble_notes.py -v
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from src.lms_agents.tools import trouble_notes as tn
from src.lms_agents.tools.roster_privacy import Roster
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register

BASE = f"{API}/api/v1/gradebook"


# ---------------------------------------------------------------------------
# 1. No database
# ---------------------------------------------------------------------------
def _key(*codes):
    return [{"question_number": n, "question": {"question_text": f"Q{n}", "standard_code": c}}
            for n, c in enumerate(codes, start=1)]


def _marks(*rows):
    return [{"question_number": n, "points_earned": e, "points_possible": p, "student_response": r}
            for n, (e, p, r) in enumerate(rows, start=1)]


def test_a_paper_note_names_the_questions_the_standard_and_the_blanks():
    key = _key("6.RP.A.1", "6.RP.A.3b", "6.RP.A.3b", "6.RP.A.3b", "6.NS.A.1")
    note = tn.paper_note(_marks((1, 1, "3:4"), (0, 1, ""), (0, 1, "12"), (1, 2, "5 mph"), (1, 1, "2")), key)
    assert note["sentence"] == ("Missed 2 of 5 (questions 2 and 3), all on 6.RP.A.3b. "
                                "Partly right on question 4. Left question 2 blank.")
    assert note["focus"]["code"] == "6.RP.A.3b" and note["lost"] == 3 and note["total"] == 5
    # Most, not all: one lost question is on another standard.
    note = tn.paper_note(_marks((0, 1, "1"), (0, 1, "2"), (0, 1, "3"), (1, 1, "4"), (1, 1, "5")), key)
    assert note["sentence"] == "Missed 3 of 5 (questions 1, 2 and 3), most of them on 6.RP.A.3b."
    # Only partly right, and no standard stands out when they are spread out.
    note = tn.paper_note(_marks((0.5, 1, "a"), (1, 1, "b"), (1, 1, "c"), (1, 1, "d"), (0.5, 1, "e")), key)
    assert note["sentence"] == "Partly right on 2 of 5 (questions 1 and 5)." and note["focus"] is None


def test_a_one_standard_sheet_names_no_standard_and_a_clean_paper_says_so():
    key = _key("1.OA.C.6", "1.OA.C.6", "1.OA.C.6")
    assert tn.paper_note(_marks((0, 2, "8"), (2, 2, "11"), (2, 2, "12")), key)["sentence"] == "Missed 1 of 3 (question 1)."
    assert tn.paper_note(_marks((2, 2, "7"), (2, 2, "11"), (2, 2, "12")), key)["sentence"] == "Every question right."
    assert tn.paper_note(_marks((0, 0, "")), key) is None                     # nothing on it carries points
    assert tn.paper_note(_marks((0, 1, "x")), [])["sentence"] == "Missed 1 of 1 (question 1)."   # a key with no standards


FACTS = {
    "subject": "Math 6", "term": "Quarter 2", "overall_percent": 84, "by_kind_of_work": {"Quizzes": 80},
    "graded_papers": 5, "trend": "rising",
    "strengths": [{"code": "6.RP.A.1", "skill": "Understand the concept of a ratio and use ratio language.", "percent": 92}],
    "next_steps": [{"code": "6.RP.A.3b", "skill": "Solve unit rate problems including those involving unit pricing.",
                    "percent": 50}],
    "missing_work": {"count": 2, "titles": ["Ben Vale retake", "Lab"]},
    "papers_with_trouble": [],
}
STUDENT = {"student_id": "s1", "class_number": 1, "display_name": "Ava Stone"}
ROSTER = Roster([
    {"student_id": "s1", "class_id": "c1", "class_name": "Math 6", "class_number": 1, "display_name": "Ava Stone"},
    {"student_id": "s2", "class_id": "c1", "class_name": "Math 6", "class_number": 2, "display_name": "Ben Vale"},
])


def test_the_plain_comment_is_written_from_the_facts():
    text = tn.plain_comment(FACTS, "Ava")
    assert text.startswith("Ava has 84% in Math 6 in Quarter 2.")
    assert "a strong understanding of the concept of a ratio" in text
    assert "keep practicing how to solve unit rate problems." in text           # cut before "including"
    assert "Ava's scores have gone up over Quarter 2." in text and "2 missing assignments" in text
    assert "STUDENT" not in text and "6.RP" not in text
    assert tn.plain_comment({"term": "the year"}, "Ava") == "Ava has no graded work this year yet."
    # A standard with no wording on file: the comment names the work instead of a code.
    bare = {**FACTS, "strengths": [], "next_steps": [{"code": "6.RP.A.3b", "skill": None, "percent": 40}],
            "papers_with_trouble": [{"title": "Ratios Quiz", "skill": None, "lost": 3, "total": 5}]}
    assert "Next, Ava will keep practicing the skills from Ratios Quiz." in tn.plain_comment(bare, "Ava")


def _client(reply):
    return SimpleNamespace(messages=SimpleNamespace(create=Mock(
        return_value=SimpleNamespace(content=[SimpleNamespace(type="text", text=reply)]))))


def test_the_model_never_sees_a_name_and_its_reply_gets_the_first_name():
    client = _client("STUDENT is confident with ratios. Next, STUDENT will practice unit rates and finish 2 missing assignments.")
    out = tn.suggest_comment(FACTS, STUDENT, ROSTER, "t1", client=client)
    assert out == {"body": "Ava is confident with ratios. Next, Ava will practice unit rates and finish 2 missing assignments.",
                   "written_by": "lulia"}
    prompt = client.messages.create.call_args.kwargs["messages"][0]["content"]
    assert "Ava" not in prompt and "Stone" not in prompt and "Ben" not in prompt and "Vale" not in prompt
    assert "STUDENT_1_2 retake" in prompt                    # another student's name in a title leaves as a token


@pytest.mark.parametrize("reply", [
    "STUDENT did well this quarter, and she should keep practicing unit rates.",     # a pronoun the facts never gave
    "Ava did well this quarter.",                                                     # no placeholder: not from the facts
    "STUDENT " + "worked " * 120,                                                     # far too long
    "",
])
def test_a_reply_that_breaks_the_rules_gives_the_plain_comment(reply):
    out = tn.suggest_comment(FACTS, STUDENT, ROSTER, "t1", client=_client(reply))
    assert out == {"body": tn.plain_comment(FACTS, "Ava"), "written_by": "plain"}


def test_no_model_or_a_failed_call_gives_the_plain_comment(monkeypatch):
    broken = SimpleNamespace(messages=SimpleNamespace(create=Mock(side_effect=RuntimeError("down"))))
    assert tn.suggest_comment(FACTS, STUDENT, ROSTER, "t1", client=broken)["written_by"] == "plain"
    monkeypatch.setattr("src.lms_agents.tools.claude_client.llm_api_key", lambda *a, **k: None)
    assert tn.suggest_comment(FACTS, STUDENT, ROSTER, "t1")["written_by"] == "plain"
    assert tn.first_name({"display_name": None, "class_number": 7}) == "Student 7"


# ---------------------------------------------------------------------------
# 2. Through the API
# ---------------------------------------------------------------------------
def _paper(aid, class_id, student_id, rows):
    sub = str(uuid.uuid4())
    _sql("""INSERT INTO submissions (submission_id, assignment_id, student_id, class_id, status, submission_method,
                                      approved_at, created_at)
            VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid, 'graded', 'scan_batch', %s, %s)""",
         sub, aid, student_id, class_id, datetime(2026, 11, 20), datetime(2026, 11, 19))
    for n, (earned, possible, response) in enumerate(rows, start=1):
        _sql("INSERT INTO grades (submission_id, question_number, student_response, points_earned, points_possible, "
             "decided_by, reason) VALUES (%s::uuid, %s, %s, %s, %s, 'rules', 'Teacher-only reason text')",
             sub, n, response, earned, possible)
    return sub


@pytest.fixture(scope="module")
def room():
    a, b = _register("troublea"), _register("troubleb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava Stone"), (2, "Ben Vale")])
    aid = _new_assignment(a["teacher_id"], cid)
    _sql("UPDATE assignments SET title = 'Adding Within 20', assigned_date = %s WHERE assignment_id = %s::uuid",
         date(2026, 11, 17), aid)
    sub = _paper(aid, cid, kids[1], [(0, 1, "8"), (1, 1, "11"), (1, 2, "")])
    return {"a": a, "b": b, "cid": cid, "kids": kids, "aid": aid, "sub": sub}


def test_the_panel_gets_a_note_for_each_paper_and_the_popover_gets_it_too(room):
    a, cid, ava, sub = room["a"], room["cid"], room["kids"][1], room["sub"]
    r = httpx.get(f"{BASE}/classes/{cid}/students/{ava}/report", headers=_auth(a), params={"term_id": "all"}, timeout=15)
    assert r.status_code == 200, r.text
    body = r.json()
    expected = "Missed 1 of 3 (question 1). Partly right on question 3. Left question 3 blank."
    assert body["notes"][sub]["sentence"] == expected
    assert body["comment"] is None and body["suggest_comments"] is True
    assert "Teacher-only reason text" not in r.text                         # a grade's reason is never quoted
    review = httpx.get(f"{API}/api/v1/submissions/{sub}/review", headers=_auth(a), timeout=15)
    assert review.status_code == 200 and review.json()["trouble"]["sentence"] == expected


def test_a_comment_is_kept_per_term_and_an_empty_box_removes_it(room):
    a, cid, ava = room["a"], room["cid"], room["kids"][1]
    url = f"{BASE}/classes/{cid}/students/{ava}/comment"
    r = httpx.put(url, headers=_auth(a), json={"term_id": "all", "body": "  Ava adds within 20 with care.  ", "suggested": True},
                  timeout=15)
    assert r.status_code == 200 and r.json()["comment"]["body"] == "Ava adds within 20 with care."
    report = httpx.get(f"{BASE}/classes/{cid}/students/{ava}/report", headers=_auth(a), params={"term_id": "all"}, timeout=15).json()
    assert report["comment"]["body"] == "Ava adds within 20 with care." and report["comment"]["suggested"] is True
    assert httpx.put(url, headers=_auth(a), json={"term_id": str(uuid.uuid4()), "body": "x"}, timeout=15).status_code == 404
    assert httpx.put(url, headers=_auth(a), json={"term_id": "all", "body": "  "}, timeout=15).json()["comment"] is None


def test_a_suggestion_names_the_student_and_no_one_else_and_can_be_turned_off(room):
    a, cid, ava = room["a"], room["cid"], room["kids"][1]
    url = f"{BASE}/classes/{cid}/students/{ava}/comment/suggest"
    r = httpx.post(url, headers=_auth(a), json={"term_id": "all"}, timeout=60)
    assert r.status_code == 200, r.text
    assert "Ava" in r.json()["body"] and "Ben" not in r.json()["body"] and r.json()["written_by"] in ("lulia", "plain")
    settings = httpx.put(f"{BASE}/classes/{cid}/settings", headers=_auth(a), json={"suggest_comments": False}, timeout=15)
    assert settings.status_code == 200 and settings.json()["suggest_comments"] is False
    assert httpx.post(url, headers=_auth(a), json={"term_id": "all"}, timeout=15).status_code == 409
    report = httpx.get(f"{BASE}/classes/{cid}/students/{ava}/report", headers=_auth(a), timeout=15).json()
    assert report["suggest_comments"] is False
    httpx.put(f"{BASE}/classes/{cid}/settings", headers=_auth(a), json={"suggest_comments": True}, timeout=15)


def test_another_teacher_reads_and_writes_nothing(room):
    b, cid, ava = room["b"], room["cid"], room["kids"][1]
    base = f"{BASE}/classes/{cid}/students/{ava}"
    assert httpx.get(f"{base}/report", headers=_auth(b), timeout=15).status_code in (403, 404)
    assert httpx.put(f"{base}/comment", headers=_auth(b), json={"body": "x"}, timeout=15).status_code in (403, 404)
    assert httpx.post(f"{base}/comment/suggest", headers=_auth(b), json={}, timeout=15).status_code in (403, 404)
    other = _new_class(room["a"])
    assert httpx.get(f"{BASE}/classes/{other}/students/{ava}/report", headers=_auth(room["a"]), timeout=15).status_code == 404
