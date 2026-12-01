import base64
import asyncio
import io
from types import SimpleNamespace

from PIL import Image
from pptx import Presentation

from src.lms_agents.tools import google_integration_sync as sync, student_slides


def test_classroom_uses_a_student_copy_of_the_presentation():
    draft = sync.coursework_payload("Comparing fractions", file_id="slides-file", make_student_copy=True)
    assert draft["state"] == "DRAFT"
    assert draft["materials"] == [
        {"driveFile": {"driveFile": {"id": "slides-file"}, "shareMode": "STUDENT_COPY"}}
    ]
    assert sync.coursework_payload("Student PDF", file_id="pdf")["materials"][0]["driveFile"]["shareMode"] == "VIEW"


def test_student_slide_preview_and_editable_export_use_the_same_artwork():
    image = io.BytesIO()
    Image.new("RGB", (48, 48), "orange").save(image, format="JPEG")
    row = {
        "title": "Compare fractions",
        "output_template_id": "worksheet",
        "version": 1,
        "content_json": {
            "title": "Compare fractions",
            "slide_artwork": base64.b64encode(image.getvalue()).decode("ascii"),
            "questions": [{"question_number": 1, "question_text": "Which fraction is bigger?", "answer": "3/4"}],
        },
    }
    html, count = student_slides.student_slides_html(row)
    assert "data:image/jpeg;base64," in html
    assert "3/4" not in html
    data, deck_count = student_slides.build_student_slides_bytes(row, pictures=False)
    presentation = Presentation(io.BytesIO(data))
    assert len(presentation.slides) == count == deck_count
    assert any(shape.shape_type == 13 for shape in presentation.slides[0].shapes)
    assert any(shape.has_text_frame and shape.name == "math-answer" and not shape.text for shape in presentation.slides[1].shapes)
    variant = student_slides.drive_variant(row)
    assert len(variant) <= 16
    assert variant != student_slides.drive_variant({**row, "content_json": {}})


def test_only_selected_next_week_worksheets_receive_artwork():
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders

    days = [{"day": day, "work_orders": [{"output_template_id": template} for template in ("worksheet", "exit_ticket")]}
            for day in ("mon", "tue")]
    rows = _build_plan_work_orders("plan", {"daily_plans": days, "illustrated_worksheet_days": ["mon"]},
                                   "class", "teacher", "Math", "4")
    selected = [row for row in rows if row["work_order"].get("illustrate_worksheet")]
    assert [(row["day"], row["template"], row["fresh"]) for row in selected] == [("mon", "worksheet", True)]


def test_worksheet_artwork_keeps_question_text_printable():
    from src.lms_agents.tools.template_renderer import render_template

    image = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(image, format="JPEG")
    content = {
        "title": "Study erosion", "instructions": "Show your work.",
        "questions": [{"question_number": 1, "question_text": "What can running water do to loose soil?", "answer": "Carry it away."}],
        "instructional_image": {"question_number": 1, "description": "A shallow stream cutting a channel in soil"},
    }
    art = base64.b64encode(image.getvalue()).decode("ascii")
    shown = render_template("worksheet", {**content, "worksheet_artwork": art})
    assert 'class="worksheet-artwork"' in shown and "What can running water do" in shown and "Carry it away." not in shown
    assert 'class="worksheet-artwork"' not in render_template("worksheet", content)


def test_create_draft_sends_the_slides_file_as_an_editable_copy(monkeypatch):
    classroom = {"google_subject": "account", "revision": "classroom-revision"}
    drive = {"google_subject": "account", "revision": "drive-revision"}
    assignment = {"title": "Fractions", "version": 2}
    requests = []
    receipts = []

    async def api_for(teacher, provider, **kwargs):
        assert provider == "classroom" and kwargs["expected_revision"] == "classroom-revision"

        async def json(method, url, *, json):
            requests.append((method, url, json))
            return {"id": "draft", "alternateLink": "https://classroom.google.com/c/course/a/draft/details"}

        return SimpleNamespace(json=json)

    async def file_id(teacher, material_id, row, pinned_drive):
        assert (teacher, material_id, row, pinned_drive) == ("teacher", "material", assignment, drive)
        return "native-slides-id"

    monkeypatch.setattr(sync, "_draft_context", lambda *args: (classroom, drive, assignment))
    monkeypatch.setattr(sync, "_classroom_slides", file_id)
    monkeypatch.setattr(sync, "api_for", api_for)
    monkeypatch.setattr(sync, "_reserve_draft", lambda *args, **kwargs: None)
    monkeypatch.setattr(sync, "_record_draft_material", lambda key, attempt, marker: receipts.append(marker))
    monkeypatch.setattr(sync, "_complete_draft", lambda *args: None)
    result = asyncio.run(sync.create_draft("teacher", "material", "course", "Fractions", "slides", 2))
    assert result["status"] == "created"
    payload = requests[0][2]
    assert payload["materials"] == receipts
    assert payload["materials"][0]["driveFile"] == {
        "driveFile": {"id": "native-slides-id"}, "shareMode": "STUDENT_COPY",
    }
