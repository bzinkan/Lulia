"""A student must be able to answer a table-based quiz in each private export."""
from copy import deepcopy
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from docx import Document
import pytest

from src.lms_agents.tools import google_exports, moodle_xml, qti, schoology, teams_quiz
from src.lms_agents.tools.quiz_transfer import QuizUnavailable
from tests.test_assessment_handoffs import one_point


PILOTS = {"moodle": moodle_xml, "qti": qti, "schoology": schoology, "teams": teams_quiz}


@pytest.fixture
def table_quiz():
    row = one_point()
    record = [["Station", "Temperature in °C"], ["North & West", "−4"], ["East", 4]]
    row["work_order"].update(package_mode="unit", lesson_collection=dict(
        record=record, visual="Show the original table on the quiz.", teacher_notes="Private source"))
    content = row["content_json"]
    content.update(title="Weather", instructions="Choose one.", minutes=12,
                   reference_visual=dict(type="data_table", headers=record[0][:],
                                         rows=deepcopy(record[1:]), repeat_with_questions=[2]))
    content["questions"][1]["question_text"] = "What is the temperature at North & West?"
    return row


def _read(pilot, raw):
    if pilot == "moodle":
        entries = ET.fromstring(raw).findall("question")
        return [entry.findtext("questiontext/text") for entry in entries]
    with ZipFile(BytesIO(raw)) as archive:
        if pilot == "teams":
            lines = Document(BytesIO(archive.read(teams_quiz.IMPORT_FILE))).paragraphs
            assert len(lines) == 8
            return [lines[n].text for n in (1, 2, 5)]
        path = "assessment.xml" if pilot == "qti" else schoology.FILE
        quiz = ET.fromstring(archive.read(path)).find("{*}assessment")
        tag = "presentation_material/{*}flow_mat" if pilot == "qti" else "rubric"
        return [quiz.findtext(f"{{*}}{tag}/{{*}}material/{{*}}mattext"),
                *(q.findtext("{*}presentation/{*}material/{*}mattext") for q in quiz.find("{*}section"))]


@pytest.mark.parametrize("pilot", PILOTS)
def test_shared_rows_keep_units_and_repeat_only_at_requested_task(table_quiz, pilot):
    original = deepcopy(table_quiz)
    plan = google_exports.checked_form_plan(table_quiz)
    table = next(i["description"] for i in plan["items"] if i["title"] == "Reference table")
    assert len(table.splitlines()) == 2 and "Temperature in °C: −4" in table
    data = PILOTS[pilot].package(table_quiz)
    directions, first, second = _read(pilot, data)
    assert "Choose one." in directions and directions.count("12 minutes") == 1
    for line in table.splitlines():
        assert directions.count(line) == second.count(line) == 1
        assert line not in first
    assert first.endswith("Which is < 3?") and second.endswith("What is the temperature at North & West?")
    assert "Private" not in directions + first + second
    assert table_quiz == original


@pytest.mark.parametrize("problem", ["missing", "changed", "private", "malformed", "graphic", "repeat", "shared", "grid"])
def test_missing_or_lossy_reference_stops_preview_and_download(table_quiz, problem):
    content = table_quiz["content_json"]
    ref = content["reference_visual"]
    if problem == "missing":
        del content["reference_visual"]
    elif problem == "changed":
        ref["rows"][1][1] = 42
    elif problem == "private":
        ref["teacher_only"] = True
    elif problem == "malformed":
        ref["rows"][0].pop()
    elif problem == "graphic":
        table_quiz["work_order"].pop("package_mode")
        ref["type"] = "bar_chart"
    elif problem == "repeat":
        ref["repeat_with_questions"] = [3]
    elif problem == "shared":
        content["shared_visual"] = {"type": "bar_chart", "labels": ["North & West"]}
    else:
        content["questions"][0]["visual"] = {"type": "rectangle_grid"}
    review = google_exports.destination_review(table_quiz, **{name + "_pilot": True for name in PILOTS})
    if problem != "grid":
        assert "blocked" in review["form"]
    for name, module in PILOTS.items():
        with pytest.raises(QuizUnavailable) as exc:
            module.package(table_quiz)
        assert review[name] == {"blocked": str(exc.value)}
        assert "North & West" not in str(exc.value)


@pytest.mark.parametrize("options", [["B. 4", "A. 2"], ["(a) 4", "(a) 2"], ["B) 4", "2"], ["B: 4", "A: 2"]])
def test_out_of_order_answer_letters_block_preview_and_download(options):
    row = one_point()
    row["content_json"]["questions"][0]["options"] = options
    preview = google_exports.destination_review(row, **{name + "_pilot": True for name in PILOTS})
    for name, module in PILOTS.items():
        with pytest.raises(QuizUnavailable, match="answer letters") as exc:
            module.package(row)
        assert preview[name] == {"blocked": str(exc.value)}
    assert "blocked" in preview["form"]


@pytest.mark.parametrize(("options", "shown"), [
    (["A. 4", "(B) 2"], "(B) 2"),
    (["C. S. Lewis", "J. R. R. Tolkien"], "B. J. R. R. Tolkien"),
])
def test_valid_letters_and_initials_keep_correct_option(options, shown):
    row = one_point()
    row["content_json"]["questions"][0]["options"] = options
    form = google_exports.checked_form_plan(row)
    first = form["items"][next(index for index, (number, _) in form["asks"].items() if number == 1)]
    first = first["questionItem"]["question"]
    assert first["grading"]["correctAnswers"]["answers"] == [{"value": options[1]}]
    quiz = ET.fromstring(moodle_xml.package(row))
    assert quiz.findtext("question/answer[@fraction='100']/text") == options[1]
    with ZipFile(BytesIO(teams_quiz.package(row))) as bundle:
        checklist = bundle.read(teams_quiz.KEY_FILE).decode("utf-8-sig")
        assert f"Correct choice  {shown}" in checklist
        doc = Document(BytesIO(bundle.read(teams_quiz.IMPORT_FILE)))
        assert doc.paragraphs[4].text == shown


def test_private_supplement_never_becomes_a_public_reference(table_quiz):
    table_quiz["work_order"].pop("package_mode")
    content = table_quiz["content_json"]
    content["reference_visual"]["teacher_only"] = True
    content["questions"][1]["question_text"] = "Which is negative?"
    content.update(instructions="Allow 12 minutes.")
    for pilot, module in PILOTS.items():
        directions, _, second = _read(pilot, module.package(table_quiz))
        assert directions == "Allow 12 minutes."
        assert second.endswith("Which is negative?") and "−4" not in second


@pytest.mark.parametrize("marker", [0, -1, True, "2"])
def test_invalid_repeat_markers_cannot_disappear_from_imports(table_quiz, marker):
    table_quiz["content_json"]["reference_visual"]["repeat_with_questions"] = [marker]
    review = google_exports.destination_review(table_quiz, qti_pilot=True)
    assert "question numbers" in review["form"]["blocked"]
    assert review["form"] == review["qti"]


def test_destination_limits_apply_to_complete_text_without_truncating_cells(table_quiz):
    data = table_quiz["content_json"]
    data.update(instructions="a" * 490)
    with pytest.raises(QuizUnavailable, match="directions"):
        teams_quiz.package(table_quiz)
    assert "Temperature in °C: −4" in _read("qti", qti.package(table_quiz))[0]
