"""A class's own games (Phase 152).

Brian, 2026-12-03: his 6th grade math class "needs a break from lecture, worksheet, IXL's", he has no projector, and
"each class environment [must] remain isolated ... a feature on the side panel where I can create a game of what I want
for that specific grade and what I am teaching".

Run: docker compose exec api pytest tests/test_class_games.py -v
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, timedelta

import httpx
import pytest

from src.lms_agents.tools import class_game_pages as pages
from src.lms_agents.tools import class_games as cg
from src.lms_agents.tools.db import get_connection
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _register


# ---------------------------------------------------------------------------
# What can be read aloud
# ---------------------------------------------------------------------------
def test_stored_words_become_words_to_say():
    assert cg.plain("What is <b>3/4</b> + 1/8?<br>Simplify.") == "What is 3/4 + 1/8? Simplify."
    assert cg.plain("5<sup>2</sup> &amp; 2 &lt; 3") == "5^2 & 2 < 3"
    assert cg.plain(None) == ""


@pytest.mark.parametrize("question, answer, why", [
    ({"question_text": "What is 3/4 + 1/8?"}, "7/8", None),
    ({"question_text": "Which is larger, 0.5 or 0.45?"}, "0.5", None),
    ({"question_text": "What is 3/4 + 1/8?", "visual": {"type": "fraction_bar"}}, "7/8", "picture"),
    ({"question_text": "Use the table below to find the unit rate."}, "4", "page"),
    ({"question_text": "How many are shaded in the model?"}, "4", "page"),
    ({"question_text": "Circle the larger fraction: 1/2 or 1/3."}, "1/2", "page"),
    ({"question_text": "Plot 3/4 on the number line."}, "3/4", "page"),
    ({"question_text": "What is 12 ÷ 3/4? Explain how you know."}, "16", "explain"),
    ({"question_text": "Solve 3/4 + 1/8 and show two ways."}, "7/8", "explain"),
    ({"question_text": "Which is equal to 1/2?"}, "B", "letter"),
    ({"question_text": "Which is equal to 1/2? A. 2/4 B. 1/3 C. 3/4"}, "A", None),
    ({"question_text": "What is 3/4 + 1/8?"}, "(open response)", "no_answer"),
    ({"question_text": "What is 3/4 + 1/8?"}, "", "no_answer"),
    ({"question_text": "Why do we need a common denominator?"},
     "Because the pieces must be the same size before they can be added together, like eighths with eighths", "long_answer"),
    ({"question_text": "x" * 300}, "1", "long"),
    ({"question_text": ""}, "1", "empty"),
])
def test_only_a_question_that_can_be_read_aloud_is_used(question, answer, why):
    assert cg.unfit(question, answer) == why


def test_a_reading_sheets_questions_are_about_a_text_nobody_is_looking_at():
    assert cg.unfit({"question_text": "Who is the main character?"}, "Mara", passage=True) == "passage"
    row = {"assignment_id": "a" * 36, "questions": [{"question_number": 1, "question_text": "Who is the main character?", "answer": "Mara"}],
           "answer_key": None, "key_corrections": None, "content_json": {"passage": {"title": "The Pond", "text": "Mara walked."}}}
    assert cg.sheet_questions(row) == []


def _row(aid, items, *, corrections=None, difficulty=None):
    questions = [{"question_number": n, "question_text": q, "answer": a, "standard_code": "6.NS.A.1",
                  **({"difficulty": difficulty[n - 1]} if difficulty else {})}
                 for n, (q, a) in enumerate(items, start=1)]
    return {"assignment_id": aid, "questions": questions, "key_corrections": corrections,
            "answer_key": {"answer_key": [{"question_number": n, "correct_answer": a, "points": 1}
                                          for n, (_, a) in enumerate(items, start=1)]}}


def test_a_sheets_questions_come_with_its_key_and_a_teachers_fix():
    aid = "0b6c2f6e-6a51-4a0e-9d57-0a8f6f0f3a11"
    row = _row(aid, [("What is 1/2 + 1/4?", "3/4"), ("What is 2/3 of 12?", "6"), ("Draw a model of 3/5.", "model"),
                     ("What is 1/2 + 1/4?", "3/4")], corrections={"2": "8"})
    found = cg.sheet_questions(row)
    assert [(q["id"], q["text"], q["answer"]) for q in found] == [
        ("0b6c2f6e-1", "What is 1/2 + 1/4?", "3/4"), ("0b6c2f6e-2", "What is 2/3 of 12?", "8")]        # the fix, no repeat
    assert found[0]["standard"] == "6.NS.A.1" and found[0]["sheet"] == aid


# ---------------------------------------------------------------------------
# Choosing, points, bingo
# ---------------------------------------------------------------------------
def _pool(sheet, n, start=0):
    return [{"id": f"{sheet}-{i}", "text": f"What is {i} + {i}?", "answer": str(2 * i), "difficulty": None,
             "standard": None, "sheet": sheet} for i in range(start + 1, start + n + 1)]


def test_the_same_game_gets_the_same_questions_and_every_sheet_gets_a_share():
    pool = _pool("s1", 10) + _pool("s2", 10, start=100) + _pool("s3", 2, start=200)
    first = cg.choose(pool, 9, "game-1")
    assert first == cg.choose(pool, 9, "game-1") and first != cg.choose(pool, 9, "game-2")
    shares = {s: sum(1 for q in first if q["sheet"] == s) for s in ("s1", "s2", "s3")}
    assert shares["s3"] == 2 and sorted(shares.values()) == [2, 3, 4], "a small sheet gives all it has, the rest is shared"
    assert len({q["text"] for q in first}) == 9
    assert len(cg.choose(pool, 99, "g")) == 22, "never more than there are"


def test_points_follow_how_hard_the_sheet_said_or_the_sheets_own_order():
    said = [dict(q, difficulty=d) for q, d in zip(_pool("s", 6), ["hard", "easy", "medium", "easy", "hard", "medium"])]
    assert [(q["points"]) for q in cg.with_points(said)] == [100, 100, 200, 200, 300, 300]
    unsaid = cg.with_points(_pool("s", 6))
    assert [q["points"] for q in unsaid] == [100, 100, 200, 200, 300, 300]
    assert [q["id"] for q in unsaid] == [f"s-{i}" for i in range(1, 7)], "easier to harder is the sheet's own order"
    assert set(unsaid[0]) == {"id", "text", "answer", "points", "standard", "sheet"}


def test_a_game_needs_enough_to_play_and_says_so_in_words_about_sheets():
    with pytest.raises(cg.GameProblem, match="at least 4 questions.*have 3"):
        cg.build(_pool("s", 3), "laptop", 12, "g")
    with pytest.raises(cg.GameProblem, match="Bingo needs at least 8.*have 6"):
        cg.build(_pool("s", 6), "paper", None, "g")
    assert len(cg.build(_pool("s", 9), "laptop", 12, "g")) == 9
    assert len(cg.build(_pool("s", 40), "laptop", 12, "g")) == 12
    assert len(cg.build(_pool("s", 40), "laptop", 99, "g")) == cg.MOST_LAPTOP
    assert len(cg.build(_pool("s", 40), "paper", None, "g")) == cg.MOST_CALLS


def test_the_same_answer_is_one_bingo_square_however_it_is_written():
    questions = [{"id": "1", "text": "a", "answer": "1/2"}, {"id": "2", "text": "b", "answer": "0.5"},
                 {"id": "3", "text": "c", "answer": "Photosynthesis"}, {"id": "4", "text": "d", "answer": "photosynthesis."},
                 {"id": "5", "text": "e", "answer": "B"}, {"id": "6", "text": "f", "answer": "a very long answer that no square could hold"},
                 {"id": "7", "text": "g", "answer": "12"}]
    assert [q["id"] for q in cg.distinct_answers(questions)] == ["1", "3", "7"]


def test_a_number_is_one_square_whatever_it_counts():
    """On a real class's sheets "$0.25" and "0.25", and "8" and "8 pages per day", were two squares of one card."""
    questions = [{"id": "1", "text": "a", "answer": "$0.25"}, {"id": "2", "text": "b", "answer": "0.25"},
                 {"id": "3", "text": "c", "answer": "8"}, {"id": "4", "text": "d", "answer": "8 pages per day"},
                 {"id": "5", "text": "e", "answer": "6 cups"}, {"id": "6", "text": "f", "answer": "6"},
                 {"id": "7", "text": "g", "answer": "50 miles per hour"}, {"id": "8", "text": "h", "answer": "2:3"},
                 {"id": "9", "text": "i", "answer": "3 and 4"}, {"id": "10", "text": "j", "answer": "3"},
                 {"id": "11", "text": "k", "answer": "60%"}, {"id": "12", "text": "l", "answer": "60"}]
    assert [q["id"] for q in cg.distinct_answers(questions)] == ["1", "3", "5", "7", "8", "9", "10", "11", "12"]


