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

Provider. ``LLM_PROVIDER=openai`` makes ``get_client()`` return an OpenAI-backed
client with the same ``messages.create`` shape (``tools/openai_backend.py``): call
sites keep their Claude model ids and Anthropic-style arguments, and the backend
maps them to OpenAI models and the Responses API. The default is ``anthropic``.
Gate a call on ``llm_api_key()``, not on ``ANTHROPIC_API_KEY``, so it runs under
either provider.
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


_PROVIDER_PREFIXES = ("anthropic:", "openai:")


def split_provider(model: str | None) -> tuple[str | None, str | None]:
    """``("anthropic", "claude-sonnet-5-5")`` for ``"anthropic:claude-sonnet-5-5"``.

    A model id may name its provider (``anthropic:`` or ``openai:``) so one step
    runs on a provider other than ``LLM_PROVIDER``, e.g.
    ``ANTHROPIC_QA_MODEL=anthropic:claude-sonnet-5-5`` keeps the QA judge on Claude
    while everything else runs on OpenAI. A bare id returns ``(None, id)``.
    """
    m = (model or "").strip()
    for prefix in _PROVIDER_PREFIXES:
        if m.startswith(prefix):
            return prefix[:-1], m[len(prefix):]
    return None, model


_OPENAI_MESSAGES: Any = None


def _openai_messages() -> Any:
    """A shared OpenAI-backed ``messages`` for ``openai:``-prefixed models."""
    global _OPENAI_MESSAGES
    if _OPENAI_MESSAGES is None:
        from src.lms_agents.tools.openai_backend import OpenAIMessagesClient

        _OPENAI_MESSAGES = OpenAIMessagesClient(api_key=llm_api_key("openai")).messages
    return _OPENAI_MESSAGES


class _Messages:
    """Proxy around ``client.messages`` that injects the thinking default."""

    def __init__(self, inner: Any):
        self._inner = inner

    def create(self, *args: Any, **kwargs: Any):
        provider, bare = split_provider(kwargs.get("model"))
        if provider == "openai":
            return _openai_messages().create(*args, **{**kwargs, "model": bare})
        if provider == "anthropic":
            kwargs["model"] = bare
        floor = _min_max_tokens()
        if isinstance(kwargs.get("max_tokens"), int) and kwargs["max_tokens"] < floor:
            kwargs["max_tokens"] = floor
        if _thinking_default_enabled() and "thinking" not in kwargs:
            extra = dict(kwargs.get("extra_body") or {})
            if "thinking" not in extra:
                extra["thinking"] = thinking_off(kwargs.get("model"))
                kwargs["extra_body"] = extra
        t0 = time.perf_counter()
        try:
            resp = self._inner.create(*args, **kwargs)
        except Exception:
            from src.lms_agents.tools.llm_usage import record_unreported_attempt
            record_unreported_attempt(kwargs.get("model"))
            raise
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


def llm_provider() -> str:
    """``openai`` or ``anthropic`` (the default), from ``LLM_PROVIDER``."""
    value = (os.environ.get("LLM_PROVIDER") or "anthropic").strip().lower()
    return "openai" if value == "openai" else "anthropic"


def llm_api_key(provider: str | None = None) -> str | None:
    """The API key of the active provider (or of ``provider``), None when unset."""
    if (provider or llm_provider()) == "openai":
        return os.environ.get("OPENAI_API_KEY") or None
    return os.environ.get("ANTHROPIC_API_KEY") or None


def get_client(api_key: str | None = None, provider: str | None = None, **kwargs: Any) -> anthropic.Anthropic:
    """A client whose ``messages.create`` takes Anthropic-shaped arguments.

    Under ``LLM_PROVIDER=openai`` (or ``provider="openai"``) it is backed by OpenAI;
    an Anthropic key passed by an older call site is ignored there.
    """
    if (provider or llm_provider()) == "openai":
        from src.lms_agents.tools.openai_backend import OpenAIMessagesClient

        key = api_key if api_key and not api_key.startswith("sk-ant-") else None
        return OpenAIMessagesClient(api_key=key or llm_api_key("openai"), **kwargs)  # type: ignore[return-value]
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
