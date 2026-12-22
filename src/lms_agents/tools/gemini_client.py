"""Legacy video helpers and backward-compatible Google authoring entry points."""
from src.lms_agents.tools import educational_author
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
    """Keep the legacy signature. The server owns model selection."""
    return educational_author.write(prompt)


def generate_json_with_fallback(prompt: str, model: str | None = None) -> dict | list:
    return educational_author.parse(generate_with_fallback(prompt, model))