def test_bingo_cards_are_different_and_the_same_every_time_they_are_printed():
    assert [cg.bingo_size(n) for n in (0, 7, 8, 15, 16, 23, 24, 40)] == [0, 0, 3, 3, 4, 4, 5, 5]
    answers = [str(n) for n in range(30)]
    one, again, two = (cg.bingo_card("g", 1, answers, 5), cg.bingo_card("g", 1, answers, 5), cg.bingo_card("g", 2, answers, 5))
    assert one == again and one != two
    assert len(one) == 25 and one[12] is None and one.count(None) == 1
    assert len(set(one) - {None}) == 24 and set(one) - {None} <= set(answers)
    four = cg.bingo_card("g", 1, answers[:16], 4)
    assert len(four) == 16 and None not in four and sorted(four) == sorted(answers[:16])
    three = cg.bingo_card("g", 1, answers[:8], 3)
    assert len(three) == 9 and three[4] is None
    assert len({tuple(cg.bingo_card("g", n, answers, 5)) for n in range(1, 31)}) == 30


def test_the_score_is_held_to_the_games_own_questions_and_teams():
    questions = [{"id": "q1", "points": 100}, {"id": "q2", "points": 300}]
    raw = {"teams": ["Red", "  Blue   Jays ", 7, "x" * 60], "log": [
        {"q": "q1", "teams": [0, 0, 1, 9, True], "points": 5000},            # the game's own points, real teams, once each
        {"q": "q1", "teams": [1], "points": 100},                             # a question is done once
        {"q": "not-in-this-game", "teams": [0], "points": 100},
        {"team": 1, "by": -100}, {"team": 5, "by": 100}, {"team": 0, "by": 10 ** 9}, {"team": 0, "by": "100"}, "junk"]}
    state = cg.clean_state(raw, questions)
    assert state["teams"] == ["Red", "Blue Jays", "x" * cg.TEAM_NAME]
    assert state["log"] == [{"q": "q1", "teams": [0, 1], "points": 100}, {"team": 1, "by": -100}]
    assert cg.clean_state(None, questions) == {"teams": ["Team 1", "Team 2"], "log": []}


def _paper_game(n=16, title="Fractions <script>alert(1)</script>"):
    questions = [{"id": f"q{i}", "text": f"What is {i} × 2? <b>bold</b>", "answer": str(i * 2), "points": 100} for i in range(1, n + 1)]
    return {"game_id": "0b6c2f6e-6a51-4a0e-9d57-0a8f6f0f3a11", "title": title, "way": "paper", "questions": questions}


def test_the_printed_pages_are_a_calling_sheet_and_a_card_a_student():
    html = pages.bingo_html(_paper_game(), 5, "6th <Math>")
    assert "<script>" not in html and "&lt;script&gt;" in html and "6th &lt;Math&gt;" in html and "<b>bold</b>" not in html
    assert html.count('class="card"') == 5 and html.count('class="pair"') == 3
    assert [f"Card {n}" in html for n in (1, 5, 6)] == [True, True, False]
    assert html.count("<tr><td class=\"n\">") == 16 and 'grid s4' in html and "FREE" not in html
    assert "FREE" in pages.bingo_html(_paper_game(24), 2) and "middle square is free" in pages.bingo_html(_paper_game(8), 1)
    assert pages.bingo_html(_paper_game(), 999).count('class="card"') == cg.MOST_CARDS
    with pytest.raises(cg.GameProblem):
        pages.bingo_html(_paper_game(5), 5)


def test_a_changed_game_is_printed_again_and_an_unchanged_one_is_not():
    game = _paper_game()
    same = cg.fingerprint(game, 20, pages.LAYOUT)
    assert same == cg.fingerprint(_paper_game(), 20, pages.LAYOUT)
    assert same != cg.fingerprint(game, 21, pages.LAYOUT) != cg.fingerprint(game, 20, pages.LAYOUT + 1)
    assert same != cg.fingerprint({**game, "questions": game["questions"][1:]}, 20, pages.LAYOUT)


def test_the_note_to_the_writer_has_no_bracket_inside_it():
    # dashboard/src/lib/materialView.mjs takes it off a topic line by its outer brackets.
    assert cg.WRITER_NOTE.startswith("(a quick class game:") and cg.WRITER_NOTE.endswith(")")
    assert "(" not in cg.WRITER_NOTE[1:] and ")" not in cg.WRITER_NOTE[:-1]


# ---------------------------------------------------------------------------
# The API: one teacher with two classes, and another teacher
# ---------------------------------------------------------------------------
def _class(t, name, grade, subject):
    r = httpx.post(f"{API}/api/v1/classes/", headers=_auth(t), timeout=15,
                   json={"teacher_id": t["teacher_id"], "name": name, "grade_level": grade, "subject": subject,
                         "school_year": "2026-2027"})
    r.raise_for_status()
    return r.json()["class_id"]


def _sheet(teacher_id, class_id, title, items, *, template="worksheet", status="complete", day=None, passage=None):
    aid = str(uuid.uuid4())
    questions = [{"question_number": n, "question_text": q, "answer": a, "standard_code": "6.NS.A.1"}
                 for n, (q, a) in enumerate(items, start=1)]
    key = {"answer_key": [{"question_number": n, "correct_answer": a, "points": 1} for n, (_, a) in enumerate(items, start=1)]}
    content = {"questions": questions, **({"passage": passage} if passage else {})}
    _sql("INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, questions, "
         "answer_key, content_json, status, file_paths, version, assigned_date) "
         "VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, 'print', %s, %s, %s, %s, '{}', 1, %s)",
         aid, teacher_id, class_id, title, template, json.dumps(questions), json.dumps(key), json.dumps(content), status, day)
    return aid


def _sums(n, start=1):
    return [(f"What is {i} + {i}?", str(2 * i)) for i in range(start, start + n)]


@pytest.fixture(scope="module")
def school():
    a, b = _register("gamea"), _register("gameb")
    math6, sci5 = _class(a, "6th Grade Math", "6", "Math"), _class(a, "5th Grade Science", "5", "Science")
    theirs = _class(b, "Their Math", "6", "Math")
    today = date.today()
    out = {
        "a": a, "b": b, "math6": math6, "sci5": sci5, "theirs": theirs,
        "kids": _roster(a, math6, [(1, "Zebediah Quince"), (2, "Ottoline Varga"), (3, "Cy")]),
        # 6th grade math: two sheets this week, an old one, a reading sheet and a draft.
        "fractions": _sheet(a["teacher_id"], math6, "Adding Fractions", _sums(10), day=today - timedelta(days=1)),
        "ticket": _sheet(a["teacher_id"], math6, "Exit Ticket: Adding Fractions", _sums(3, start=50), template="exit_ticket",
                         day=today - timedelta(days=1)),
        "ratios": _sheet(a["teacher_id"], math6, "Ratios", _sums(18, start=100), day=today - timedelta(days=40)),
        "story": _sheet(a["teacher_id"], math6, "The Pond", [("Who is the main character?", "Mara")],
                        passage={"title": "The Pond", "text": "Mara walked to the pond."}),
        "draft": _sheet(a["teacher_id"], math6, "A draft Lulia prepared", _sums(6, start=300), status="prepared"),
        # 5th grade science, same teacher: never offered to 6th grade math.
        "cells": _sheet(a["teacher_id"], sci5, "Cells", [(f"What part of a cell does job {i}?", f"part {i}") for i in range(1, 9)],
                        day=today),
        "their_sheet": _sheet(b["teacher_id"], theirs, "Their Sheet", _sums(10, start=500), day=today),
    }
    _sql("UPDATE assignments SET created_at = NOW() - INTERVAL '40 days' WHERE assignment_id = %s::uuid", out["ratios"])
    return out


def _page(t, class_id):
    return httpx.get(f"{API}/api/v1/class-games/classes/{class_id}", headers=_auth(t), timeout=30)


