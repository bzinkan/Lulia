"""Instructor-only Moodle question bank. Independent XML readback, no credentials or live LMS."""
from contextlib import nullcontext
from copy import deepcopy
from uuid import uuid4
from xml.etree import ElementTree as ET

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from src.lms_agents.routers import assignments
from src.lms_agents.tools import google_exports, moodle_xml, qti
from tests.test_qti import quiz


def material():
    row = quiz()
    row["answer_key"] = {"total_points": 5, "answer_key": [
        {"question_number": 1, "correct_answer": "B", "points": 2},
        {"question_number": 2, "correct_answer": "4", "points": 3}]}
    row["content_json"].update(instructions="Work independently.\nUse < or > when comparing.",
                               private_notes="Never export personal details")
    row["content_json"]["questions"][1]["explanation"] = "Private rationale"
    return row


def test_moodle_xml_preserves_directions_stems_choices_points_and_effective_key():
    row = material()
    before = deepcopy(row)
    xml = moodle_xml.package(row)
    assert row == before and xml.startswith(b"<?xml ")
    for private in (row["teacher_id"], row["assignment_id"], "Never export personal details", "Private rationale"):
        assert private.encode() not in xml
    root = ET.fromstring(xml)
    assert root.tag == "quiz"
    directions, *items = root.findall("question")
    assert directions.get("type") == "description" and directions.findtext("defaultgrade") == "0"
    assert directions.findtext("questiontext/text") == row["content_json"]["instructions"]
    decoded = []
    for item in items:
        assert item.get("type") == "multichoice"
        assert item.findtext("name/text").startswith("Signs & values")
        assert item.find("questiontext").get("format") == "plain_text"
        assert item.findtext("shuffleanswers") == "0" and item.findtext("single") == "true"
        choices = item.findall("answer")
        assert all(c.get("format") == "plain_text" and c.get("fraction") in ("0", "100") for c in choices)
        decoded.append((item.findtext("questiontext/text"), [c.findtext("text") for c in choices],
                        [c.findtext("text") for c in choices if c.get("fraction") == "100"],
                        int(item.findtext("defaultgrade"))))
    assert decoded == [("Which is < 3?", ["4", "2"], ["2"], 2), ("Which is negative?", ["−4", "4"], ["−4"], 3)]
    del row["content_json"]["instructions"]
    assert len(ET.fromstring(moodle_xml.package(row))) == 2


@pytest.mark.parametrize("change", [
    {"visual": {"type": "clock"}}, {"question_type": "short_answer"}, {"options": ["4", "4"]},
    {"question_text": "Choose <b>two</b>"}, {"question_text": r"Find \(4\)"}, {"question_text": "Unsafe\x00text"},
    {"options": ["B", "C"]}, {"points": 1.5}, {"question_number": 2}, {"options": ["One", None]},
])
def test_moodle_and_canvas_both_refuse_lossy_conversions(change):
    row = quiz()
    row["content_json"]["questions"][0].update(change)
    for export in (qti.package, moodle_xml.package):
        with pytest.raises(ValueError):
            export(row)


def test_review_only_exposes_counts_and_blockers_to_eligible_teachers():
    row = material()
    assert "moodle" not in google_exports.destination_review(row, qti_pilot=True)
    review = google_exports.destination_review(row, moodle_pilot=True)
    assert "qti" not in review and review["moodle"] == {"questions": 2, "points": 5, "directions": True}
    assert "−4" not in str(review) and "Private rationale" not in str(review)
    row["content_json"]["sources"] = [{"text": "Private source"}]
    assert "supporting material" in google_exports.destination_review(row, moodle_pilot=True)["moodle"]["blocked"]
    with pytest.raises(ValueError):
        moodle_xml.package(row)
    row = material()
    row["work_order"]["assessment_plan"]["total_points"] = 9
    with pytest.raises(ValueError, match="totals"):
        moodle_xml.package(row)
    row = material()
    row["qa_report"]["key_check"] = {"problems": ["Private key was wrong"]}
    summary = google_exports.destination_review(row, moodle_pilot=True)["moodle"]
    assert "blocked" in summary and "Private key" not in str(summary)


