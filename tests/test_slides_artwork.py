import asyncio
import base64
import io
from contextlib import nullcontext
from types import SimpleNamespace

from PIL import Image
from pptx import Presentation

from src.lms_agents.tools import google_integration_sync as sync, student_slides


def test_sunburst_cover_prompt_respects_style_without_changing_worksheet_artwork(monkeypatch):
    import openai
    from src.lms_agents.tools import roster_privacy, slide_artwork

    image = io.BytesIO()
    Image.effect_noise((1024, 1024), 100).convert("RGB").save(image, format="JPEG", quality=95)
    data = SimpleNamespace(b64_json=base64.b64encode(image.getvalue()).decode("ascii"))
    prompts = []

    def generate(**kwargs):
        assert kwargs["model"] == slide_artwork.MODEL
        prompts.append(kwargs["prompt"])
        return SimpleNamespace(data=[data])

    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: SimpleNamespace(images=SimpleNamespace(generate=generate)))
    monkeypatch.setattr(sync, "transaction", lambda: nullcontext(None))
    monkeypatch.setattr(roster_privacy, "load_roster", lambda *_: roster_privacy.Roster([]))
    assert slide_artwork.make_cover_art("teacher", "Soil erosion")
    assert slide_artwork.make_cover_art("teacher", "Soil erosion", image_style="photorealistic")
    assert slide_artwork.make_cover_art("teacher", "Soil erosion", printable=True, image_style="photorealistic")
    assert slide_artwork.make_cover_art("teacher", "A nineteenth-century canal town", printable=True, subject="History")
    standard, photo, worksheet, history_photo = prompts
    assert "photorealistic photograph" in history_photo and "grayscale" in history_photo
    assert "charcoal outlines" not in history_photo
    assert slide_artwork.image_style_for({"subject": "English Language Arts"}) == "photorealistic"
    assert slide_artwork.image_style_for({"subject": "Social Studies", "slide_image_style": "standard"}) == "photorealistic"
    assert slide_artwork.image_style_for({"subject": "General", "art_subject": "APUSH"}) == "photorealistic"
    assert slide_artwork.artwork_caption({"subject": "General", "art_subject": "English"}) == "Lulia generated literary illustration"
    from src.lms_agents.tools.assignment_pptx import deck_work_order
    plain = {"subject": "General", "art_subject": "History", "topic": "The Civil War"}
    assert slide_artwork.artwork_caption(deck_work_order({"work_order": plain})) == "Lulia generated historical reconstruction"
    assert slide_artwork.artwork_caption({"subject": "Civics"}) == "Lulia generated illustration of the setting"
    assert slide_artwork.image_style_for({"subject": "Biology"}) is None
    assert "editorial illustration" in standard and "photorealistic photograph" in photo
    assert "black-and-white copier" in worksheet and "photorealistic" not in worksheet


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


def test_student_tutorial_and_question_images_survive_google_slides_source_export():
    image = io.BytesIO()
    Image.new("RGB", (32, 32), "orange").save(image, format="JPEG")
    art = base64.b64encode(image.getvalue()).decode("ascii")
    row = {"title": "Erosion", "output_template_id": "worksheet", "work_order": {"subject": "Science"},
           "content_json": {"title": "Erosion", "questions": [{"question_number": 1, "question_text": "Explain erosion."}],
                            "instructional_image": {"question_number": 1, "description": "A riverbank after a flood"},
                            "question_artwork": art, "tutorial_artwork": art,
                            "student_slide_lesson": {"tutorial": ["Watch how flowing water moves soil."],
                                                     "image_description": "A muddy stream moving loose soil"}}}
    html, preview_count = student_slides.student_slides_html(row)
    raw, slide_count = student_slides.build_student_slides_bytes(row, pictures=False)
    deck = Presentation(io.BytesIO(raw))
    assert preview_count == slide_count == 4
    assert html.count("data:image/jpeg;base64,") == 3
    assert all(any(s.shape_type == 13 for s in deck.slides[i].shapes) for i in (0, 1, 2))


def test_a_form_attaches_context_artwork_to_the_matching_question_only():
    from src.lms_agents.tools.google_exports import form_plan

    image = io.BytesIO()
    Image.new("RGB", (32, 32), "orange").save(image, format="JPEG")
    art = base64.b64encode(image.getvalue()).decode("ascii")
    row = {"title": "History", "output_template_id": "quiz_test",
           "content_json": {"title": "History", "instructional_image": {
               "question_number": 2, "description": "An old railway station and platform"},
               "question_artwork": art, "questions": [
                   {"question_number": 1, "question_text": "Put these events in order.",
                    "visual": {"type": "timeline", "events": []}},
                   {"question_number": 2, "question_text": "How did railways change trade?"}]}}
    pictures = form_plan(row)["pictures"]
    assert [position for position, _ in pictures] == [1, 2]
    assert pictures[0][1]["type"] == "timeline" and pictures[1][1]["artwork"] == art


