"""Phase 209: feedback from teachers, sent from Settings and answered in the admin console.

Run: docker compose exec api pytest tests/test_product_feedback.py -v
"""
from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.routers import admin_feedback as console
from src.lms_agents.routers import product_feedback as routes
from src.lms_agents.tools import account_access, admin_auth
from src.lms_agents.tools import product_feedback as pf
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection

API = "/api/v1/product-feedback"
ADMIN_API = "/api/v1/admin/product-feedback"
OWNER = "owner@example.test"


# ------------------------------------------------------------------ plain code

def test_a_message_keeps_its_lines_and_loses_what_is_not_text():
    assert pf.clean_text("  It broke.\r\n\r\n\r\n\r\nTwice.  \x00\x07 ") == "It broke.\n\nTwice."
    assert pf.clean_text("a teacher 👩‍🏫") == "a teacher 👩‍🏫"      # the joiner inside an emoji stays
    assert pf.clean_text(None) == ""


def test_an_empty_or_long_message_says_what_to_change():
    with pytest.raises(pf.Problem, match="few words"):
        pf.checked("  \n ")
    with pytest.raises(pf.Problem, match="2,001 characters"):
        pf.checked("x" * (pf.MAX_MESSAGE + 1))
    assert pf.checked("x" * pf.MAX_MESSAGE)


def test_a_students_name_is_left_out_and_ordinary_words_stay():
    names = ["Ava Lee", "Page Turner", "Will Ortiz", "José"]
    text, hidden = pf.without_names("Ava Lee's paper and ava's quiz did not scan. Then jose asked why.", names)
    assert text == "[student]'s paper and [student]'s quiz did not scan. Then [student] asked why."
    assert hidden
    # "page" and "will" are words too: only a capital in the middle of a sentence makes one a name
    text, hidden = pf.without_names("the second page will not print", names)
    assert (text, hidden) == ("the second page will not print", False)
    assert pf.without_names("I asked Will about it", names) == ("I asked [student] about it", True)
    assert pf.without_names("Nothing here", []) == ("Nothing here", False)


def test_a_browser_line_is_read_into_words():
    chromebook = "Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    edge = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 Edg/131.0"
    safari = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15"
    assert pf.browser_words(chromebook) == "Chrome on a Chromebook"
    assert pf.browser_words(edge) == "Edge on Windows"
    assert pf.browser_words(safari) == "Safari on a Mac"
    assert pf.browser_words("python-httpx/0.27") == "" and pf.browser_words(None) == ""


def test_the_notice_to_the_owner_says_who_wrote_and_about_what(monkeypatch):
    monkeypatch.setenv("DASHBOARD_URL", "https://lulialessonlab.com/")
    item = {"kind": "problem", "area": "scan", "message": "Page 2 <never> scans."}
    teacher = {"name": "Pat Teacher", "email": "pat@example.com", "state": "OH", "grade": "5", "subject": "Math"}
    first, second = pf.notice_for_admins(item, teacher, ["a@example.test", "b@example.test"])
    assert (first.to, second.to) == ("a@example.test", "b@example.test")
    assert first.subject == "Lulia feedback: Something isn't working · Scan & Grade"
    assert "Pat Teacher, pat@example.com, OH, grade 5 Math wrote:" in first.text
    assert "Page 2 <never> scans." in first.text and "https://lulialessonlab.com/admin/feedback" in first.text
    assert "Page 2 &lt;never&gt; scans." in first.html and "<never>" not in first.html
    assert pf.notice_for_admins(item, teacher, []) == []


def test_the_answer_goes_to_the_teacher_with_a_way_back(monkeypatch):
    monkeypatch.setenv("DASHBOARD_URL", "https://lulialessonlab.com")
    mail = pf.reply_for_teacher("pat@example.com", "The bingo cards print too small. " * 12, "Fixed today.\nThanks!")
    assert mail.to == "pat@example.com" and mail.subject == "An answer to your Lulia feedback"
    assert "Fixed today.\nThanks!" in mail.text and "https://lulialessonlab.com/settings#feedback" in mail.text
    assert "…" in mail.text and "Fixed today.<br>Thanks!" in mail.html
    assert "Pat" not in mail.text          # the account's name is never quoted