def test_independent_gates_owner_class_privacy_and_grade_controls(monkeypatch):
    row = material()
    app = FastAPI()
    app.include_router(assignments.router)

    class Cursor:
        def execute(self, sql, args):
            assert "a.teacher_id = %s::uuid" in sql and "c.teacher_id = a.teacher_id" in sql
            self.args = args

        def fetchone(self):
            return row if self.args == (row["assignment_id"], row["teacher_id"]) else None

    class Connection:
        def cursor(self, **kwargs):
            return nullcontext(Cursor())

    user, other = row["teacher_id"], str(uuid4())
    app.dependency_overrides[assignments.require_teacher] = lambda: user
    app.dependency_overrides[assignments.get_db] = Connection
    path = "/assignments/" + row["assignment_id"] + "/moodle"
    monkeypatch.delenv("LULIA_MOODLE_PILOT_TEACHERS", raising=False)
    monkeypatch.setenv("LULIA_QTI_PILOT_TEACHERS", user)
    with TestClient(app) as client:
        assert client.get(path).status_code == 404
        monkeypatch.delenv("LULIA_QTI_PILOT_TEACHERS")
        monkeypatch.setenv("LULIA_MOODLE_PILOT_TEACHERS", f"{user}, {other}")
        assert client.get(path.replace("/moodle", "/qti")).status_code == 404
        response = client.get(path)
        assert response.status_code == 200 and response.content == moodle_xml.package(row)
        assert "no-store" in response.headers["cache-control"]
        assert response.headers["content-type"] == "application/xml"
        assert response.headers["content-disposition"].endswith('instructor.xml"')
        assert response.headers["x-content-type-options"] == "nosniff"
        row["status"] = "generating"
        assert client.get(path).status_code == 409
        row["status"] = "complete"
        row["work_order"]["quarantined"] = True
        assert client.get(path).status_code == 409
        row["work_order"].pop("quarantined")
        row["qa_report"]["key_check"] = {"problems": ["Wrong"]}
        assert client.get(path).status_code == 409
        row["qa_report"].pop("key_check")
        row["content_json"]["passage"] = "Read first"
        assert client.get(path).status_code == 422
        user = other
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("change", [
    {"response_mode": "draw"}, {"response_mode": "oral"}, {"allow_multiple": True}, {"response_mode": "multi_select"},
    {"choices": ["4", "3"]}, {"options": ["2", "2 "]},
    {"question_text": "Pick one.\nA. 9\nB. 5"}, {"options": ["b", "C"]},
    {"question_text": "Read the graph ![graph](graph.png)"}, {"picture": {"key": "file"}},
    {"question_number": "invalid"}, {"points": None}, {"points": True}, {"points": 0},
])
def test_quiz_transfer_does_not_default_unrepresentable_items(change):
    row = quiz()
    row["work_order"] = {}
    row["content_json"]["questions"][0].update(change)
    for package in (moodle_xml.package, qti.package):
        with pytest.raises(ValueError):
            package(row)


@pytest.mark.parametrize("field", ["worksheet_artwork", "question_artwork", "visuals", "table"])
def test_orphaned_media_and_stale_references_block_both_previews(field):
    row = material()
    row["content_json"][field] = {"private": "DATA"}
    info = google_exports.destination_review(row, moodle_pilot=True, qti_pilot=True)
    for destination in ("moodle", "qti"):
        assert "supporting material" in info[destination]["blocked"]
        assert "DATA" not in info[destination]["blocked"]


def test_preview_respects_shared_release_checks_without_exposing_qa_text():
    row = material()
    for update in ({"status": "processing"}, {"work_order": {"quarantined": True}},
                   {"qa_report": {"key_check": {"problems": ["Hidden key"]}}}):
        info = google_exports.destination_review({**row, **update}, moodle_pilot=True, qti_pilot=True)
        assert info["moodle"]["blocked"] == info["qti"]["blocked"]
        assert "Hidden key" not in info["moodle"]["blocked"]


def test_choices_appear_once_and_untrusted_legacy_scores_are_rechecked():
    row = material()
    row["content_json"]["questions"][0]["question_text"] = "Which is < 3?\nA. 4\nB. 2"
    xml = ET.fromstring(moodle_xml.package(row))
    assert xml.findtext("question[@type='multichoice']/questiontext/text") == "Which is < 3?"
    for updates in ({"total_points": 6}, {"answer_key": [{"question_number": 1, "points": None}]},
                    {"answer_key": [{"question_number": 1, "points": 3}, {"question_number": 2, "points": 2}]}):
        bad = {**row, "answer_key": {**row["answer_key"], **updates}}
        for package in (moodle_xml.package, qti.package):
            with pytest.raises(ValueError):
                package(bad)
