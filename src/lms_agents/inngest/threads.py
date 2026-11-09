"""Run blocking Inngest step bodies on a worker thread.

Inngest calls each step through ``POST /api/inngest`` inside the API process, on
the FastAPI event loop. The async ``step.run`` of the installed SDK (0.4.x)
calls the step callback directly (``transforms.maybe_await(handler(...))``), so
a callback that does synchronous work (crew code, Claude calls through the
shared client, psycopg2, boto3, subprocess) holds the loop for the whole step.
A 50 s generation step then stalls every other request the API is serving.

Passing a plain ``def`` to ``step.run`` does not help: it still runs on the
loop. Only a sync *function handler* goes to the SDK's thread pool, and that
would make every handler ``StepSync``-based. Instead, step bodies that block are
decorated with :func:`in_thread`, which turns them into coroutines that run the
body through :func:`asyncio.to_thread`. ``to_thread`` copies context variables,
so ``usage_context`` (llm_usage ids) set around or inside the body still reaches
the Claude calls.
"""
from __future__ import annotations

import asyncio
import functools
from typing import Any, Awaitable, Callable, TypeVar

T = TypeVar("T")


def in_thread(fn: Callable[..., T]) -> Callable[..., Awaitable[T]]:
    """Decorate a blocking step body so ``step.run`` awaits it on a worker thread."""

    @functools.wraps(fn)
    async def runner(*args: Any, **kwargs: Any) -> T:
        return await asyncio.to_thread(fn, *args, **kwargs)

    return runner
