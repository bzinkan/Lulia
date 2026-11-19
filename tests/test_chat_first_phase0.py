"""Chat-first Phase 0 (docs/CHAT_FIRST_PLAN.md section 3).

Unit tests run anywhere (no DB, no LLM, no network). The integration tests at
the bottom need the running api container (Playwright, MinIO, Postgres) and
skip themselves elsewhere.

Run: docker compose exec api pytest tests/test_chat_first_phase0.py -v
"""
from __future__ import annotations

import os
import types
import uuid

import pytest

from src.lms_agents.config.pricing import llm_price_per_mtok
from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.routers.assignments import WorkOrder, normalize_topic
from src.lms_agents.tools import assignment_pdf, chat_assistant, claude_client, llm_usage
from src.lms_agents.tools.template_renderer import render_template

ASSIGNMENT_ID = "11111111-1111-1111-1111-111111111111"
TEACHER_ID = "22222222-2222-2222-2222-222222222222"


def _content():
    return {
        "title": "Comparing Fractions",
        "instructions": "Use the fraction strips. Show your thinking.",
        "word_bank": ["numerator", "denominator"],
        "questions": [
            {"question_number": 1, "question_text": "Compare 2/3 and 3/4.", "answer": "3/4 is greater",
             "difficulty": "easy", "standard_code": "4.NF.A.2",
             "visual": {"type": "fraction_bar", "bars": [{"numerator": 2, "denominator": 3, "label": "2/3"},
                                                          {"numerator": 3, "denominator": 4, "label": "3/4"}]}},
            {"question_number": 2, "question_text": "Which is closer to 1: 5/6 or 7/8?", "answer": "7/8",
             "difficulty": "medium", "standard_code": "4.NF.A.2"},
        ],
        "scaffolds": {
            "worked_example": {"problem": "Compare 1/2 and 2/5", "steps": ["Same whole", "Benchmark 1/2"], "answer": "1/2 > 2/5"},
            "self_check_prompt": "Did you compare the same whole?",
        },
    }


# ---------------------------------------------------------------------------
# A fake psycopg2 connection that records every execute() call
# ---------------------------------------------------------------------------
class _FakeCursor:
    def __init__(self, sink):
        self.sink = sink

    def execute(self, sql, params=None):
        self.sink.append((sql, params))

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    def close(self):
        pass


class _FakeConn:
    def __init__(self, sink):
        self.sink = sink

    def cursor(self, **_kw):
        return _FakeCursor(self.sink)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def _adapted(param):
    """psycopg2.extras.Json keeps the python object on `.adapted`."""
    return getattr(param, "adapted", param)


# ---------------------------------------------------------------------------
# 1. The topic reaches the work order
# ---------------------------------------------------------------------------
def test_work_order_accepts_topic_and_folds_topic_hint():
    legacy = normalize_topic(WorkOrder(topic_hint="comparing fractions").model_dump())
    assert legacy["topic"] == "comparing fractions"
    assert legacy["original_prompt"] == "comparing fractions"
    assert "topic_hint" not in legacy

    explicit = normalize_topic(WorkOrder(topic="area of rectangles", topic_hint="ignored").model_dump())
    assert explicit["topic"] == "area of rectangles"

    blank = normalize_topic(WorkOrder().model_dump())
    assert blank["topic"] is None and blank["original_prompt"] is None
    assert WorkOrder().design_theme == "retro_earth" or WorkOrder().design_theme == "modern_clean"


def test_pending_row_stores_the_work_order(monkeypatch):
    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _FakeConn(sink))
    crew.create_pending_assignment({
        "teacher_id": TEACHER_ID, "work_order_id": "PG-1", "topic": "comparing fractions",
        "standards_ids": ["4.NF.A.2"], "_private": "dropped", "source_assignment_content": {"big": True},
    })
    sql, params = sink[-1]
    assert "work_order" in sql
    stored = _adapted(params[-1])
    assert stored["topic"] == "comparing fractions"
    assert "_private" not in stored and "source_assignment_content" not in stored


