"""Generate Curriculum: real standards, a unit picker, and saved units that appear."""
from __future__ import annotations

from uuid import uuid4

import pytest
from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools import curriculum_generator as generator
from src.lms_agents.tools.class_intelligence import get_standards_coverage
from src.lms_agents.tools.curriculum_importer import store_calendar_entries
from src.lms_agents.tools.curriculum_units import MAX_FULL_YEAR_STANDARDS, clean_standards, group_units
from src.lms_agents.tools.db import get_connection


def row(rid, code, description, domain, parent=None, subject="Science"):
    return {
        "standard_id": rid,
        "parent_id": parent,
        "code": code,
        "description": description,
        "domain": domain,
        "grade_level": "6",
        "subject": subject,
        "framework_name": "Ohio Learning Standards",
    }


def ohio_science_rows():
    return [
        # The current edition, with a named topic.
        row("ps", "PS", "Physical Science", "Physical Science"),
        row("topic", "[1]", "Matter and Motion", "Physical Science", "ps"),
        row("ps1", "6.PS.1", "All matter is made up of small particles called atoms.", "Physical Science", "topic"),
        row("ps2", "6.PS.2", "Changes of state are explained by a model of matter.", "Physical Science", "topic"),
        # The alternate-assessment copy of the same standard, with its ladder.
        row("alt", "[0]", "Physical Science", "Physical Science"),
        row("alt2", "6.PS.2", "Changes of state, alternate wording.", "Physical Science", "alt"),
        row("cx", "[2]", "Complexity a", "Physical Science", "alt2"),
        row("cxa", "6.PS.2a", "Compare the motion of particles.", "Physical Science", "cx"),
        row("lp", "[2]", "Learning Progression", "Physical Science", "alt2"),
        row("lpa", "6.PS.2.lp.a", "Model movement of particles.", "Physical Science", "lp"),
        # What does not belong in a science class's units.
        row("ai", "AI", "ARTIFICIAL INTELLIGENCE", "ARTIFICIAL INTELLIGENCE"),
        row("aia", "AI.M.6.a", "Explain machine learning.", "ARTIFICIAL INTELLIGENCE", "ai"),
        row("lit", "RST.6-8.1", "Cite textual evidence.", "Science and Technical Subjects"),
        row("nos", "68.NS.1", "Use scientific processes.", "Nature of Science (K-8)"),
    ]


def test_only_a_classes_real_standards_are_kept():
    standards = clean_standards(ohio_science_rows(), "Science")
    assert [s["code"] for s in standards] == ["6.PS.1", "6.PS.2"]
    by_code = {s["code"]: s for s in standards}
    assert by_code["6.PS.2"]["description"] == "Changes of state are explained by a model of matter."
    assert all(s["topic"] == "Matter and Motion" for s in standards)


def test_a_standard_keeps_its_parts_together_and_headings_are_dropped():
    rows = [
        row("d", "[0]", "Ratios and Proportional Relationships", "Ratios and Proportional Relationships", subject="Math"),
        row("c", "6.RP.A", "Understand ratio concepts.", "Ratios and Proportional Relationships", "d", "Math"),
        row("s", "6.RP.3", "Use ratio reasoning.", "Ratios and Proportional Relationships", "c", "Math"),
        row("sa", "6.RP.3.a", "Make tables of equivalent ratios.", "Ratios and Proportional Relationships", "s", "Math"),
        row("cc", "CCSS.Math.Content.6.RP.A", "A cluster heading.", "Ratios and Proportional Relationships", subject="Math"),
        row("mp", "MP.1", "Make sense of problems.", "Standards for Mathematical Practice", subject="Math"),
    ]
    assert [s["code"] for s in clean_standards(rows, "Math")] == ["6.RP.3"]


def test_spellings_of_a_strand_are_one_unit():
    rows = [
        row("a", "6.RP.1", "Understand a ratio.", "Ratio and Proportional Relationships", subject="Math"),
        row("b", "6.RP.2", "Understand a unit rate.", "Ratios and Proportional Relationships", subject="Math"),
        row("c", "6.RP.3", "Use rate reasoning.", "Ratios and Proportional Relationships", subject="Math"),
    ]
    units = group_units(clean_standards(rows, "Math"))
    assert len(units) == 1
    assert units[0]["name"] == "Ratios and Proportional Relationships"
    assert units[0]["standards_count"] == 3


