"""Both planning paths use the teacher's selected editions before charge or fan-out."""
import asyncio
import json
from datetime import date
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.lms_agents.crews import planning_crew as planner
from src.lms_agents.routers import plans
from src.lms_agents.tools import plan_humanities as ph
from src.lms_agents.tools.humanities_sources import SourceError


def test_only_authenticated_private_docs_supply_the_day(monkeypatch):
    cur = MagicMock()
    key = "00000000-0000-4000-8000-000000000001"
    cur.fetchone.return_value = {"id": key, "title": "Journal", "text": "At dawn.", "attribution": "Teacher", "unit": "paragraph"}
    selection = [{"day":"mon", "activity":"close_reading", "source_ids":[key], "prompt":"Analyze the journal."}]
    monkeypatch.setattr(ph.sources, "pilot_enabled", lambda teacher, **opts: teacher == "owner")
    monkeypatch.setattr("src.lms_agents.tools.roster_privacy.load_roster", lambda *args: MagicMock(hide=lambda x: x))
    pinned = ph.resolve(cur, "owner", "10", "English", ["mon"], selection)
    assert cur.execute.call_args.args[1] == (key, "owner")
    days = ph.apply_days([{"day":"mon", "work_orders":[{"output_template_id":"worksheet", "sources":[{"text":"Fake"}],
                          "accommodations":["iep_reduced"], "question_count":6}]}], pinned)
    assert days[0]["work_orders"][0]["output_template_id"] == "close_reading"
    assert ph.apply_days(days, pinned) == days
    built = planner._build_plan_work_orders("plan", {"daily_plans":days, "humanities_days":pinned}, "class", "owner", "English", "10")
    assert len(built) == 1 and built[0]["fresh"]
    assert built[0]["work_order"]["accommodation_versions"] == ["iep_reading_reduced"]
    assert built[0]["work_order"]["question_count"] == 6
    assert built[0]["work_order"]["humanities_sources"][0]["text"] == "At dawn."
    assert built[0]["work_order"]["topic"] == "Analyze the journal."
    with pytest.raises(SourceError, match="Macbeth"):
        ph.for_order({**days[0], "topic":"Read Macbeth"}, days[0]["work_orders"][0], pinned, "10", "English", enabled=True)
    with pytest.raises(SourceError):
        ph.resolve(cur, "owner", "3", "English", ["mon"], selection)
    with pytest.raises(SourceError, match="pilot"):
        ph.resolve(cur, "other", "10", "English", ["mon"], selection)
    with pytest.raises(SourceError, match="student"):
        ph.resolve(cur, "owner", "10", "English", ["mon"], [{**selection[0], "prompt":"Ask student@example.org."}])


def test_missing_source_fails_and_old_writing_prompt_has_a_rubric():
    for topic, template in (("Read Macbeth", "worksheet"), ("", "classroom_dbq")):
        with pytest.raises(SourceError, match="Create"):
            ph.for_order({"day":"mon", "topic":topic}, {"output_template_id":template,"humanities_sources":[{"text":"Faked"}]},
                         {}, "11", "English", enabled=True)
    order = {"output_template_id": "writing_prompts"}
    assert ph.for_order({"day":"mon"}, order, {}, "9", "ELA", enabled=True)["humanities_activity"] == "essay_planner"
    assert ph.for_order({"day":"mon"}, order, {}, "9", "ELA", enabled=False) == {}
    assert ph.for_order({"day":"mon"}, order, {}, "4", "ELA", enabled=True) == {}


def test_sync_approval_makes_the_selected_reading_without_a_library_lookup(monkeypatch):
    text = {"id":"journal", "title":"Journal", "text":"At dawn.", "attribution":"Teacher", "unit":"paragraph"}
    data = {"grade_level":"10", "subject":"English", "daily_plans":[{"day":"mon", "work_orders":[{"output_template_id":"worksheet"}]}],
            "humanities_days":{"mon":{"humanities_activity":"close_reading", "humanities_sources":[text]}}}
    conn = MagicMock()
    conn.cursor.return_value.fetchone.return_value = {"plan_data":data, "teacher_id":"owner", "class_id":"class"}
    monkeypatch.setattr(planner, "get_connection", lambda: conn)
    monkeypatch.setattr(ph, "permitted", lambda *a: True)
    monkeypatch.setattr(planner, "generation_enabled", lambda: False)
    monkeypatch.setattr(planner, "_run_quality_safely", lambda *args: None)
    monkeypatch.setattr(planner, "_update_plan_progress", lambda *args: None)
    with patch("src.lms_agents.crews.assignment_crew.run_assignment_crew", return_value={"assignment_id":"sheet"}) as make, \
         patch.object(planner, "_attach_library_material") as shelf:
        planner.approve_plan("plan")
        shelf.assert_not_called()
        assert make.call_args.args[0]["humanities_sources"] == [text]