# ---------------------------------------------------------------------------
# 2. The whole content is stored
# ---------------------------------------------------------------------------
def test_store_assignment_persists_full_content_and_provenance(monkeypatch):
    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _FakeConn(sink))
    content = _content()
    crew._store_assignment(
        {"teacher_id": TEACHER_ID, "work_order_id": "PG-2", "topic": "comparing fractions",
         "output_template_id": "worksheet", "standards_ids": ["4.NF.A.2"]},
        content, {"answer_key": [], "total_points": 2}, {"score": 88, "approved": True},
        {"student_html": "<p>s</p>", "answer_key_html": "<p>k</p>", "renderer": "python"},
        assignment_id=ASSIGNMENT_ID, pedagogy_brief={"_pack_id": "g35_math"},
    )
    sql, params = sink[-1]
    assert "content_json=%s" in sql and "work_order=%s" in sql and "pack_id=%s" in sql and "renderer=%s" in sql
    adapted = [_adapted(p) for p in params]
    stored_content = next(p for p in adapted if isinstance(p, dict) and "scaffolds" in p)
    assert stored_content["scaffolds"]["worked_example"]["steps"] == ["Same whole", "Benchmark 1/2"]
    assert stored_content["instructions"] == content["instructions"]
    stored_wo = next(p for p in adapted if isinstance(p, dict) and p.get("topic") == "comparing fractions")
    assert stored_wo["work_order_id"] == "PG-2"
    assert "g35_math" in adapted and "python" in adapted


# ---------------------------------------------------------------------------
# 3. Deterministic rendering, default renderer, shelf look
# ---------------------------------------------------------------------------
def test_render_round_trip_is_byte_identical_and_carries_scaffolds():
    content = _content()
    first = render_template("worksheet", content)
    second = render_template("worksheet", content)
    assert first == second
    assert "Worked Example" in first and "Did you compare the same whole?" in first
    assert 'class="qnum"' in first and 'class="sheet-band"' in first and "sheet-namebar" in first
    assert "<svg" in first  # the fraction bars rendered
    key = render_template("worksheet", content, answer_key=True)
    assert "3/4 is greater" in key and "Answer Key" in key


def test_python_renderer_is_the_default_and_reports_itself(monkeypatch):
    monkeypatch.delenv("WORKSHEET_RENDERER", raising=False)
    out = crew.render_format_view(
        {"output_template_id": "worksheet"}, _content(), {"answer_key": []}, None, answer_key=False,
    )
    assert out["renderer"] == "python"
    assert "Comparing Fractions" in out["student_html"]
    monkeypatch.setenv("WORKSHEET_RENDERER", "python")
    both = crew.run_format_agent(None, {"output_template_id": "worksheet"}, _content(), {"answer_key": []})
    assert both["renderer"] == "python" and "<svg" in both["answer_key_html"]


# ---------------------------------------------------------------------------
# 4. Prompt caching and usage recording
# ---------------------------------------------------------------------------
class _FakeMessages:
    def __init__(self, usage=None):
        self.calls = []
        self.usage = usage

    def create(self, **kwargs):
        self.calls.append(kwargs)
        block = types.SimpleNamespace(type="text", text='{"ok": true}')
        return types.SimpleNamespace(content=[block], usage=self.usage, model=kwargs.get("model"), stop_reason="end_turn")


def test_call_claude_marks_cached_system_block():
    fake = types.SimpleNamespace(messages=_FakeMessages())
    crew._call_claude(fake, "claude-sonnet-5-5", "SYSTEM", "user", max_tokens=1024, cache_system=True)
    system = fake.messages.calls[-1]["system"]
    assert isinstance(system, list) and system[0]["cache_control"] == {"type": "ephemeral"}
    # Plain strings still pass through untouched.
    crew._call_claude(fake, "claude-sonnet-5-5", "SYSTEM", "user", max_tokens=1024)
    assert fake.messages.calls[-1]["system"] == "SYSTEM"


def test_content_static_rules_lifted_out_of_the_user_prompt():
    rules = crew._CONTENT_STATIC_RULES
    assert rules.startswith("OUTPUT FORMAT")
    assert '"scaffolds": {' in rules and "hundredths_grid" in rules and rules.rstrip().endswith("=== END VISUALS ===")
    assert "{{" not in rules  # unescaped: this is a plain string, not an f-string
    assert len(rules) > 4000


def test_pricing_table_and_cost_estimate():
    assert llm_price_per_mtok("claude-sonnet-5-5") == (2.0, 10.0)
    assert llm_price_per_mtok("claude-haiku-5-5-20261001") == (0.10, 0.50)
    assert llm_price_per_mtok("gpt-0-unknown") is None
    cost = llm_usage.estimate_cost_usd("claude-sonnet-5-5", 10_000, 2_000, cache_read_tokens=5_000, cache_write_tokens=1_000)
    # 10k*2 + 2k*10 + 5k*0.2 + 1k*2.5 = 20 + 20 + 1 + 2.5 USD per MTok scale
    assert abs(cost - 0.0435) < 1e-9