def topic_units():
    return group_units(clean_standards(ohio_science_rows() + [
        row("es", "ESS", "Earth and Space Science", "Earth and Space Science"),
        row("est", "[1]", "Rocks, Minerals and Soil", "Earth and Space Science", "es"),
        row("es1", "6.ESS.1", "Minerals have specific properties.", "Earth and Space Science", "est"),
    ], "Science"))


def test_the_years_plan_uses_every_real_standard_once():
    plan = [
        {"unit_name": "Matter", "standards": ["6.PS.1", "6.PS.1", "9.XX.9"]},
        {"unit_name": "Nothing real", "standards": ["FAKE"]},
    ]
    settled = generator.settle_year(plan, topic_units())
    placed = [code for unit in settled for code in unit["standards"]]
    assert sorted(placed) == ["6.ESS.1", "6.PS.1", "6.PS.2"]
    assert settled[0]["standards"] == ["6.PS.1", "6.PS.2"], "a missing standard joins its topic"
    assert settled[1]["unit_name"] == "Rocks, Minerals and Soil", "a topic left out comes back as its own unit"


def test_a_failed_plan_falls_back_to_the_states_topics():
    settled = generator.settle_year(None, topic_units())
    assert {u["unit_name"] for u in settled} == {"Matter and Motion", "Rocks, Minerals and Soil"}


# ------------------------------------------------------------------ saved units appear

CODES = {"matter": ["TST.PS.1", "TST.PS.2"], "rocks": ["TST.ESS.1"]}


def fake_units(*args, **kwargs):
    standards = [
        {"code": c, "description": f"Standard {c}", "strand": "Physical Science", "topic": "Matter and Motion",
         "unit_id": "matter", "framework_name": "Test Standards"} for c in CODES["matter"]
    ] + [
        {"code": c, "description": f"Standard {c}", "strand": "Earth Science", "topic": "Rocks and Soil",
         "unit_id": "rocks", "framework_name": "Test Standards"} for c in CODES["rocks"]
    ]
    return {
        "state_code": "OH", "grade_level": "6", "subject": "Science", "framework_name": "Test Standards",
        "is_fallback": False, "note": None, "full_year_available": True, "standards": standards,
        "units": [
            {"unit_id": "matter", "name": "Matter and Motion", "strand": "Physical Science",
             "standards": standards[:2], "standards_count": 2},
            {"unit_id": "rocks", "name": "Rocks and Soil", "strand": "Earth Science",
             "standards": standards[2:], "standards_count": 1},
        ],
    }


def execute(sql, params=(), fetch=False):
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()] if fetch else None
        conn.commit()
        return rows
    finally:
        cur.close()
        conn.close()


@pytest.fixture
def new_class(monkeypatch):
    monkeypatch.setattr(generator, "load_state_units", fake_units)
    monkeypatch.setattr(generator, "_ask_for_json", lambda *a, **k: {"topic": "Students learn it.", "estimated_weeks": 3})
    teacher_id, class_id = str(uuid4()), str(uuid4())
    execute(
        "INSERT INTO teachers (teacher_id, name, email) VALUES (%s, 'Curriculum Test', %s)",
        (teacher_id, f"curriculum-{teacher_id}@example.test"),
    )
    execute(
        "INSERT INTO classes (class_id, teacher_id, name, grade_level, subject, school_year) VALUES (%s, %s, 'Science 6', '6', 'Science', '2026-2027')",
        (class_id, teacher_id),
    )
    yield class_id
    execute("DELETE FROM class_intelligence WHERE class_id = %s", (class_id,))
    execute("DELETE FROM curriculum_calendar WHERE class_id = %s", (class_id,))
    execute("DELETE FROM classes WHERE class_id = %s", (class_id,))
    execute("DELETE FROM teachers WHERE teacher_id = %s", (teacher_id,))


def build(class_id, scope="one_unit", unit_id="matter"):
    return generator.generate_curriculum_from_standards(
        "6", "Science", "OH", scope=scope, unit_id=unit_id, class_id=class_id
    )


