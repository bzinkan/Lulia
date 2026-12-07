"""Sunburst artwork for slide covers and optional worksheet teaching illustrations."""
from __future__ import annotations

import base64
import io
import logging
import os
import re

MODEL = "gpt-image-2.6-sunburst"
FIELD = "slide_artwork"
WORKSHEET_FIELD = "worksheet_artwork"
QUESTION_FIELD = "question_artwork"
TUTORIAL_FIELD = "tutorial_artwork"
TEACHING_FIELD = "teaching_artwork"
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
    'When a real scene, object, setting, or historical reconstruction strengthens the instruction and an exact diagram '
    'is not needed, add an "image_description" to the most useful teach slide without a structured visual. Describe '
    'one specific scene with no text, labels, maps, exact measurements, or answers. Use structured diagrams, '
    'charts, timelines, and mathematical models whenever accuracy depends on the details.'
)


def teaching_art(content: dict, slide: dict) -> str:
    art = content.get(TEACHING_FIELD)
    if (isinstance(art, dict) and not slide.get("visual")
            and art.get("description") == image_description(slide.get("image_description"))):
        return encoded_art(art, "image")
    return ""


def make_teaching_art(work_order: dict, content: dict) -> dict:
    """Illustrate the first suitable teaching slide, using the chosen cover style."""
    for slide in content.get("deck", {}).get("teach") or []:
        if not isinstance(slide, dict) or slide.get("visual"):
            continue
        if description := image_description(slide.get("image_description")):
            image = make_cover_art(work_order["teacher_id"], description,
                                   image_style=image_style_for(work_order), instructional=True)
            return {"description": description, "image": image} if image else {}
    return {}


def text_model_content(content: dict) -> dict:
    from src.lms_agents.tools.student_slide_lesson import FIELD as LESSON_FIELD

    media = {FIELD, WORKSHEET_FIELD, QUESTION_FIELD, TUTORIAL_FIELD, TEACHING_FIELD, LESSON_FIELD}
    return {key: value for key, value in content.items() if key not in media}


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
    if not (topic and os.environ.get("OPENAI_API_KEY")):
        return ""
    try:
        from openai import OpenAI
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
        result = OpenAI(timeout=75, max_retries=0).images.generate(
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


def ensure_saved_cover(teacher_id: str, row: dict) -> dict:
    """Give an existing student deck an illustration without changing its questions."""
    from src.lms_agents.tools.google_integration_sync import transaction

    content = row.get("content_json") or {}
    if encoded_art(content) or not content.get("questions"):
        return row
    artwork = make_cover_art(teacher_id, content.get("title") or row.get("title"),
                             image_style=image_style_for(row.get("work_order") or {}))
    if not artwork:
        return row
    with transaction() as cur:
        cur.execute(
            """UPDATE assignments
               SET content_json=jsonb_set(content_json, '{slide_artwork}', to_jsonb(%s::text))
               WHERE assignment_id=%s AND teacher_id=%s AND version=%s
               AND NOT (content_json ? 'slide_artwork')
               RETURNING content_json""",
            (artwork, row["assignment_id"], teacher_id, row["version"]),
        )
        updated = cur.fetchone()
        if not updated:
            cur.execute("SELECT content_json FROM assignments WHERE assignment_id=%s AND teacher_id=%s AND version=%s",
                        (row["assignment_id"], teacher_id, row["version"]))
            updated = cur.fetchone()
    return {**row, "content_json": updated["content_json"]} if updated else row
