"""Per-call LLM usage recording (Phase 0 of docs/CHAT_FIRST_PLAN.md).

OpenAI Messages calls go through ``claude_client.get_client()``; its ``messages.create``
wrapper hands the response to :func:`record`, which writes one ``llm_usage`` row per
call: model, tokens (input / output / cache read / cache write), the estimated cost
from ``config/pricing.LLM_PRICES_PER_MTOK``, latency, and whatever context the caller
attached with :func:`usage_context` (agent name, assignment_id, thread_id, teacher_id,
work_order_id). Costs are estimates unless reconciled with provider billing.

Recording is best effort: it never raises into the caller, and ``LLM_USAGE_RECORD=0``
turns it off (tests without a database, offline scripts).
"""
from __future__ import annotations

import contextvars
import logging
import os
import uuid
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Iterator, Optional

log = logging.getLogger(__name__)

_CTX: contextvars.ContextVar[Optional[dict]] = contextvars.ContextVar("lulia_llm_usage_ctx", default=None)

CONTEXT_FIELDS = ("agent", "assignment_id", "thread_id", "teacher_id", "work_order_id")


@contextmanager
def usage_context(**fields: Any) -> Iterator[None]:
    """Attach ids to every LLM call made inside the block.

    Nests: an inner ``usage_context(agent="qa")`` keeps the outer assignment_id and
    only overrides ``agent``. ``None`` values are ignored so callers can pass
    whatever they have.
    """
    current = dict(_CTX.get() or {})
    for key, value in fields.items():
        if value is not None:
            current[key] = value
    token = _CTX.set(current)
    try:
        yield
    finally:
        _CTX.reset(token)


def current_context() -> dict:
    return dict(_CTX.get() or {})


def enabled() -> bool:
    return (os.environ.get("LLM_USAGE_RECORD") or "1").strip().lower() not in ("0", "false", "no", "off")


def estimate_cost_usd(
    model: str | None,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    cache_write_12h_tokens: int = 0,
) -> float:
    """Raw input excludes reads and writes. Long-lived writes are a subset of writes."""
    from src.lms_agents.config.pricing import llm_cached_input_per_mtok, llm_price_per_mtok

    prices = llm_price_per_mtok(model)
    if not prices:
        return 0.0
    in_price, out_price = prices
    cached_price = llm_cached_input_per_mtok(model)
    if model.startswith("gemini-2.5-pro") and input_tokens + cache_read_tokens > 200_000:
        in_price, out_price, cached_price = 2.50, 15.00, 0.25
    if cached_price is None:
        cached_price = in_price * 0.10
    if model.startswith("gpt-6") and input_tokens + cache_read_tokens + cache_write_tokens > 272_000:
        in_price *= 2
        out_price *= 1.5
        cached_price *= 2
    total = (
        input_tokens * in_price
        + output_tokens * out_price
        + cache_read_tokens * cached_price
        + (cache_write_tokens - cache_write_12h_tokens) * in_price * 1.25
        + cache_write_12h_tokens * in_price * 2.5
    )
    return total / 1_000_000


def reported_token_counts(usage: Any) -> bool:
    for key in ("input_tokens", "output_tokens"):
        value = usage.get(key) if isinstance(usage, dict) else getattr(usage, key, None)
        if type(value) is not int or value < 0:
            return False
    return True


def usage_from_response(resp: Any) -> dict | None:
    """Counts from a normalized response. Reasoning is already in output tokens."""
    usage = getattr(resp, "usage", None)
    if usage is None and not current_context().get("browser_task_id"):
        return None

    def _int(name: str) -> int:
        try:
            return int(getattr(usage, name, 0) or 0)
        except (TypeError, ValueError):
            return 0

    return {
        "input_tokens": _int("input_tokens"),
        "output_tokens": _int("output_tokens"),
        "cache_read_tokens": _int("cache_read_input_tokens"),
        "cache_write_tokens": _int("cache_creation_input_tokens"),
        "cache_write_12h_tokens": _int("cache_creation_12h_input_tokens"),
        "reasoning_tokens": _int("reasoning_tokens"),
        "image_input_tokens": _int("image_input_tokens"),
        "image_cache_read_tokens": _int("image_cache_read_tokens"),
    }