def units_of(class_id):
    return execute(
        """SELECT calendar_id, unit_name, standards_scheduled, unit_status, generation_source
             FROM curriculum_calendar WHERE class_id = %s
            ORDER BY COALESCE(sort_order, week_number)""",
        (class_id,),
        fetch=True,
    )


def test_a_new_classs_saved_unit_appears(new_class):
    assert not execute("SELECT 1 FROM class_intelligence WHERE class_id = %s", (new_class,), fetch=True)
    result = build(new_class)
    assert "error" not in result
    coverage = get_standards_coverage(new_class)
    assert coverage["has_curriculum"] is True
    assert [u["unit_name"] for u in coverage["units"]] == ["Matter and Motion"]
    assert [s["code"] for s in coverage["units"][0]["standards_list"]] == CODES["matter"]


def test_an_uploaded_pacing_guide_appears(new_class):
    stored = store_calendar_entries(new_class, [{"week_number": 1, "unit_name": "From my guide", "standards_scheduled": []}])
    assert stored == 1
    assert get_standards_coverage(new_class)["has_curriculum"] is True


def test_units_hidden_by_the_old_bug_are_replaced(new_class):
    execute(
        """INSERT INTO curriculum_calendar (class_id, week_number, unit_name, standards_scheduled, generation_source)
           VALUES (%s, 1, 'Hidden old unit', %s, 'ai_generated')""",
        (new_class, Json(["[1]", "AI.M.6.a"])),
    )
    build(new_class)
    assert [u["unit_name"] for u in units_of(new_class)] == ["Matter and Motion"]


def test_building_a_unit_again_replaces_it_and_keeps_its_status(new_class):
    build(new_class)
    first = units_of(new_class)[0]
    execute("UPDATE curriculum_calendar SET unit_status = 'in_progress' WHERE calendar_id = %s", (first["calendar_id"],))
    build(new_class)
    after = units_of(new_class)
    assert len(after) == 1
    assert after[0]["calendar_id"] == first["calendar_id"]
    assert after[0]["unit_status"] == "in_progress"


def test_a_second_topic_is_added_after_the_first(new_class):
    build(new_class, unit_id="matter")
    build(new_class, unit_id="rocks")
    assert [u["unit_name"] for u in units_of(new_class)] == ["Matter and Motion", "Rocks and Soil"]


def test_a_full_year_replaces_generated_units_but_never_an_upload(new_class, monkeypatch):
    store_calendar_entries(new_class, [{"week_number": 1, "unit_name": "From my guide", "standards_scheduled": []}])
    build(new_class, unit_id="rocks")
    monkeypatch.setattr(generator, "_ask_for_json", lambda *a, **k: {"units": [
        {"unit_name": "All of Science", "standards": CODES["matter"] + CODES["rocks"]},
    ]})
    build(new_class, scope="full_year", unit_id=None)
    assert [u["unit_name"] for u in units_of(new_class)] == ["From my guide", "All of Science"]
    position = execute("SELECT current_calendar_id FROM class_intelligence WHERE class_id = %s", (new_class,), fetch=True)[0]
    assert position["current_calendar_id"] in {u["calendar_id"] for u in units_of(new_class)}


def test_the_picker_marks_what_is_already_in_the_class(new_class):
    assert not any(u["in_curriculum"] for u in generator.units_for_class(new_class, "6", "Science", "OH")["units"])
    build(new_class)
    marks = {u["unit_id"]: u["in_curriculum"] for u in generator.units_for_class(new_class, "6", "Science", "OH")["units"]}
    assert marks == {"matter": True, "rocks": False}


def test_a_unit_that_is_not_the_states_is_refused(new_class):
    result = build(new_class, unit_id="made-up")
    assert result["error"]
    assert units_of(new_class) == []


def test_a_grade_band_too_wide_for_one_year_is_refused(new_class, monkeypatch):
    many = fake_units()
    many["full_year_available"] = False
    many["standards"] = many["standards"] * (MAX_FULL_YEAR_STANDARDS + 1)
    monkeypatch.setattr(generator, "load_state_units", lambda *a, **k: many)
    result = build(new_class, scope="full_year", unit_id=None)
    assert "one unit at a time" in result["error"]
    assert units_of(new_class) == []
