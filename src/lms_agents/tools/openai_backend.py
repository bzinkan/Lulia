"""OpenAI Responses backend for existing Messages-shaped text and vision calls.

Bare legacy model IDs in saved jobs map to their OpenAI tier. Explicit cross-provider
routes are rejected. All new calls use OpenAI role settings.

Reasoning. Luna and Terra accept the effort
``none``; Sol and Astra start at ``low``. ``OPENAI_REASONING_EFFORT`` sets one effort
for every call (a caller's own ``extra_body={"reasoning": {...}}`` wins). Reasoning
tokens count against ``max_output_tokens``, so when the effort is not ``none`` the
budget gets ``OPENAI_REASONING_HEADROOM`` more tokens (billed only as generated). A
model that refuses an effort or a sampling parameter is retried once without it, and
the adjustment is remembered for that model.

Caching. OpenAI caches prompt prefixes of 1024 tokens or more by itself. The
``cache_control`` markers are dropped, the system prompt becomes ``instructions``
(the front of the prompt) and a ``prompt_cache_key`` taken from its first block keeps
requests that share the static rules on the same cache.

Privacy. ``store=False``: OpenAI does not keep the response for later retrieval
(scanned student work goes through OCR). Architecture decision 10 still holds: no
student PII is put in a prompt, whatever the provider.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

from src.lms_agents.tools.model_roles import model_for

# Models whose lowest reasoning effort is "low" (no "none"), from OpenAI's model
# page on 2026-11-18. Anything else starts at "none"; a refusal is learned below.
_MIN_EFFORT_LOW_PREFIXES = ("gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6-astra")

# Per-model adjustments learned from a 400 (e.g. {"gpt-x": {"effort": "low"}}).
_LEARNED: dict[str, dict[str, Any]] = {}

# Request keys that have no Responses API equivalent and are dropped.
_DROPPED_KEYS = ("stop_sequences", "metadata", "top_k", "service_tier", "betas")


# ---------------------------------------------------------------------------
# Model and effort choice
# ---------------------------------------------------------------------------

def map_model(model: str | None) -> str:
    """The OpenAI model for ``model`` (a Claude id is mapped by tier)."""
    m = (model or "").strip()
    if m.startswith("openai:"):
        m = m[len("openai:"):]
    if ":" in m:
        raise ValueError("Only OpenAI model routes are supported")
    if m.startswith("claude-"):
        return model_for("fast" if "haiku" in m else "routine")
    return m or model_for("routine")


def default_effort(model: str) -> str | None:
    """The reasoning effort a call gets unless the caller or the env says otherwise.

    ``None`` means "send no reasoning parameter" (a model that does not reason).
    """
    learned = _LEARNED.get(model, {})
    if "effort" in learned:
        return learned["effort"]
    env = (os.environ.get("OPENAI_REASONING_EFFORT") or "").strip().lower()
    if env:
        return env
    if model.startswith(_MIN_EFFORT_LOW_PREFIXES):
        return "low"
    return "none"


def _headroom() -> int:
    try:
        return max(0, int(os.environ.get("OPENAI_REASONING_HEADROOM") or 8192))
    except ValueError:
        return 8192


# ---------------------------------------------------------------------------
# Request translation (Anthropic Messages -> OpenAI Responses)
# ---------------------------------------------------------------------------

def _block_text(block: Any) -> str:
    if isinstance(block, str):
        return block
    if isinstance(block, dict) and block.get("type", "text") == "text":
        return str(block.get("text") or "")
    return ""


def _system_to_instructions(system: Any) -> tuple[str | None, str | None]:
    """``(instructions, cache_seed)`` from a string or a list of text blocks."""
    if system is None:
        return None, None
    if isinstance(system, str):
        return (system or None), (system[:4000] if system else None)
    blocks = [b for b in system if _block_text(b)]
    texts = [_block_text(b) for b in blocks]
    if not texts:
        return None, None
    # Seed the cache key with the blocks the caller marked as cacheable (the static
    # rules); fall back to the first block.
    marked = [_block_text(b) for b in blocks if isinstance(b, dict) and b.get("cache_control")]
    seed = "\n\n".join(marked) if marked else texts[0]
    return "\n\n".join(texts), seed[:4000]


def _image_part(block: dict) -> dict:
    src = block.get("source") or {}
    detail = block.get("detail") or "auto"     # a caller may ask for "high" or "original" (the scan reader)
    if src.get("type") == "url":
        return {"type": "input_image", "image_url": src.get("url"), "detail": detail}
    media = src.get("media_type") or "image/jpeg"
    return {"type": "input_image", "image_url": f"data:{media};base64,{src.get('data', '')}", "detail": detail}


def _document_part(block: dict) -> dict:
    src = block.get("source") or {}
    if src.get("type") == "text":
        return {"type": "input_text", "text": str(src.get("data") or "")}
    media = src.get("media_type") or "application/pdf"
    return {
        "type": "input_file",
        "filename": block.get("title") or "document.pdf",
        "file_data": f"data:{media};base64,{src.get('data', '')}",
    }


def _tool_result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_block_text(b) for b in content)
    return json.dumps(content) if content is not None else ""


def messages_to_input(messages: list[dict]) -> list[dict]:
    """Anthropic ``messages`` as Responses API ``input`` items."""
    items: list[dict] = []
    for msg in messages or []:
        role = msg.get("role") or "user"
        content = msg.get("content")
        if isinstance(content, str):
            items.append({"role": role, "content": content})
            continue
        parts: list[dict] = []
        texts: list[str] = []
        for block in content or []:
            btype = block.get("type") if isinstance(block, dict) else "text"
            if btype == "text" or isinstance(block, str):
                if role == "assistant":
                    texts.append(_block_text(block))
                else:
                    parts.append({"type": "input_text", "text": _block_text(block)})
            elif btype == "image":
                parts.append(_image_part(block))
            elif btype == "document":
                parts.append(_document_part(block))
            elif btype == "tool_use":
                items.append({
                    "type": "function_call",
                    "call_id": block.get("id"),
                    "name": block.get("name"),
                    "arguments": json.dumps(block.get("input") or {}),
                })
            elif btype == "tool_result":
                items.append({
                    "type": "function_call_output",
                    "call_id": block.get("tool_use_id"),
                    "output": _tool_result_text(block),
                })
            # thinking / redacted_thinking blocks are Claude-only: skipped.
        if role == "assistant":
            if texts:
                items.append({"role": "assistant", "content": "".join(texts)})
        elif parts:
            items.append({"role": role, "content": parts})
    return items


def tools_to_functions(tools: list[dict] | None) -> list[dict] | None:
    if not tools:
        return None
    out = []
    for t in tools:
        if t.get("type") not in (None, "custom"):
            continue  # Anthropic server tools (web search etc.) have no mapping here
        out.append({
            "type": "function",
            "name": t["name"],
            "description": t.get("description") or "",
            "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
            "strict": False,
        })
    return out or None


def _tool_choice(choice: Any) -> Any:
    if not isinstance(choice, dict):
        return None
    kind = choice.get("type")
    if kind == "any":
        return "required"
    if kind == "tool":
        return {"type": "function", "name": choice.get("name")}
    if kind == "none":
        return "none"
    return "auto"


def build_request(kwargs: dict) -> dict:
    """Responses API parameters for an Anthropic-shaped ``messages.create`` call."""
    model = map_model(kwargs.get("model"))
    instructions, seed = _system_to_instructions(kwargs.get("system"))
    params: dict[str, Any] = {
        "model": model,
        "input": messages_to_input(kwargs.get("messages") or []),
        "store": False,
    }
    if instructions:
        params["instructions"] = instructions
    if seed and not _LEARNED.get(model, {}).get("no_cache_key"):
        params["prompt_cache_key"] = "lulia-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]

    extra = dict(kwargs.get("extra_body") or {})
    extra.pop("thinking", None)
    caller_reasoning = extra.pop("reasoning", None)
    if caller_reasoning:
        params["reasoning"] = caller_reasoning
        effort = str(caller_reasoning.get("effort") or "")
    else:
        effort = default_effort(model)
        if effort:
            params["reasoning"] = {"effort": effort}

    max_tokens = kwargs.get("max_tokens")
    if isinstance(max_tokens, int):
        params["max_output_tokens"] = max_tokens + (_headroom() if effort and effort != "none" else 0)

    # Sampling only means something without reasoning, and reasoning models refuse it.
    if (not effort or effort == "none") and not _LEARNED.get(model, {}).get("no_sampling"):
        for key in ("temperature", "top_p"):
            if kwargs.get(key) is not None:
                params[key] = kwargs[key]

    functions = tools_to_functions(kwargs.get("tools"))
    if functions:
        params["tools"] = functions
        choice = _tool_choice(kwargs.get("tool_choice"))
        if choice:
            params["tool_choice"] = choice

    for key in ("timeout", "extra_headers", "extra_query"):
        if kwargs.get(key) is not None:
            params[key] = kwargs[key]
    if extra:
        params["extra_body"] = extra
    dropped = [k for k in _DROPPED_KEYS if kwargs.get(k) is not None]
    if dropped:
        log.debug(f"[OpenAI] dropped unsupported parameters: {dropped}")
    return params


# ---------------------------------------------------------------------------
# Response translation (OpenAI Responses -> Anthropic-shaped object)
# ---------------------------------------------------------------------------

@dataclass
class TextBlock:
    text: str
    type: str = "text"


@dataclass
class ToolUseBlock:
    id: str
    name: str
    input: dict
    type: str = "tool_use"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_creation_12h_input_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass
class Message:
    id: str
    model: str
    content: list = field(default_factory=list)
    stop_reason: str = "end_turn"
    usage: Usage = field(default_factory=Usage)
    role: str = "assistant"
    type: str = "message"
    provider: str = "openai"


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def to_message(resp: Any, model: str) -> Message:
    """An Anthropic-shaped :class:`Message` from a Responses API response."""
    content: list = []
    refused = False
    invalid_output = False
    for item in _get(resp, "output", None) or []:
        kind = _get(item, "type")
        if kind in ("message", "function_call") and _get(item, "status") not in (None, "completed"):
            invalid_output = True
        if kind == "message":
            for part in _get(item, "content", None) or []:
                ptype = _get(part, "type")
                if ptype == "output_text" and _get(part, "text"):
                    content.append(TextBlock(text=_get(part, "text")))
                elif ptype == "refusal":
                    refused = True
                    content.append(TextBlock(text=_get(part, "refusal") or ""))
        elif kind == "function_call":
            try:
                args = json.loads(_get(item, "arguments"))
            except (TypeError, ValueError):
                args = None
            if not isinstance(args, dict):
                invalid_output = True
                continue
            content.append(ToolUseBlock(id=_get(item, "call_id") or _get(item, "id") or "", name=_get(item, "name") or "", input=args))
        # "reasoning" items carry no answer text: skipped.

    usage_obj = _get(resp, "usage", None)
    total_in = _int(_get(usage_obj, "input_tokens"))
    details = _get(usage_obj, "input_tokens_details")
    cached = _int(_get(details, "cached_tokens"))
    writes = _int(_get(details, "cache_write_tokens"))
    long_writes = _int(_get(_get(details, "cache_write_tokens_details"), "ttl_12h_tokens"))
    usage = Usage(
        input_tokens=max(0, total_in - cached - writes),
        cache_creation_input_tokens=writes,
        cache_creation_12h_input_tokens=long_writes,
        output_tokens=_int(_get(usage_obj, "output_tokens")),
        cache_read_input_tokens=cached,
        reasoning_tokens=_int(_get(_get(usage_obj, "output_tokens_details", None), "reasoning_tokens")),
    )

    # A call can appear before a refusal or an interrupted item. Never dispatch
    # even the earlier calls in that batch. Keep the usage for every outcome.
    status = _get(resp, "status")
    reason = _get(_get(resp, "incomplete_details"), "reason")
    if status not in ("completed", "incomplete") or _get(resp, "error"):
        stop = "failed"
    elif refused or (status == "incomplete" and reason == "content_filter"):
        stop = "refusal"
    elif status == "incomplete":
        stop = "max_tokens" if reason == "max_output_tokens" else "failed"
    elif invalid_output:
        stop = "failed"
    elif any(isinstance(b, ToolUseBlock) for b in content):
        stop = "tool_use"
    else:
        stop = "end_turn"
    if stop == "max_tokens":
        content = [block for block in content if isinstance(block, TextBlock)]
    elif stop in ("failed", "refusal"):
        content = []
    return Message(id=_get(resp, "id") or "", model=_get(resp, "model") or model, content=content, stop_reason=stop, usage=usage)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

def _adjust_after_refusal(params: dict, message: str) -> bool:
    """Change ``params`` after a 400 that names a parameter. True if worth a retry."""
    msg = message.lower()
    model = params.get("model", "")
    learned = _LEARNED.setdefault(model, {})
    if ("temperature" in msg or "top_p" in msg) and ("temperature" in params or "top_p" in params):
        params.pop("temperature", None)
        params.pop("top_p", None)
        learned["no_sampling"] = True
        return True
    if "prompt_cache_key" in msg and "prompt_cache_key" in params:
        params.pop("prompt_cache_key")
        learned["no_cache_key"] = True
        return True
    if "detail" in msg:
        changed = False
        for item in params.get("input") or []:
            content = item.get("content") if isinstance(item, dict) else None
            for part in content if isinstance(content, list) else []:
                if part.get("type") == "input_image" and part.get("detail") not in (None, "auto"):
                    part["detail"] = "auto"
                    changed = True
        if changed:
            return True
    if "reasoning" in msg and "reasoning" in params:
        effort = (params["reasoning"] or {}).get("effort")
        if effort == "none":
            params["reasoning"] = {"effort": "low"}
            learned["effort"] = "low"
            if isinstance(params.get("max_output_tokens"), int):
                params["max_output_tokens"] += _headroom()
        else:
            params.pop("reasoning")
            learned["effort"] = None  # the model does not reason
        return True
    return False


class _OpenAIMessages:
    """``client.messages`` look-alike backed by ``client.responses``."""

    def __init__(self, client: Any):
        self._client = client

    def create(self, *args: Any, **kwargs: Any) -> Message:
        if kwargs.get("stream"):
            raise NotImplementedError("Streaming is not supported by the OpenAI backend")
        params = build_request(kwargs)
        t0 = time.perf_counter()
        resp = None
        for attempt in range(4):
            try:
                resp = self._client.responses.create(**params)
                break
            except Exception as exc:  # noqa: BLE001 - SDK error classes vary by version
                status = getattr(exc, "status_code", None)
                if status == 400 and attempt < 3 and _adjust_after_refusal(params, str(exc)):
                    log.warning(f"[OpenAI] {params['model']} refused a parameter, retrying")
                    continue
                from src.lms_agents.tools.llm_usage import record_unreported_attempt
                record_unreported_attempt(params["model"], retries=attempt)
                raise
        message = to_message(resp, params["model"])
        try:
            from src.lms_agents.tools.llm_usage import record, reported_token_counts
            outcome = {"end_turn": "completed", "tool_use": "completed", "refusal": "rejected"}.get(
                message.stop_reason, "failed")
            record(message, params["model"], ms=int((time.perf_counter() - t0) * 1000),
                   retries=attempt, outcome=outcome,
                   usage_reported=(reported_token_counts(_get(resp, "usage"))
                                   and message.usage.cache_creation_12h_input_tokens <= message.usage.cache_creation_input_tokens
                                   and message.usage.cache_read_input_tokens + message.usage.cache_creation_input_tokens
                                   <= _int(_get(_get(resp, "usage"), "input_tokens"))))
        except Exception:  # noqa: BLE001 - bookkeeping must never break a generation
            pass
        return message


class OpenAIMessagesClient:
    """The shared OpenAI client."""

    provider = "openai"

    def __init__(self, api_key: str | None = None, **kwargs: Any):
        from openai import OpenAI

        allowed = {k: v for k, v in kwargs.items() if k in ("timeout", "max_retries", "base_url", "default_headers")}
        key = api_key or os.getenv("OPENAI_API_KEY")
        if (key or "").strip().startswith("sk-ant-"):
            raise ValueError("Expected an OpenAI key")
        self._client = OpenAI(api_key=key, **allowed)
        self.messages = _OpenAIMessages(self._client)

    @property
    def raw(self) -> Any:
        """The underlying ``openai.OpenAI`` client, for OpenAI-only features."""
        return self._client
