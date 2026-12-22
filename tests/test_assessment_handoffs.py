"""Fictional import readback, restricted database access and two independent pilot switches."""
from io import BytesIO
from uuid import uuid4
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from docx import Document
from psycopg2.extras import Json

from src.lms_agents.tools import google_exports, schoology, teams_quiz
from src.lms_agents.tools.quiz_transfer import QuizUnavailable
from tests.test_billing_isolation import accounts
from tests.test_database_isolation import isolated
from tests.test_moodle_xml import material


def one_point():
    row = material()
    for q in row["content_json"]["questions"] + row["answer_key"]["answer_key"]:
        q["points"] = 1
    row["answer_key"]["total_points"] = row["work_order"]["assessment_plan"]["total_points"] = 2
    return row


def test_schoology_fictional_cartridge_import_resolves_module_and_scores_every_choice():
    row = one_point()
    with ZipFile(BytesIO(schoology.package(row))) as z:
        assert z.namelist() == ["imsmanifest.xml", "quiz/assessment.xml"]
        manifest = ET.fromstring(z.read("imsmanifest.xml"))
        assert manifest.tag == "{http://www.imsglobal.org/xsd/imsccv1p3/imscp_v1p1}manifest"
        assert manifest.findtext("{*}metadata/{*}schemaversion") == "1.3.0"
        organization = manifest.find("{*}organizations/{*}organization")
        assert organization.get("structure") == "rooted-hierarchy"
        assert len(organization.findall("{*}item")) == 1
        ref = organization.find("{*}item/{*}item/{*}item")
        resource = manifest.find("{*}resources/{*}resource")
        assert ref.get("identifierref") == resource.get("identifier")
        assert ref.findtext("{*}title") == "Signs & values"
        assert resource.get("type") == "imsqti_xmlv1p2/imscc_xmlv1p3/assessment" and not resource.get("href")
        raw = z.read(resource.find("{*}file").get("href"))
        assert b"Private rationale" not in raw and row["assignment_id"].encode() not in raw
        root = ET.fromstring(raw)
    assert root.tag == "{http://www.imsglobal.org/xsd/ims_qtiasiv1p2}questestinterop"
    quiz = root.find("{*}assessment")
    assert quiz.get("title") == row["content_json"]["title"]
    assert quiz.findtext("{*}rubric/{*}material/{*}mattext") == row["content_json"]["instructions"]
    assert len(quiz.findall("{*}section")) == 1
    items = []
    for item in quiz.find("{*}section"):
        metadata = {f.findtext("{*}fieldlabel"): f.findtext("{*}fieldentry")
                    for f in item.find("{*}itemmetadata/{*}qtimetadata")}
        assert metadata == {"cc_profile": "cc.multiple_choice.v0p1", "cc_weighting": "1"}
        prompt = item.find("{*}presentation")
        choices = prompt.find("{*}response_lid")
        assert choices.get("rcardinality") == "Single"
        render = choices.find("{*}render_choice")
        assert render.get("shuffle") == "No"
        rule = item.find("{*}resprocessing/{*}respcondition")
        correct = rule.find("{*}conditionvar/{*}varequal")
        assert correct.get("respident") == choices.get("ident")
        assert rule.find("{*}setvar").get("varname") == "SCORE"
        scores = [(option.findtext("{*}material/{*}mattext"),
                   int(rule.findtext("{*}setvar")) if option.get("ident") == correct.text else 0) for option in render]
        items.append((prompt.findtext("{*}material/{*}mattext"), scores))
    assert items == [("Which is < 3?", [("4", 0), ("2", 100)]), ("Which is negative?", [("−4", 100), ("4", 0)])]


def test_teams_fictional_import_document_has_only_questions_and_the_private_checklist_has_the_effective_key():
    row = material()
    with ZipFile(BytesIO(teams_quiz.package(row))) as z:
        assert z.namelist() == ["Import into Forms.docx", "Private - scoring checklist.txt"]
        doc = z.read("Import into Forms.docx")
        checklist = z.read("Private - scoring checklist.txt").decode("utf-8-sig")
    lines = [line.text for line in Document(BytesIO(doc)).paragraphs]
    assert lines == ["Signs & values", row["content_json"]["instructions"],
                     "1. Which is < 3?", "A. 4", "B. 2", "2. Which is negative?", "A. −4", "B. 4"]
    with ZipFile(BytesIO(doc)) as word:
        for name in word.namelist():
            data = word.read(name)
            assert b"Correct choice" not in data and b"Private rationale" not in data
            assert row["teacher_id"].encode() not in data
    assert "Total points  5" in checklist
    assert "Correct choice  B. 2\r\n    Points  2" in checklist
    assert "Correct choice  A. −4\r\n    Points  3" in checklist
    assert "Private rationale" not in checklist and "Never export" not in checklist


