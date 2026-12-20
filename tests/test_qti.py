"""Synthetic QTI package round trip. No Canvas account, network or student work."""
from contextlib import nullcontext
from io import BytesIO
from uuid import uuid4
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from src.lms_agents.routers import assignments
from src.lms_agents.tools import qti


def quiz():
    return {"assignment_id": str(uuid4()), "status": "complete", "version": 2, "output_template_id": "quiz_test",
            "teacher_id": str(uuid4()), "work_order": {"assessment_plan": {"total_points": 5}},
            "qa_report": {"approved": True}, "key_corrections": {"2": "−4"},
            "content_json": {"title": "Signs & values", "instructions": "Pick one.",
                             "questions": [
                                 {"question_number": 1, "question_text": "Which is < 3?", "question_type": "multiple_choice",
                                  "options": ["4", "2"], "answer": "B", "points": 2},
                                 {"question_number": 2, "question_text": "Which is negative?", "question_type": "multiple_choice",
                                  "options": ["−4", "4"], "answer": "4", "points": 3},
                             ]}}


@pytest.mark.parametrize("directions", ["", "Compare < and >.\nThen choose a value in °C."])
def test_qti_assessment_directions_require_flow_material(directions):
    row = quiz()
    row["content_json"]["instructions"] = directions
    with ZipFile(BytesIO(qti.package(row))) as archive:
        assessment = ET.fromstring(archive.read("assessment.xml")).find("{*}assessment")
    presentation = assessment.find("{*}presentation_material")
    if not directions:
        assert presentation is None
        return
    # QTI 1.2.1 presentation_materialType requires one or more flow_mat
    # children. Item-level presentation and CC rubric use different structures.
    assert [node.tag for node in presentation] == ["{http://www.imsglobal.org/xsd/ims_qtiasiv1p2}flow_mat"]
    assert presentation.findtext("{*}flow_mat/{*}material/{*}mattext") == directions


def test_zip_manifest_items_points_utf8_and_teacher_correction():
    row = quiz()
    with ZipFile(BytesIO(qti.package(row))) as archive:
        assert set(archive.namelist()) == {"imsmanifest.xml", "assessment.xml"}
        manifest = ET.fromstring(archive.read("imsmanifest.xml"))
        resource = manifest.find(".//{*}resource")
        assert resource.get("type") == "imsqti_xmlv1p2"
        assert resource.get("href") == resource.find("{*}file").get("href")
        data = archive.read(resource.get("href"))
        assert row["teacher_id"].encode() not in data and row["assignment_id"].encode() not in data
        root = ET.fromstring(data)
        assert root.find("{*}assessment").get("title") == "Signs & values"
        decoded = []
        for item in root.findall(".//{*}item"):
            opts = {node.get("ident"): node.findtext(".//{*}mattext")
                    for node in item.findall(".//{*}response_label")}
            key = item.findtext(".//{*}varequal")
            fields = {node.findtext("{*}fieldlabel"): node.findtext("{*}fieldentry")
                      for node in item.findall(".//{*}qtimetadatafield")}
            decoded.append((item.findtext(".//{*}mattext"), list(opts.values()), opts[key], fields["points_possible"]))
        assert decoded == [("Which is < 3?", ["4", "2"], "2", "2"), ("Which is negative?", ["−4", "4"], "−4", "3")]


@pytest.mark.parametrize("change", [
    {"visual": {"type": "clock"}}, {"question_type": "multi_select"}, {"options": ["4", "4"]},
    {"question_text": "A <b>rich</b> prompt"}, {"question_text": r"Evaluate \(\sqrt{4}\)"},
    {"options": ["B", "C"]}, {"answer": "Unknown"}, {"points": 1.5}, {"question_number": 2},
])
def test_no_silent_conversion(change):
    row = quiz()
    row["content_json"]["questions"][0].update(change)
    with pytest.raises(qti.QTIUnavailable):
        qti.package(row)


def test_download_is_owner_only_disabled_by_default_and_checks_held_quizzes(monkeypatch):
    row = quiz()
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

    app.dependency_overrides[assignments.require_teacher] = lambda: user
    app.dependency_overrides[assignments.get_db] = Connection
    path = "/assignments/" + row["assignment_id"] + "/qti"
    user = row["teacher_id"]
    monkeypatch.delenv("LULIA_QTI_PILOT_TEACHERS", raising=False)
    with TestClient(app) as client:
        assert client.get(path).status_code == 404
        other = str(uuid4())
        monkeypatch.setenv("LULIA_QTI_PILOT_TEACHERS", f"{user},{other}")
        monkeypatch.setattr(assignments, "assessment_hold", lambda r: None)
        response = client.get(path)
        assert response.status_code == 200 and response.content.startswith(b"PK")
        assert "no-store" in response.headers["cache-control"]
        assert response.headers["content-type"] == "application/zip"
        monkeypatch.setattr(assignments, "assessment_hold", lambda r: "Check the key")
        assert client.get(path).status_code == 409
        user = other
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("points", [0, -1, 1.5, "broken", True])
def test_invalid_raw_rubric_points_cannot_be_defaulted_to_one(points):
    row = quiz()
    row["work_order"] = {}
    row["answer_key"] = {"answer_key": [{"question_number": 1, "points": points, "correct_answer": "B"}]}
    with pytest.raises(qti.QTIUnavailable, match="whole-number"):
        qti.package(row)
