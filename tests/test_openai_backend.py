"""OpenAI backend behind the shared LLM client.

Offline: a fake OpenAI client records the Responses API request and returns a
canned response, so these tests check the translation both ways without a key.
"""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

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
    assert ob.map_model("claude-sonnet-5-5") == "gpt-6.1-terra"
    assert ob.map_model("claude-sonnet-4-6") == "gpt-6.1-terra"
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
    sol = ob.build_request({"model": "gpt-6.2-sol", "max_tokens": 4096, "temperature": 0,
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
    assert response_text(resp) == ""
    assert response_text(resp, allow_truncated=True) == '{"questions": ['


@pytest.mark.parametrize("status, reason, item_status, outcome", [
    ("failed", None, "completed", "failed"),
    ("cancelled", None, "completed", "failed"),
    ("incomplete", "max_output_tokens", "completed", "failed"),
    ("incomplete", "content_filter", "completed", "rejected"),
    ("incomplete", None, "completed", "failed"),
    ("completed", None, "incomplete", "failed"),
    ("completed", "refusal", "completed", "rejected"),
])
def test_unsuccessful_response_charges_usage_but_never_runs_tools(monkeypatch, status, reason, item_status, outcome):
    from src.lms_agents.tools import llm_usage, lulia_ask

    rows = []
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")
    monkeypatch.setattr(llm_usage, "_insert", rows.append)
    monkeypatch.setattr(lulia_ask, "_context", lambda _: (lulia_ask.Roster([]), date(2026, 12, 18)))
    monkeypatch.setattr(lulia_ask, "load_history", lambda _: (None, []))
    monkeypatch.setattr(lulia_ask, "_take_call", lambda *_: True)
    monkeypatch.setattr(lulia_ask, "_give_call", lambda *_: pytest.fail("refunded a returned call"))
    monkeypatch.setattr(lulia_ask.feature_flags, "browser_assistant_enabled", lambda _: False)
    monkeypatch.setattr(lulia_ask, "run_tool", lambda *_: pytest.fail("unsafe tool dispatch"))
    monkeypatch.setattr(lulia_ask, "_save_history", lambda *_: pytest.fail("saved partial answer"))
    reply = _text_reply("A partial answer", status=status, reason=reason)
    if reason == "refusal":
        reply["output"][1]["content"].append({"type": "refusal", "refusal": "Declined"})
    reply["output"].append({"type": "function_call", "status": item_status, "call_id": "call_1",
                            "name": "waiting_list", "arguments": "{}"})
    assert not any(b.type == "tool_use" for b in ob.to_message(reply, "gpt-6-luna").content)
    client = SimpleNamespace(messages=_messages([reply]))
    assert lulia_ask.ask("fictional", "What is waiting?", client=client)["answer"] == lulia_ask.TROUBLE
    row, = rows
    assert row["outcome"] == outcome and row["measured"] and row["cost_usd"] > 0
    assert row["cache_read_tokens"] == 1024 and row["output_tokens"] == 50 and row["reasoning_tokens"] == 10


def test_truncated_valid_json_cannot_pass_as_a_qa_verdict(monkeypatch):
    from src.lms_agents.crews.assignment_crew import _call_claude
    from src.lms_agents.tools import llm_usage

    rows = []
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")
    monkeypatch.setattr(llm_usage, "_insert", rows.append)
    reply = _text_reply('{"approved": true}', status="incomplete", reason="max_output_tokens")
    client = SimpleNamespace(messages=_messages([reply]))
    with llm_usage.usage_context(agent="qa"):
        assert _call_claude(client, "gpt-6.2-sol", "Check", "Review") == ""
    row, = rows
    assert row["outcome"] == "failed" and row["operation"] == "verification" and row["measured"]


def test_malformed_argument_discards_entire_batch_and_missing_usage_is_unknown(monkeypatch):
    from src.lms_agents.tools import llm_usage

    rows = []
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")
    monkeypatch.setattr(llm_usage, "_insert", rows.append)
    reply = {"status": "completed", "output": [
        {"type": "function_call", "call_id": "call_1", "name": "waiting_list", "arguments": "{}"},
        {"type": "function_call", "call_id": "call_2", "name": "find_sheets", "arguments": '{"query":'},
    ]}
    result = _messages([reply]).create(model="gpt-6-luna", messages=[])
    assert result.stop_reason == "failed" and not result.content
    row, = rows
    assert row["outcome"] == "failed" and not row["measured"]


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


def test_shared_client_rejects_other_keys_and_providers(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert llm_provider() == "openai"
    assert not llm_api_key() and not llm_api_key("anthropic")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert llm_api_key() == "sk-test"
    with pytest.raises(ValueError):
        get_client(provider="anthropic")
    with pytest.raises(ValueError):
        get_client(api_key="sk-ant-test")
    with pytest.raises(ValueError):
        ob.map_model("anthropic:claude-sonnet-5-5")
    assert ob.map_model("openai:gpt-6.2-sol") == "gpt-6.2-sol"


def test_openai_prices_and_cached_input():
    assert llm_price_per_mtok("gpt-6.2-sol") == (2.00, 10.00)
    assert llm_price_per_mtok("gpt-6-luna-2026-10-01") == (0.10, 0.50)
    assert llm_cached_input_per_mtok("gpt-6.2-sol") == 0.10
    assert llm_cached_input_per_mtok("claude-sonnet-5-5") is None
    # 1M fresh input + 1M cached input on Sol: $2.00 + $0.10.
    assert estimate_cost_usd("gpt-6.2-sol", 1_000_000, 0, cache_read_tokens=1_000_000) == pytest.approx(4.20)
    # Claude keeps its 10% cache-read rule.
    assert estimate_cost_usd("claude-sonnet-5-5", 0, 0, cache_read_tokens=1_000_000) == pytest.approx(0.20)