def test_usage_context_nests_and_record_builds_the_row(monkeypatch):
    rows = []
    monkeypatch.setattr(llm_usage, "_insert", lambda row: rows.append(row))
    monkeypatch.delenv("LLM_USAGE_RECORD", raising=False)
    usage = types.SimpleNamespace(input_tokens=1200, output_tokens=300, cache_read_input_tokens=1000, cache_creation_input_tokens=0)
    resp = types.SimpleNamespace(usage=usage, model="claude-sonnet-5-5")
    with llm_usage.usage_context(assignment_id=ASSIGNMENT_ID, teacher_id=TEACHER_ID, work_order_id="PG-3"):
        with llm_usage.usage_context(agent="content"):
            row = llm_usage.record(resp, "claude-sonnet-5-5", ms=820)
        # The inner block's agent does not leak outward; the outer ids stay.
        assert "agent" not in llm_usage.current_context()
        assert llm_usage.current_context()["assignment_id"] == ASSIGNMENT_ID
    assert rows and rows[-1] is row
    assert row["agent"] == "content" and row["assignment_id"] == ASSIGNMENT_ID and row["teacher_id"] == TEACHER_ID
    assert row["work_order_id"] == "PG-3" and row["cache_read_tokens"] == 1000 and row["ms"] == 820
    assert row["cost_usd"] == round((1200 * 2 + 300 * 10 + 1000 * 0.2) / 1e6, 6)
    # Non-uuid ids are dropped, not inserted as junk.
    with llm_usage.usage_context(assignment_id="no_class"):
        assert llm_usage.record(resp, "claude-haiku-5-5")["assignment_id"] is None
    # No usage block (streams) -> nothing recorded.
    assert llm_usage.record(types.SimpleNamespace(), "claude-haiku-5-5") is None


def test_client_wrapper_records_every_call(monkeypatch):
    seen = []
    monkeypatch.setattr(llm_usage, "record", lambda resp, model, ms=None, **kw: seen.append((model, ms)))
    usage = types.SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    proxy = claude_client._Messages(_FakeMessages(usage=usage))
    proxy.create(model="claude-haiku-5-5", max_tokens=64, messages=[])
    assert seen and seen[-1][0] == "claude-haiku-5-5" and isinstance(seen[-1][1], int)


# ---------------------------------------------------------------------------
# 5. Chat tools are tenant-scoped
# ---------------------------------------------------------------------------
def test_chat_find_assignment_filters_by_teacher(monkeypatch):
    sink = []
    monkeypatch.setattr(chat_assistant, "get_connection", lambda: _FakeConn(sink))
    chat_assistant._execute_tool("find_assignment", {"query": "fractions"}, TEACHER_ID)
    sql, params = sink[-1]
    assert "teacher_id = %s::uuid" in sql and params[0] == TEACHER_ID


def test_chat_class_analytics_requires_ownership(monkeypatch):
    monkeypatch.setattr(chat_assistant, "_owns_class", lambda teacher_id, class_id: False)
    out = chat_assistant._execute_tool("get_class_analytics", {"class_id": str(uuid.uuid4())}, TEACHER_ID)
    assert "class not found" in out


# ---------------------------------------------------------------------------
# 6. PDF helpers
# ---------------------------------------------------------------------------
def test_pdf_key_and_variant_normalisation():
    assert assignment_pdf.pdf_key(ASSIGNMENT_ID, 2, "answer_key") == f"assignments/{ASSIGNMENT_ID}/v2/teacher.pdf"
    assert assignment_pdf.pdf_key(ASSIGNMENT_ID, None, "anything") == f"assignments/{ASSIGNMENT_ID}/v1/student.pdf"
    assert assignment_pdf.normalize_variant("KEY") == "teacher" and assignment_pdf.normalize_variant(None) == "student"
    row = {"file_paths": {"student_html": "<p>s</p>", "answer_key_html": "<p>k</p>"}}
    assert assignment_pdf.html_for(row, "teacher") == "<p>k</p>"
    with pytest.raises(assignment_pdf.PdfUnavailable):
        assignment_pdf.ensure_pdf(ASSIGNMENT_ID, {"file_paths": {}}, "student")


def test_ensure_pdf_caches_by_version(monkeypatch):
    calls = {"render": 0, "put": 0}
    store = types.SimpleNamespace(
        exists=lambda bucket, key: calls["put"] > 0,
        put_bytes=lambda bucket, key, data, content_type=None: calls.__setitem__("put", calls["put"] + 1),
        presigned_get=lambda bucket, key, expires=900, download_name=None: f"https://example.test/{key}?dl={download_name}",
    )
    # ensure_pdf does `from src.lms_agents.tools import storage` at call time, which
    # reads the package attribute, so swap that (not sys.modules).
    import src.lms_agents.tools as tools_pkg
    monkeypatch.setattr(tools_pkg, "storage", store)
    monkeypatch.setattr(assignment_pdf, "html_to_pdf_bytes", lambda html, **kw: calls.__setitem__("render", calls["render"] + 1) or b"%PDF-1.4")
    row = {"version": 3, "file_paths": {"student_html": "<html><body>hi</body></html>"}}
    first = assignment_pdf.ensure_pdf(ASSIGNMENT_ID, row, "student")
    second = assignment_pdf.ensure_pdf(ASSIGNMENT_ID, row, "student", download_name="x.pdf")
    assert first["cached"] is False and second["cached"] is True
    assert calls == {"render": 1, "put": 1}
    assert second["url"].endswith("v3/student.pdf?dl=x.pdf")