def _uuid_or_none(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def record(resp: Any, model: str | None, ms: int | None = None, **extra: Any) -> dict | None:
    """Write one ``llm_usage`` row for ``resp``. Returns the row (None when skipped)."""
    if not enabled():
        return None
    usage = usage_from_response(resp)
    if usage is None:
        return None
    ctx = current_context()
    for key, value in extra.items():
        if value is not None:
            ctx[key] = value
    from src.lms_agents.config.pricing import llm_price_per_mtok
    model_id = model or getattr(resp, "model", None) or ""
    searches = int(ctx.get("web_search_calls", 0))
    # OpenAI hosted web search: $10/1000 actual tool invocations, in addition to tokens.
    tool_cost = searches * 0.01
    operation = ctx.get("operation", "text")
    if operation == "text" and (ctx.get("agent") in ("qa", "accommodation_review")
                                or (ctx.get("agent") or "").endswith("_check")):
        operation = "verification"
    if operation in ("image_generate", "image_edit"):
        from src.lms_agents.tools.image_usage import image_cost_usd
        estimate = image_cost_usd(model_id, usage)
    elif llm_price_per_mtok(model_id):
        estimate = estimate_cost_usd(
            model_id, usage["input_tokens"], usage["output_tokens"], usage["cache_read_tokens"],
            usage["cache_write_tokens"], usage["cache_write_12h_tokens"],
        )
    else:
        estimate = None
    row = {
        **usage,
        "operation": operation,
        "outcome": ctx.get("outcome", "completed"),
        "retries": ctx.get("retries", 0) + int(bool(ctx.get("retry_call"))),
        "model": model_id,
        "agent": ctx.get("agent"),
        "assignment_id": _uuid_or_none(ctx.get("assignment_id")),
        "thread_id": _uuid_or_none(ctx.get("thread_id")),
        "teacher_id": _uuid_or_none(ctx.get("teacher_id")),
        "work_order_id": (str(ctx["work_order_id"])[:120] if ctx.get("work_order_id") else None),
        "ms": ms,
        "browser_task_id": _uuid_or_none(ctx.get("browser_task_id")),
        "provider_response_id": getattr(resp, "id", None) or None,
        "web_search_calls": searches,
        "tool_cost_usd": tool_cost,
        "measured": bool(estimate is not None and reported_token_counts(getattr(resp, "usage", None))
                         and ctx.get("usage_reported", True)),
    }
    # cost_usd is non-null for historical compatibility. Always consult measured.
    row["cost_usd"] = round((estimate if row["measured"] else 0) + tool_cost, 10)
    try:
        _insert(row)
    except Exception as exc:  # noqa: BLE001 - bookkeeping must never break a generation
        log.warning("[LLM usage] not recorded (%s)", type(exc).__name__)
    cost = f"${row['cost_usd']:.6f}" if row["measured"] else "unknown"
    log.info(
        f"[LLM usage] {row['agent'] or '-'} {model_id} in={row['input_tokens']} "
        f"out={row['output_tokens']} cache_read={row['cache_read_tokens']} "
        f"cache_write={row['cache_write_tokens']} cost={cost} ms={ms}"
    )
    return row


def record_gemini(response, model: str, agent: str = "browser_video_review"):
    """Count the actual input, cached input, generated and thinking tokens once."""
    meta = getattr(response, "usage_metadata", None)
    usage = None
    reported = False
    if meta is not None:
        def count(name):
            value = getattr(meta, name, None)
            return value if type(value) is int and value >= 0 else None
        prompt = count("prompt_token_count")
        candidates = count("candidates_token_count")
        total = count("total_token_count")
        cached = count("cached_content_token_count") or 0
        tools = count("tool_use_prompt_token_count") or 0
        output = (candidates or 0) + (count("thoughts_token_count") or 0)
        # Older Gemini clients omit the thinking-token field. Their reported total
        # still includes thoughts, generated answers and any tool-use prompt input.
        have_total = total is not None and prompt is not None and total >= prompt + tools
        if have_total:
            output = total - prompt - tools
        reported = bool(prompt and cached <= prompt and (candidates is not None or have_total))
        usage = SimpleNamespace(
            input_tokens=max(0, (prompt or 0) - cached) + tools,
            cache_read_input_tokens=cached,
            output_tokens=output,
        )
    return record(SimpleNamespace(usage=usage, id=getattr(response, "response_id", None)), model,
                  agent=agent, usage_reported=reported)


def record_unreported_attempt(model: str, *, retries: int = 0):
    """An interrupted provider call has unknown usage until billing reconciliation."""
    record(SimpleNamespace(usage=SimpleNamespace()), model, usage_reported=False, outcome="failed", retries=retries)


@contextmanager
def provider_attempt(model: str):
    try:
        yield
    except Exception:
        record_unreported_attempt(model)
        raise


def _insert(row: dict) -> None:
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO llm_usage
               (assignment_id, thread_id, teacher_id, work_order_id, agent, model,
                input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, ms,
                browser_task_id, provider_response_id, measured, web_search_calls, tool_cost_usd,
                reasoning_tokens, cache_write_12h_tokens, image_input_tokens, image_cache_read_tokens,
                operation, outcome, retries)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                       %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (browser_task_id,provider_response_id)
               WHERE browser_task_id IS NOT NULL AND provider_response_id IS NOT NULL DO NOTHING""",
            (
                row.get("assignment_id"), row.get("thread_id"), row.get("teacher_id"),
                row.get("work_order_id"), row.get("agent"), row.get("model"),
                row.get("input_tokens", 0), row.get("output_tokens", 0),
                row.get("cache_read_tokens", 0), row.get("cache_write_tokens", 0),
                row.get("cost_usd", 0), row.get("ms"),
                row.get("browser_task_id"), row.get("provider_response_id"), row["measured"],
                row["web_search_calls"], row["tool_cost_usd"],
                row["reasoning_tokens"], row["cache_write_12h_tokens"], row["image_input_tokens"],
                row["image_cache_read_tokens"], row["operation"], row["outcome"], row["retries"],
            ),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def usage_for_assignment(assignment_id: str) -> dict:
    """Totals for one artifact: calls, tokens, cost, and a per-agent breakdown."""
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT agent, model, COUNT(*) AS calls,
                      SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                      SUM(cache_read_tokens) AS cache_read_tokens,
                      SUM(cost_usd) AS cost_usd, SUM(ms) AS ms
               FROM llm_usage WHERE assignment_id = %s::uuid
               GROUP BY agent, model ORDER BY agent, model""",
            (str(assignment_id),),
        )
        rows = [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()
    total = {
        "calls": sum(int(r["calls"]) for r in rows),
        "input_tokens": sum(int(r["input_tokens"] or 0) for r in rows),
        "output_tokens": sum(int(r["output_tokens"] or 0) for r in rows),
        "cache_read_tokens": sum(int(r["cache_read_tokens"] or 0) for r in rows),
        "cost_usd": round(float(sum(float(r["cost_usd"] or 0) for r in rows)), 6),
        "ms": int(sum(int(r["ms"] or 0) for r in rows)),
    }
    return {"assignment_id": str(assignment_id), "total": total, "by_agent": rows}
