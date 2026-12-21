"""OpenAI batch preparation and immediate standards alignment."""
from __future__ import annotations
from src.lms_agents.tools.model_roles import model_for
from src.lms_agents.tools.claude_client import get_client, response_text

import json
import logging
import os
import re
from typing import Callable

log = logging.getLogger(__name__)

# The prompt template is copied from standards_alignment.align_chunk() so the
# offline script never has to import the online path (keeps concerns separated).
PROMPT_TEMPLATE = """You are an expert curriculum standards alignment specialist.

Given this educational content chunk and a list of candidate standards, determine which standards this content teaches or supports.

Content chunk:
{content}

Candidate standards:
{candidates}

Also determine:
1. The reading level of this content (Flesch-Kincaid grade level, numeric)
2. The appropriate grade bands (array from: "K-2", "3-5", "6-8", "9-12", "college")

Return ONLY a JSON object:
{{
  "alignments": [
    {{"code": "4.NF.1", "strength": "strong"}},
    {{"code": "4.NF.2", "strength": "partial"}}
  ],
  "reading_level": 4.2,
  "grade_bands": ["3-5"]
}}

Rules:
- "strong" = this content directly teaches or assesses this standard
- "partial" = this content supports or builds toward this standard
- Only include standards with strong or partial alignment (omit "none")
- Be conservative — only mark "strong" if the content clearly and directly addresses the standard
- reading_level should be a numeric Flesch-Kincaid grade estimate
- grade_bands should reflect the vocabulary and cognitive complexity, not just the topic"""


def build_alignment_prompt(chunk_content: str, candidates: list[dict]) -> str:
    """Construct the judgment prompt from a chunk and its top-20 candidate standards."""
    candidate_lines = []
    for c in candidates:
        code = c.get("code", "?")
        desc = c.get("description", "")
        grade = c.get("grade_level", "?")
        subj = c.get("subject", "?")
        candidate_lines.append(f"- {code}: {desc} (Grade {grade}, {subj})")
    candidates_text = "\n".join(candidate_lines)
    return PROMPT_TEMPLATE.format(
        content=chunk_content[:1500],
        candidates=candidates_text,
    )


def parse_response(text: str) -> dict | None:
    """Extract a JSON object from a model response.

    Tolerates markdown fences and trailing prose (Haiku often appends
    an **Explanation:** paragraph after the JSON). We find the first
    complete JSON object using brace-matching rather than relying on
    the response being pure JSON.
    """
    if not text:
        return None
    text = text.strip()
    # Strip markdown fences
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)

    # Try the full text first (works for GPT-4o-mini with json_object mode)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Fallback: find the first { ... } block via brace-matching.
    # Handles Haiku's habit of appending explanations after the JSON.
    start = text.find("{")
    if start == -1:
        log.warning(f"No JSON object found in response; raw={text[:200]}")
        return None

    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                candidate = text[start : i + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError as e:
                    log.warning(f"Failed to parse extracted JSON: {e}; raw={candidate[:200]}")
                    return None

    log.warning(f"Unmatched braces in response; raw={text[:200]}")
    return None


# ---------------------------------------------------------------------------
# Provider implementations
# ---------------------------------------------------------------------------

def _openai_sync(prompt: str) -> dict | None:
    """Use the shared metered OpenAI client for immediate offline alignment."""
    if not os.getenv("OPENAI_API_KEY"):
        log.warning("OPENAI_API_KEY not set")
        return None
    try:
        resp = get_client(provider="openai").messages.create(
            model=os.getenv("OPENAI_ALIGN_MODEL") or model_for("extraction"),
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        return parse_response(response_text(resp))
    except Exception as exc:
        log.warning("OpenAI sync alignment failed (%s)", type(exc).__name__)
        return None


def _openai_batch_stub(prompt: str) -> dict | None:
    raise RuntimeError(
        "openai-batch is prepare-only. Use align_standards_offline.py "
        "'prepare' subcommand to write JSONL, then 'submit' to upload."
    )


_PROVIDERS: dict[str, Callable[[str], dict | None]] = {
    "openai-batch": _openai_batch_stub,
    "openai-sync": _openai_sync,
}


def get_provider(name: str | None = None) -> Callable[[str], dict | None]:
    """Resolve a provider by name (or env ALIGN_PROVIDER, default openai-batch)."""
    if name is None:
        name = os.environ.get("ALIGN_PROVIDER", "openai-batch")
    if name not in _PROVIDERS:
        raise ValueError(
            f"Unknown ALIGN_PROVIDER={name!r}. Options: {sorted(_PROVIDERS.keys())}"
        )
    return _PROVIDERS[name]


def list_providers() -> list[str]:
    return sorted(_PROVIDERS.keys())
