"""The key may supply guided-note answers, but a public or stale guide must keep its blanks."""
from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

import pymupdf
import pytest
from playwright.sync_api import sync_playwright

from src.lms_agents.crews.assignment_crew import printed_view
from src.lms_agents.tools import assignment_docx, printed_support
from src.lms_agents.tools.lesson_archive import File, _letter_pages, _pdf
from src.lms_agents.tools.lesson_downloads import Material


def _row():
    steps = ["The distance around a rectangle is its ____.", "We can measure it in ____."]
    scaffolds = dict(graphic_organizer=dict(title="Guided notes", steps=steps),
                     guided_key=dict(teacher_only=True, prompts=steps[:], answers=["perimeter", "centimeters"]))
    return dict(output_template_id="study_guide", work_order=dict(output_template_id="study_guide",
                                                                  subject="Math", grade_level="4"),
                design_theme="illustrated", answer_key=None,
                content_json=dict(title="Rectangle review", scaffolds=scaffolds,
                                  questions=[dict(question_number=1, question_type="short_answer",
                                                  question_text="How many corners?", answer="Four")]))


def test_private_key_is_a_copy_and_cannot_fill_the_next_student_view():
    row = _row()
    sc = row["content_json"]["scaffolds"]
    original = deepcopy(sc)
    teacher = printed_support.study_scaffolds(sc, True)
    assert "guided_key" not in teacher
    assert teacher["graphic_organizer"]["steps"] == [
        "The distance around a rectangle is its perimeter.", "We can measure it in centimeters."]
    teacher["graphic_organizer"]["steps"].clear()
    assert sc == original
    student = printed_support.study_scaffolds(sc, False)
    assert student["graphic_organizer"] == original["graphic_organizer"]
    assert "guided_key" not in student
    assert "centimeters" not in str(printed_view(row["content_json"], {}, "study_guide"))


@pytest.mark.parametrize("bad", [None, False, {}, [], 12, "", "   ", "x" * 81, "two\nlines", "____",
                                  "<em>units</em>", r"\frac{1}{2}", "h\u202eidden", "2\x00cm"])
def test_one_invalid_answer_suppresses_the_entire_key(bad):
    sc = _row()["content_json"]["scaffolds"]
    sc["guided_key"]["answers"][-1] = bad
    assert printed_support.guided_answers(sc) == []
    assert printed_support.study_scaffolds(sc, True)["graphic_organizer"] == sc["graphic_organizer"]


@pytest.mark.parametrize("defect", ["reordered", "edited", "missing", "extra", "teacher_box", "hidden_organizer",
                                     "same_but_malformed_step", "two_blanks", "no_blank", "long_blank", "bad_flag"])
def test_visibility_prompt_alignment_and_all_blank_positions_are_required(defect):
    sc = _row()["content_json"]["scaffolds"]
    key, org = sc["guided_key"], sc["graphic_organizer"]
    if defect == "reordered":
        org["steps"].reverse()
    elif defect == "edited":
        org["steps"][0] += " "
    elif defect == "missing":
        key["answers"].pop()
    elif defect == "extra":
        key["answers"].append("extra")
    elif defect == "teacher_box":
        sc["teacher_only"] = True
    elif defect == "hidden_organizer":
        org["teacher_only"] = True
    elif defect == "bad_flag":
        key["teacher_only"] = 1
    else:
        org["steps"][0] = key["prompts"][0] = {
            "same_but_malformed_step": {}, "two_blanks": "____ and ____",
            "no_blank": "No response", "long_blank": "Too long: _____"}[defect]
    assert printed_support.guided_answers(sc) == []
    assert "perimeter" not in str(printed_support.study_scaffolds(sc, True))
    assert "perimeter" not in str(printed_support.study_scaffolds(sc, False))


def test_even_an_unmarked_key_cannot_be_exposed_by_the_student_filter():
    sc = _row()["content_json"]["scaffolds"]
    sc["guided_key"].pop("teacher_only")
    assert not printed_support.guided_answers(sc)
    assert "centimeters" not in str(printed_support.scaffolds(sc, False))
    assert "centimeters" not in str(printed_support.study_scaffolds(sc, True))


def test_rendered_pdf_and_word_fill_the_key_only_and_reject_changed_steps():
    row = _row()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, java_script_enabled=False, service_workers="block")
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            for role in ("teacher", "student", "teacher"):
                show = role == "teacher" and not row.get("version")
                item = File("notes.pdf", Material("tue", "study_guide", row), role == "teacher")
                pdf = _pdf(page, _letter_pages(item), item)
                with pymupdf.open(stream=pdf, filetype="pdf") as doc:
                    text = "\n".join(s.get_text() for s in doc)
                with ZipFile(BytesIO(assignment_docx.build_docx_bytes(row, role, pictures=False))) as z:
                    xml = z.read("word/document.xml").decode()
                for rendered in (text, xml):
                    assert ("perimeter" in rendered) == show
                    assert ("centimeters" in rendered) == show
                    assert ("____" in rendered) != show
                if role == "student":
                    row["version"] = 2
                    row["content_json"]["scaffolds"]["graphic_organizer"]["steps"][0] = "New question: ____."
        finally:
            browser.close()