def test_independent_destination_guidance_and_refusals():
    row = material()
    with pytest.raises(QuizUnavailable, match="one point"):
        schoology.package(row)
    check = google_exports.destination_review(row, teams_pilot=True, schoology_pilot=True)
    assert check["teams"] == {"questions": 2, "points": 5, "directions": True}
    assert "one point" in check["schoology"]["blocked"]
    assert "moodle" not in check and "qti" not in check
    assert "teams" not in google_exports.destination_review(row, schoology_pilot=True)
    assert "schoology" not in google_exports.destination_review(row, teams_pilot=True)
    row["content_json"]["questions"][0]["options"] = ["B. 4", "A. 2"]
    with pytest.raises(QuizUnavailable):
        teams_quiz.package(row)
    row = one_point()
    row["content_json"]["title"] = "Birds 🦉"
    with pytest.raises(QuizUnavailable, match="emoji"):
        schoology.package(row)


@pytest.mark.parametrize("problem", [{"visual": {"type": "clock"}}, {"question_type": "multiple_answer"},
                                      {"points": 2}, {"options": ["One", "One"]}, {"question_text": r"\(x^2\)"}])
def test_both_pilots_reject_lossy_conversions(problem):
    row = one_point()
    row["content_json"]["questions"][0].update(problem)
    for provider in (teams_quiz, schoology):
        with pytest.raises(QuizUnavailable):
            provider.package(row)


def test_pilot_switches_private_exports_and_holds_in_restricted_api(accounts, isolated, monkeypatch):
    (owner, _, client), (other, _, outsider) = isolated
    admin = accounts[2]
    row = one_point()
    row["work_order"] = {"output_template_id": "quiz_test"}  # Imported quiz without a blueprint
    aid = str(uuid4())
    base = "/api/v1/assignments/" + aid

    def sql(query, *values):
        with admin, admin.cursor() as cur:
            cur.execute(query, values)

    sql("""INSERT INTO assignments(assignment_id,teacher_id,class_id,work_order_id,output_template_id,
               output_format,title,status,work_order,questions,content_json,answer_key,qa_report,key_corrections,file_paths)
           VALUES (%s,%s,%s,'fiction','quiz_test','html','Numbers','complete',%s,%s,%s,%s,%s,%s,'{}')""",
        aid, owner, owner, Json(row["work_order"]), Json(row["content_json"]["questions"]), Json(row["content_json"]),
        Json(row["answer_key"]), Json(row["qa_report"]), Json(row["key_corrections"]))
    try:
        destinations = ("qti", "schoology", "moodle", "teams")
        for goal in destinations:
            monkeypatch.delenv(f"LULIA_{goal.upper()}_PILOT_TEACHERS", raising=False)
        launch = client.get(base).json()
        assert "form" in launch["export_review"]
        for goal in destinations:
            assert launch[f"{goal}_pilot"] is False
            assert goal not in launch["export_review"]
            assert client.get(base + "/" + goal).status_code == 404

        monkeypatch.setenv("LULIA_QTI_PILOT_TEACHERS", owner)
        for goal in ("schoology", "teams"):
            monkeypatch.delenv(f"LULIA_{goal.upper()}_PILOT_TEACHERS", raising=False)
            assert client.get(base + "/" + goal).status_code == 404
        for goal, ext in (("schoology", ".imscc"), ("teams", ".zip")):
            flag = f"LULIA_{goal.upper()}_PILOT_TEACHERS"
            monkeypatch.setenv(flag, f"{owner}, {other}")
            url = base + "/" + goal
            details = client.get(base).json()
            assert details[f"{goal}_pilot"]
            assert details["export_review"][goal] == {"questions": 2, "points": 2, "directions": True}
            assert ("teams" if goal == "schoology" else "schoology") not in details["export_review"]
            response = client.get(url)
            assert response.status_code == 200 and response.content.startswith(b"PK")
            assert "no-store" in response.headers["cache-control"]
            assert response.headers["content-disposition"].endswith(f'instructor{ext}"')
            assert outsider.get(url).status_code == 404
            sql("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json({"approved": False}), aid)
            assert client.get(url).status_code == 409
            sql("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json({"approved": True}), aid)
            sql("UPDATE assignments SET content_json=content_json || %s WHERE assignment_id=%s",
                Json({"passage": "Read this first."}), aid)
            assert client.get(url).status_code == 422
            sql("UPDATE assignments SET content_json=%s WHERE assignment_id=%s", Json(row["content_json"]), aid)
            monkeypatch.delenv(flag)
            assert client.get(url).status_code == 404
    finally:
        sql("DELETE FROM assignments WHERE assignment_id=%s", aid)