def test_google_form_updates_the_image_inside_the_graded_question(monkeypatch):
    from src.lms_agents.tools import google_exports

    row = {"title": "Erosion", "output_template_id": "quiz_test", "version": 1,
           "content_json": {"title": "Erosion", "questions": [{"question_number": 1,
               "question_text": "What moves the soil?", "answer": "Water", "visual": {"type": "pictures"}}]}}
    sent = []
    recorded = []

    async def request(method, url, *, json=None, params=None):
        from tests.form_recorder import Draft
        if method == "GET":
            return request.draft.get()
        if url == google_exports.FORMS:
            request.draft = Draft("form", json["info"])
        if url.endswith(":batchUpdate"):
            request.draft.apply(json["requests"])
        sent.append((url, json, params))
        return {"formId": "form"}

    async def api_for(*args):
        return SimpleNamespace(json=request)

    monkeypatch.setattr(google_exports, "api_for", api_for)
    monkeypatch.setattr(google_exports, "drive_subject", lambda *_: "account")
    monkeypatch.setattr(google_exports, "_record", lambda *args, **kwargs: recorded.append(kwargs))
    monkeypatch.setattr(google_exports, "_picture_urls", lambda *args: ["https://images.example/erosion.png"])
    result = asyncio.run(google_exports.make_form("teacher", "assignment", row))
    assert sent[0][2] == {"unpublished": "true"}
    create = sent[1][1]["requests"][-1]["createItem"]
    patch = sent[2][1]["requests"][0]["updateItem"]
    assert patch["location"] == create["location"] == {"index": 1}
    assert patch["updateMask"] == "questionItem.image"
    assert patch["item"]["questionItem"]["question"] == create["item"]["questionItem"]["question"]
    assert patch["item"]["questionItem"]["image"]["sourceUri"].endswith("erosion.png")
    assert result["pictures_missing"] == 0
    assert not any(url.endswith(":setPublishSettings") for url, *_ in sent)
    assert result["draft"] and not result["verification_pending"] and recorded[-1]["responder_url"] is None

    sent.clear()
    monkeypatch.setattr(google_exports, "_picture_urls", lambda *args: [None])
    result = asyncio.run(google_exports.make_form("teacher", "assignment", row))
    assert result["pictures_missing"] == 1 and result["drawings_pending"]
    assert result["responder_url"] is None and recorded[-1]["responder_url"] is None
    assert sent[0][2] == {"unpublished": "true"} and len(sent) == 2


def test_a_missing_teacher_file_picture_is_not_uploaded_as_a_placeholder(monkeypatch):
    from src.lms_agents.tools import file_quiz, google_exports, storage

    monkeypatch.setattr(storage, "presigned_get", lambda *args, **kwargs: "https://example.test/image.jpg")
    monkeypatch.setattr(file_quiz, "picture_uri", lambda key: None)
    writes = []
    monkeypatch.setattr(storage, "put_bytes", lambda *args, **kwargs: writes.append(args))

    assert google_exports._picture_urls("assignment", {}, [{"type": "file_picture", "key": "missing"}]) == [None]
    assert writes == []


def test_teaching_scene_uses_selected_style_and_is_embedded_in_export(monkeypatch):
    from src.lms_agents.tools import lesson_photos, slide_artwork
    from src.lms_agents.tools.assignment_pptx import build_editable_pptx_bytes
    from src.lms_agents.tools.slide_html_builder import deck_slides

    image = io.BytesIO()
    Image.new("RGB", (32, 32), "orange").save(image, format="JPEG")
    art = base64.b64encode(image.getvalue()).decode("ascii")
    stop = {"title": "A rail depot", "bullets": ["Goods moved quickly."],
            "image_description": "A nineteenth-century freight depot with crates"}
    content = {"title": "Railways", "deck": {"title": "Railways", "teach": [stop]}}
    work_order = {"teacher_id": "teacher", "subject": "Social Studies", "slide_image_style": "standard"}
    made = {"key": "photos/" + "a" * 32 + ".jpg", "w": 1100, "h": 733}
    styles = []

    # Each teach slide's picture is painted and checked by lesson_photos (Phase 174), in the style chosen on Create.
    def paint(shows, *, teacher_id, subject, grade=None, style="photo"):
        assert teacher_id == "teacher" and list(shows) == [stop["image_description"]]
        styles.append(style)
        return {stop["image_description"]: made}

    monkeypatch.setattr(lesson_photos, "paint", paint)
    monkeypatch.setattr(lesson_photos, "art", lambda value: art if value == made else "")
    content[slide_artwork.TEACHING_FIELD] = slide_artwork.make_teaching_art(work_order, content)
    # Reading and social studies pictures are photographs whatever the style chosen (`image_style_for`); another
    # subject keeps the teacher's standard illustration.
    assert styles == ["photo"]
    slide_artwork.make_teaching_art({**work_order, "subject": "Science"}, {"deck": {"teach": [stop]}})
    assert styles == ["photo", "illustration"]
    row = {"title": "Railways", "output_template_id": "slide_deck", "work_order": work_order, "content_json": content}
    slides = deck_slides(content, work_order)
    assert "data:image/jpeg;base64," in [s["body"] for s in slides if s["kind"] == "teach"][0]
    raw, _ = build_editable_pptx_bytes(row, pictures=False)
    assert any(s.shape_type == 13 for s in Presentation(io.BytesIO(raw)).slides[1].shapes)
    assert slide_artwork.teaching_art(content, {**stop, "title": "Freight by rail"}) == art
    assert not slide_artwork.teaching_art(content, {**stop, "image_description": "A different teaching scene"})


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