def _make(t, class_id, **body):
    return httpx.post(f"{API}/api/v1/class-games/classes/{class_id}", headers=_auth(t), json=body, timeout=60)


def _game(t, game_id):
    return httpx.get(f"{API}/api/v1/class-games/{game_id}", headers=_auth(t), timeout=30)


def test_the_page_offers_this_classes_sheets_only_with_what_a_game_can_use(school):
    a = school["a"]
    page = _page(a, school["math6"])
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["class"]["name"] == "6th Grade Math" and body["class"]["grade_level"] == "6" and body["roster"] == 3
    by = {s["assignment_id"]: s for s in body["sheets"]}
    assert set(by) == {school["fractions"], school["ticket"], school["ratios"], school["story"]}, "no draft, no other class"
    assert (by[school["fractions"]]["ready"], by[school["fractions"]]["squares"]) == (10, 10)
    assert by[school["story"]]["ready"] == 0, "a reading sheet's questions are about its passage"
    assert {i for i, s in by.items() if s["suggested"]} == {school["fractions"], school["ticket"]}, "what the class did lately"
    assert body["games"] == []
    science = _page(a, school["sci5"]).json()
    assert [s["assignment_id"] for s in science["sheets"]] == [school["cells"]] and science["roster"] == 0
    assert _page(school["b"], school["math6"]).status_code == 403
    assert _page(a, str(uuid.uuid4())).status_code == 404


def test_a_laptop_game_from_the_classes_sheets_is_ready_at_once_and_stays_in_its_class(school):
    a = school["a"]
    made = _make(a, school["math6"], way="laptop", source="sheets", assignment_ids=[school["fractions"], school["ticket"]], count=8)
    assert made.status_code == 200, made.text
    game = made.json()
    assert (game["status"], game["way"], game["count"], game["from"], game["sheets"]) == ("ready", "laptop", 8, "sheets", 2)
    assert game["title"] == "Adding Fractions" and game["class_id"] == school["math6"]
    assert [q["points"] for q in game["questions"]] == sorted(q["points"] for q in game["questions"])
    assert {q["sheet"] for q in game["questions"]} == {school["fractions"], school["ticket"]}
    assert all(q["answer"] and q["text"].startswith("What is") for q in game["questions"])
    assert game["state"] == {"teams": ["Team 1", "Team 2"], "log": []}
    school["laptop"] = game["game_id"]

    assert [g["game_id"] for g in _page(a, school["math6"]).json()["games"]] == [game["game_id"]]
    assert _page(a, school["sci5"]).json()["games"] == [], "another class of the same teacher never lists it"
    opened = _game(a, game["game_id"]).json()
    assert opened["class_name"] == "6th Grade Math" and opened["roster"] == 3 and opened["questions"] == game["questions"]
    # Another teacher: every route reads as not found.
    b = school["b"]
    assert _game(b, game["game_id"]).status_code == 404
    assert httpx.put(f"{API}/api/v1/class-games/{game['game_id']}/state", headers=_auth(b), json={"state": {}}, timeout=15).status_code == 404
    assert httpx.delete(f"{API}/api/v1/class-games/{game['game_id']}", headers=_auth(b), timeout=15).status_code == 404
    assert httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(b), json={}, timeout=15).status_code == 404
    # No student is named and nothing reaches the gradebook.
    assert "Zebediah" not in made.text and "Ottoline" not in made.text
    assert _sql("SELECT COUNT(*) FROM submissions s JOIN assignments x ON x.assignment_id = s.assignment_id "
                "WHERE x.teacher_id = %s::uuid", a["teacher_id"]) == [(0,)]


def test_a_sheet_of_another_class_or_another_teacher_is_refused(school):
    a = school["a"]
    for class_id, ids in ((school["sci5"], [school["fractions"]]),                      # the same teacher's other class
                          (school["math6"], [school["fractions"], school["cells"]]),      # one of each
                          (school["math6"], [school["their_sheet"]]),                     # another teacher's
                          (school["math6"], [school["draft"]])):                          # not a finished sheet
        r = _make(a, class_id, way="laptop", source="sheets", assignment_ids=ids)
        assert r.status_code == 422 and r.json()["detail"] == "Choose sheets from this class.", r.text
    assert _make(a, school["math6"], way="laptop", source="sheets", assignment_ids=[]).json()["detail"] == "Tick at least one sheet."
    assert _make(a, school["math6"], way="laptop", source="sheets", assignment_ids=[school["ticket"]]).status_code == 422   # 3 questions
    assert _make(a, school["math6"], way="tv", source="sheets", assignment_ids=[school["fractions"]]).status_code == 422
    assert _make(school["b"], school["math6"], way="laptop", source="sheets", assignment_ids=[school["fractions"]]).status_code == 403
    assert len(_page(a, school["math6"]).json()["games"]) == 1, "a refusal makes nothing"


def test_the_score_is_kept_so_the_page_opened_again_shows_the_same_game(school):
    a, game_id = school["a"], school["laptop"]
    questions = _game(a, game_id).json()["questions"]
    state = {"teams": ["Red", "Blue", "Green"], "log": [
        {"q": questions[0]["id"], "teams": [0, 2], "points": 99999}, {"q": "someone-elses", "teams": [1], "points": 100},
        {"team": 1, "by": 100}]}
    saved = httpx.put(f"{API}/api/v1/class-games/{game_id}/state", headers=_auth(a), json={"state": state}, timeout=15)
    assert saved.status_code == 200, saved.text
    kept = _game(a, game_id).json()["state"]
    assert kept == saved.json()["state"] == {"teams": ["Red", "Blue", "Green"], "log": [
        {"q": questions[0]["id"], "teams": [0, 2], "points": questions[0]["points"]}, {"team": 1, "by": 100}]}


def test_a_question_can_be_taken_out_until_the_game_would_be_too_small(school):
    a, game_id = school["a"], school["laptop"]
    questions = _game(a, game_id).json()["questions"]
    first = questions[0]["id"]                                    # the one with a mark in the score
    out = httpx.delete(f"{API}/api/v1/class-games/{game_id}/questions/{first}", headers=_auth(a), timeout=15)
    assert out.status_code == 200, out.text
    assert first not in [q["id"] for q in out.json()["questions"]] and out.json()["count"] == 7
    assert out.json()["state"]["log"] == [{"team": 1, "by": 100}], "its mark goes with it"
    assert httpx.delete(f"{API}/api/v1/class-games/{game_id}/questions/{first}", headers=_auth(a), timeout=15).status_code == 404
    for q in questions[1:4]:
        assert httpx.delete(f"{API}/api/v1/class-games/{game_id}/questions/{q['id']}", headers=_auth(a), timeout=15).status_code == 200
    last = httpx.delete(f"{API}/api/v1/class-games/{game_id}/questions/{questions[4]['id']}", headers=_auth(a), timeout=15)
    assert last.status_code == 409 and "at least 4" in last.json()["detail"]
    # The sheet the questions came from is as it was.
    assert _sql("SELECT jsonb_array_length(questions) FROM assignments WHERE assignment_id = %s::uuid", school["fractions"]) == [(10,)]


def test_bingo_prints_a_calling_sheet_and_a_different_card_for_every_student(school):
    import fitz
    a = school["a"]
    made = _make(a, school["math6"], way="paper", source="sheets", assignment_ids=[school["ratios"]])
    assert made.status_code == 200, made.text
    game = made.json()
    assert (game["way"], game["count"], game["state"]) == ("paper", 18, None)
    assert game["bingo"] == {"size": 4, "answers": 18, "calls": 18}
    printed = httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(a), json={"cards": 5}, timeout=120)
    assert printed.status_code == 200, printed.text
    assert printed.json()["cards"] == 5
    pdf = httpx.get(printed.json()["pdf_url"], headers=_auth(a), timeout=30)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    doc = fitz.open(stream=pdf.content, filetype="pdf")
    text = [page.get_text() for page in doc]
    assert "calling sheet" in text[0].lower() and "How to play" in text[0] and "6th grade math" in text[0].lower()
    cards = "\n".join(text[1:])
    assert [f"Card {n}" in cards for n in (1, 2, 3, 4, 5, 6)] == [True] * 5 + [False]
    assert len(doc) == 1 + 3, "one page to call from, then two cards a page"
    assert not re.search("Zebediah|Ottoline", "\n".join(text)), "no student is named on a card"
    # The same game and number of cards is the same file; with no number, a card a student.
    again = httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(a), json={"cards": 5}, timeout=120)
    assert again.json()["pdf_url"] != printed.json()["pdf_url"]  # fresh grant, same cached bytes
    assert httpx.get(again.json()["pdf_url"], headers=_auth(a), timeout=30).content == pdf.content
    assert httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(a), json={}, timeout=120).json()["cards"] == 3
    # A laptop game has no cards, and a paper game keeps no score.
    assert httpx.post(f"{API}/api/v1/class-games/{school['laptop']}/print", headers=_auth(a), json={}, timeout=30).status_code == 409
    assert httpx.put(f"{API}/api/v1/class-games/{game['game_id']}/state", headers=_auth(a), json={"state": {}}, timeout=15).status_code == 409
    too_few = _make(a, school["math6"], way="paper", source="sheets", assignment_ids=[school["ticket"]])
    assert too_few.status_code == 422 and "Bingo needs at least 8" in too_few.json()["detail"]


