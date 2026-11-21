"""OpenAI backend behind the shared LLM client (LLM_PROVIDER=openai).

Offline: a fake OpenAI client records the Responses API request and returns a
canned response, so these tests check the translation both ways without a key.
"""
from __future__ import annotations

import pytest

from src.lms_agents.tools import openai_backend as ob
from src.lms_agents.tools.claude_client import get_client, llm_api_key, llm_provider, response_text
from src.lms_agents.tools.llm_usage import estimate_cost_usd
from src.lms_agents.config.pricing import llm_cached_input_per_mtok, llm_price_per_mtok


class FakeResponses:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def create(self, **params):
        self.calls.append(params)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeOpenAI:
    def __init__(self, replies):
        self.responses = FakeResponses(replies)


class BadRequest(Exception):
    status_code = 400


def _text_reply(text="ok", status="completed", reason=None, in_tok=1200, cached=1024, out_tok=50):
    return {
        "id": "resp_1",
        "model": "gpt-6.2-sol",
        "status": status,
        "incomplete_details": {"reason": reason} if reason else None,
        "output": [
            {"type": "reasoning", "summary": []},
            {"type": "message", "content": [{"type": "output_text", "text": text}]},
        ],
        "usage": {
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "input_tokens_details": {"cached_tokens": cached},
            "output_tokens_details": {"reasoning_tokens": 10},
        },
    }


def _messages(replies):
    return ob._OpenAIMessages(FakeOpenAI(replies))


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ("OPENAI_MAIN_MODEL", "OPENAI_FAST_MODEL", "OPENAI_REASONING_EFFORT",
                "OPENAI_REASONING_HEADROOM", "LLM_PROVIDER"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_USAGE_RECORD", "0")
    ob._LEARNED.clear()
    yield
    ob._LEARNED.clear()


def test_claude_ids_map_by_tier_and_openai_ids_pass_through(monkeypatch):
    assert ob.map_model("claude-haiku-5-5") == "gpt-6-luna"
    assert ob.map_model("claude-sonnet-5-5") == "gpt-6.2-sol"
    assert ob.map_model("claude-sonnet-4-6") == "gpt-6.2-sol"
    assert ob.map_model("gpt-6.1-terra") == "gpt-6.1-terra"
    monkeypatch.setenv("OPENAI_MAIN_MODEL", "gpt-6.1-terra")
    assert ob.map_model("claude-sonnet-5-5") == "gpt-6.1-terra"


def test_cached_system_block_becomes_instructions_and_cache_key():
    params = ob.build_request({
        "model": "claude-sonnet-5-5",
        "max_tokens": 4096,
        "system": [
            {"type": "text", "text": "STATIC RULES", "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": "dynamic part"},
        ],
        "messages": [{"role": "user", "content": "write a sheet"}],
        "extra_body": {"thinking": {"type": "between_tools"}},
    })
    assert params["instructions"] == "STATIC RULES\n\ndynamic part"
    assert params["prompt_cache_key"].startswith("lulia-")
    assert params["store"] is False
    assert "extra_body" not in params  # the Claude-only thinking switch is dropped
    assert params["input"] == [{"role": "user", "content": "write a sheet"}]
    # Same static block, different dynamic part: same cache key.
    other = ob.build_request({
        "model": "claude-sonnet-5-5", "max_tokens": 10,
        "system": [{"type": "text", "text": "STATIC RULES", "cache_control": {"type": "ephemeral"}},
                   {"type": "text", "text": "another class"}],
        "messages": [{"role": "user", "content": "x"}],
    })
    assert other["prompt_cache_key"] == params["prompt_cache_key"]


def test_effort_and_budget_per_model(monkeypatch):
    sol = ob.build_request({"model": "claude-sonnet-5-5", "max_tokens": 4096, "temperature": 0,
                            "messages": [{"role": "user", "content": "x"}]})
    assert sol["reasoning"] == {"effort": "low"}
    assert sol["max_output_tokens"] == 4096 + 8192
    assert "temperature" not in sol  # reasoning models refuse sampling parameters

    luna = ob.build_request({"model": "claude-haiku-5-5", "max_tokens": 1024, "temperature": 0,
                             "messages": [{"role": "user", "content": "x"}]})
    assert luna["reasoning"] == {"effort": "none"}
    assert luna["max_output_tokens"] == 1024
    assert luna["temperature"] == 0

    monkeypatch.setenv("OPENAI_REASONING_EFFORT", "medium")
    monkeypatch.setenv("OPENAI_REASONING_HEADROOM", "2000")
    luna_med = ob.build_request({"model": "claude-haiku-5-5", "max_tokens": 1024,
                                 "messages": [{"role": "user", "content": "x"}]})
    assert luna_med["reasoning"] == {"effort": "medium"}
    assert luna_med["max_output_tokens"] == 3024


def test_image_block_becomes_input_image():
    params = ob.build_request({
        "model": "claude-sonnet-5-5", "max_tokens": 2048,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "QUJD"}},
            {"type": "text", "text": "Extract the answers."},
        ]}],
    })
    parts = params["input"][0]["content"]
    assert parts[0] == {"type": "input_image", "image_url": "data:image/jpeg;base64,QUJD", "detail": "auto"}
    assert parts[1] == {"type": "input_text", "text": "Extract the answers."}


