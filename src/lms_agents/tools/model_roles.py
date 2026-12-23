"""Server-side OpenAI routing. Separate instruction, visual reasoning, independent checking and extraction."""
from __future__ import annotations

import os
import re

FAST = "gpt-6-luna"
ROUTINE = "gpt-6.1-terra"  # Retain for OCR, imports and matched baseline trials.
EDUCATION = "gpt-6.2-astra"
COMPLEX = "gpt-6.2-sol"
ADVANCED = "gpt-6.3-astra"
IMAGE = "gpt-image-2.6-sunburst"

_BASE = {"education": EDUCATION, "fast": FAST, "routine": ROUTINE, "complex": COMPLEX, "advanced": ADVANCED}
# QA has its own pin. Changing the writer or planning tier never changes the checker.
_DEFAULTS = {
    "writer": "education", "planning": "advanced", "pedagogy": "writer", "repair": "writer",
    "visual_planning": "advanced", "grading": "fast", "ocr": "routine", "refine": "writer",
    "rubric": "writer", "intent": "fast", "extraction": "fast", "qa": "complex",
    "design": "writer", "curriculum": "planning", "interactive": "writer",
    "ai_fill": "writer", "video": "writer", "lulia_ask": "writer",
}


def _configured(role: str) -> str:
    """Return a bare model ID. Never accept a model ID from a teacher's work order."""
    if role not in _BASE and role not in _DEFAULTS:
        raise ValueError(f"Unknown model role {role!r}")
    key = f"OPENAI_{role.upper()}_MODEL"
    value = os.getenv(key, "").strip()
    if not value:
        if role == "routine":
            value = os.getenv("OPENAI_MAIN_MODEL", "").strip() or ROUTINE
        elif role in _BASE:
            value = _BASE[role]
        elif role == "qa":
            value = COMPLEX
        else:
            return _configured(_DEFAULTS[role])
    if not re.fullmatch(r"gpt-[0-9][a-z0-9.-]*", value):
        raise ValueError(f"{key} requires an OpenAI text model ID")
    from src.lms_agents.config.pricing import llm_price_per_mtok
    if not llm_price_per_mtok(value):
        raise ValueError(f"{key} requires a priced OpenAI model")
    return value


def _base_id(model: str) -> str:
    return re.sub(r"-(?:\d{8}|\d{4}-\d{2}-\d{2}|\d{3})$", "", model)


def model_for(role: str) -> str:
    """Keep production authors and checkers separate even for dated snapshots."""
    value = _configured(role)
    if (role in ("routine", "writer", "education", "advanced")
            or _DEFAULTS.get(role) in ("writer", "advanced", "planning")):
        if _base_id(value) == _base_id(_configured("qa")):
            raise ValueError(f"OPENAI_QA_MODEL must differ from the {role} model")
    return value