def test_a_topic_with_a_students_name_or_no_topic_makes_nothing(school):
    a = school["a"]
    before = _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", a["teacher_id"])
    named = _make(a, school["math6"], way="laptop", source="fresh", topic="fractions for Zebediah Quince")
    assert named.status_code == 422 and "student names" in named.json()["detail"]
    assert _make(a, school["math6"], way="laptop", source="fresh", topic=" ").status_code == 422
    assert _make(a, school["math6"], way="laptop", source="nowhere", topic="fractions").status_code == 422
    assert _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", a["teacher_id"]) == before


def _finish(sheet_id, items, status="complete"):
    questions = [{"question_number": n, "question_text": q, "answer": a} for n, (q, a) in enumerate(items, start=1)]
    key = {"answer_key": [{"question_number": n, "correct_answer": a} for n, (_, a) in enumerate(items, start=1)]}
    _sql("UPDATE assignments SET status = %s, stage = NULL, questions = %s, answer_key = %s, content_json = %s "
         "WHERE assignment_id = %s::uuid", status, json.dumps(questions), json.dumps(key),
         json.dumps({"questions": questions}), sheet_id)


def test_lulia_writes_the_questions_as_a_sheet_and_the_game_is_ready_when_the_sheet_is(school):
    a = school["a"]
    made = _make(a, school["math6"], way="laptop", source="fresh", topic="dividing fractions by whole numbers", count=8)
    assert made.status_code == 200, made.text
    game = made.json()
    assert (game["status"], game["from"], game["count"], game["title"]) == ("writing", "fresh", 0, "dividing fractions by whole numbers")
    sheet_id = game["sheet_id"]
    ((class_id, template, order),) = _sql(
        "SELECT class_id::text, output_template_id, work_order FROM assignments WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid",
        sheet_id, a["teacher_id"])
    order = order if isinstance(order, dict) else json.loads(order)
    assert class_id == school["math6"] and template == "task_cards", "written for this class, kept as its task cards"
    assert (order["grade_level"], order["subject"], order["question_count"]) == ("6", "Math", 8)
    assert order["topic"] == f"dividing fractions by whole numbers {cg.WRITER_NOTE}" and order["original_prompt"] == "dividing fractions by whole numbers"
    assert order["class_game_id"] == game["game_id"] and order["standards_origin"] == "matched"

    # While the sheet is being written the game waits and says where it is.
    _sql("UPDATE assignments SET status = 'generating', stage = 'checking' WHERE assignment_id = %s::uuid", sheet_id)
    waiting = _game(a, game["game_id"]).json()
    assert (waiting["status"], waiting["stage"], waiting["questions"]) == ("writing", "checking", [])
    assert _page(a, school["math6"]).json()["games"][0]["status"] == "writing"
    # Done: only what can be read aloud is in the game.
    _finish(sheet_id, [(f"What is {i}/2 ÷ {i}?", "1/2" if i == 1 else f"{i}/{2 * i}") for i in range(1, 8)]
            + [("Draw a model of 3/4 ÷ 3.", "model")])
    ready = _game(a, game["game_id"]).json()
    assert (ready["status"], ready["count"], ready["error"], ready["stage"]) == ("ready", 7, None, None)
    assert ready["state"] == {"teams": ["Team 1", "Team 2"], "log": []}
    assert _page(a, school["math6"]).json()["games"][0]["status"] == "ready"


def test_a_sheet_that_failed_or_holds_too_little_ends_the_game_with_a_sentence(school):
    a = school["a"]
    failed = _make(a, school["math6"], way="laptop", source="fresh", topic="unit rates").json()
    _sql("UPDATE assignments SET status = 'failed', stage = NULL WHERE assignment_id = %s::uuid", failed["sheet_id"])
    assert (_game(a, failed["game_id"]).json()["status"], _game(a, failed["game_id"]).json()["error"]) == ("failed", cg.FAILED)
    thin = _make(a, school["math6"], way="paper", source="fresh", topic="percent of a number").json()
    order = _sql("SELECT work_order->>'question_count' FROM assignments WHERE assignment_id = %s::uuid", thin["sheet_id"])
    assert order == [(str(cg.FRESH_BINGO),)], "bingo asks for enough for a 4 by 4 card"
    _finish(thin["sheet_id"], _sums(5, start=900))
    ended = _game(a, thin["game_id"]).json()
    assert ended["status"] == "failed" and "bingo needs at least 8" in ended["error"] and "5" in ended["error"]
    assert "bingo" not in ended, "nothing to print"


def test_removing_a_game_leaves_the_sheets_where_they_are(school):
    a = school["a"]
    sheets = _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", a["teacher_id"])
    assert httpx.delete(f"{API}/api/v1/class-games/{school['laptop']}", headers=_auth(a), timeout=15).status_code == 200
    assert _game(a, school["laptop"]).status_code == 404
    assert httpx.delete(f"{API}/api/v1/class-games/{school['laptop']}", headers=_auth(a), timeout=15).status_code == 404
    assert _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", a["teacher_id"]) == sheets


def test_the_table_is_in_the_fresh_schema_and_the_migration():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'class_games'")
    columns = {row[0] for row in cur.fetchall()}
    cur.close()
    conn.close()
    assert {"game_id", "teacher_id", "class_id", "title", "way", "status", "source", "questions", "state", "error"} <= columns
    migration = open("alembic/versions/20261203_0062_class_games.py", encoding="utf-8").read()
    assert 'down_revision = "0061_lesson_days"' in migration and all(c in migration for c in columns)


# ---------------------------------------------------------------------------
# Phase 157: the shelf of games, words and the top-up. The rules first, with no database.
# ---------------------------------------------------------------------------
WORDS = [("nucleus", "The part that controls what the cell does and holds its DNA."),
         ("cell membrane", "The thin layer that controls what goes in and out."),
         ("cell wall", "The stiff outer layer that supports a plant cell."),
         ("cytoplasm", "The jelly-like fluid that fills the inside."),
         ("mitochondria", "The parts that release energy from food."),
         ("chloroplast", "The part of a plant that makes food from sunlight."),
         ("vacuole", "The part that stores water and other materials."),
         ("organelle", "A small part inside that has its own job."),
         ("tissue", "A group of similar units that work together."),
         ("organ", "A group of tissues that work together.")]


def _box(words):
    return [{"term": w, "definition": d, "standard_code": "6.LS.1"} for w, d in words]


def test_a_sheets_word_list_becomes_questions_whose_answer_is_the_word():
    aid = "0b6c2f6e-6a51-4a0e-9d57-0a8f6f0f3a11"
    box = _box(WORDS[:3]) + [
        {"term": "cell", "definition": "Cells are the smallest units of life."},          # the meaning says the word
        {"term": "osmosis", "definition": ""}, {"term": "diffusion"}, "mitosis",           # no meaning to read out
        {"term": "a very long vocabulary term that no card could hold", "definition": "Something long to say."},
        {"term": "Nucleus.", "definition": "The same word again, written another way."},
        {"term": "<b>tissue</b>", "definition": "A group of similar units<br>that work together."}]
    found = cg.sheet_words({"assignment_id": aid, "content_json": {"scaffolds": {"vocabulary_box": box}}})
    assert [(q["id"], q["answer"]) for q in found] == [
        ("0b6c2f6e-w1", "nucleus"), ("0b6c2f6e-w2", "cell membrane"), ("0b6c2f6e-w3", "cell wall"), ("0b6c2f6e-w10", "tissue")]
    assert found[0] == {"id": "0b6c2f6e-w1", "text": WORDS[0][1], "answer": "nucleus", "kind": "word", "difficulty": None,
                        "standard": "6.LS.1", "sheet": aid}
    assert found[3]["text"] == "A group of similar units that work together."
    assert cg.sheet_words({"assignment_id": aid, "vocabulary": box}) == found, "the stored part alone is enough"
    assert cg.sheet_words({"assignment_id": aid, "content_json": {}}) == [] == cg.sheet_words({"assignment_id": aid, "vocabulary": "x"})
    # A word keeps what it is through the points, and a question gains nothing.
    assert cg.with_points(found)[0]["kind"] == "word" and "kind" not in cg.with_points(_pool("s", 4))[0]


