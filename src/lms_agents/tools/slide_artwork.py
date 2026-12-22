"""Sunburst artwork for slide covers and optional worksheet teaching illustrations."""
from __future__ import annotations

from src.lms_agents.tools.image_usage import get_image_client, image_call, image_enabled
from src.lms_agents.tools.llm_usage import usage_context

import base64
import io
import logging
import re
from functools import lru_cache
from typing import Optional

from src.lms_agents.tools.model_roles import IMAGE as MODEL
FIELD = "slide_artwork"
WORKSHEET_FIELD = "worksheet_artwork"
QUESTION_FIELD = "question_artwork"
# The scene description is an internal request to the painter, not reviewed
# student text. Keep the same neutral context label on the sheet and in Office.
QUESTION_ART_LABEL = "Illustration for this question"
TUTORIAL_FIELD = "tutorial_artwork"
TEACHING_FIELD = "teaching_artwork"
TUTORIAL_PICTURES = "tutorial_pictures"     # {description: {key, w, h}}: the slides tutorial's pictures (Phase 174)
log = logging.getLogger(__name__)
_JPEG_DATA = re.compile(r"[A-Za-z0-9+/]+={0,2}\Z")


PHOTO_STYLE = ("Use a photorealistic photograph with natural lighting, realistic materials and a clear focal point. "
               "For historical scenes reconstruct the stated period and place. For literature illustrate the setting "
               "as a staged scene. Avoid archival document imitations, lettering, maps, dates and signatures.")


def humanities_subject(subject):
    from src.lms_agents.tools.pedagogy_director import _normalize_subject
    return _normalize_subject(str(subject or "")) in ("ela", "social")


def art_subject(work_order):
    order = work_order or {}
    return order.get("art_subject") or order.get("subject")


def image_style_for(work_order):
    if humanities_subject(art_subject(work_order)):
        return "photorealistic"
    return (work_order or {}).get("slide_image_style")


def artwork_caption(work_order, description=""):
    from src.lms_agents.tools.pedagogy_director import _normalize_subject
    work_order = work_order or {}
    subject = _normalize_subject(str(art_subject(work_order) or ""))
    if subject == "social":
        context = " ".join(str(s or "") for s in (art_subject(work_order), work_order.get("topic"), description))
        if (work_order.get("humanities_activity") in ("historical_corroboration", "ap_us_history_dbq") or
                re.search(r"histor|century|ancient|medieval|colonial|reconstruction|revolution|civil war|suffrage|\b1\d{3}\b", context, re.I)):
            return "Lulia generated historical reconstruction"
        return "Lulia generated illustration of the setting"
    return "Lulia generated literary illustration" if subject == "ela" else ""


def encoded_art(content: dict | None, field: str = FIELD) -> str:
    value = (content or {}).get(field)
    return value if (isinstance(value, str) and value.startswith("/9j/") and len(value) <= 300_000
                     and _JPEG_DATA.fullmatch(value)) else ""