# ---------------------------------------------------------------------------
# 7. Integration: real Playwright, real API (api container only)
# ---------------------------------------------------------------------------
def _playwright_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return False
    return os.path.exists(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "/opt/ms-playwright"))


@pytest.mark.skipif(not _playwright_available(), reason="Playwright Chromium not installed (api image only)")
def test_html_to_pdf_bytes_renders_a_pdf():
    html = render_template("worksheet", _content())
    pdf = assignment_pdf.html_to_pdf_bytes(html)
    assert pdf.startswith(b"%PDF") and len(pdf) > 5_000


API = os.environ.get("API_BASE_FOR_TESTS", "http://api:8000")


def _api_up() -> bool:
    try:
        import httpx
        return httpx.get(f"{API}/health", timeout=3).status_code < 500
    except Exception:
        try:
            import httpx
            return httpx.get(f"{API}/docs", timeout=3).status_code < 500
        except Exception:
            return False


@pytest.mark.skipif(not _api_up(), reason="API not reachable (run inside the api container)")
def test_stored_assignment_round_trips_through_the_api():
    import httpx

    def register(tag):
        r = httpx.post(f"{API}/api/v1/auth/register",
                       json={"email": f"phase0_{tag}_{uuid.uuid4().hex[:8]}@lulia.example",
                             "password": "TestPass123", "name": f"Phase0 {tag}"}, timeout=15)
        r.raise_for_status()
        return r.json()

    owner, other = register("owner"), register("other")
    auth = lambda t: {"Authorization": f"Bearer {t['access_token']}"}  # noqa: E731

    content = _content()
    student = render_template("worksheet", content)
    key = render_template("worksheet", content, answer_key=True)
    aid = crew._store_assignment(
        {"teacher_id": owner["teacher_id"], "work_order_id": f"T-{uuid.uuid4().hex[:6]}",
         "topic": "comparing fractions", "output_template_id": "worksheet", "standards_ids": ["4.NF.A.2"]},
        content, {"answer_key": [], "total_points": 2}, {"score": 90, "approved": True},
        {"student_html": student, "answer_key_html": key, "renderer": "python"},
        pedagogy_brief={"_pack_id": "g35_math"},
    )

    got = httpx.get(f"{API}/api/v1/assignments/{aid}", headers=auth(owner), timeout=15).json()
    assert got["content_json"]["scaffolds"]["self_check_prompt"] == content["scaffolds"]["self_check_prompt"]
    assert got["work_order"]["topic"] == "comparing fractions"
    assert got["pack_id"] == "g35_math" and got["renderer"] == "python" and got["version"] == 1
    # Re-render from storage reproduces the stored HTML byte for byte.
    assert render_template("worksheet", got["content_json"]) == got["student_html"]

    preview = httpx.get(f"{API}/api/v1/assignments/{aid}/preview?version=student", headers=auth(owner), timeout=15)
    assert preview.status_code == 200 and "text/html" in preview.headers["content-type"]
    assert "sheet-band" in preview.text
    assert httpx.get(f"{API}/api/v1/assignments/{aid}/preview?version=teacher",
                     headers=auth(other), timeout=15).status_code == 403

    pdf = httpx.get(f"{API}/api/v1/assignments/{aid}/pdf?variant=teacher&download=1", headers=auth(owner), timeout=120)
    assert pdf.status_code == 200, pdf.text
    body = pdf.json()
    assert body["variant"] == "teacher" and body["version"] == 1 and f"assignments/{aid}/v1/teacher.pdf" in body["pdf_url"]
    again = httpx.get(f"{API}/api/v1/assignments/{aid}/pdf?variant=teacher", headers=auth(owner), timeout=60).json()
    assert again["cached"] is True
    assert httpx.get(f"{API}/api/v1/assignments/{aid}/pdf?variant=teacher",
                     headers=auth(other), timeout=15).status_code == 403

    from src.lms_agents.tools.db import get_connection
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='llm_usage'")
    cols = {r[0] for r in cur.fetchall()}
    cur.execute("DELETE FROM assignments WHERE assignment_id = %s::uuid", (aid,))
    conn.commit()
    cur.close(); conn.close()
    assert {"assignment_id", "agent", "model", "cache_read_tokens", "cost_usd"} <= cols