def test_a_sheet_that_gives_a_game_nothing_says_why_in_a_few_words():
    fit, why = cg.sheet_read(_row("a" * 36, [("Label the parts of the cell.", "nucleus"), ("Draw a plant cell.", "drawing"),
                                              ("Explain why plants need light.", "to make food")]))
    assert fit == [] and why == cg.WHY_NOT["page"]
    assert cg.sheet_read({"assignment_id": "a" * 36, "questions": [], "answer_key": None, "key_corrections": None})[1] == cg.WHY_NOT["empty"]
    assert len(cg.sheet_read(_row("a" * 36, _sums_plain(3)))[0]) == 3


def _sums_plain(n, start=1):
    return [(f"What is {i} + {i}?", str(2 * i)) for i in range(start, start + n)]


def test_loop_cards_close_the_loop_and_are_the_same_every_time():
    questions = cg.with_points(_pool("s", 10))
    cards = cg.loop_cards("g", questions)
    assert cards == cg.loop_cards("g", questions) and cards != cg.loop_cards("other", questions)
    assert [c["number"] for c in cards] == list(range(1, 11))
    assert sorted(c["answer"] for c in cards) == sorted(q["answer"] for q in questions)
    for index, card in enumerate(cards):
        assert card["have"] == cards[index - 1]["answer"], "each card holds the answer to the one before it"
    assert cards[0]["have"] == cards[-1]["answer"], "and the first holds the last one's, so the loop closes"
    assert not any(c["word"] for c in cards)
    assert all(c["word"] for c in cg.loop_cards("g", cg.with_points([dict(q, kind="word") for q in _pool("s", 8)])))


def test_a_loop_is_a_card_a_student_when_the_class_has_the_answers():
    assert [cg.loop_size(n, roster) for n, roster in ((30, 24), (16, 24), (40, 0), (40, 3), (40, 99), (8, 8))] == [24, 16, 30, 30, 30, 8]
    assert len(cg.build(_pool("s", 40), "loop", None, "g", roster=24)) == 24
    assert len(cg.build(_pool("s", 40), "room", None, "g", roster=24)) == cg.MOST_ROOM
    with pytest.raises(cg.GameProblem, match="Loop cards need at least 8.*these words have 5.*Tick more words"):
        cg.build(_pool("s", 5), "loop", None, "g", what="words")
    with pytest.raises(cg.GameProblem, match="Around the room needs at least 8.*these sheets have 7"):
        cg.build(_pool("s", 7), "room", None, "g")


def test_wall_cards_have_mixed_letters_that_lead_all_the_way_round():
    questions = cg.with_points(_pool("s", 12))
    cards = cg.room_cards("g", questions)
    assert cards == cg.room_cards("g", questions)
    assert sorted(c["letter"] for c in cards) == list("ABCDEFGHIJKL")
    by_letter = {c["letter"]: c for c in cards}
    at, walked = cards[0]["letter"], []
    for _ in cards:
        walked.append(at)
        # The answer to this card's question is at the top of the card it sends you to.
        assert by_letter[by_letter[at]["next"]]["have"] == by_letter[at]["answer"]
        at = by_letter[at]["next"]
    assert at == cards[0]["letter"] and sorted(walked) == list("ABCDEFGHIJKL"), "one loop through every card"
    assert [c["letter"] for c in cards] != list("ABCDEFGHIJKL"), "nobody walks it by the alphabet"


def _loop_game(n=10, title="Cells <script>alert(1)</script>", words=False):
    questions = [{"id": f"q{i}", "text": f"Meaning number {i} <b>bold</b>", "answer": f"word{i}", "points": 100,
                  **({"kind": "word"} if words else {})} for i in range(1, n + 1)]
    return {"game_id": "0b6c2f6e-6a51-4a0e-9d57-0a8f6f0f3a11", "title": title, "game": "loop", "questions": questions}


def test_the_loop_pages_are_the_teachers_page_and_eight_cards_a_page():
    html = pages.loop_html(_loop_game(10, words=True), "6th <Science>")
    assert "<script>" not in html and "&lt;script&gt;" in html and "6th &lt;Science&gt;" in html and "<b>bold</b>" not in html
    assert html.count('class="lc"') == 10 and html.count('class="loop"') == 2, "eight to a page"
    assert html.count("<span class=star>") == 1 and "Who has the word that means" in html and "Our time" in html
    cards = re.findall(r'class="have[^"]*">(word\d+)<', html)
    loop = [c["have"] for c in cg.loop_cards(_loop_game()["game_id"], _loop_game(10, words=True)["questions"])]
    assert cards[0] == loop[0] and sorted(cards) == sorted(loop) and cards != loop, "the star first, the rest mixed"
    assert "Who has the answer to" in pages.loop_html(_loop_game(8)) and "Name" not in html
    assert pages.loop_html(_loop_game(10)) == pages.loop_html(_loop_game(10)), "the same pages every time"
    with pytest.raises(cg.GameProblem):
        pages.loop_html(_loop_game(7))


def test_the_wall_pages_are_a_key_two_cards_a_page_and_strips_four_a_page():
    game = {**_loop_game(12), "game": "room"}
    html = pages.room_html(game, 5, "6th <Science>")
    assert "<script>" not in html and "6th &lt;Science&gt;" in html
    assert html.count('class="wc"') == 12 and html.count('class="pair"') == 6
    assert html.count('class="st"') == 5 and html.count('class="strips"') == 2
    assert "The loop: " in html and html.count('class="letter"') == 12
    letters = re.findall(r'class="letter">([A-Z])<', html)
    assert letters == sorted(letters), "the wall cards print in the order of the alphabet"
    assert pages.room_html(game, 999).count('class="st"') == cg.MOST_STRIPS
    assert "which word means this?" in pages.room_html({**_loop_game(8, words=True), "game": "room"}, 1)
    with pytest.raises(cg.GameProblem):
        pages.room_html({**_loop_game(6), "game": "room"}, 4)


def test_a_top_up_asks_for_the_rest_and_never_for_one_question():
    assert [cg.topup_count("bingo", n) for n in (0, 7, 13, 15, 16, 30)] == [16, 9, 4, 4, 0, 0]
    assert [cg.topup_count("loop", n) for n in (7, 16)] == [9, 0] and [cg.topup_count("room", n) for n in (7, 11, 12)] == [5, 4, 0]
    assert [cg.topup_count("board", n, 12) for n in (0, 3, 11, 12)] == [12, 9, 4, 0]
    assert cg.topup_count("board", 2, 99) == 18 and cg.topup_count("board", 1) == 11


def test_the_writer_is_told_which_answers_are_taken_inside_the_one_note():
    assert cg.writer_note() == cg.WRITER_NOTE == cg.writer_note([]) == cg.writer_note(["", "(3, 4)", "a; b", "[x]"])
    note = cg.writer_note(["1/2", "(3, 4)", "nucleus"] + [str(n) for n in range(40)])
    assert note.startswith("(a quick class game:") and note.endswith(")")
    assert "(" not in note[1:] and ")" not in note[:-1], "the page takes the note off a topic by its one pair of brackets"
    assert "none of these may be an answer again: 1/2; nucleus; 0; 1;" in note and "3, 4" not in note
    assert note.count(";") == cg.WRITER_NOTE.count(";") + cg.AVOID_ANSWERS


