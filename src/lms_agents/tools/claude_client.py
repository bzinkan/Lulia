"""
Shared Anthropic client factory and response helpers.

Claude 5.5 models think adaptively by default. That breaks two assumptions baked
into the ~30 call sites written for Haiku/Sonnet 4.5:

1. ``resp.content[0]`` is the text block. With thinking on, block 0 is a
   ``thinking`` block; the pinned ``anthropic==0.42`` SDK does not know that type
   and parses it as a TextBlock whose ``text`` is None, so ``.text.strip()`` raises.
2. ``max_tokens`` budgets the answer only. Thinking tokens count against
   ``max_tokens``, so a 256-token parse call can spend its whole budget thinking
   and return no text at all (``stop_reason == "max_tokens"``).

``get_client()`` returns a normal ``anthropic.Anthropic`` whose ``messages.create``
turns thinking off unless the caller passes its own ``thinking`` (as a kwarg or in
``extra_body``), or ``CLAUDE_THINKING=model`` is set to let the model decide.
It also raises small ``max_tokens`` budgets to ``CLAUDE_MIN_MAX_TOKENS`` (default
1024): the 5.5 models answer with a short preamble that the 4.5-era 200-512 token
budgets did not leave room for. Output tokens are billed only as generated, so a
higher ceiling costs nothing when the answer is short.
``response_text()`` returns the concatenated text blocks whatever the SDK version.
Every non-streaming call is also recorded in ``llm_usage`` (tokens, cache hits,
cost, latency; see ``tools/llm_usage.py``), tagged with whatever ``usage_context()``
the caller set.
"""
from __future__ import annotations

import os
import time
from typing import Any

import anthropic

# Models that reject {"type": "disabled"} and want {"type": "between_tools"} instead
# (which turns off up-front thinking; with no tools in the request that is "off").
_BETWEEN_TOOLS_PREFIXES = ("claude-sonnet-5", "claude-opus-5", "claude-fable-", "claude-mythos-")


def thinking_off(model: str | None) -> dict[str, str]:
    """The ``thinking`` body value that disables thinking for ``model``."""
    m = model or ""
    if m.startswith(_BETWEEN_TOOLS_PREFIXES):
        return {"type": "between_tools"}
    return {"type": "disabled"}


def _thinking_default_enabled() -> bool:
    return (os.environ.get("CLAUDE_THINKING") or "off").strip().lower() == "off"


def _min_max_tokens() -> int:
    try:
        return int(os.environ.get("CLAUDE_MIN_MAX_TOKENS") or 1024)
    except ValueError:
        return 1024


class _Messages:
    """Proxy around ``client.messages`` that injects the thinking default."""

    def __init__(self, inner: Any):
        self._inner = inner

    def create(self, *args: Any, **kwargs: Any):
        floor = _min_max_tokens()
        if isinstance(kwargs.get("max_tokens"), int) and kwargs["max_tokens"] < floor:
            kwargs["max_tokens"] = floor
        if _thinking_default_enabled() and "thinking" not in kwargs:
            extra = dict(kwargs.get("extra_body") or {})
            if "thinking" not in extra:
                extra["thinking"] = thinking_off(kwargs.get("model"))
                kwargs["extra_body"] = extra
        t0 = time.perf_counter()
        resp = self._inner.create(*args, **kwargs)
        if not kwargs.get("stream"):
            # One llm_usage row per call. Best effort: bookkeeping must never
            # break a generation.
            try:
                from src.lms_agents.tools.llm_usage import record
                record(resp, kwargs.get("model"), ms=int((time.perf_counter() - t0) * 1000))
            except Exception:
                pass
        return resp

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def get_client(api_key: str | None = None, **kwargs: Any) -> anthropic.Anthropic:
    """``anthropic.Anthropic(...)`` with Lulia's thinking default applied."""
    client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"), **kwargs)
    client.messages = _Messages(client.messages)  # shadows the cached_property
    return client


def response_text(resp: Any) -> str:
    """All text blocks of a Messages response joined; thinking/tool blocks skipped."""
    parts: list[str] = []
    for block in getattr(resp, "content", None) or []:
        if getattr(block, "type", None) == "text":
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
    return "".join(parts)
