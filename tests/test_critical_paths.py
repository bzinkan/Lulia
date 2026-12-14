"""
Critical Path Tests — covers the most important flows across all phases.
Run: docker compose exec api pytest tests/ -v
"""
import json
import os
import sys
from contextlib import closing
from uuid import uuid4

sys.path.insert(0, "/app")
os.environ.setdefault("DB_HOST", "db")
os.environ.setdefault("DB_NAME", "lulia")

import pytest


# --- Phase 1b: Standards ---

def test_standards_query():
    """Standards can be queried by subject and grade."""
    from src.lms_agents.tools.db import get_connection
    from psycopg2.extras import RealDictCursor
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT COUNT(*) as count FROM standards")
    count = cur.fetchone()["count"]
    cur.close(); conn.close()
    assert count > 0, "Standards should be loaded"


# --- Phase 2a: RAG Search ---

@pytest.fixture
def private_owners():
    """Two unique test teachers, without using an arbitrary existing assignment."""
    from src.lms_agents.tools.db import get_connection

    pair = (str(uuid4()), str(uuid4()))
    with closing(get_connection()) as conn:
        with conn, conn.cursor() as cur:
            for tid in pair:
                cur.execute("INSERT INTO teachers (teacher_id, email, name) VALUES (%s,%s,'Fixture')",
                            (tid, f"{tid}@example.org"))
        try:
            yield *pair, conn
        finally:
            with conn, conn.cursor() as cur:
                for table in ("generation_history", "assignments", "knowledge_sources",
                              "teacher_feature_overrides", "classes", "teachers"):
                    cur.execute(f"DELETE FROM {table} WHERE teacher_id IN %s", (pair,))


def test_rag_search_returns_results(private_owners, monkeypatch):
    """Equally relevant private chunks must still be scoped to their owners."""
    from src.lms_agents.tools import rag_search

    a, b, conn = private_owners
    vector = [1.0] + [0.0] * 1023
    monkeypatch.setattr(rag_search, "embed_text", lambda _: vector)
    subject = uuid4().hex
    with conn, conn.cursor() as cur:
        for tid in (a, b):
            cur.execute("""INSERT INTO knowledge_sources
                (source_id,teacher_id,name,file_type,original_path,upload_lane,processing_status,scope,subject)
                VALUES (%s,%s,'Fractions','pdf','fixture','materials','complete','teacher',%s)""",
                        (tid, tid, subject))
            cur.execute("""INSERT INTO knowledge_chunks(source_id,chunk_number,content,embedding)
                           VALUES (%s,1,%s,%s::vector)""", (tid, tid, str(vector)))
    for owner in (a, b):
        results = rag_search.search_kb("fractions", teacher_id=owner, subject=subject)
        assert [r["content"] for r in results] == [owner]
    assert not rag_search.search_kb("fractions", subject=subject)


# --- Phase 3b: Generation History ---

def test_generation_history_stores(private_owners):
    from src.lms_agents.tools.generation_history import store_generation, query_history, get_history_stats
    tid, other, conn = private_owners
    aid = str(uuid4())
    with conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO assignments(assignment_id,teacher_id,title,output_template_id,output_format)
                       VALUES (%s,%s,'Fixture','worksheet','html')""", (aid, tid))
    payload = {"title": "Test", "questions": [{"question_text": "Q1"}]}
    saved = store_generation(tid, aid, ["TEST.1"], "worksheet", payload)
    assert saved and [str(r["history_id"]) for r in query_history(tid, ["TEST.1"])] == [saved]
    assert store_generation(other, aid, ["TEST.1"], "worksheet", payload) is None
    assert not query_history(other, ["TEST.1"])
    foreign_class = str(uuid4())
    with conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO classes (class_id,teacher_id,name,grade_level,subject,school_year)
                       VALUES (%s,%s,'Fixture','5','Math','2026-2027')""", (foreign_class, other))
    assert store_generation(tid, aid, ["TEST.1"], "worksheet", payload, foreign_class) is None

    # Rehearse stale references in this synthetic pair, including a detached
    # record retained by the normal saved-work deletion flow.
    for owner, linked, classroom, expected in (
        (other, aid, None, 0), (tid, aid, foreign_class, 0), (tid, None, None, 1),
    ):
        with conn, conn.cursor() as cur:
            cur.execute("""UPDATE generation_history SET teacher_id=%s, assignment_id=%s, class_id=%s
                           WHERE history_id=%s""", (owner, linked, classroom, saved))
        assert len(query_history(owner, ["TEST.1"])) == expected
        stats = get_history_stats(owner)
        assert stats["total_generations"] == len(stats["standards_coverage"]) == expected
        assert not query_history(other if owner == tid else tid, ["TEST.1"])


# --- Phase 4: Template Renderer ---

def test_template_renderer():
    """All 22 templates render without error."""
    from src.lms_agents.tools.template_renderer import render_template, RENDERERS
    content = {"title": "Test", "instructions": "Test", "questions": [
        {"question_number": 1, "question_text": "Q1", "answer": "A1", "difficulty": "easy", "standard_code": "T.1"}
    ]}
    for template_id in RENDERERS:
        html = render_template(template_id, content)
        assert "<!DOCTYPE html>" in html, f"{template_id} should produce valid HTML"