def test_a_finished_top_up_keeps_the_teachers_own_first():
    kept, written = _pool("mine", 7), _pool("new", 12, start=5)             # answers 12 and 14 come back
    status, error, questions, note = cg.finished("bingo", kept, written)
    assert (status, error, note) == ("ready", None, None)
    assert {q["id"] for q in kept} <= {q["id"] for q in questions} and len(questions) == 17
    assert len({q["answer"] for q in questions}) == 17, "one square an answer"
    # Its sheet failed: the teacher's own are the game when they are enough, and the game says so.
    assert cg.finished("bingo", _pool("mine", 9), None)[::3] == ("ready", cg.TOPUP_KEPT.format(n=9))
    status, error, questions, _ = cg.finished("room", kept, None)
    assert status == "failed" and questions == [] and "with yours there are 7" in error and "around the room needs at least 8" in error
    assert cg.finished("board", _pool("mine", 2), _pool("new", 1, start=50))[1] == cg.TOPUP_SHORT.format(n=3, needs="a game needs", need=4)
    # No top-up: as it was.
    assert cg.finished("loop", [], None)[:2] == ("failed", cg.FAILED)
    assert "loop cards need at least 8" in cg.finished("loop", [], _pool("new", 5))[1]
    assert len(cg.finished("room", [], _pool("new", 20))[2]) == cg.MOST_ROOM
    assert len(cg.finished("loop", _pool("mine", 20), _pool("new", 20, start=100), roster=24)[2]) == 24


# ---------------------------------------------------------------------------
# Phase 157 through the API: a science class with word lists
# ---------------------------------------------------------------------------
def _vocabulary(sheet_id, words):
    _sql("UPDATE assignments SET content_json = content_json || %s::jsonb WHERE assignment_id = %s::uuid",
         json.dumps({"scaffolds": {"vocabulary_box": _box(words)}}), sheet_id)


@pytest.fixture(scope="module")
def lab():
    t = _register("gamewords")
    science, other = _class(t, "6th Grade Science", "6", "Science"), _class(t, "5th Grade Science", "5", "Science")
    today = date.today()
    out = {
        "t": t, "science": science, "other": other,
        "kids": _roster(t, science, [(1, "Zebediah Quince"), (2, "Ottoline Varga")]),
        "parts": _sheet(t["teacher_id"], science, "Cell Parts and Their Jobs", [("Label the parts of the cell.", "nucleus")],
                        day=today - timedelta(days=1)),
        "theory": _sheet(t["teacher_id"], science, "Cell Theory", _sums(3, start=700), day=today - timedelta(days=3)),
        "matter": _sheet(t["teacher_id"], science, "Measuring Matter", _sums(10, start=20), day=today - timedelta(days=5)),
        "named": _sheet(t["teacher_id"], science, "Review for Zebediah Quince", _sums(3, start=800), day=today - timedelta(days=6)),
        "elsewhere": _sheet(t["teacher_id"], other, "Rocks", _sums(4, start=900), day=today),
    }
    _vocabulary(out["parts"], WORDS)
    _vocabulary(out["theory"], [("nucleus", "The same word on an older sheet."), ("microscope", "A tool that makes very small things look larger."),
                                ("unicellular", "Made of only one cell."), ("multicellular", "Made of many cells.")])
    _vocabulary(out["elsewhere"], [("mineral", "A solid found in nature that was never alive.")])
    return out


def _words(t, class_id):
    return [w for group in _page(t, class_id).json()["word_lists"] for w in group["words"]]


def test_the_page_lists_the_classes_words_and_says_why_a_sheet_gives_nothing(lab):
    t = lab["t"]
    body = _page(t, lab["science"]).json()
    by = {s["assignment_id"]: s for s in body["sheets"]}
    assert (by[lab["parts"]]["ready"], by[lab["parts"]]["why"], by[lab["parts"]]["words"]) == (0, cg.WHY_NOT["page"], 10)
    assert (by[lab["theory"]]["ready"], by[lab["theory"]]["why"], by[lab["theory"]]["words"]) == (3, None, 3)
    assert by[lab["matter"]]["words"] == 0
    lists = body["word_lists"]
    assert [g["assignment_id"] for g in lists] == [lab["parts"], lab["theory"]], "newest first, only sheets with words"
    assert [w["word"] for w in lists[0]["words"]] == [w for w, _ in WORDS] and lists[0]["title"] == "Cell Parts and Their Jobs"
    assert [w["word"] for w in lists[1]["words"]] == ["microscope", "unicellular", "multicellular"], "a word is listed once"
    assert lists[0]["words"][0]["meaning"] == WORDS[0][1]
    assert [g["suggested"] for g in lists] == [True, False], "review starts with one lesson"
    assert "mineral" not in json.dumps(body), "another class's words are not offered"


def test_loop_cards_from_the_classes_words_print_a_page_for_the_teacher_and_the_cards(lab):
    import fitz
    t = lab["t"]
    words = _words(t, lab["science"])
    made = _make(t, lab["science"], game="loop", source="words", word_ids=[w["id"] for w in words[:11]])
    assert made.status_code == 200, made.text
    game = made.json()
    assert (game["status"], game["game"], game["way"], game["from"], game["count"], game["sheets"]) == ("ready", "loop", "paper", "words", 11, 2)
    assert game["title"] == "Words: Cell Parts and Their Jobs, Cell Theory" and game["state"] is None and "bingo" not in game
    assert all(q["kind"] == "word" for q in game["questions"]) and {q["answer"] for q in game["questions"]} == {w["word"] for w in words[:11]}
    printed = httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(t), json={}, timeout=120)
    assert printed.status_code == 200, printed.text
    assert printed.json()["cards"] == 11
    pdf = httpx.get(printed.json()["pdf_url"], headers=_auth(t), timeout=30)
    doc = fitz.open(stream=pdf.content, filetype="pdf")
    text = [page.get_text() for page in doc]
    assert len(doc) == 1 + 2, "the teacher's page, then eight cards a page"
    assert "loop cards" in text[0].lower() and "How to play" in text[0] and "6th grade science" in text[0].lower()
    cards = "\n".join(text[1:])
    assert cards.lower().count("i have") == 11 and cards.lower().count("who has the word that means") == 11
    assert all(w["word"] in cards for w in words[:11])
    assert not re.search("Zebediah|Ottoline", "\n".join(text)), "no student is named on a card"
    again = httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(t), json={}, timeout=120)
    assert httpx.get(again.json()["pdf_url"], headers=_auth(t), timeout=30).content == pdf.content, "made once"
    # A word can be taken out until the loop would be too short, and a paper game keeps no score.
    for q in game["questions"][:3]:
        assert httpx.delete(f"{API}/api/v1/class-games/{game['game_id']}/questions/{q['id']}", headers=_auth(t), timeout=15).status_code == 200
    last = httpx.delete(f"{API}/api/v1/class-games/{game['game_id']}/questions/{game['questions'][3]['id']}", headers=_auth(t), timeout=15)
    assert last.status_code == 409 and "Loop cards need at least 8" in last.json()["detail"]
    assert httpx.put(f"{API}/api/v1/class-games/{game['game_id']}/state", headers=_auth(t), json={"state": {}}, timeout=15).status_code == 409


def test_words_of_another_class_and_too_few_words_make_nothing(lab):
    t = lab["t"]
    words = _words(t, lab["science"])
    theirs = _words(t, lab["other"])
    assert [w["word"] for w in theirs] == ["mineral"]
    for class_id, ids in ((lab["other"], [words[0]["id"]]), (lab["science"], [theirs[0]["id"]]),
                          (lab["science"], [words[0]["id"], "made-up"])):
        r = _make(t, class_id, game="board", source="words", word_ids=ids)
        assert r.status_code == 422 and r.json()["detail"] == "Choose words from this class.", r.text
    assert _make(t, lab["science"], game="bingo", source="words", word_ids=[]).json()["detail"] == "Tick at least one word."
    few = _make(t, lab["science"], game="bingo", source="words", word_ids=[w["id"] for w in words[:5]])
    assert few.status_code == 422 and "Bingo needs at least 8" in few.json()["detail"] and "these words have 5" in few.json()["detail"]
    assert _make(t, lab["science"], game="chess", source="words", word_ids=[words[0]["id"]]).status_code == 422
    # The board reads a word's meaning out like any question.
    board = _make(t, lab["science"], game="board", source="words", word_ids=[w["id"] for w in words[:6]], count=8).json()
    assert (board["game"], board["way"], board["count"], board["state"]["log"]) == ("board", "laptop", 6, [])


