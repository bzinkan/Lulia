"""Meter image requests and record the verdict after an optional visual review."""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from types import SimpleNamespace

from src.lms_agents.config.pricing import image_price_per_mtok
from src.lms_agents.tools.llm_usage import record


def image_enabled() -> bool:
    from src.lms_agents.tools.claude_client import llm_api_key
    # A text-only client (including a test double) must never enable painting.
    return bool(os.getenv("OPENAI_API_KEY") and llm_api_key())


def get_image_client(*, timeout: int):
    """One metered attempt per call. Explicit picture reviews handle retries."""
    from src.lms_agents.tools.claude_client import get_client, llm_api_key
    key = llm_api_key()
    if not key:
        raise ValueError("An OpenAI image key is required")
    return get_client(api_key=key, timeout=timeout, max_retries=0).raw


def image_cost_usd(model: str, usage: dict) -> float | None:
    rates = image_price_per_mtok(model)
    if not rates:
        return None
    text, cached_text, image, cached_image, output = rates
    return (
        (usage["input_tokens"] - usage["image_input_tokens"]) * text
        + (usage["cache_read_tokens"] - usage["image_cache_read_tokens"]) * cached_text
        + usage["image_input_tokens"] * image
        + usage["image_cache_read_tokens"] * cached_image
        + usage["output_tokens"] * output
    ) / 1_000_000


def _count(obj, field, default=None):
    n = obj.get(field, default) if isinstance(obj, dict) else getattr(obj, field, default)
    return n if type(n) is int and n >= 0 else None


def _details(obj, field):
    return obj.get(field) if isinstance(obj, dict) else getattr(obj, field, None)


def _normalize(response):
    usage = _details(response, "usage")
    details = _details(usage, "input_tokens_details")
    images = _count(details, "image_tokens")
    text = _count(details, "text_tokens")
    cached = _count(details, "cached_tokens", 0)
    cached_images = _count(_details(details, "cached_tokens_details"), "image_tokens", 0 if not cached else None)
    output = _count(usage, "output_tokens")
    valid = (None not in (text, images, cached, cached_images, output)
             and _count(usage, "input_tokens") == text + images
             and cached_images <= images and 0 <= cached - cached_images <= text
             and _count(_details(usage, "output_tokens_details"), "text_tokens", 0) == 0)
    # Never assume a price when usage or the modality split is missing.
    tokens = SimpleNamespace(
        input_tokens=max(0, (text or 0) + (images or 0) - (cached or 0)),
        output_tokens=output or 0, cache_read_input_tokens=cached or 0,
        image_input_tokens=max(0, (images or 0) - (cached_images or 0)),
        image_cache_read_tokens=cached_images or 0,
    )
    return SimpleNamespace(usage=tokens, id=_details(response, "id")), valid


@dataclass
class _Review:
    retry: int
    accepted: bool = False
    pending: dict | None = None


_review: ContextVar[_Review | None] = ContextVar("image_review", default=None)


@contextmanager
def image_review(retry: int):
    """Scope a single picture attempt. Cache hits make no provider calls."""
    review = _Review(retry)
    token = _review.set(review)
    try:
        yield review
    finally:
        _review.reset(token)
        if review.pending:
            record(**review.pending, outcome="completed" if review.accepted else "rejected")


def image_call(fn, operation: str, *, model: str, **kwargs):
    """Log metadata only. Never retain a prompt, image, URL or provider error."""
    review = _review.get()
    start = time.perf_counter()
    response = None
    try:
        response = fn(model=model, **kwargs)
        return response
    finally:
        normalized, valid = _normalize(response)
        fields = dict(resp=normalized, model=model, ms=int(1000 * (time.perf_counter() - start)),
                      operation=operation, retries=int(bool(review and review.retry)), usage_reported=valid)
        if review and response is not None:
            review.pending = fields
        else:
            record(**fields, outcome="failed" if response is None else "completed")