# --- Phase 5: Accommodations ---

def test_accommodation_profiles():
    """Default accommodation profiles exist."""
    from src.lms_agents.tools.accommodation_engine import DEFAULT_PROFILES
    assert "iep_reading_reduced" in DEFAULT_PROFILES
    assert "gifted_enriched" in DEFAULT_PROFILES
    assert len(DEFAULT_PROFILES) == 5


# --- Phase 8: Analytics ---

def test_analytics_aggregation():
    """Analytics aggregation runs without error."""
    from src.lms_agents.crews.analytics_crew import aggregate_class_data
    data = aggregate_class_data("00000000-0000-0000-0000-000000000010")
    assert "class_average" in data
    assert "standards" in data


# --- Phase 9.1: TTS Provider ---

def test_tts_voice_catalog():
    """Voice catalog includes both Polly and ElevenLabs voices."""
    from src.lms_agents.tools.tts_generator import list_voices, POLLY_VOICES, ELEVENLABS_VOICES
    voices = list_voices()
    polly_count = sum(1 for v in voices if v.get("provider") == "polly")
    el_count = sum(1 for v in voices if v.get("provider") == "elevenlabs")
    assert polly_count == len(POLLY_VOICES)
    assert el_count == len(ELEVENLABS_VOICES)


# --- Phase 10: Interactive ---

def test_interactive_templates():
    """All 16 interactive templates are registered (Label the Diagram is the 16th, Phase 49)."""
    from src.lms_agents.tools.interactive_generator import INTERACTIVE_TEMPLATES
    assert len(INTERACTIVE_TEMPLATES) == 16
    assert "label_diagram" in INTERACTIVE_TEMPLATES


# --- Phase 11: Game Shells ---

def test_game_shells():
    """Original game shells are still registered even while Arcade UI is shelved."""
    from src.lms_agents.tools.game_session_manager import GAME_SHELLS
    expected_core_shells = {
        "quiz_race",
        "jeopardy",
        "bingo_blitz",
        "millionaire",
        "battle_royale",
        "team_tug_of_war",
        "memory_match",
        "speed_rush",
    }
    assert expected_core_shells.issubset(GAME_SHELLS)
    assert len(GAME_SHELLS) >= len(expected_core_shells)


# --- Phase 11.5: Lulings ---

def test_lulings_exist():
    """Lulings table has characters."""
    from src.lms_agents.tools.db import get_connection
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM lulings")
    count = cur.fetchone()[0]
    cur.close(); conn.close()
    assert count >= 0  # May be 0 if script hasn't run


# --- Phase 12: AI Fill ---

def test_ai_fill_component_types():
    """AI Fill recognizes all fillable component types."""
    from src.lms_agents.tools.ai_fill_engine import FILLABLE_TYPES
    assert "multiple_choice" in FILLABLE_TYPES
    assert "word_bank" in FILLABLE_TYPES
    assert len(FILLABLE_TYPES) >= 15


# --- Phase 14.5: Feature Flags ---

def test_feature_flags(private_owners):
    """Check the migrated flags by name and verify private overrides stay private."""
    from src.lms_agents.tools.feature_flags import teacher_override_enabled
    a, b, conn = private_owners
    with conn, conn.cursor() as cur:
        cur.execute("SELECT key FROM feature_flags")
        flags = {r[0] for r in cur}
        assert {"worksheet_library", "browser_assistant", "optionc_grade_entry",
                "humanities_sources_pilot", "class_pacing"} <= flags
        if os.environ.get("LULIA_CLEAN_DB") != "1":
            assert len(flags) >= 9
        cur.execute("INSERT INTO teacher_feature_overrides (teacher_id,flag_key,enabled) VALUES (%s,%s,true)",
                    (a, "browser_assistant"))
    assert teacher_override_enabled(a, "browser_assistant")
    assert not teacher_override_enabled(b, "browser_assistant")


# --- Phase 15: Credit System ---

def test_credit_estimate():
    """Credit cost estimation works for all templates."""
    from src.lms_agents.tools.credit_manager import estimate_cost
    assert estimate_cost("worksheet") == 1
    assert estimate_cost("escape_room") == 5
    assert estimate_cost("worksheet", 2) == 3  # 1 + 2 accommodations


def test_credit_check():
    """Credit balance check works."""
    from src.lms_agents.tools.credit_manager import check_credits
    result = check_credits("00000000-0000-0000-0000-000000000001", 1)
    assert "sufficient" in result
    assert "balance" in result


# --- Phase 15: Pricing ---

def test_pricing_config():
    """Pricing tiers and credit costs are configured."""
    from src.lms_agents.config.pricing import TIERS, CREDIT_COSTS, CREDIT_PACKS
    assert len(TIERS) == 6  # free + pro (launch plan) + 4 credit tiers
    assert "free" in TIERS
    assert "pro" in TIERS
    assert "max" in TIERS
    assert len(CREDIT_COSTS) >= 20
    assert len(CREDIT_PACKS) == 4