def test_around_the_room_prints_a_key_the_wall_cards_and_a_strip_a_student(lab):
    import fitz
    t = lab["t"]
    made = _make(t, lab["science"], game="room", source="sheets", assignment_ids=[lab["matter"], lab["theory"]])
    assert made.status_code == 200, made.text
    game = made.json()
    assert (game["game"], game["way"], game["count"], game["from"]) == ("room", "paper", 12, "sheets"), "twelve of the thirteen"
    printed = httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(t), json={"cards": 5}, timeout=120)
    assert printed.status_code == 200, printed.text
    doc = fitz.open(stream=httpx.get(printed.json()["pdf_url"], headers=_auth(t), timeout=30).content, filetype="pdf")
    text = [page.get_text() for page in doc]
    assert len(doc) == 1 + 6 + 2, "a key, two wall cards a page, four strips a page"
    assert "around the room" in text[0].lower() and "The loop:" in text[0] and "your key" in text[0].lower()
    assert all("the answer to another card" in page.lower() for page in text[1:7])
    assert "my answer" in text[7].lower() and "my answer" in text[8].lower()
    assert not re.search("Zebediah|Ottoline|Name", "\n".join(text[1:]), re.I), "no name and no line for one"
    # With no number, a strip a student.
    assert httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/print", headers=_auth(t), json={}, timeout=120).json()["cards"] == 2


def test_a_top_up_keeps_the_classes_own_and_lulia_writes_only_the_rest(lab):
    t = lab["t"]
    made = _make(t, lab["science"], game="bingo", source="sheets", assignment_ids=[lab["theory"]], topup=True)
    assert made.status_code == 200, made.text
    game = made.json()
    assert (game["status"], game["game"], game["from"], game["kept"], game["topup"], game["count"]) == ("writing", "bingo", "sheets", 3, 13, 0)
    assert game["title"] == "Cell Theory" and game["questions"] == []
    ((order,),) = _sql("SELECT work_order FROM assignments WHERE assignment_id = %s::uuid AND class_id = %s::uuid",
                       game["sheet_id"], lab["science"])
    order = order if isinstance(order, dict) else json.loads(order)
    assert (order["question_count"], order["output_template_id"], order["original_prompt"]) == (13 + cg.TOPUP_SPARE, "task_cards", "Cell Theory")
    assert order["topic"] == f"Cell Theory {cg.writer_note(['1400', '1402', '1404'])}", "the kept answers are named as taken"
    assert order["standards_ids"] == ["6.NS.A.1"] and order["standards_origin"] == "matched", "the kept questions' own standard"
    # Written: the three kept come first, and a written question with a kept answer is not a second square.
    _finish(game["sheet_id"], [("What is 700 + 700?", "1400")] + _sums(12, start=3000))
    ready = _game(t, game["game_id"]).json()
    assert (ready["status"], ready["count"], ready["kept"], ready["topup"], ready["note"]) == ("ready", 15, 3, 13, None)
    assert ready["bingo"]["size"] == 3 and len({q["answer"] for q in ready["questions"]}) == 15
    assert {q["sheet"] for q in ready["questions"]} == {lab["theory"], game["sheet_id"]}

    # Enough already: the same request makes the game at once and writes nothing.
    before = _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", t["teacher_id"])
    full = _make(t, lab["science"], game="room", source="sheets", assignment_ids=[lab["matter"], lab["theory"]], topup=True).json()
    assert (full["status"], full["count"], full["topup"]) == ("ready", 12, 0)
    assert _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", t["teacher_id"]) == before


def test_a_top_up_that_fails_leaves_the_game_with_the_teachers_own_or_says_so(lab):
    t = lab["t"]
    enough = _make(t, lab["science"], game="bingo", source="sheets", assignment_ids=[lab["matter"]], topup=True).json()
    assert (enough["status"], enough["kept"], enough["topup"]) == ("writing", 10, 6)
    _sql("UPDATE assignments SET status = 'failed', stage = NULL WHERE assignment_id = %s::uuid", enough["sheet_id"])
    ready = _game(t, enough["game_id"]).json()
    assert (ready["status"], ready["count"], ready["note"]) == ("ready", 10, cg.TOPUP_KEPT.format(n=10))
    thin = _make(t, lab["science"], game="loop", source="words", word_ids=[w["id"] for w in _words(t, lab["science"])[:4]], topup=True).json()
    assert (thin["status"], thin["from"], thin["kept"], thin["topup"]) == ("writing", "words", 4, 12)
    order = _sql("SELECT work_order->>'topic' FROM assignments WHERE assignment_id = %s::uuid", thin["sheet_id"])[0][0]
    assert order.startswith("Cell Parts and Their Jobs (a quick class game:") and "may be an answer again: nucleus; cell membrane" in order
    _sql("UPDATE assignments SET status = 'failed', stage = NULL WHERE assignment_id = %s::uuid", thin["sheet_id"])
    ended = _game(t, thin["game_id"]).json()
    assert ended["status"] == "failed" and "with yours there are 4" in ended["error"] and "loop cards need at least 8" in ended["error"]


def test_a_top_up_never_sends_a_students_name_to_the_writer(lab):
    t = lab["t"]
    before = _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", t["teacher_id"])
    named = _make(t, lab["science"], game="bingo", source="sheets", assignment_ids=[lab["named"]], topup=True)
    assert named.status_code == 422 and named.json()["detail"] == cg.NO_TOPIC
    assert _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", t["teacher_id"]) == before
    # With another sheet beside it, the topic is that sheet's alone.
    both = _make(t, lab["science"], game="bingo", source="sheets", assignment_ids=[lab["named"], lab["theory"]], topup=True).json()
    topic = _sql("SELECT work_order->>'topic' FROM assignments WHERE assignment_id = %s::uuid", both["sheet_id"])[0][0]
    assert topic.startswith("Cell Theory (a quick class game:") and "Zebediah" not in topic and "Quince" not in topic


def test_a_row_an_older_api_wrote_reads_by_its_way_and_the_column_is_in_the_migration(lab):
    t = lab["t"]
    game_id = str(uuid.uuid4())
    _sql("INSERT INTO class_games (game_id, teacher_id, class_id, title, way, status, questions) "
         "VALUES (%s::uuid, %s::uuid, %s::uuid, 'An older game', 'paper', 'ready', %s::jsonb)",
         game_id, t["teacher_id"], lab["science"], json.dumps(cg.with_points(_pool("s", 9))))
    old = _game(t, game_id).json()
    assert (old["game"], old["way"], old["bingo"]["size"]) == ("bingo", "paper", 3)
    assert _sql("SELECT game FROM class_games WHERE game_id = %s::uuid", game_id) == [(None,)]
    migration = open("alembic/versions/20261203_0063_class_game_kind.py", encoding="utf-8").read()
    assert 'down_revision = "0062_class_games"' in migration and "ADD COLUMN IF NOT EXISTS game" in migration
    assert "NOT NULL" not in migration.split('"""')[2], "an older API never names the column"
    init = open("scripts/init.sql", encoding="utf-8").read()
    check = "CHECK (game IN ('board', 'bingo', 'loop', 'room', 'clock', 'four'))"
    assert "game VARCHAR(20) " + check in init
    migration = open("alembic/versions/20261216_0079_class_game_formats.py", encoding="utf-8").read()
    assert check in migration and 'down_revision = "0078_google_handoff"' in migration


def test_review_matches_todays_topic_or_the_last_topic_and_never_next_weeks():
    today = date(2026, 12, 16)
    def material(key, topic, offset):
        return {"assignment_id": key, "topic": topic, "day": (today + timedelta(days=offset)).isoformat(),
                "ready": 4, "words": 4}

    future = material("later", "Fractions", 2)
    items = [future, material("ticket", "Fractions", -1), material("work", "Fractions", -2),
             material("numbers", "Decimals", 0), material("old", "Decimals", -34)]
    assert cg.suggested(items, today) == ["numbers"]
    assert cg.suggested(items, today, lesson={"title": "Fractions", "date": today.isoformat()}) == ["ticket", "work"]
    assert cg.suggested([future], today) == cg.suggested([future], today, "words") == []
    assert cg.suggested([future, items[-1]], today) == ["old"]


