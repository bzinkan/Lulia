"""
OCR Processor — reads what a student wrote on scanned pages.

The reader copies each answer as written and never judges it; scoring happens in
``answer_rules`` and ``answer_matcher``. Model and image detail are settings:
``ANTHROPIC_OCR_MODEL`` (else the Sonnet setting) and ``OCR_IMAGE_DETAIL``.
"""
from src.lms_agents.tools.claude_client import get_client, llm_api_key, llm_provider, response_text, split_provider
import base64
import json
import logging
import os
import re
from typing import Any

log = logging.getLogger(__name__)


def media_type_of(data: bytes) -> str:
    """The image type by its first bytes (a PNG sent as image/jpeg is refused)."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def reader_model() -> str:
    return (os.environ.get("ANTHROPIC_OCR_MODEL")
            or os.environ.get("ANTHROPIC_SONNET_MODEL", "claude-sonnet-5-5")).strip()


def _image_block(data: bytes, model: str, detail: str | None) -> dict:
    block: dict[str, Any] = {"type": "image", "source": {"type": "base64", "media_type": media_type_of(data),
                                                         "data": base64.b64encode(data).decode()}}
    provider = split_provider(model)[0] or llm_provider()
    if detail and provider == "openai":        # only OpenAI's image input has a detail setting
        block["detail"] = detail
    return block


def _failed_read() -> dict:
    return {"responses": {}, "confidence": {}, "flagged": [], "student_name": None, "failed": True}


def parse_reading(text: str) -> dict | None:
    """The reader's JSON, one question at a time, so one odd value loses one answer
    and not the page. A missing or unusable confidence stays missing, and the
    grader treats that as not sure. None when there is no usable JSON."""
    match = re.search(r"\{[\s\S]*\}", text or "")
    if not match:
        return None
    try:
        data = json.loads(match.group())
    except ValueError:
        return None
    raw = data.get("responses") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return None
    raw_confidence = data.get("confidence") if isinstance(data.get("confidence"), dict) else {}
    responses: dict[str, str] = {}
    confidence: dict[str, float] = {}
    for key, value in raw.items():
        try:
            number = str(int(str(key).strip()))
        except (TypeError, ValueError):
            continue
        responses[number] = "" if value is None else str(value)
        try:
            score = float(raw_confidence.get(key, raw_confidence.get(number)))
        except (TypeError, ValueError):
            continue
        if 0.0 <= score <= 1.0:
            confidence[number] = score
    return {"responses": responses, "confidence": confidence}


def process_pages_with_vision(pages: list[bytes], assignment_questions: list[dict], *,
                              model: str | None = None, detail: str | None = None) -> dict:
    """
    Read the scanned pages of ONE student's copy of an assignment (front and back,
    or a packet), in page order.

    PII POLICY (CLAUDE.md decision #10): Student PII is NEVER sent to LLMs. This function
    does NOT ask the model to read student names. Roster matching happens separately.

    Args:
        pages: raw image bytes (JPEG/PNG), one per page
        assignment_questions: list of question dicts from the assignment
        model, detail: override the settings (the grader test uses these)

    Returns:
        {
          "responses": {"1": "student answer", "2": "", ...},   # "" = left blank
          "confidence": {"1": 0.95, "2": 0.45, ...},
          "flagged": [2],         # question numbers with low confidence
          "student_name": None,   # always null — set by teacher-facing roster picker
          "failed": False,        # True when nothing could be read (no model, an error)
        }
    """
    api_key = llm_api_key()
    if not api_key:
        log.warning("No LLM API key set: OCR skipped")
        return _failed_read()

    client = get_client(api_key=api_key)
    chosen = (model or reader_model()).strip()
    chosen_detail = detail if detail is not None else (os.environ.get("OCR_IMAGE_DETAIL") or "").strip().lower() or None

    # Build question list for context
    q_list = "\n".join(
        f"Question {q.get('question_number', i+1)}: {q.get('question_text', '')[:80]}"
        for i, q in enumerate(assignment_questions)
    )

    images = [_image_block(p, chosen, chosen_detail) for p in pages]
    if not images:
        return _failed_read()
    several = (f"These are the {len(images)} scanned pages of one student's assignment, in page order. "
               if len(images) > 1 else "This is a scanned student assignment. ")

    try:
        response = client.messages.create(
            model=chosen,
            max_tokens=min(8000, max(2048, 256 + 70 * len(assignment_questions))),
            messages=[{
                "role": "user",
                "content": [
                    *images,
                    {
                        "type": "text",
                        "text": (
                            f"{several}Copy what the student wrote for each numbered question.\n\n"
                            f"Questions on this assignment:\n{q_list}\n\n"
                            f"Rules:\n"
                            f"- Copy each answer exactly as written, mistakes included. Never correct, finish, simplify\n"
                            f"  or solve it, and never answer a question yourself.\n"
                            f"- Printed text is not an answer. Read only what the student added: handwriting, a circled\n"
                            f"  or marked choice, a filled bubble.\n"
                            f"- For a circled or marked choice, give its letter if it has one, otherwise its words.\n"
                            f"- Write a fraction with a slash (3/4). Keep the space in a mixed number (2 1/2). Keep any\n"
                            f"  unit or symbol the student wrote.\n"
                            f"- If a question has no answer, use an empty string.\n"
                            f"IMPORTANT: Do NOT read, extract, or report any names, initials, or other identifying\n"
                            f"information that may appear on the page. Ignore the name field entirely. Focus solely on\n"
                            f"the numbered answers.\n\n"
                            f"Respond with JSON:\n"
                            f"{{\n"
                            f'  "responses": {{"1": "student answer for Q1", "2": ""}},\n'
                            f'  "confidence": {{"1": 0.95, "2": 0.45}},\n'
                            f'  "notes": "any observations about readability (do not mention names)"\n'
                            f"}}\n\n"
                            f"Confidence scale: 1.0=very clear, 0.5=partially readable, 0.0=illegible. For a blank\n"
                            f"answer, give 1.0 only if you are sure nothing is written there.\n"
                            f"Respond with ONLY the JSON."
                        ),
                    },
                ],
            }],
        )

        reading = parse_reading(response_text(response))
        if reading is not None:
            flagged = sorted(int(n) for n, score in reading["confidence"].items() if score < 0.5)
            return {
                "responses": reading["responses"],
                "confidence": reading["confidence"],
                "flagged": flagged,
                # student_name intentionally always None — PII never leaves the roster DB.
                "student_name": None,
                "failed": False,
            }

    except Exception as e:
        log.error(f"Vision OCR failed: {e}")

    return _failed_read()


def process_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text from a digital PDF (not scanned). Returns plain text."""
    try:
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        text = ""
        for page in doc:
            text += page.get_text() + "\n"
        doc.close()
        return text
    except Exception as e:
        log.error(f"PDF text extraction failed: {e}")
        return ""
