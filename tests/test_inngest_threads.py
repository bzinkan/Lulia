"""Durable generation steps must not hold the API's event loop.

Inngest calls every step through POST /api/inngest inside the API process. The
SDK's async ``step.run`` calls the step callback directly, so a blocking body
written as ``async def`` stalls every other request for the step's whole
duration (50 s for a Content Agent attempt). These tests drive the real
``assignment_generation`` handler with a fake ``step`` and blocking fakes of the
crew phases, and check that the loop keeps ticking, each phase runs on a worker
thread, and ``usage_context`` still reaches the phases that call Claude.
"""
from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace

from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools.llm_usage import current_context, usage_context

BLOCK_S = 0.2
TICK_S = 0.01


class _FakeStep:
    """Runs each step body once, the way the SDK does on a first execution."""

    def __init__(self):
        self.ran: list[str] = []

    async def run(self, step_id, handler, *args):
        self.ran.append(step_id)
        out = handler(*args)
        if asyncio.iscoroutine(out):
            out = await out
        return out

    async def sleep(self, *_a, **_kw):
        return None


async def _ticks_while(coro) -> tuple[object, int]:
    """Await ``coro`` while a ticker counts how often the loop got control."""
    ticks = 0
    done = asyncio.Event()

    async def ticker():
        nonlocal ticks
        while not done.is_set():
            ticks += 1
            await asyncio.sleep(TICK_S)

    t = asyncio.create_task(ticker())
    try:
        result = await coro
    finally:
        done.set()
        await t
    return result, ticks


def test_in_thread_runs_off_the_loop_and_keeps_context():
    seen = {}

    @in_thread
    def body(x):
        seen["thread"] = threading.get_ident()
        seen["ctx"] = current_context()
        time.sleep(BLOCK_S)
        return x * 2

    async def main():
        seen["loop_thread"] = threading.get_ident()
        with usage_context(assignment_id="a-1", agent="content"):
            return await _ticks_while(body(21))

    result, ticks = asyncio.run(main())
    assert result == 42
    assert seen["thread"] != seen["loop_thread"]
    assert seen["ctx"] == {"assignment_id": "a-1", "agent": "content"}
    # A blocked loop would tick once; a free one ticks roughly BLOCK_S / TICK_S times.
    assert ticks >= 5


def test_assignment_generation_steps_do_not_block_the_loop(monkeypatch):
    from src.lms_agents.inngest import ownership
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.inngest.functions.assignment_generation import assignment_generation
    from src.lms_agents.tools import credit_manager

    calls: list[tuple[str, int, dict]] = []
    stages: list[str | None] = []

    def blocking(name, value):
        def fake(*_a, **_kw):
            calls.append((name, threading.get_ident(), current_context()))
            time.sleep(BLOCK_S)
            return value
        return fake

    monkeypatch.setattr(credit_manager, "credits_enforced", lambda: False)
    monkeypatch.setattr(ownership, "verified_owner", lambda *_: "00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(crew, "set_stage", lambda _aid, stage: stages.append(stage))
    monkeypatch.setattr(crew, "prepare_generation", blocking("prepare", {
        "curriculum_output": {"standards_source": "selected"},
        "pedagogy_brief": None, "teacher_style": None, "max_qa_retries": 0,
    }))
    monkeypatch.setattr(crew, "run_one_attempt", blocking("attempt", {
        "content": {"questions": []}, "rubric": {}, "qa": {"score": 95}, "work_order": None,
    }))
    monkeypatch.setattr(crew, "qa_verdict_passes", lambda *_a, **_kw: True)
    monkeypatch.setattr(crew, "render_format_view", blocking("format", {
        "student_html": "<p>s</p>", "answer_key_html": "<p>k</p>", "renderer": "python",
    }))
    monkeypatch.setattr(crew, "finalize_assignment", blocking("store", {"ok": True}))

    ctx = SimpleNamespace(event=SimpleNamespace(data={
        "assignment_id": "aid-1",
        "work_order": {"teacher_id": "t-1", "work_order_id": "wo-1"},
    }))
    step = _FakeStep()

    async def main():
        loop_thread = threading.get_ident()
        result, ticks = await _ticks_while(assignment_generation._handler(ctx=ctx, step=step))
        return loop_thread, result, ticks

    loop_thread, result, ticks = asyncio.run(main())

    assert result == {"assignment_id": "aid-1", "status": "complete"}
    assert step.ran == ["charge-credits", "prepare", "attempt-1", "format-student", "format-key", "store"]
    assert [c[0] for c in calls] == ["prepare", "attempt", "format", "format", "store"]
    assert all(thread != loop_thread for _, thread, _ in calls)
    # Five 0.2 s phases: a free loop ticks ~100 times, a blocked one a handful.
    assert ticks >= 5 * BLOCK_S / TICK_S / 2
    assert stages == ["brief", "writing", "rendering"]
    by_name = {name: ctx for name, _, ctx in calls}
    for phase in ("prepare", "attempt"):
        assert by_name[phase].get("assignment_id") == "aid-1"
        assert by_name[phase].get("teacher_id") == "t-1"