def test_missing_source_is_rejected_before_cap_status_fanout_or_model(monkeypatch):
    data = {"grade_level":"10", "subject":"English", "daily_plans":[{"day":"mon", "topic":"Macbeth",
            "work_orders":[{"output_template_id":"worksheet", "sources":[{"text":"Faked"}]}]}]}
    monkeypatch.setattr(ph, "permitted", lambda *a: True)
    conn = MagicMock()
    cur = conn.cursor.return_value
    cur.fetchone.return_value = ("owner", "suggested", None, data, "10", "English")
    monkeypatch.setattr(plans, "_pool_get_connection", lambda: conn)
    with patch("src.lms_agents.tools.launch_limits.check_pack_cap") as cap, \
         patch("src.lms_agents.inngest.client.inngest_client.send", new_callable=AsyncMock) as enqueue:
        with pytest.raises(SourceError, match="Create"):
            asyncio.run(plans.start_plan_generation("plan", teacher_id="owner"))
        cap.assert_not_called()
        enqueue.assert_not_awaited()
    assert cur.execute.call_count == 1
    conn.commit.assert_not_called()
    cur.reset_mock()
    cur.fetchone.return_value = {"plan_data":data, "teacher_id":"owner", "class_id":"class"}
    monkeypatch.setattr(planner, "get_connection", lambda: conn)
    with patch("src.lms_agents.crews.assignment_crew.run_assignment_crew") as make, patch.object(planner, "_attach_library_material") as shelf:
        assert "Create" in planner.approve_plan("plan")["error"]
        make.assert_not_called()
        shelf.assert_not_called()
    assert cur.execute.call_count == 1
    conn.commit.assert_not_called()

def test_nonpilot_english_class_can_plan_an_original_reading(monkeypatch):
    from src.lms_agents.tools.db import get_connection
    owner, class_id = str(uuid4()), str(uuid4())
    topic = "Close reading of an original nature passage"
    generated = {"day":"mon", "date":"2026-11-30", "title":topic, "topic":topic, "standards":[],
                 "procedures":[], "work_orders":[{"output_template_id":"reading_comprehension"}]}
    model = MagicMock()
    model.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps({"daily_plans":[generated]}))], usage=None)
    monkeypatch.setattr(planner, "_get_client", lambda: model)
    monkeypatch.setattr(planner, "generate_brief", lambda **kwargs: None)
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Teacher')", (owner,owner+"@example.test"))
            cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                        "VALUES (%s,%s,'English 8','English','8','2026-27')", (class_id, owner))
        conn.commit()
        options = {"selected_days":["mon"], "duration_type":"day", "week_start_date":date(2026,11,30),
                   "content_source":"custom", "custom_prompt":topic}
        assert not ph.permitted(owner, "8", "English")
        for material in ("close_reading", "essay_planner"):
            rejected = planner.run_planner(class_id, owner, **options, material_types=[material])
            assert "pilot" in rejected["error"]
        model.messages.create.assert_not_called()
        plan = planner.run_planner(class_id, owner, **options, material_types=["reading_comprehension"])
        assert plan.get("status") == "suggested", plan
        with conn.cursor() as cur:
            cur.execute("SELECT plan_data FROM lesson_plans WHERE plan_id = %s AND teacher_id = %s", (plan["plan_id"], owner))
            persisted = cur.fetchone()[0]
        built = planner._build_plan_work_orders(plan["plan_id"], persisted, class_id, owner, "English", "8")
        assert len(built) == 1
        work = built[0]["work_order"]
        assert work["output_template_id"] == "reading_comprehension" and work["topic"] == topic
        assert not work.get("humanities_activity") and not work.get("humanities_sources")
        assert not persisted.get("humanities_days")
    finally:
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM lesson_plans WHERE teacher_id = %s", (owner,))
            cur.execute("DELETE FROM classes WHERE class_id = %s", (class_id,))
            cur.execute("DELETE FROM teachers WHERE teacher_id = %s", (owner,))
        conn.commit()
        conn.close()