def test_unscheduled_sheet_after_utc_midnight_is_available_today(monkeypatch):
    today = date(2026, 12, 16)
    sheet = {"kind": "worksheet", "assignment_id": "a", "class_id": "c", "label": "Worksheet", "title": "Sums"}
    lesson = {"title": "Sums", "day": None, "made": "2026-12-17", "sheets": [sheet]}
    monkeypatch.setattr(cg.print_shelf, "for_class", lambda *a, **kw: {"lessons": [lesson], "roster": 12})
    sheets, _ = cg.class_sheets(None, "t", "c", today=today)
    assert not sheets[0]["upcoming"]
    assert cg.suggested([{**sheets[0], "ready": 4}], today) == ["a"]


def test_count_distinct_prompts_before_enforcing_minimum():
    pool = _pool("a", 3)
    repeated = {**pool[0], "id": "b-1", "sheet": "b", "answer": "7"}
    for kind in ("clock", "board"):
        with pytest.raises(cg.GameProblem, match="have 3"):
            cg.build(pool + [repeated], kind, 4, "g")
        assert len(cg.finished(kind, pool, _pool("extra", 6, start=4), count=4)[2]) == 4
    for kind in ("four", "bingo", "loop", "room"):
        with pytest.raises(cg.GameProblem, match="have 7"):
            cg.build(_pool("a", 7) + [repeated], kind, None, "g")
    assert cg.fresh_count("clock") == 4 and cg.fresh_count("clock", 20) == 12
    assert cg.fresh_count("four") == 16 and cg.topup_count("four", 8) == 8
    assert len(cg.build(_pool("s", 30), "four", None, "g")) == 16


def test_clock_holds_only_valid_decisions_in_order_and_no_more_than_five_minutes():
    qs = _pool("a", 4)
    raw = {"teams": ["Red", "Blue"], "deadline": 10, "remaining_ms": 888888, "revealed": True,
           "log": [{"q": "other", "correct": True}, {"q": "a-2", "correct": True},
                   {"q": "a-1", "correct": 1}, {"q": "a-1", "correct": False, "student": "L"},
                   {"q": "a-1", "correct": True}, {"q": "a-2", "correct": True}, "junk"]}
    clean = cg.clean_state(raw, qs, "clock")
    assert clean == {"remaining_ms": 300000, "revealed": True,
                     "log": [{"q": "a-1", "correct": False}, {"q": "a-2", "correct": True}]}
    assert cg.clean_state({**raw, "remaining_ms": -1}, qs, "clock") == {**clean, "remaining_ms": 0, "revealed": False}
    assert cg.clean_state({"remaining_ms": False}, qs, "clock")["remaining_ms"] == 300000


def test_preselected_material_and_exact_counts_across_sheets_and_key_terms():
    t = _register("gamespick")
    room = _class(t, "Fractions", "6", "Mathematics")
    other = _class(t, "Science", "6", "Science")
    today = date.today()
    a = _sheet(t["teacher_id"], room, "Fractions", [("What is one half?", "1/2")] + _sums(3), day=today)
    b = _sheet(t["teacher_id"], room, "Exit ticket: Fractions", [("What is 50% as a decimal?", "0.5")]
               + _sums(3, start=4), template="exit_ticket", day=today)
    tomorrow = _sheet(t["teacher_id"], room, "Ratios", _sums(8, start=30), day=today + timedelta(days=1))
    terms = _sheet(t["teacher_id"], room, "Vocabulary", [], template="key_terms", day=today)
    _vocabulary(terms, WORDS[:8])
    _vocabulary(tomorrow, [WORDS[0], WORDS[8]])
    body = _page(t, room).json()
    by = {s["assignment_id"]: s for s in body["sheets"]}
    assert set(by) == {a, b, tomorrow} and by[tomorrow]["upcoming"] and not by[tomorrow]["suggested"]
    assert by[a]["suggested"] and by[b]["suggested"] and by[a]["squares"] == by[b]["squares"] == 4
    assert len(set(by[a]["question_keys"] + by[b]["question_keys"])) == 8
    assert len({ans for _, ans in by[a]["paper_keys"] + by[b]["paper_keys"]}) == 7
    assert "have 7" in _make(t, room, game="bingo", source="sheets", assignment_ids=[a, b]).json()["detail"]
    assert _make(t, room, game="board", source="sheets", assignment_ids=[a, b], count=8).json()["count"] == 8
    assert _make(t, room, game="four", source="sheets", assignment_ids=[tomorrow]).json()["count"] == 8

    current, future = body["word_lists"]
    assert current["key_terms"] and current["suggested"] and current["assignment_id"] == terms
    assert future["upcoming"] and not future["suggested"]
    assert [w["word"] for w in future["words"]] == [WORDS[8][0]], "a future duplicate never displaces today's term"
    ids = [w["id"] for w in current["words"]]
    assert _make(t, room, game="four", source="words", word_ids=ids).json()["count"] == 8
    assert _make(t, other, game="four", source="words", word_ids=ids).status_code == 422
    assert _make(t, room, game="board", source="sheets", assignment_ids=[terms]).status_code == 422


def test_clock_recovers_a_paused_game_and_does_not_accept_print_or_change_after_start(school):
    t = school["a"]
    created = _make(t, school["math6"], game="clock", source="sheets", assignment_ids=[school["fractions"]])
    assert created.status_code == 200, created.text
    game = created.json()
    assert (game["way"], game["count"], game["started"], game["finished"]) == ("laptop", 4, False, False)
    assert game["state"] == {"remaining_ms": 300000, "log": [], "revealed": False}
    url = f"{API}/api/v1/class-games/{game['game_id']}"
    state = {"remaining_ms": 204132, "log": [{"q": game["questions"][0]["id"], "correct": True}], "revealed": True}
    saved = httpx.put(f"{url}/state", headers=_auth(t), json={"state": {**state, "running": True}}, timeout=15)
    assert saved.json()["state"] == _game(t, game["game_id"]).json()["state"] == state
    summary = _page(t, school["math6"]).json()["games"][0]
    assert summary["game_id"] == game["game_id"] and summary["started"] and not summary["finished"]
    assert summary["remaining"] == 3 and summary["remaining_ms"] == 204132 and "state" not in summary
    assert httpx.post(f"{url}/print", headers=_auth(t), json={}, timeout=15).status_code == 409
    assert httpx.delete(f"{url}/questions/{game['questions'][1]['id']}", headers=_auth(t), timeout=15).status_code == 409
    httpx.put(f"{url}/state", headers=_auth(t), json={"state": {**state, "remaining_ms": 0}}, timeout=15).raise_for_status()
    expired = _game(t, game["game_id"]).json()
    assert expired["finished"] and expired["remaining_ms"] == 0 and not expired["state"]["revealed"]


def test_four_in_a_row_prints_one_board_per_pair_and_a_teacher_key(school):
    import fitz

    t = school["a"]
    game = _make(t, school["math6"], game="four", source="sheets", assignment_ids=[school["ratios"]]).json()
    assert game["way"] == "paper" and game["count"] == 16 and game["state"] is None
    url = f"{API}/api/v1/class-games/{game['game_id']}/print"
    assert httpx.post(url, headers=_auth(school["b"]), json={}, timeout=15).status_code == 404
    printed = httpx.post(url, headers=_auth(t), json={}, timeout=120)
    assert printed.status_code == 200, printed.text
    assert printed.json()["cards"] == 2, "two partner boards for a class of three"
    pdf = httpx.get(printed.json()["pdf_url"], headers=_auth(t), timeout=30)
    with fitz.open(stream=pdf.content, filetype="pdf") as doc:
        key, one, two = (page.get_text().lower() for page in doc)
    assert "teacher key" in key and "board 1" in one and "board 2" in two
    assert "teacher key" not in one and "teacher key" not in two and "zebediah" not in key + one + two


def test_five_minute_rounds_cap_generated_questions_and_keep_replacements():
    t = _register("gamequick")
    room = _class(t, "Math", "6", "Mathematics")
    original = _sheet(t["teacher_id"], room, "Adding", _sums(2))
    for kind, source in [("clock", {"source": "fresh", "topic": "Adding whole numbers"}),
                         ("board", {"source": "sheets", "assignment_ids": [original], "topup": True})]:
        made = _make(t, room, game=kind, count=4, **source)
        assert made.status_code == 200, made.text
        waiting = made.json()
        _finish(waiting["sheet_id"], _sums(6, start=8))
        ready = _game(t, waiting["game_id"]).json()
        assert ready["count"] == 4 and ready["can_swap"]
        if kind == "board":
            assert sum(q["sheet"] == original for q in ready["questions"]) == 2
