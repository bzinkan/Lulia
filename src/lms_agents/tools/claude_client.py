"""Shared text client. Preserve the existing Messages interface for stored work orders."""
from __future__ import annotations

import os
from typing import Any

from src.lms_agents.tools.openai_backend import OpenAIMessagesClient


def split_provider(model: str | None) -> tuple[str | None, str | None]:
    value = (model or "").strip()
    if ":" in value:
        provider, bare = value.split(":", 1)
        return provider, bare
    return None, model


def llm_provider() -> str:
    return "openai"


def llm_api_key(provider: str | None = None) -> str | None:
    if provider not in (None, "openai"):
        return None
    key = os.getenv("OPENAI_API_KEY", "").strip()
    return key if key and not key.startswith("sk-ant-") else None


def get_client(api_key: str | None = None, provider: str | None = None, **kwargs: Any) -> OpenAIMessagesClient:
    if provider not in (None, "openai"):
        raise ValueError("Only the OpenAI text provider is available")
    if api_key and api_key.startswith("sk-ant-"):
        raise ValueError("Expected an OpenAI key")
    return OpenAIMessagesClient(api_key=api_key or llm_api_key(), **kwargs)


def response_text(resp: Any, *, allow_truncated: bool = False) -> str:
    """Return only usable answers. A partial JSON object can look like a verdict."""
    stop = getattr(resp, "stop_reason", None)
    if stop not in (None, "end_turn", "tool_use") and not (allow_truncated and stop == "max_tokens"):
        return ""
    return "".join(block.text for block in (getattr(resp, "content", None) or [])
                   if getattr(block, "type", None) == "text" and getattr(block, "text", None))
