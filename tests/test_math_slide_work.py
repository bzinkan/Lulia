import io
import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


from src.lms_agents.tools import assignment_pptx, slide_html_builder, student_slides


def row_for(template="worksheet", subject="Mathematics"):
    return {
        "title": "Mixed practice",
        "output_template_id": template,
        "status": "complete",
        "version": 1,
        "work_order": {"grade_level": "4", "subject": subject},
        "content_json": {
            "title": "Mixed practice",
            "deck": {"objective": "I can show my reasoning."},
            "questions": [
                {"question_number": 1, "question_text": "Find 1/4 + 3/8.", "answer": "SECRET FRACTION KEY"},
                {"question_number": 2, "text": "Find the area of the rectangle.", "answer": "SECRET AREA KEY"},
            ],
        },
    }


def editable_text(slide):
    return [shape.text for shape in slide.shapes if shape.has_text_frame]


@pytest.mark.parametrize("template", ["worksheet", "slide_deck"])
def test_math_google_slides_have_editable_steps_and_a_separate_final_answer(template):
    row = row_for(template)
    build = student_slides.build_student_slides_bytes if template == "worksheet" else assignment_pptx.build_editable_pptx_bytes
    data, _ = build(row, pictures=False)
    deck = Presentation(io.BytesIO(data))
    slides = [slide for slide in deck.slides if "Show your work" in editable_text(slide)]
    assert len(slides) == 2
    assert any("common denominator" in text for text in editable_text(slides[0]))
    assert any("measurements" in text for text in editable_text(slides[1]))
    for slide in slides:
        fields = [shape for shape in slide.shapes if shape.name.startswith("math-")]
        assert all(shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and shape.has_text_frame and not shape.text for shape in fields)
        assert {name.name for name in fields} >= {"math-step1", "math-step3"}
        work = next(shape for shape in fields if shape.name == "math-step3")
        answer = [shape for shape in fields if shape.name.startswith("math-answer")]
        assert answer and all(shape.top >= work.top + work.height for shape in answer)
        assert "Final answer" in editable_text(slide)
        assert all("SECRET" not in text for text in editable_text(slide))


def both_fraction_fields_are_blank(html):
    import re

    return all(re.search(rf'data-field="math-answer-{part}"[^>]*></div>', html)
               for part in ("numerator", "denominator"))


def test_student_previews_show_the_steps_and_refresh_old_cached_math_files():
    row = row_for()
    html, _ = student_slides.student_slides_html(row)
    assert html.count(">Show your work</div>") == html.count(">Final answer</div>") == 2
    assert "common denominator" in html and "measurements" in html and "SECRET" not in html
    assert student_slides.drive_variant(row) == "chromebook-s6"
    assert student_slides.slides_key("assignment", row) == "assignments/assignment/v1/student-slides.s6.house-cover.pptx"
    assert both_fraction_fields_are_blank(html) and "Type your final answer." not in html

    slides = slide_html_builder.deck_slides(row["content_json"], row["work_order"])
    questions = [slide["body"] for slide in slides if slide["kind"] == "practice"]
    assert "common denominator" in questions[0] and "measurements" in questions[1]
    assert both_fraction_fields_are_blank(questions[0])
    assert all("Show your work" in html and "Final answer" in html and "SECRET" not in html for html in questions)


def test_non_math_and_teacher_key_keep_their_response_layout():
    row = row_for(subject="English Language Arts")
    html, _ = student_slides.student_slides_html(row)
    assert "Show your work" not in html and "Type your answer here." in html
    assert student_slides.drive_variant(row) == "chromebook-s2"

    teacher, _ = assignment_pptx.build_editable_pptx_bytes(row_for("slide_deck"), "teacher", pictures=False)
    text = [text for slide in Presentation(io.BytesIO(teacher)).slides for text in editable_text(slide)]
    assert any("SECRET FRACTION KEY" in v for v in text) and "Show your work" not in text



