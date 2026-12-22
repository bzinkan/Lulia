"""Offline checks for model isolation and list-price accounting."""
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import image_usage, llm_usage, openai_backend
from src.lms_agents.tools.admin_metrics import _allowance
from src.lms_agents.tools.model_roles import ADVANCED, COMPLEX, EDUCATION, FAST, IMAGE, ROUTINE, model_for


@pytest.fixture
def rows(monkeypatch):
    saved = []
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")
    monkeypatch.setattr(llm_usage, "_insert", saved.append)
    return saved


def test_routing_roles_and_explicit_checker(monkeypatch):
    for role in ("MAIN", "FAST", "WRITER", "QA", "ROUTINE", "INTENT", "VISUAL_PLANNING"):
        monkeypatch.delenv(f"OPENAI_{role}_MODEL", raising=False)
    assert model_for("intent") == FAST and model_for("writer") == EDUCATION
    assert model_for("qa") == COMPLEX and model_for("visual_planning") == ADVANCED
    monkeypatch.setenv("OPENAI_WRITER_MODEL", ADVANCED)
    assert model_for("writer") == ADVANCED and model_for("qa") == COMPLEX
    assert openai_backend.default_effort(ADVANCED) == "low"
    for value in ("anthropic:claude-sonnet-5-5", "gpt-9-unknown", COMPLEX, COMPLEX + "-2026-12-01"):
        monkeypatch.setenv("OPENAI_WRITER_MODEL", value)
        with pytest.raises(ValueError):
            model_for("writer")
    monkeypatch.setenv("OPENAI_QA_MODEL", ADVANCED)
    assert model_for("writer") == COMPLEX + "-2026-12-01"
    assert model_for("qa") == ADVANCED


def test_usage_separates_cache_writes_and_reasoning(rows):
    def create(**kwargs):
        assert kwargs["store"] is False
        return {"id": "test", "output": [], "usage": {
            "input_tokens": 250, "input_tokens_details": {
                "cached_tokens": 80, "cache_write_tokens": 70,
                "cache_write_tokens_details": {"ttl_12h_tokens": 20}},
            "output_tokens": 90, "output_tokens_details": {"reasoning_tokens": 40}}}

    client = openai_backend._OpenAIMessages(SimpleNamespace(responses=SimpleNamespace(create=create)))
    with llm_usage.usage_context(agent="qa"):
        client.create(model=ADVANCED, messages=[{"role": "user", "content": "hello"}], max_tokens=100)
    row, = rows
    assert row["input_tokens"] == 100 and row["reasoning_tokens"] == 40 and row["output_tokens"] == 90
    assert row["cache_write_tokens"] == 70 and row["cache_write_12h_tokens"] == 20
    assert row["operation"] == "verification" and row["measured"]
    assert row["cost_usd"] == pytest.approx((8 * 100 + 0.4 * 80 + 10 * 50 + 20 * 20 + 40 * 90) / 1e6)
    assert llm_usage.estimate_cost_usd(ADVANCED, 272000, 1, 1) == pytest.approx((16 * 272000 + 60 + .8) / 1e6)


def test_sunburst_review_and_edit_counted_once(rows):
    def reply(**kwargs):
        return SimpleNamespace(usage={"input_tokens": 150, "output_tokens": 400,
                                     "input_tokens_details": {"image_tokens": 100, "text_tokens": 50}})
    with image_usage.image_review(0):
        image_usage.image_call(reply, "image_generate", model=IMAGE, prompt="private")
    with image_usage.image_review(1) as verdict:
        image_usage.image_call(reply, "image_edit", model=IMAGE, image=b"private")
        verdict.accepted = True
    assert [(row["operation"], row["outcome"], row["retries"]) for row in rows] == [
        ("image_generate", "rejected", 0), ("image_edit", "completed", 1)]
    assert "private" not in repr(rows)
    for row in rows:
        assert row["measured"] and row["cost_usd"] == pytest.approx((100 * 8 + 50 * 5 + 400 * 30) / 1e6)


def test_failures_and_incomplete_usage_never_claim_free_calls(rows, monkeypatch):
    image_usage.image_call(lambda **kw: SimpleNamespace(), "image_generate", model=IMAGE)
    with pytest.raises(RuntimeError):
        def fail(**kw):
            raise RuntimeError("provider details")
        image_usage.image_call(fail, "image_edit", model=IMAGE)
    assert len(rows) == 2 and not any(r["measured"] for r in rows)
    assert rows[-1]["outcome"] == "failed"
    monkeypatch.setenv("OPENAI_ALLOWANCE_USD", "500")
    assert _allowance(300, 2)["estimated_remaining_usd"] is None
    assert _allowance(300, 0)["estimated_remaining_usd"] == 200
    monkeypatch.setenv("OPENAI_ALLOWANCE_USD", "nan")
    assert _allowance(300, 0)["estimated_remaining_usd"] is None


def test_image_client_rejects_cross_provider_keys_and_leaves_retry_to_review(monkeypatch):
    from src.lms_agents.tools import claude_client
    monkeypatch.setenv("OPENAI_API_KEY", "sk-ant-test")
    with pytest.raises(ValueError):
        image_usage.get_image_client(timeout=60)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(claude_client, "get_client", lambda **kwargs: SimpleNamespace(raw=kwargs))
    client = image_usage.get_image_client(timeout=90)
    assert client["max_retries"] == 0 and client["timeout"] == 90


def test_sunburst_cached_inputs_use_their_own_modality_rates(rows):
    response = {"usage": {"input_tokens": 300, "input_tokens_details": {
        "text_tokens": 100, "image_tokens": 200, "cached_tokens": 50,
        "cached_tokens_details": {"image_tokens": 35}}, "output_tokens": 100}}
    image_usage.image_call(lambda **kwargs: response, "image_edit", model=IMAGE)
    row, = rows
    expected = (85 * 5 + 15 * 1.25 + 165 * 8 + 35 * 2 + 100 * 30) / 1e6
    assert row["measured"] and row["cost_usd"] == pytest.approx(expected)
    del response["usage"]["input_tokens_details"]["cached_tokens_details"]
    image_usage.image_call(lambda **kwargs: response, "image_edit", model=IMAGE)
    assert not rows[-1]["measured"]
