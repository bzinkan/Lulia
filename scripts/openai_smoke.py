"""Live smoke test of the OpenAI backend: one fast-tier and one main-tier call.

    docker compose exec -e LLM_PROVIDER=openai -e LLM_USAGE_RECORD=0 api python scripts/openai_smoke.py

Costs well under a cent. Prints the model each Claude id mapped to, the reply, the
token counts and the time, so a wrong key, a model that refuses a parameter or a
missing credit shows up before a real sheet is made.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.lms_agents.tools import openai_backend as ob  # noqa: E402
from src.lms_agents.tools.claude_client import get_client, llm_provider, response_text  # noqa: E402
from src.lms_agents.tools.llm_usage import estimate_cost_usd  # noqa: E402

STATIC = "You write short, correct answers for a teacher's worksheet tool. " * 40  # > 1024 tokens with the rest


def main() -> int:
    print(f"provider: {llm_provider()}")
    if llm_provider() != "openai":
        print("Set LLM_PROVIDER=openai to run this check.")
        return 1
    client = get_client()
    ok = True
    for claude_id in ("claude-haiku-5-5", "claude-sonnet-5-5"):
        model = ob.map_model(claude_id)
        t0 = time.perf_counter()
        try:
            resp = client.messages.create(
                model=claude_id,
                max_tokens=1024,
                system=[{"type": "text", "text": STATIC, "cache_control": {"type": "ephemeral"}},
                        {"type": "text", "text": "Answer with JSON only."}],
                messages=[{"role": "user", "content": 'What is 7 x 8? Reply as {"answer": n}.'}],
            )
        except Exception as exc:  # noqa: BLE001
            print(f"{claude_id} -> {model}: FAILED {type(exc).__name__}: {exc}")
            ok = False
            continue
        secs = time.perf_counter() - t0
        u = resp.usage
        cost = estimate_cost_usd(model, u.input_tokens, u.output_tokens, u.cache_read_input_tokens)
        print(
            f"{claude_id} -> {resp.model}: {response_text(resp)!r} stop={resp.stop_reason} "
            f"in={u.input_tokens} cached={u.cache_read_input_tokens} out={u.output_tokens} "
            f"(reasoning {u.reasoning_tokens}) {secs:.1f}s ${cost:.5f}"
        )
    if ob._LEARNED:
        print(f"adjustments learned: {ob._LEARNED}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
