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
    pdf = httpx.get(printed.json()["pdf_url"], timeout=30)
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
    assert again.json()["pdf_url"].split("?")[0] == printed.json()["pdf_url"].split("?")[0]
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