@pytest.mark.parametrize("template,expected_variant", [("worksheet", "classroom-s6"), ("slide_deck", "classroom-deck-2")])
def test_classroom_draft_uploads_native_slides_with_editable_math_steps(monkeypatch, template, expected_variant):
    import asyncio
    from types import SimpleNamespace

    from src.lms_agents.tools import google_exports, google_integration_sync as sync

    row = row_for(template)
    classroom = {"google_subject": "account", "revision": "classroom-revision"}
    drive = {"google_subject": "account", "revision": "drive-revision"}
    requests = []

    async def api_for(teacher, provider, **kwargs):
        async def json(method, url, **request):
            requests.append((provider, request))
            return {"id": "native-slides" if provider == "drive" else "draft"}

        return SimpleNamespace(json=json)

    def existing(teacher, kind, **kwargs):
        assert (teacher, kind, kwargs["variant"]) == ("teacher", "slides", expected_variant)
        return None

    def bytes_for(build, material_id, material, *args):
        assert material is row and material_id == "material"
        return build(material, pictures=False)[0]

    monkeypatch.setattr(sync, "api_for", api_for)
    monkeypatch.setattr(sync, "_draft_context", lambda *args: (classroom, drive, row))
    monkeypatch.setattr(sync, "_reserve_draft", lambda *args, **kwargs: None)
    monkeypatch.setattr(sync, "_record_draft_material", lambda *args: None)
    monkeypatch.setattr(sync, "_complete_draft", lambda *args: None)
    monkeypatch.setattr(google_exports, "existing", existing)
    monkeypatch.setattr(google_exports, "_record", lambda *args, **kwargs: None)
    monkeypatch.setattr("src.lms_agents.tools.slide_artwork.make_cover_art",
                        lambda *a, **k: pytest.fail("Classroom draft requested new cover art"))
    monkeypatch.setattr(student_slides, "student_slides_bytes",
                        lambda *args: bytes_for(student_slides.build_student_slides_bytes, *args))
    monkeypatch.setattr(assignment_pptx, "pptx_bytes",
                        lambda *args: bytes_for(assignment_pptx.build_editable_pptx_bytes, *args))

    result = asyncio.run(sync.create_draft("teacher", "material", "course", row["title"], "slides", 1))
    assert result["status"] == "created"
    assert [provider for provider, _ in requests] == ["drive", "classroom"]
    drive_request, classroom_request = [request for _, request in requests]
    body = drive_request["content"]
    assert b'application/vnd.google-apps.presentation' in body
    pptx, _, _ = body[body.index(b"PK\x03\x04"):].rpartition(b"\r\n--")
    slides = Presentation(io.BytesIO(pptx)).slides
    practice = [slide for slide in slides if "Show your work" in editable_text(slide)]
    assert len(practice) == 2
    assert any(shape.name == "math-answer-numerator" and shape.has_text_frame for shape in practice[0].shapes)
    assert all(not shape.text for slide in practice for shape in slide.shapes if shape.name.startswith("math-"))
    assert all("SECRET" not in text for slide in slides for text in editable_text(slide))
    assert classroom_request["json"]["materials"] == [{
        "driveFile": {"driveFile": {"id": "native-slides"}, "shareMode": "STUDENT_COPY"},
    }]




def test_math_steps_match_early_grades_and_avoid_guessing_a_mixed_operation():
    from src.lms_agents.tools.slide_practice import math_steps

    first_grade = row_for()
    first_grade["work_order"]["grade_level"] = "1"
    first_grade["content_json"]["questions"] = [
        {"question_number": 1, "question_text": "Which group has more cubes?"}
    ]
    preview, _ = student_slides.student_slides_html(first_grade)
    assert "Mark which is more, less, or the same." in preview
    assert "Draw or write both amounts." in preview

    compare = math_steps("Which is greater, 1/2 + 1/3 or 3/4?", grade="5")
    assert "compare" in compare[0] and all("numerators" not in step for step in compare)
    mixed = math_steps("Subtract 1/3 from 2/3, then add 1/2.", grade="5")
    assert all("numerators" not in step for step in mixed)
    assert math_steps("Find 1/4 + 3/8.", grade="5")[0] == "Find a common denominator."
    assert math_steps("Find 5/8 – 3/8.", grade="5")[0] == "Write the shared denominator."




def test_long_multiline_question_leaves_the_last_choice_visible():
    row = row_for("slide_deck")
    question = "Which expression equals 12?\n\nA. 2 + 6\nB. 3 × 4\nC. 6 − 2\nD. 9 + 4"
    row["content_json"]["questions"][0]["question_text"] = question
    data, _ = assignment_pptx.build_editable_pptx_bytes(row, pictures=False)
    first_question = Presentation(io.BytesIO(data)).slides[2]
    # python-pptx reads a native PowerPoint line break as a vertical tab.
    prompt = next(shape for shape in first_question.shapes
                  if shape.has_text_frame and shape.text.replace("\v", "\n") == question)
    assert prompt.text_frame.paragraphs[0].runs[0].font.size.pt <= 19




def test_existing_math_deck_preview_uses_current_layout_without_changing_saved_html():
    row = row_for("slide_deck")
    original = '<div class="math-work">Type your answer.</div>'
    refreshed = slide_html_builder.current_student_deck_preview(row, original)
    assert refreshed.count("Show your work") == 2
    assert "Final answer" in refreshed and "SECRET" not in refreshed
    assert "meta" not in row["content_json"]["deck"]
    assert slide_html_builder.current_student_deck_preview(row, refreshed) == refreshed
    other_subject = row_for("slide_deck", "Science")
    assert slide_html_builder.current_student_deck_preview(other_subject, original) == original


@pytest.mark.parametrize("template", ["worksheet", "slide_deck"])
def test_fraction_work_fields_start_blank_and_are_native_shapes(template):
    row = row_for(template)
    row["content_json"]["questions"][0]["question_text"] = "Find 2/3 + 3/8. Write your answer as a mixed number."
    build = student_slides.build_student_slides_bytes if template == "worksheet" else assignment_pptx.build_editable_pptx_bytes
    original = Presentation(io.BytesIO(build(row, pictures=False)[0]))
    slides = [slide for slide in original.slides if "Show your work" in editable_text(slide)]
    fractions, geometry = [
        {shape.name: shape for shape in slide.shapes if shape.has_text_frame and shape.name.startswith("math-")}
        for slide in slides
    ]
    assert fractions["math-answer-numerator"].top < fractions["math-answer-denominator"].top
    assert fractions["math-answer-whole"].left < fractions["math-answer-numerator"].left
    assert len([name for name in fractions if name.startswith("math-step2-")]) == 4
    assert "math-answer" in geometry
    assert all(shape.text == "" for fields in (fractions, geometry) for shape in fields.values())
    assert all("SECRET" not in text for slide in original.slides for text in editable_text(slide))
