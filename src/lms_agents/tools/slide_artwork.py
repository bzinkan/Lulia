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
log = logging.getLogger(__name__)
_JPEG_DATA = re.compile(r"[A-Za-z0-9+/]+={0,2}\Z")


def encoded_art(content: dict | None, field: str = FIELD) -> str:
    value = (content or {}).get(field)
    return value if (isinstance(value, str) and value.startswith("/9j/") and len(value) <= 300_000
                     and _JPEG_DATA.fullmatch(value)) else ""


def worksheet_image_request(content: dict) -> dict | None:
    """Accept a specific image for a question with room for an illustration."""
    from src.lms_agents.tools.fraction_worksheet import uses_fraction_layout

    brief = content.get("instructional_image")
    if not isinstance(brief, dict) or uses_fraction_layout(content):
        return None
    number, description = brief.get("question_number"), brief.get("description")
    if type(number) is not int or not isinstance(description, str) or not 16 <= len(description.strip()) <= 320:
        return None
    question = next((q for q in content.get("questions") or [] if isinstance(q, dict)
                     and str(q.get("question_number")) == str(number)), {})
    if not question.get("question_text") or question.get("visual"):
        return None
    return {"question_number": number, "description": description.strip()}


def text_model_content(content: dict) -> dict:
    return {key: value for key, value in content.items() if key not in {FIELD, WORKSHEET_FIELD}}


def carry_worksheet_artwork(original: dict, revised: dict) -> None:
    """Keep the illustration only while its original question still uses it."""
    revised.pop(WORKSHEET_FIELD, None)
    revised.pop("instructional_image", None)
    art = encoded_art(original, WORKSHEET_FIELD)
    brief = worksheet_image_request(original)
    if not art or not brief or not worksheet_image_request({**revised, "instructional_image": brief}):
        return
    number = str(brief["question_number"])
    previous = next(q for q in original["questions"] if isinstance(q, dict) and str(q.get("question_number")) == number)
    updated = next(q for q in revised["questions"] if isinstance(q, dict) and str(q.get("question_number")) == number)
    if previous.get("question_text") == updated.get("question_text"):
        revised["instructional_image"] = brief
        revised[WORKSHEET_FIELD] = art


def make_cover_art(teacher_id: str, topic: str, *, printable: bool = False) -> str:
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
        result = OpenAI(timeout=75, max_retries=0).images.generate(
            model=MODEL, n=1, size="1024x1024", quality="high", prompt=(
                job + " Depict recognizable objects with clear shapes. " + style +
                " Use a square, composed scene "
                "with a quiet background. No letters, text, numerals, equations, labels, student likenesses, "
                "answers or watermarks. The subject of the illustration is: " + topic
            ),
        )
        with Image.open(io.BytesIO(base64.b64decode(result.data[0].b64_json))) as image:
            image = image.convert("RGB")
            image.thumbnail((840, 840))
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=84, optimize=True)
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
    artwork = make_cover_art(teacher_id, content.get("title") or row.get("title"))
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