def test_text_reply_usage_and_response_text():
    msgs = _messages([_text_reply("hello")])
    resp = msgs.create(model="claude-sonnet-5-5", max_tokens=100,
                       messages=[{"role": "user", "content": "hi"}])
    assert response_text(resp) == "hello"
    assert resp.stop_reason == "end_turn"
    # Anthropic counts cache reads apart from input; OpenAI includes them.
    assert resp.usage.input_tokens == 1200 - 1024
    assert resp.usage.cache_read_input_tokens == 1024
    assert resp.usage.output_tokens == 50


def test_truncated_reply_reports_max_tokens():
    msgs = _messages([_text_reply("{\"questions\": [", status="incomplete", reason="max_output_tokens")])
    resp = msgs.create(model="claude-haiku-5-5", max_tokens=100, messages=[{"role": "user", "content": "x"}])
    assert resp.stop_reason == "max_tokens"


def test_tools_round_trip_as_tool_use_blocks():
    reply = {
        "id": "resp_2", "model": "gpt-6.2-sol", "status": "completed",
        "output": [{"type": "function_call", "call_id": "call_1", "name": "find_assignment",
                    "arguments": "{\"query\": \"fractions\"}"}],
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }
    msgs = _messages([reply])
    resp = msgs.create(
        model="claude-sonnet-5-5", max_tokens=1024, system="assistant",
        messages=[{"role": "user", "content": "find my fractions sheet"}],
        tools=[{"name": "find_assignment", "description": "Search",
                "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}}}],
    )
    sent = msgs._client.responses.calls[0]
    assert sent["tools"][0]["type"] == "function"
    assert sent["tools"][0]["name"] == "find_assignment"
    assert sent["tools"][0]["parameters"]["properties"]["query"]["type"] == "string"
    assert resp.stop_reason == "tool_use"
    block = resp.content[0]
    assert (block.type, block.name, block.input) == ("tool_use", "find_assignment", {"query": "fractions"})


def test_refused_effort_is_retried_and_remembered():
    msgs = _messages([
        BadRequest("Unsupported value: 'reasoning.effort' does not support 'none' with this model."),
        _text_reply("ok"),
        _text_reply("again"),
    ])
    resp = msgs.create(model="gpt-7-test", max_tokens=100, messages=[{"role": "user", "content": "x"}])
    assert response_text(resp) == "ok"
    first, second = msgs._client.responses.calls[:2]
    assert first["reasoning"] == {"effort": "none"}
    assert second["reasoning"] == {"effort": "low"}
    assert second["max_output_tokens"] == 100 + 8192
    msgs.create(model="gpt-7-test", max_tokens=100, messages=[{"role": "user", "content": "x"}])
    assert msgs._client.responses.calls[2]["reasoning"] == {"effort": "low"}  # learned, no failed call


def test_other_errors_are_raised():
    msgs = _messages([BadRequest("Invalid 'input': something else")])
    with pytest.raises(BadRequest):
        msgs.create(model="claude-haiku-5-5", max_tokens=10, messages=[{"role": "user", "content": "x"}])


def test_get_client_follows_llm_provider(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-test")
    assert llm_provider() == "anthropic"
    assert llm_api_key() == "sk-ant-test"
    assert not isinstance(get_client(api_key="sk-ant-test"), ob.OpenAIMessagesClient)

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert llm_provider() == "openai"
    assert llm_api_key() == "sk-proj-test"
    client = get_client(api_key="sk-ant-test")  # an old call site passing the Anthropic key
    assert isinstance(client, ob.OpenAIMessagesClient)
    assert client.raw.api_key == "sk-proj-test"
    # A caller can still ask for one provider by name.
    assert not isinstance(get_client(api_key="sk-ant-test", provider="anthropic"), ob.OpenAIMessagesClient)


class _FakeMessages:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return "delegated"


def test_anthropic_prefix_keeps_one_step_on_claude(monkeypatch):
    from src.lms_agents.tools import claude_client

    fake = _FakeMessages()
    monkeypatch.setattr(ob, "_ANTHROPIC_MESSAGES", fake)
    msgs = _messages([])  # no OpenAI reply queued: the call must not reach OpenAI
    out = msgs.create(model="anthropic:claude-sonnet-5-5", max_tokens=10,
                      messages=[{"role": "user", "content": "judge this"}])
    assert out == "delegated"
    assert fake.calls[0]["model"] == "claude-sonnet-5-5"
    assert msgs._client.responses.calls == []
    assert claude_client.split_provider("openai:gpt-6.2-sol") == ("openai", "gpt-6.2-sol")
    assert claude_client.split_provider("claude-haiku-5-5") == (None, "claude-haiku-5-5")


def test_openai_prefix_sends_one_step_to_openai_under_claude(monkeypatch):
    from src.lms_agents.tools import claude_client

    fake = _FakeMessages()
    monkeypatch.setattr(claude_client, "_OPENAI_MESSAGES", fake)
    inner = _FakeMessages()
    out = claude_client._Messages(inner).create(model="openai:gpt-6.1-terra", max_tokens=10,
                                                messages=[{"role": "user", "content": "x"}])
    assert out == "delegated"
    assert fake.calls[0]["model"] == "gpt-6.1-terra"
    assert inner.calls == []
    # An explicit anthropic: prefix is just stripped on the Claude side.
    claude_client._Messages(inner).create(model="anthropic:claude-haiku-5-5", max_tokens=10,
                                          messages=[{"role": "user", "content": "x"}])
    assert inner.calls[0]["model"] == "claude-haiku-5-5"


def test_openai_prices_and_cached_input():
    assert llm_price_per_mtok("gpt-6.2-sol") == (2.00, 10.00)
    assert llm_price_per_mtok("gpt-6-luna-2026-10-01") == (0.10, 0.50)
    assert llm_cached_input_per_mtok("gpt-6.2-sol") == 0.10
    assert llm_cached_input_per_mtok("claude-sonnet-5-5") is None
    # 1M fresh input + 1M cached input on Sol: $2.00 + $0.10.
    assert estimate_cost_usd("gpt-6.2-sol", 1_000_000, 0, cache_read_tokens=1_000_000) == pytest.approx(2.10)
    # Claude keeps its 10% cache-read rule.
    assert estimate_cost_usd("claude-sonnet-5-5", 0, 0, cache_read_tokens=1_000_000) == pytest.approx(0.20)