# ------------------------------------------------------------------ the routes

def _sql(sql: str, params: tuple = ()):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        rows = cur.fetchall() if cur.description else None
        conn.commit()
        return rows
    finally:
        cur.close()
        conn.close()


def _teacher(name: str = "Pat Teacher") -> dict:
    teacher_id, email = str(uuid4()), f"feedback-{uuid4().hex[:10]}@example.com"
    _sql(
        """INSERT INTO teachers (teacher_id, email, name, auth_provider, state_code, onboarding_complete)
           VALUES (%s::uuid, %s, %s, 'email', 'OH', true)""",
        (teacher_id, email, name),
    )
    return {"id": teacher_id, "email": email, "headers": {"Authorization": f"Bearer {make_token(teacher_id, email)}"}}


def _forget(teacher_id: str) -> None:
    _sql("DELETE FROM support_tickets WHERE teacher_id = %s::uuid", (teacher_id,))
    _sql("DELETE FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))


@pytest.fixture()
def sent(monkeypatch):
    """Every email the routes would send, kept instead of sent."""
    box: list = []
    for module in (routes, console):
        monkeypatch.setattr(module, "send_email", lambda message: box.append(message) or True)
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", OWNER)
    return box


@pytest.fixture()
def client():
    account_access.clear()
    yield TestClient(app)
    account_access.clear()


@pytest.fixture()
def teacher():
    made = _teacher()
    class_id = str(uuid4())
    _sql(
        """INSERT INTO classes (class_id, teacher_id, name, subject, grade_level, school_year)
           VALUES (%s::uuid, %s::uuid, '5 Math', 'Math', '5', '2026-2027')""",
        (class_id, made["id"]),
    )
    _sql("INSERT INTO students (class_id, class_number, display_name) VALUES (%s::uuid, 1, 'Ava Lee')", (class_id,))
    yield {**made, "class_id": class_id}
    _forget(made["id"])


@pytest.fixture()
def other():
    made = _teacher("Sam Other")
    yield made
    _forget(made["id"])


@pytest.fixture()
def admin(monkeypatch):
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", OWNER)
    return {"X-Admin-Token": admin_auth.create_admin_session(OWNER)}


def _send(client, who, **body):
    body = {"kind": "problem", "message": "The print window stays blank.", **body}
    return client.post(API, json=body, headers=who["headers"])


def test_a_new_teacher_sees_the_form_and_an_empty_list(client, teacher):
    data = client.get(API, headers=teacher["headers"]).json()
    assert [k["id"] for k in data["kinds"]] == list(pf.KINDS)
    assert [a["id"] for a in data["areas"]] == list(pf.AREAS)
    assert (data["items"], data["left_today"], data["max_message"]) == ([], pf.MESSAGES_A_DAY, pf.MAX_MESSAGE)


def test_a_message_is_stored_with_what_the_teacher_teaches_and_the_owner_is_told(client, teacher, sent):
    chromebook = "Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
    res = _send(client, teacher, area="scan", class_id=teacher["class_id"],
                message="Ava Lee's paper did not scan.\n\nIt was upside down.")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["names_removed"] is True
    item = body["item"]
    assert (item["kind"], item["area"], item["status"], item["replies"]) == ("problem", "scan", "open", [])
    assert item["message"] == "[student]'s paper did not scan.\n\nIt was upside down."
    [(category, subject, details)] = _sql(
        "SELECT category, subject, details FROM support_tickets WHERE ticket_id = %s::uuid", (item["id"],))
    assert category == "feedback" and subject.startswith("Something isn't working · Scan & Grade: [student]'s paper")
    assert details == {"kind": "problem", "area": "scan", "grade": "5", "subject": "Math"}
    # the owner gets one email, with no student's name in it
    [mail] = sent
    assert mail.to == OWNER and "Ava" not in mail.text and "grade 5 Math" in mail.text and teacher["email"] in mail.text
    # the browser is kept in words when the request says one
    again = client.post(API, json={"kind": "idea", "message": "A dark mode."},
                        headers={**teacher["headers"], "User-Agent": chromebook}).json()["item"]
    [(details,)] = _sql("SELECT details FROM support_tickets WHERE ticket_id = %s::uuid", (again["id"],))
    assert details == {"kind": "idea", "area": None, "browser": "Chrome on a Chromebook"}
    listed = client.get(API, headers=teacher["headers"]).json()
    assert [i["id"] for i in listed["items"]] == [again["id"], item["id"]] and listed["left_today"] == pf.MESSAGES_A_DAY - 2


def test_what_cannot_be_sent_is_refused_in_a_sentence_and_nothing_is_stored(client, teacher, other, sent):
    assert _send(client, teacher, kind="rant").json()["detail"] == "Choose what kind of message this is."
    assert _send(client, teacher, message="   ").json()["detail"] == "Write a few words first."
    assert "2,001 characters" in _send(client, teacher, message="x" * 2001).json()["detail"]
    # another teacher's class says nothing about this teacher; a part Lulia does not list is "something else"
    theirs = str(uuid4())
    _sql("INSERT INTO classes (class_id, teacher_id, name, subject, grade_level, school_year) "
         "VALUES (%s::uuid, %s::uuid, '9 Bio', 'Science', '9', '2026-2027')", (theirs, other["id"]))
    item = _send(client, teacher, class_id=theirs, area="the moon").json()["item"]
    [(details,)] = _sql("SELECT details FROM support_tickets WHERE ticket_id = %s::uuid", (item["id"],))
    assert details == {"kind": "problem", "area": "other"}
    assert _sql("SELECT count(*) FROM support_tickets WHERE teacher_id = %s::uuid", (teacher["id"],))[0][0] == 1
    assert len(sent) == 1


def test_ten_messages_a_day_and_the_eleventh_waits(client, teacher, sent):
    for n in range(pf.MESSAGES_A_DAY):
        assert _send(client, teacher, message=f"Message {n}").status_code == 200
    res = _send(client, teacher, message="One more")
    assert res.status_code == 429 and "tomorrow" in res.json()["detail"]
    assert client.get(API, headers=teacher["headers"]).json()["left_today"] == 0
    assert len(sent) == pf.MESSAGES_A_DAY


def test_one_teacher_never_reads_or_answers_anothers(client, teacher, other, sent):
    item = _send(client, teacher).json()["item"]
    assert client.get(API, headers=other["headers"]).json()["items"] == []
    res = client.post(f"{API}/{item['id']}/reply", json={"message": "Mine now"}, headers=other["headers"])
    assert res.status_code == 404 and res.json()["detail"] == "Lulia couldn't find that message."
    assert _sql("SELECT count(*) FROM ticket_replies WHERE ticket_id = %s::uuid", (item["id"],))[0][0] == 0


def test_the_console_reads_answers_and_closes_and_the_teacher_sees_it(client, teacher, admin, sent):
    item = _send(client, teacher, area="games", class_id=teacher["class_id"]).json()["item"]
    sent.clear()
    waiting = client.get(f"{ADMIN_API}/waiting", headers=admin).json()["waiting"]
    assert waiting >= 1
    inbox = client.get(ADMIN_API, params={"status": "open", "area": "games"}, headers=admin).json()
    mine = next(i for i in inbox["items"] if i["id"] == item["id"])
    assert mine["teacher"] == {"id": teacher["id"], "name": "Pat Teacher", "email": teacher["email"], "state": "OH"}
    assert (mine["grade"], mine["subject"], mine["status"]) == ("5", "Math", "open")
    assert inbox["counts"]["open"] >= 1
    games = next(a for a in inbox["areas"] if a["area"] == "games")
    assert games["label"] == "Games" and games["problem"] >= 1 and games["total"] >= games["problem"]

    answered = client.post(f"{ADMIN_API}/{item['id']}/reply", json={"message": "Fixed. Try it now."}, headers=admin)
    assert answered.json() == {"status": "in_progress", "emailed": True}
    [mail] = sent
    assert mail.to == teacher["email"] and "Fixed. Try it now." in mail.text and "Pat" not in mail.text
    [thread] = client.get(API, headers=teacher["headers"]).json()["items"]
    assert thread["status"] == "in_progress"
    assert [(r["from"], r["message"]) for r in thread["replies"]] == [("lulia", "Fixed. Try it now.")]
    assert client.get(f"{ADMIN_API}/waiting", headers=admin).json()["waiting"] == waiting - 1

    # the teacher writes back: it is new again, the owner is told, and a name is left out here too
    sent.clear()
    back = client.post(f"{API}/{item['id']}/reply", json={"message": "It works for Ava Lee now."}, headers=teacher["headers"])
    assert back.status_code == 200 and back.json()["names_removed"] is True
    thread = back.json()["item"]
    assert thread["status"] == "open" and thread["replies"][-1] == {
        "from": "teacher", "message": "It works for [student] now.", "created_at": thread["replies"][-1]["created_at"]}
    [mail] = sent
    assert mail.to == OWNER and "It works for [student] now." in mail.text

    done = client.put(f"{ADMIN_API}/{item['id']}/status", json={"status": "resolved"}, headers=admin)
    assert done.json() == {"status": "resolved"}
    [(status, resolved)] = _sql("SELECT status, resolved_at FROM support_tickets WHERE ticket_id = %s::uuid", (item["id"],))
    assert status == "resolved" and resolved is not None
    assert client.put(f"{ADMIN_API}/{item['id']}/status", json={"status": "gone"}, headers=admin).status_code == 400
    actions = [row[0] for row in _sql(
        "SELECT action FROM admin_audit_log WHERE target_id = %s ORDER BY created_at", (item["id"],))]
    assert actions == ["feedback_reply", "feedback_status"]


def test_the_console_is_the_owners_only_and_reports_keep_to_reports(client, teacher, admin, sent):
    item = _send(client, teacher).json()["item"]
    for call in (client.get(ADMIN_API, headers=teacher["headers"]),
                 client.get(f"{ADMIN_API}/waiting", headers=teacher["headers"]),
                 client.post(f"{ADMIN_API}/{item['id']}/reply", json={"message": "hi"}, headers=teacher["headers"]),
                 client.put(f"{ADMIN_API}/{item['id']}/status", json={"status": "resolved"}, headers=teacher["headers"])):
        assert call.status_code in (401, 403), call.text
    # a sheet report is not feedback, and feedback is not on the Reports page
    _sql("INSERT INTO support_tickets (teacher_id, subject, message, category) VALUES (%s::uuid, 'Problem with a sheet', 'x', 'content')",
         (teacher["id"],))
    for query in ({}, {"status": "open"}):
        reports = client.get("/api/v1/admin/support/tickets", params=query, headers=admin).json()["tickets"]
        assert reports and "feedback" not in {t["category"] for t in reports}
    inbox = client.get(ADMIN_API, headers=admin).json()["items"]
    assert [i["id"] for i in inbox if i["teacher"]["id"] == teacher["id"]] == [item["id"]]
    assert client.get("/api/v1/admin/today", headers=admin).json()["feedback_waiting"] >= 1
    assert client.post(f"{ADMIN_API}/{uuid4()}/reply", json={"message": "hi"}, headers=admin).status_code == 404
