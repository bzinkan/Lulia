"""Uploading the teacher's own worksheet from Create and Scan (Phase 128).

The upload itself is tests/test_own_sheets.py. Here: which messages ask for it, that asking
makes nothing and calls no model, and that the Print dialog knows a sheet still has to be checked.

Run: docker compose exec api pytest tests/test_create_own_sheet.py -v
"""
from __future__ import annotations

import httpx
import pytest

from src.lms_agents.tools import create_orchestrator as orch
from tests.test_chat_first_phase2 import CLASS_ID, _artifact, turn, world  # noqa: F401 - world is a fixture
from tests.test_chat_first_phase2 import ARTIFACT_ID
from tests.test_own_sheets import BASE, CHECK, READING, _client, _create, _picture, _sheet_pdf
from tests.test_print_for_class import _roster
from tests.test_scan_batches import API, _auth, _new_class, _register


@pytest.mark.parametrize("text", [
    "upload my worksheet", "Upload my own worksheet", "upload worksheet", "upload a worksheet I made",
    "can I upload my 5th grade fractions quiz?", "I want to upload an exit ticket", "uploading my own test",
    "upload this worksheet so I can grade it in Lulia", "upload my worksheet and make it a Lulia sheet",
    "can I use my own worksheet", "bring my own sheet", "I have my own quiz on fractions to grade",
    "turn my own worksheet into a Lulia sheet", "grade a worksheet I already have", "scan a quiz I made",
    "use a worksheet that I’ve bought",
])
def test_a_message_about_the_teachers_own_sheet_is_read_as_one(text):
    assert orch.looks_like_own_sheet(text)


@pytest.mark.parametrize("text", [
    "comparing fractions", "make a worksheet on equivalent ratios", "make a worksheet on upload and download speeds",
    "upload and download speeds worksheet", "make a worksheet like my own worksheet",
    "I have my own quiz on fractions, make one like it", "make my own worksheet on decimals",
    "upload this worksheet to Google Classroom", "upload my sheet to my drive", "a quiz on owning a pet",
    "upload my lesson plans", "make 2 and 5 easier", "print this worksheet", "use a worksheet on decimals",
])
def test_other_messages_are_left_alone(text):
    assert not orch.looks_like_own_sheet(text)


def test_asking_to_upload_opens_the_window_and_makes_nothing(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(orch, "intent_llm", lambda *a, **k: pytest.fail("no model call is needed"))
    out = turn(message="upload my worksheet", class_id=CLASS_ID)
    msg = out["message"]
    assert msg["kind"] == "own_sheet" and msg["actions"][0] == orch.OWN_SHEET_ACTION
    assert [a["type"] for a in msg["actions"]] == ["own_sheet", "file_quiz"]       # and the other road, to a Google Form (Phase 162)
    assert "blank copy" in msg["text"] and "keeps its own look" in msg["text"]
    assert not world["enqueued"] and not world["refined"] and not world["used"]
    assert "topic" not in out["context"] and out["artifact"] is None
    assert [m["role"] for m in world["threads"][out["thread_id"]]["messages"]] == ["teacher", "lulia"]


def test_no_class_is_needed_and_the_sheet_on_screen_is_not_changed(world):  # noqa: F811
    assert turn(message="upload my own worksheet")["message"]["kind"] == "own_sheet"     # no grade or subject asked
    out = turn(message="comparing fractions", class_id=CLASS_ID)
    tid = out["thread_id"]
    world["artifacts"][ARTIFACT_ID] = _artifact()
    world["threads"][tid]["artifact_ids"] = [ARTIFACT_ID]
    world["threads"][tid]["context"]["artifact_id"] = ARTIFACT_ID
    out = turn(thread_id=tid, message="use my own worksheet instead")                    # reads as an edit otherwise
    assert out["message"]["kind"] == "own_sheet" and not world["refined"]
    assert out["context"]["artifact_id"] == ARTIFACT_ID and out["context"]["topic"] == "comparing fractions"


def test_the_print_dialog_is_told_which_sheet_must_be_checked_first():
    a = _register("ownprint")
    cid = _new_class(a)
    _roster(a, cid, [(1, "Ava Stone")])
    ready = _create(a, cid, [("adding.pdf", _sheet_pdf())], _client(READING, CHECK))
    photo = _create(a, cid, [("adding.png", _picture(_sheet_pdf()))], _client(READING, CHECK))

    def options(aid):
        return httpx.get(f"{API}/api/v1/assignments/{aid}/print-options", headers=_auth(a), timeout=30).json()

    assert options(ready)["can_code"] is True and options(ready)["finish_first"] is False
    waiting = options(photo)
    assert waiting["can_code"] is False and waiting["finish_first"] is True and "name" in waiting["reason"]
    saved = httpx.put(f"{BASE}/{photo}", headers=_auth(a), timeout=30, json={"name_box": [0.05, 0.02, 0.62, 0.09]})
    assert saved.status_code == 200 and options(photo)["finish_first"] is False

    mine = httpx.get(f"{API}/api/v1/assignments/mine?limit=200", headers=_auth(a), timeout=30).json()["items"]
    assert {ready, photo} <= {row["assignment_id"] for row in mine if row["output_template_id"] == "own_sheet"}   # Scan's list
