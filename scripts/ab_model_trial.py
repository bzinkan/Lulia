"""
A/B one work order through the Assignment Crew under a given Sonnet-tier model.

Runs inside the api container (the crew needs the DB, KB, and Anthropic key):

  docker compose exec -T -e ANTHROPIC_SONNET_MODEL=claude-haiku-5-5  api python scripts/ab_model_trial.py
  docker compose exec -T -e ANTHROPIC_SONNET_MODEL=claude-sonnet-5-5 api python scripts/ab_model_trial.py

Pin the QA judge so one model scores every run (otherwise each model grades
itself): add -e ANTHROPIC_QA_MODEL=claude-sonnet-5-5 to both commands. Judge
calls are costed apart from generation calls in the output.

Prints one JSON object: elapsed seconds, per-model call/token counts with an
estimated cost, the QA Agent verdict, the quality-gate score, and every
question's text so topic drift is visible. Writes an assignment row for the
trial teacher it registers (dev database only). --state gives that teacher a
state_code so auto-matched standards come from one framework.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
import re
import sys
import time
import uuid

import httpx

sys.path.insert(0, "/app")
from src.lms_agents.tools import claude_client  # noqa: E402

PRICE_PER_MTOK = {  # input, output — platform.claude.com/docs/en/about-claude/pricing, 2026-11-07
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-haiku-4-5-20251001": (1.00, 5.00),
    "claude-sonnet-4-5-20250929": (3.00, 15.00),
}

calls: list[dict] = []
qa_trajectory: list[dict] = []  # one entry per QA round: score / approved / failed checks
_in_qa = False  # True while run_qa_agent runs, so judge calls are tagged
_orig_create = claude_client._Messages.create


def _recording_create(self, *args, **kwargs):
    provider, bare = claude_client.split_provider(kwargs.get("model"))
    if provider == "openai":  # handed to the OpenAI backend, which records it
        return _orig_create(self, *args, **kwargs)
    t = time.time()
    resp = _orig_create(self, *args, **kwargs)
    u = getattr(resp, "usage", None)
    calls.append({
        "model": bare,
        "input_tokens": getattr(u, "input_tokens", 0) or 0,
        "output_tokens": getattr(u, "output_tokens", 0) or 0,
        "seconds": round(time.time() - t, 2),
        "stop_reason": getattr(resp, "stop_reason", None),
        "agent": "qa" if _in_qa else "gen",
    })
    return resp


claude_client._Messages.create = _recording_create

# LLM_PROVIDER=openai: the same recorder around the OpenAI backend, keyed by the
# OpenAI model the Claude id was mapped to.
from src.lms_agents.tools import openai_backend  # noqa: E402
_orig_openai_create = openai_backend._OpenAIMessages.create


def _recording_openai_create(self, *args, **kwargs):
    if claude_client.split_provider(kwargs.get("model"))[0] == "anthropic":
        return _orig_openai_create(self, *args, **kwargs)  # recorded on the Claude side
    t = time.time()
    resp = _orig_openai_create(self, *args, **kwargs)
    u = resp.usage
    calls.append({
        "model": openai_backend.map_model(claude_client.split_provider(kwargs.get("model"))[1]),
        "input_tokens": u.input_tokens + u.cache_read_input_tokens,
        "output_tokens": u.output_tokens,
        "seconds": round(time.time() - t, 2),
        "stop_reason": resp.stop_reason,
        "agent": "qa" if _in_qa else "gen",
    })
    return resp


openai_backend._OpenAIMessages.create = _recording_openai_create


def _prices(model: str) -> tuple[float, float]:
    from src.lms_agents.config.pricing import llm_price_per_mtok
    return PRICE_PER_MTOK.get(model) or llm_price_per_mtok(model) or (0.0, 0.0)


def register_trial_teacher(api: str, state_code: str | None) -> str:
    src = open("/app/tests/test_tenant_isolation.py", encoding="utf-8").read()
    m = re.search(r'f"\{API\}(/api/v1/auth/[a-z_]+)"', src)
    reg = m.group(1) if m else "/api/v1/auth/register"
    r = httpx.post(f"{api}{reg}", timeout=30, json={
        "email": f"ab-trial-{uuid.uuid4().hex[:8]}@example.com", "password": "TestPass123", "name": "AB Trial",
        "state_code": state_code})
    r.raise_for_status()
    tok = r.json()["access_token"]
    me = httpx.get(f"{api}/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}, timeout=30)
    me.raise_for_status()
    body = me.json()
    return body.get("teacher_id") or body.get("id")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="Comparing fractions with unlike denominators")
    ap.add_argument("--subject", default="Math")
    ap.add_argument("--grade", default="4")
    ap.add_argument("--count", type=int, default=8)
    ap.add_argument("--template", default="worksheet")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--render", action="store_true", help="also run the Format Agent (may call Gemini)")
    ap.add_argument("--state", default=None, help="state_code for the trial teacher, e.g. OH")
    a = ap.parse_args()

    from src.lms_agents.crews import assignment_crew as ac
    from src.lms_agents.tools import pedagogy_director as pd
    from src.lms_agents.tools.content_quality_gate import score_assignment_payload

    _orig_qa = ac.run_qa_agent

    def _tagged_qa(*args, **kwargs):
        global _in_qa
        _in_qa = True
        try:
            out = _orig_qa(*args, **kwargs)
        finally:
            _in_qa = False
        qa_trajectory.append({
            "score": out.get("score"), "approved": out.get("approved"),
            "failed": [k for k, v in (out.get("checks") or {}).items()
                       if isinstance(v, dict) and v.get("pass") is False],
        })
        return out

    ac.run_qa_agent = _tagged_qa

    teacher_id = register_trial_teacher(a.api, (a.state or '').strip().upper() or None)
    prompt = f"{a.template.title()} for grade {a.grade} {a.subject} on {a.topic}: {a.count} questions"
    work_order = {
        "work_order_id": f"ABTRIAL-{os.urandom(4).hex()}",
        "class_id": None,
        "teacher_id": teacher_id,
        "output_template_id": a.template,
        "interactive_template_id": None,
        "topic": a.topic,
        "original_prompt": prompt,
        "subject": a.subject,
        "grade_level": str(a.grade),
        "standards_ids": [],
        "question_count": a.count,
        "difficulty_distribution": {"easy": 3, "medium": 4, "hard": 3},
        "has_kb_coverage": True,
    }

    t0 = time.time()
    error = None
    result: dict = {}
    try:
        result = ac.run_assignment_crew(work_order, skip_format=not a.render) or {}
    except Exception as e:  # report, don't crash the comparison
        error = f"{type(e).__name__}: {e}"
    elapsed = round(time.time() - t0, 1)

    by_model: dict[str, dict] = {}
    for c in calls:
        d = by_model.setdefault(c["model"], {"calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0, "max_tokens_hits": 0})
        d["calls"] += 1
        d["input_tokens"] += c["input_tokens"]
        d["output_tokens"] += c["output_tokens"]
        d["seconds"] = round(d["seconds"] + c["seconds"], 1)
        d["max_tokens_hits"] += 1 if c["stop_reason"] == "max_tokens" else 0
    total_cost = 0.0
    for model, d in by_model.items():
        pin, pout = _prices(model)
        d["est_cost_usd"] = round(d["input_tokens"] / 1e6 * pin + d["output_tokens"] / 1e6 * pout, 4)
        total_cost += d["est_cost_usd"]

    def _cost(c: dict) -> float:
        pin, pout = _prices(c["model"])
        return c["input_tokens"] / 1e6 * pin + c["output_tokens"] / 1e6 * pout

    judge_cost = sum(_cost(c) for c in calls if c["agent"] == "qa")
    gen_cost = sum(_cost(c) for c in calls if c["agent"] == "gen")

    content = result.get("content") or {}
    questions = content.get("questions") if isinstance(content, dict) else None
    questions = questions or result.get("questions") or []
    qa = result.get("qa_report") or {}
    gate = None
    try:
        gate = score_assignment_payload({**result, "questions": questions}) if result else None
    except Exception as e:
        gate = {"error": f"{type(e).__name__}: {e}"}

    # Same stems the Curriculum Agent matches on ("comparing" -> "compar", so
    # "Compare 3/4 and 2/3" counts); whole-word matching missed those.
    from src.lms_agents.tools.standards_match import match_stems
    # Five-letter prefixes so "comparing" also catches "Compare"/"comparison".
    stems = [s[:5] if len(s) >= 6 else s for s in match_stems(a.topic)]
    on_topic = sum(1 for q in questions if any(s in json.dumps(q).lower() for s in stems))

    print(json.dumps({
        "sonnet_tier_model": ac.SONNET,
        "pedagogy_model": pd.SONNET,
        "qa_model": ac.QA_MODEL,
        "trial_state": a.state,
        "elapsed_seconds": elapsed,
        "error": error,
        "llm_calls": by_model,
        "est_total_cost_usd": round(total_cost, 4),
        "est_generation_cost_usd": round(gen_cost, 4),
        "est_judge_cost_usd": round(judge_cost, 4),
        "qa_rounds": sum(1 for c in calls if c["agent"] == "qa"),
        "qa_trajectory": qa_trajectory,
        "difficulty_required": work_order.get("difficulty_distribution"),
        "difficulty_labels": dict(Counter(str(q.get("difficulty")) for q in questions if isinstance(q, dict))),
        "visual_types": dict(Counter(
            (q.get("visual") or {}).get("type", "none") if isinstance(q, dict) and isinstance(q.get("visual"), (dict, type(None))) else "?"
            for q in questions)),
        "scaffolds_present": sorted((content.get("scaffolds") or {}).keys()) if isinstance(content, dict) else [],
        "qa_approved": qa.get("approved"),
        "qa_score": qa.get("score"),
        "qa_failed_checks": [k for k, v in (qa.get("checks") or {}).items() if isinstance(v, dict) and v.get("pass") is False],
        "quality_gate": {k: gate.get(k) for k in ("score", "passed", "status", "issues") if isinstance(gate, dict) and k in gate} if gate else None,
        "question_count": len(questions),
        "questions_mentioning_topic": on_topic,
        "questions": [str((q.get("question_text") if isinstance(q, dict) else q))[:110] for q in questions],
        "questions_full": [str((q.get("question_text") if isinstance(q, dict) else q)) for q in questions],
    }, indent=1, default=str))


if __name__ == "__main__":
    main()
