"""
Unified Gemini Client — shared by Slides, Forms, and any future Gemini integrations.

Uses Gemini Flash for content generation. Falls back to the OpenAI fast model if Gemini fails.
"""
from src.lms_agents.tools.model_roles import model_for
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.llm_usage import provider_attempt, record_gemini, usage_context
import json
import logging
import os
import re

log = logging.getLogger(__name__)

# gemini-2.5-flash is deprecated; Google routes it to 3.5 Flash-Lite from 2026-12-01.
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")


def get_gemini_model(model: str | None = None):
    """Get a configured Gemini GenerativeModel instance."""
    import google.generativeai as genai
    api_key = os.environ.get("GOOGLE_GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GOOGLE_GEMINI_API_KEY not set")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(model or GEMINI_MODEL)


def generate_with_gemini(prompt: str, model: str | None = None) -> str:
    """Call Gemini Flash and return text response."""
    try:
        m = get_gemini_model(model)
        model_id = model or GEMINI_MODEL
        with usage_context(agent="gemini_content"), provider_attempt(model_id):
            response = m.generate_content(prompt)
        record_gemini(response, model_id, agent="gemini_content")
        return response.text
    except Exception as e:
        log.error("[Gemini] API error (%s)", type(e).__name__)
        raise


def generate_with_gemini_json(prompt: str, model: str | None = None) -> dict | list:
    """Call Gemini and parse JSON from response."""
    text = generate_with_gemini(prompt, model)
    text = text.strip()
    # Strip markdown code fences
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    text = text.strip()
    return json.loads(text)


def generate_with_fallback(prompt: str, model: str | None = None) -> str:
    """
    Try Gemini first, fall back to the OpenAI fast model if Gemini fails.
    Returns the text response from whichever provider succeeds.
    """
    try:
        return generate_with_gemini(prompt, model)
    except Exception as e:
        log.warning("[Gemini] Failed (%s), falling back to the OpenAI fast model", type(e).__name__)

    # Fallback: the OpenAI fast model
    api_key = llm_api_key()
    if not api_key:
        raise ValueError("Both Gemini and OpenAI API keys are unavailable")

    client = get_client(api_key=api_key)
    resp = client.messages.create(
        model=model_for("fast"),
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    return response_text(resp)


def generate_json_with_fallback(prompt: str, model: str | None = None) -> dict | list:
    """Try Gemini for JSON, fall back to the OpenAI fast model."""
    text = generate_with_fallback(prompt, model)
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    text = text.strip()
    # Find JSON in the response: whichever of `{` / `[` opens FIRST is the
    # document. (Scanning `{` before `[` returned only the first object of an
    # array response, which is why the Gemini Slides path served an empty
    # skeleton; see docs/slide_generator_spec.md.)
    starts = [(text.find(s), s, e) for s, e in (("{", "}"), ("[", "]")) if text.find(s) >= 0]
    if starts:
        idx, start, end = min(starts)
        depth = 0
        for i in range(idx, len(text)):
            if text[i] == start:
                depth += 1
            elif text[i] == end:
                depth -= 1
                if depth == 0:
                    return json.loads(text[idx:i + 1])
    return json.loads(text)