@lru_cache(maxsize=128)
def _library_cover(name: str) -> str:
    from PIL import Image
    from src.lms_agents.tools import sheet_art

    try:
        uri = sheet_art.data_uri(name)
        if not uri:
            return ""
        with Image.open(io.BytesIO(base64.b64decode(uri.partition(",")[2]))) as source:
            picture = source.convert("RGBA")
            picture.thumbnail((640, 640))
            side = max(picture.size)
            canvas = Image.new("RGB", (side, side), "#fbf2e5")
            origin = ((side - picture.width) // 2, (side - picture.height) // 2)
            canvas.paste(picture, origin, picture.getchannel("A"))
            output = io.BytesIO()
            canvas.save(output, "JPEG", quality=88, optimize=True)
    except OSError:
        return ""
    return base64.b64encode(output.getvalue()).decode("ascii")


@lru_cache(maxsize=48)
def _measurement_cover(columns: int, rows: int) -> str:
    """A graph notebook with a single, unlabelled model. Only geometry is cached."""
    from PIL import Image, ImageDraw

    # Render above projection size, then smooth the diagonal pencil and rings.
    sheet = Image.new("RGB", (1600, 1600), "#fcf1db")
    d = ImageDraw.Draw(sheet)
    ink, gold, ivory = "#173f37", "#f7be4e", "#fffcf3"
    d.rounded_rectangle((94, 183, 1506, 1496), 87, fill="#e8d5b5")
    d.rounded_rectangle((94, 149, 1506, 1460), 85, fill="#266655", outline=ink, width=8)
    d.rounded_rectangle((132, 162, 1468, 1400), 60, fill="#ecdeb9", outline=ink, width=6)
    d.rounded_rectangle((132, 126, 1468, 1364), 60, fill=ivory, outline=ink, width=6)
    for x in range(240, 1380, 160):
        d.ellipse((x-31, 175, x+31, 237), fill=ink)
        d.rounded_rectangle((x-17, 56, x+17, 213), 17, fill=gold, outline=ink, width=6)
    for x in range(202, 1410, 48):
        for y in range(276, 1310, 48):
            d.circle((x, y), 3, fill="#bad1bd")
    step = min(1110 // columns, 782 // rows, 352)
    left, top = 800 - columns*step//2, 685 - rows*step//2
    right, bottom = left + columns*step, top + rows*step
    d.rectangle((left, top, right, bottom), fill="#d5ebd9")
    for col in range(1, columns):
        x = left + col*step
        d.line((x, top, x, bottom), fill="#448477", width=6)
    for row in range(1, rows):
        y = top + row*step
        d.line((left, y, right, y), fill="#448477", width=6)
    d.rectangle((left, top, right, bottom), outline=ink, width=13)
    d.circle((left, top), 22, fill="#ed704d", outline=ink, width=5)
    # Keep the pencil wholly outside the counted squares.
    d.rounded_rectangle((471, 1166, 1342, 1270), 24, fill="#ee8a76", outline=ink, width=6)
    d.rectangle((474, 1166, 1178, 1270), fill=gold, outline=ink, width=6)
    d.rectangle((478, 1218, 1170, 1262), fill="#eb9437")
    d.line((483, 1183, 1168, 1183), fill="#ffe496", width=10)
    d.rectangle((1170, 1166, 1232, 1270), fill="#b2d6c7", outline=ink, width=6)
    d.polygon([(473, 1166), (473, 1270), (304, 1218)], fill="#f6d2a8", outline=ink, width=6)
    d.polygon([(304, 1218), (361, 1201), (361, 1235)], fill=ink)
    output = io.BytesIO()
    sheet.resize((800, 800), Image.Resampling.LANCZOS).save(output, "JPEG", quality=92, optimize=True)
    return base64.b64encode(output.getvalue()).decode("ascii")


def cover_for(content: dict | None, work_order: dict | None, title: str) -> tuple[str, str]:
    """Return the saved cover or a matching house illustration, with its caption if applicable."""
    from src.lms_agents.tools import sheet_art

    if art := encoded_art(content):
        return art, artwork_caption(work_order, title)
    order = work_order or {}
    if (order.get("package_mode") == "unit" and order.get("output_template_id") == "slide_deck"
            and art_subject(order) == order.get("subject") and not order.get("slide_image_style")):
        from src.lms_agents.tools import rectangle_plate
        from src.lms_agents.tools.assessment_plan import subject_family
        if (subject_family(order.get("subject"), order.get("course_name")) == "math"
                and (dimensions := rectangle_plate.dimensions(order.get("lesson_collection")))):
            _, columns, rows = dimensions[1][0]
            return _measurement_cover(columns, rows), ""
    name = sheet_art.pick(title, order.get("topic"), art_subject(order))
    return (_library_cover(name) if name else ""), ""


def image_description(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) and 16 <= len(value.strip()) <= 320 else ""


def worksheet_image_request(content: dict, *, digital: bool = False) -> dict | None:
    """Accept a specific image for a question with room for an illustration."""
    from src.lms_agents.tools.fraction_worksheet import uses_fraction_layout

    brief = content.get("instructional_image")
    if not isinstance(brief, dict) or (not digital and uses_fraction_layout(content)):
        return None
    number, description = brief.get("question_number"), brief.get("description")
    if type(number) is not int or not (description := image_description(description)):
        return None
    question = next((q for q in content.get("questions") or [] if isinstance(q, dict)
                     and str(q.get("question_number")) == str(number)), {})
    if not (question.get("question_text") or question.get("text")) or question.get("visual"):
        return None
    return {"question_number": number, "description": description.strip()}


def question_art(content: dict, number) -> str:
    brief = worksheet_image_request(content, digital=True)
    if brief and str(brief["question_number"]) == str(number):
        return encoded_art(content, QUESTION_FIELD) or encoded_art(content, WORKSHEET_FIELD)
    return ""


TEACHING_IMAGE_RULE = (
    'Give every teach slide without a structured visual an "image_description": what to paint for the class to look '
    'at while that slide is taught. It shows the slide\'s own subject at the scale the slide is about: a cell or a '
    'tissue as it looks under a classroom microscope, a place or a time as it looked, a process while it happens. Each '
    'one shows something the slides before did not: a closer view, another angle, another kind. Describe one specific '
    'picture with no text, labels, maps, exact measurements, or answers, and never call it a real photograph. Use '
    'structured diagrams, charts, timelines, and mathematical models whenever accuracy depends on the details.'
)


def teaching_art(content: dict, slide: dict) -> str:
    """The picture painted for a teach slide, as base64 JPEG, or "". A deck before Phase 174 kept one picture inline."""
    from src.lms_agents.tools import lesson_photos

    art = content.get(TEACHING_FIELD)
    description = image_description(slide.get("image_description"))
    if not isinstance(art, dict) or slide.get("visual") or not description:
        return ""
    if isinstance(art.get("pictures"), dict) and (made := art["pictures"].get(description)):
        return lesson_photos.art(made)
    return encoded_art(art, "image") if art.get("description") == description else ""


def _teaching_made(content: dict, slide: dict) -> Optional[dict]:
    from src.lms_agents.tools import lesson_photos

    art = content.get(TEACHING_FIELD)
    description = image_description(slide.get("image_description"))
    if not isinstance(art, dict) or slide.get("visual") or not description or not isinstance(art.get("pictures"), dict):
        return None
    return lesson_photos.made_of(art["pictures"].get(description))


def painted_caption(work_order: dict | None, description: str = "") -> str:
    """What prints under a picture Lulia painted: Lulia's own label on a reading or social studies picture
    (``artwork_caption``), else "Illustration", so a painting is never passed off as a photograph (Phase 174)."""
    return artwork_caption(work_order, description) or "Illustration"


def teaching_caption(content: dict, slide: dict, work_order: dict | None = None) -> str:
    """What prints under a teach slide's picture: a library photo's credit (Phase 177), else ``painted_caption``."""
    from src.lms_agents.tools import lesson_photos

    made = _teaching_made(content, slide)
    if lesson_photos.is_photo(made):
        return lesson_photos.caption(made)
    return painted_caption(work_order, image_description(slide.get("image_description")))


def teaching_notes(content: dict, slide: dict) -> str:
    """A teach slide's notes, with a library photo's full credit after them (title, author, licence and source)."""
    from src.lms_agents.tools import specimen_photos

    notes = str(slide.get("notes") or "")
    made = _teaching_made(content, slide) or {}
    credit = specimen_photos.full_credit(made.get("photo")) if made.get("photo") else ""
    return f"{notes}\n\nPhoto credit: {credit}".strip() if credit else notes


def teaching_descriptions(content: dict) -> list[str]:
    return list(dict.fromkeys(
        d for slide in (content.get("deck") or {}).get("teach") or []
        if isinstance(slide, dict) and not slide.get("visual") and (d := image_description(slide.get("image_description")))))


def make_teaching_art(work_order: dict, content: dict, *, before: dict | None = None) -> dict:
    """A picture for every teach slide that asks for one, painted at the same time and checked (``lesson_photos``),
    in the style the teacher chose. A picture ``before`` already has is kept."""
    from src.lms_agents.tools import lesson_photos

    wanted = teaching_descriptions(content)
    before = before if isinstance(before, dict) else {}
    # A deck made before Phase 174 kept one picture inline; it stays while its slide still asks for it.
    old = ({"description": before["description"], "image": before["image"]}
           if before.get("description") in wanted and encoded_art(before, "image") else {})
    kept = {}
    if isinstance(before.get("pictures"), dict):
        kept = {d: m for d, m in before["pictures"].items() if d in wanted and lesson_photos.made_of(m)}
    missing = [d for d in wanted if d not in kept and d != old.get("description")]
    if missing:
        # Reading and social studies pictures are photographs, whatever the deck's style (``image_style_for``).
        style = "photo" if humanities_subject(art_subject(work_order)) else lesson_photos.style_of(work_order)
        kept.update(lesson_photos.paint(missing, teacher_id=str(work_order.get("teacher_id") or "") or None,
                                        subject=art_subject(work_order), grade=work_order.get("grade_level"),
                                        style=style))
    pictures = {d: kept[d] for d in wanted if d in kept}
    return {**old, **({"pictures": pictures} if pictures else {})}


def text_model_content(content: dict) -> dict:
    from src.lms_agents.tools import science_drawings
    from src.lms_agents.tools.student_slide_lesson import FIELD as LESSON_FIELD

    from src.lms_agents.tools.week_figures import FIELD as FIGURES      # the week's figures: keys a model never sees

    media = {FIELD, WORKSHEET_FIELD, QUESTION_FIELD, TUTORIAL_FIELD, TUTORIAL_PICTURES, TEACHING_FIELD, LESSON_FIELD, FIGURES}
    return science_drawings.for_model({key: value for key, value in content.items() if key not in media})


def carry_worksheet_artwork(original: dict, revised: dict) -> None:
    """Keep the illustration only while its original question still uses it."""
    revised.pop(WORKSHEET_FIELD, None)
    revised.pop(QUESTION_FIELD, None)
    revised.pop("instructional_image", None)
    artwork = {field: art for field in (WORKSHEET_FIELD, QUESTION_FIELD) if (art := encoded_art(original, field))}
    brief = worksheet_image_request(original, digital=True)
    if not artwork or not brief or not worksheet_image_request({**revised, "instructional_image": brief}, digital=True):
        return
    number = str(brief["question_number"])
    previous = next(q for q in original["questions"] if isinstance(q, dict) and str(q.get("question_number")) == number)
    updated = next(q for q in revised["questions"] if isinstance(q, dict) and str(q.get("question_number")) == number)
    if previous.get("question_text") == updated.get("question_text"):
        revised["instructional_image"] = brief
        revised.update(artwork)


def make_cover_art(teacher_id: str, topic: str, *, printable: bool = False, image_style: str | None = None,
                   instructional: bool = False, subject: str | None = None) -> str:
    if not (topic and image_enabled()):
        return ""
    try:

        from PIL import Image
        from src.lms_agents.tools.google_integration_sync import transaction
        from src.lms_agents.tools.roster_privacy import load_roster
        from src.lms_agents.tools.week_focus import scrub_students

        with transaction() as cur:
            topic = scrub_students(load_roster(cur, teacher_id).hide(topic))[:350]
        style = (
            "Use bold charcoal outlines on pure white, with no fills or shading, for a black-and-white copier."
            if printable else "Use warm paper texture and muted teal, coral and gold."
        )
        job = ("Create a clear teaching illustration of the described scene to place beside a worksheet question."
               if printable else "Create one polished editorial illustration for the cover of a school lesson.")
        if humanities_subject(subject):
            image_style = "photorealistic"
        if (not printable or humanities_subject(subject)) and image_style == "photorealistic":
            job = "Create one photorealistic photograph for the cover of a school lesson."
            style = PHOTO_STYLE
            if printable:
                job = "Create one photorealistic photograph for a classroom worksheet."
                style += " Compose for a grayscale photocopy with separated tones and a light background."
        if instructional:
            medium = "photorealistic photograph" if image_style == "photorealistic" else "clear educational illustration"
            job = f"Create one {medium} that students can observe while learning. Focus on the requested subject."
            style += " For a historical setting recreate the stated place and period. Avoid modern objects unless requested."
        with usage_context(teacher_id=teacher_id, agent="slide_artwork"):
            result = image_call(get_image_client(timeout=75).images.generate, "image_generate",
                model=MODEL, n=1, size="1024x1024", quality="high", prompt=(
                    job + " Depict recognizable objects with clear shapes. " + style +
                    " Use a square, composed scene "
                    "with a quiet background. No letters, text, numerals, equations, labels, student likenesses, "
                    "answers or watermarks. The subject of the image is: " + topic
                ),
            )
        with Image.open(io.BytesIO(base64.b64decode(result.data[0].b64_json))) as image:
            image = image.convert("RGB")
            image.thumbnail((840, 840))
            for quality in (84, 74, 62, 50):
                output = io.BytesIO()
                image.save(output, format="JPEG", quality=quality, optimize=True)
                if len(output.getvalue()) <= 225_000:
                    return base64.b64encode(output.getvalue()).decode("ascii")
            image.thumbnail((480, 480))
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=65, optimize=True)
            return encoded_art({FIELD: base64.b64encode(output.getvalue()).decode("ascii")})
    except Exception as exc:
        log.warning("Sunburst could not generate artwork (%s)", type(exc).__name__)
        return ""
