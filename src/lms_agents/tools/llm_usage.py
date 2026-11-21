"""Per-call LLM usage recording (Phase 0 of docs/CHAT_FIRST_PLAN.md).

Every Claude call goes through ``claude_client.get_client()``; its ``messages.create``
wrapper hands the response to :func:`record`, which writes one ``llm_usage`` row per
call: model, tokens (input / output / cache read / cache write), the estimated cost
from ``config/pricing.LLM_PRICES_PER_MTOK``, latency, and whatever context the caller
attached with :func:`usage_context` (agent name, assignment_id, thread_id, teacher_id,
work_order_id). Cost per artifact is then a SQL query, not an estimate.

Recording is best effort: it never raises into the caller, and ``LLM_USAGE_RECORD=0``
turns it off (tests without a database, offline scripts).
"""
from __future__ import annotations

import contextvars
import logging
import os
import uuid
from contextlib import contextmanager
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
) -> float:
    """List-price estimate. Cache reads bill at the model's listed cached-input
    price (OpenAI), else at 10% of input; cache writes at 125% (Claude only)."""
    from src.lms_agents.config.pricing import llm_cached_input_per_mtok, llm_price_per_mtok

    prices = llm_price_per_mtok(model)
    if not prices:
        return 0.0
    in_price, out_price = prices
    cached_price = llm_cached_input_per_mtok(model)
    if cached_price is None:
        cached_price = in_price * 0.10
    total = (
        input_tokens * in_price
        + output_tokens * out_price
        + cache_read_tokens * cached_price
        + cache_write_tokens * in_price * 1.25
    )
    return total / 1_000_000


def usage_from_response(resp: Any) -> dict | None:
    """Token counts from an anthropic Messages response (None for streams/no usage)."""
    usage = getattr(resp, "usage", None)
    if usage is None:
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
    model_id = model or getattr(resp, "model", None) or ""
    row = {
        **usage,
        "model": model_id,
        "agent": ctx.get("agent"),
        "assignment_id": _uuid_or_none(ctx.get("assignment_id")),
        "thread_id": _uuid_or_none(ctx.get("thread_id")),
        "teacher_id": _uuid_or_none(ctx.get("teacher_id")),
        "work_order_id": (str(ctx["work_order_id"])[:120] if ctx.get("work_order_id") else None),
        "ms": ms,
    }
    row["cost_usd"] = round(
        estimate_cost_usd(
            model_id, row["input_tokens"], row["output_tokens"],
            row["cache_read_tokens"], row["cache_write_tokens"],
        ),
        6,
    )
    try:
        _insert(row)
    except Exception as exc:  # noqa: BLE001 - bookkeeping must never break a generation
        log.warning(f"[LLM usage] not recorded ({exc})")
    log.info(
        f"[LLM usage] {row['agent'] or '-'} {model_id} in={row['input_tokens']} "
        f"out={row['output_tokens']} cache_read={row['cache_read_tokens']} "
        f"cache_write={row['cache_write_tokens']} cost=${row['cost_usd']:.4f} ms={ms}"
    )
    return row


def _insert(row: dict) -> None:
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO llm_usage
               (assignment_id, thread_id, teacher_id, work_order_id, agent, model,
                input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, ms)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                row.get("assignment_id"), row.get("thread_id"), row.get("teacher_id"),
                row.get("work_order_id"), row.get("agent"), row.get("model"),
                row.get("input_tokens", 0), row.get("output_tokens", 0),
                row.get("cache_read_tokens", 0), row.get("cache_write_tokens", 0),
                row.get("cost_usd", 0), row.get("ms"),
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
