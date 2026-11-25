"""A teacher's own units: suggested from plain words, saved only by the teacher, safe to change."""
from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import httpx
import pytest
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import curriculum_generator as generator
from src.lms_agents.tools import custom_units
from src.lms_agents.tools.class_intelligence import get_current_curriculum_context, get_standards_coverage
from src.lms_agents.tools.curriculum_units import grade_fits, load_state_units, standard_details
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_match import rank_topic_candidates
from src.lms_agents.tools.custom_units import UnitProblem, draft_units, parse_unit_list, save_units
from src.lms_agents.tools.week_focus import focus_options
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register


class FakeModel:
    def __init__(self, reply):
        self.reply = reply
        self.sent = []
        self.messages = self

    def create(self, **kwargs):
        self.sent.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=None, model=kwargs.get("model"))


@pytest.fixture
def room():
    teacher = _register("ownunits")
    class_id = _new_class(teacher)
    stem = uuid.uuid4().hex[:6].upper()
    state = "Z" + stem[0] if stem[0].isalpha() else "ZQ"
    framework = str(uuid.uuid4())
    _sql("UPDATE classes SET grade_level = '5', subject = 'Math' WHERE class_id = %s::uuid", class_id)
    _sql("UPDATE teachers SET state_code = %s WHERE teacher_id = %s::uuid", state, teacher["teacher_id"])
    _sql(
        """INSERT INTO standards_frameworks (framework_id, name, tier, state_code, is_active, priority)
           VALUES (%s::uuid, 'Own units test', 'state', %s, true, 99)""",
        framework, state,
    )
    codes = {"fractions": f"5.T{stem}.1", "volume": f"5.T{stem}.2", "gcf": f"6.T{stem}.4", "far": f"8.T{stem}.1"}
    for code, grade, domain, text in (
        (codes["fractions"], "5", "Fractions", "Add fractions with unlike denominators."),
        (codes["volume"], "5", "Measurement and Data", "Find the volume of a solid."),
        (codes["gcf"], "6", "The Number System", "Find the greatest common factor and least common multiple."),
        (codes["far"], "8", "Functions", "Understand functions."),
    ):
        _sql(
            """INSERT INTO standards (standard_id, framework_id, code, description, grade_level, subject, domain)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s, 'Math', %s)""",
            str(uuid.uuid4()), framework, code, text, grade, domain,
        )
    yield {"teacher": teacher, "teacher_id": teacher["teacher_id"], "class_id": class_id, **codes}
    _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
    _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


def _url(room, path):
    return f"{API}/api/v1/classes/{room['class_id']}/intelligence/curriculum{path}"


def _save(room, *units):
    return save_units(room["class_id"], room["teacher_id"], [
        {"name": name, "summary": "", "standards": codes} for name, codes in units
    ])


def _names(room):
    return [u["unit_name"] for u in get_standards_coverage(room["class_id"]).get("units", [])]


# ------------------------------------------------------------------ reading what the teacher typed

@pytest.mark.parametrize("text, names", [
    ("Module 2: two-digit division, Module 3: numerical expressions, Module 5: volume",
     ["Module 2: two-digit division", "Module 3: numerical expressions", "Module 5: volume"]),
    ("Module 6: fractions, GCF and LCM", ["Module 6: fractions, GCF and LCM"]),
    ("- Unit 1: place value\n2. Unit 2: decimals\n\n* Review week", ["Unit 1: place value", "Unit 2: decimals", "Review week"]),
])
def test_a_pasted_list_becomes_units(text, names):
    assert [u["name"] for u in parse_unit_list(text)] == names


def test_a_list_has_limits():
    with pytest.raises(UnitProblem):
        parse_unit_list("   ")
    with pytest.raises(UnitProblem):
        parse_unit_list("\n".join(f"Unit {n}" for n in range(30)))


@pytest.mark.parametrize("label, grade, fits", [
    ("5", "5", True), ("6", "5", False), ("6-8", "7", True), ("6-8", "5", False),
    ("K-2", "1", True), ("9-VocationalTraining", "11", True), ("K", "K", True),
])
def test_grade_labels(label, grade, fits):
    assert grade_fits(label, grade) is fits


# ------------------------------------------------------------------ suggestions

def test_the_catalog_puts_the_class_grade_first_and_flags_a_borrowed_one(room):
    catalog = httpx.get(_url(room, "/catalog"), headers=_auth(room["teacher"]), timeout=15).json()
    codes = [s["code"] for s in catalog["standards"]]
    assert codes.index(room["fractions"]) < codes.index(room["gcf"])
    assert room["far"] not in codes, "only the grades beside the class"
    flags = {s["code"]: s["other_grade"] for s in catalog["standards"]}
    assert flags[room["fractions"]] is False and flags[room["gcf"]] is True
    assert next(s for s in catalog["standards"] if s["code"] == room["fractions"])["tier"] == "state"


def test_review_state_only_fills_a_missing_profile_state(room):
    def read(params):
        response = httpx.get(_url(room, "/catalog"), params=params, headers=_auth(room["teacher"]), timeout=15)
        response.raise_for_status()
        return response.json()

    profile_state = read({"state_if_missing": "AL"})["state_code"]
    assert profile_state != "AL"
    _sql("UPDATE teachers SET state_code = NULL WHERE teacher_id = %s::uuid", room["teacher_id"])
    selected = read({"state_if_missing": profile_state})
    assert any(s["code"] == room["fractions"] and s["tier"] == "state" for s in selected["standards"])
    assert read({})["state_code"] is None


def test_custom_wording_is_only_resolved_for_the_owner(room):
    state = _sql("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", room["teacher_id"])[0][0]
    framework = str(uuid.uuid4())
    code = f"5.T{uuid.uuid4().hex[:6].upper()}.3"
    _sql(
        """INSERT INTO standards_frameworks (framework_id, name, tier, state_code, is_active, priority, uploaded_by)
           VALUES (%s::uuid, 'Fictional teacher upload', 'custom', %s, true, 1, %s::uuid)""",
        framework, state, room["teacher_id"],
    )
    try:
        _sql(
            """INSERT INTO standards (standard_id, framework_id, code, description, grade_level, subject)
               VALUES (%s::uuid, %s::uuid, %s, 'Model equal groups.', '5', 'Math')""",
            str(uuid.uuid4()), framework, code,
        )
        public_codes = {s["code"] for s in load_state_units(state, "5", "Math")["standards"]}
        assert code not in public_codes
        assert standard_details([code], state, "5", "Math") == {}
        assert standard_details([code], state, "6", "Math", str(uuid.uuid4())) == {}
        assert standard_details([code], state, "5", "Math", room["teacher_id"])[code]["tier"] == "custom"
        conn = get_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                for sc, owner, allowed in [(state, room["teacher_id"], True), (state, None, False),
                                           (state, str(uuid.uuid4()), False), (None, None, False)]:
                    _, candidates = rank_topic_candidates(cur, "Model equal groups", state_code=sc,
                                                          grade="5", subject="Math", teacher_id=owner)
                    assert (code in {candidate["code"] for candidate in candidates}) is allowed
        finally:
            conn.close()
    finally:
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


def test_a_suggestion_uses_only_real_codes_and_saves_nothing(room):
    model = FakeModel({"units": [
        {"index": 0, "codes": [room["fractions"], room["gcf"], "INVENTED.1", room["far"]]},
        {"index": 1, "codes": [room["volume"]]},
    ]})
    result = draft_units(room["class_id"], room["teacher_id"], "Module 6: Fractions, GCF\nModule 5: Volume", client=model)
    assert result["suggested"] is True
    assert result["units"][0]["codes"] == [room["fractions"], room["gcf"]]
    assert result["units"][1]["codes"] == [room["volume"]]
    assert _names(room) == []
    assert _sql("SELECT COUNT(*) FROM curriculum_calendar WHERE class_id = %s::uuid", room["class_id"]) == [(0,)]


@pytest.mark.parametrize("typed, state", [
    ("Unit 3: Geometry", "Geometry"),
    ("module 4 - number and operations - fractions", "Number and Operations — Fractions"),
    ("  Rocks,   Minerals and Soil ", "Rocks, Minerals and Soil"),
])
def test_a_unit_name_matches_loosely(typed, state):
    assert custom_units._unit_key(typed) == custom_units._unit_key(state)


def test_the_catalog_offers_the_state_units_the_class_does_not_have(room):
    def state_units():
        catalog = httpx.get(_url(room, "/catalog"), headers=_auth(room["teacher"]), timeout=15).json()
        return {u["name"]: u for u in catalog["state_units"]}

    units = state_units()
    assert set(units) == {"Fractions", "Measurement and Data"}, "the class's own grade only"
    assert units["Fractions"]["codes"] == [room["fractions"]]
    assert not any(u["in_class"] for u in units.values())

    _save(room, ("Unit 1: Fractions", [room["fractions"]]))
    assert {name: u["in_class"] for name, u in state_units().items()} == {"Fractions": True, "Measurement and Data": False}


def test_a_state_unit_name_takes_its_standards_without_the_model(room):
    model = FakeModel({"units": [{"index": 0, "codes": [room["gcf"]]}]})
    result = draft_units(room["class_id"], room["teacher_id"],
                         "Fractions\nUnit 2: measurement and data\nModule 6: GCF and LCM", client=model)
    assert [u["codes"] for u in result["units"]] == [[room["fractions"]], [room["volume"]], [room["gcf"]]]
    asked = model.sent[0]["messages"][0]["content"].split("STANDARDS:")[0]
    assert "0. Module 6: GCF and LCM" in asked
    assert "Fractions" not in asked and "measurement" not in asked

    silent = FakeModel(RuntimeError("not needed"))
    result = draft_units(room["class_id"], room["teacher_id"], "Fractions\nMeasurement and Data", client=silent)
    assert silent.sent == [] and result["suggested"] is True
    assert [u["codes"] for u in result["units"]] == [[room["fractions"]], [room["volume"]]]


def test_a_failed_suggestion_still_keeps_the_units(room):
    result = draft_units(room["class_id"], room["teacher_id"], "Module 5: Volume", client=FakeModel(RuntimeError("down")))
    assert result["suggested"] is False
    assert result["units"] == [{"name": "Module 5: Volume", "summary": "Volume", "codes": []}]
    assert result["note"] == custom_units.NO_SUGGESTION


def test_a_students_name_never_reaches_the_model(room):
    _roster(room["teacher"], room["class_id"], [(3, "Zephyrine")])
    model = FakeModel({"units": [{"index": 0, "codes": []}]})
    draft_units(room["class_id"], room["teacher_id"], "Extra fractions for Zephyrine", name="Reteach", single=True, client=model)
    assert "Zephyrine" not in json.dumps(model.sent)


# ------------------------------------------------------------------ saving

def test_a_saved_unit_works_across_the_app(room):
    _save(room, ("Module 6: Fractions", [room["fractions"], room["gcf"]]))
    coverage = get_standards_coverage(room["class_id"])
    assert coverage["has_curriculum"] is True
    assert coverage["units"][0]["source"] == "teacher"
    assert get_current_curriculum_context(room["class_id"])["current_unit"] == "Module 6: Fractions"

    detail = httpx.get(_url(room, "/standards"), headers=_auth(room["teacher"]), timeout=15).json()["standards"]
    assert detail[room["gcf"]]["description"].startswith("Find the greatest common factor")
    assert detail[room["gcf"]]["other_grade"] is True
    assert detail[room["fractions"]]["other_grade"] is False

    unit = focus_options(room["class_id"])["units"][0]
    assert unit["name"] == "Module 6: Fractions"
    assert {s["code"]: s["other_grade"] for s in unit["standards"]} == {room["fractions"]: False, room["gcf"]: True}
    assert all(s["tier"] == "state" for s in unit["standards"])


def test_a_code_outside_the_list_is_refused(room):
    with pytest.raises(UnitProblem):
        _save(room, ("Module", [room["far"]]))
    assert _names(room) == []


def test_a_students_name_cannot_be_saved_in_a_unit(room):
    _roster(room["teacher"], room["class_id"], [(3, "Zephyrine")])
    with pytest.raises(UnitProblem):
        _save(room, ("Zephyrine's reteach", [room["fractions"]]))


def test_a_shared_standard_has_one_mark_and_counts_once(room):
    _save(room, ("Module 2", [room["fractions"]]), ("Module 6", [room["fractions"], room["volume"]]))
    assert get_standards_coverage(room["class_id"])["total_standards"] == 2
    response = httpx.put(_url(room, "/standards/taught"), headers=_auth(room["teacher"]),
                         json={"code": room["fractions"], "taught": True}, timeout=15)
    assert response.status_code == 200
    coverage = get_standards_coverage(room["class_id"])
    assert coverage["total_covered"] == 1
    assert [u["standards_covered"] for u in coverage["units"]] == [1, 1]


def test_full_year_never_replaces_a_teachers_unit(room, monkeypatch):
    _save(room, ("Module 6", [room["fractions"]]))
    monkeypatch.setattr(generator, "_ask_for_json", lambda *a, **k: {"units": [
        {"unit_name": "Generated", "standards": [room["fractions"], room["volume"]]},
    ]})
    state = _sql("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", room["teacher_id"])[0][0]
    result = generator.generate_curriculum_from_standards("5", "Math", state, scope="full_year", class_id=room["class_id"])
    assert "error" not in result
    assert _names(room) == ["Module 6", "Generated"]
    generator.generate_curriculum_from_standards("5", "Math", state, scope="full_year", class_id=room["class_id"])
    assert _names(room) == ["Module 6", "Generated"]


def test_an_edited_generated_unit_becomes_the_teachers(room, monkeypatch):
    unit_id = str(uuid.uuid4())
    _sql(
        """INSERT INTO curriculum_calendar (calendar_id, class_id, week_number, unit_name, standards_scheduled, sort_order, generation_source)
           VALUES (%s::uuid, %s::uuid, 1, 'Generated', %s::jsonb, 1, 'ai_generated')""",
        unit_id, room["class_id"], json.dumps([room["fractions"]]),
    )
    _sql("INSERT INTO class_intelligence (class_id, has_curriculum, current_calendar_id) VALUES (%s::uuid, true, %s::uuid)",
         room["class_id"], unit_id)
    response = httpx.put(_url(room, f"/own-units/{unit_id}"), headers=_auth(room["teacher"]), timeout=15,
                         json={"name": "My fractions", "summary": "", "standards": [room["fractions"], room["gcf"]]})
    assert response.status_code == 200, response.text
    assert _sql("SELECT generation_source FROM curriculum_calendar WHERE calendar_id = %s::uuid", unit_id) == [("teacher",)]
    monkeypatch.setattr(generator, "_ask_for_json", lambda *a, **k: {"units": [{"unit_name": "New", "standards": [room["volume"]]}]})
    state = _sql("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", room["teacher_id"])[0][0]
    generator.generate_curriculum_from_standards("5", "Math", state, scope="full_year", class_id=room["class_id"])
    assert "My fractions" in _names(room)


def test_an_old_hidden_unit_is_not_revealed_by_saving(room):
    _sql(
        """INSERT INTO curriculum_calendar (class_id, week_number, unit_name, standards_scheduled, generation_source)
           VALUES (%s::uuid, 1, 'Hidden old unit', '["[1]"]'::jsonb, 'ai_generated')""",
        room["class_id"],
    )
    _save(room, ("Module 6", [room["fractions"]]))
    assert _names(room) == ["Module 6"]


def test_units_can_be_put_in_order(room):
    saved = _save(room, ("One", []), ("Two", []), ("Three", []))
    ids = [u["calendar_id"] for u in saved]
    response = httpx.put(_url(room, "/own-units/order"), headers=_auth(room["teacher"]), timeout=15,
                         json={"calendar_ids": [ids[2], ids[0], ids[1]]})
    assert response.status_code == 200, response.text
    assert _names(room) == ["Three", "One", "Two"]
    assert [u["unit_number"] for u in get_standards_coverage(room["class_id"])["units"]] == [1, 2, 3]
    partial = httpx.put(_url(room, "/own-units/order"), headers=_auth(room["teacher"]), timeout=15,
                        json={"calendar_ids": ids[:2]})
    assert partial.status_code == 409


def test_deleting_a_unit_keeps_taught_marks_and_moves_the_position(room):
    saved = _save(room, ("One", [room["fractions"]]), ("Two", [room["volume"]]))
    httpx.put(_url(room, "/standards/taught"), headers=_auth(room["teacher"]),
              json={"code": room["volume"], "taught": True}, timeout=15).raise_for_status()
    first = saved[0]["calendar_id"]
    assert httpx.delete(_url(room, f"/own-units/{first}"), headers=_auth(room["teacher"]), timeout=15).status_code == 200
    assert _names(room) == ["Two"]
    assert get_current_curriculum_context(room["class_id"])["current_unit"] == "Two"
    assert _sql("SELECT COUNT(*) FROM class_standards_taught WHERE class_id = %s::uuid", room["class_id"]) == [(1,)]

    last = saved[1]["calendar_id"]
    assert httpx.delete(_url(room, f"/own-units/{last}"), headers=_auth(room["teacher"]), timeout=15).json()["units_left"] == 0
    assert get_standards_coverage(room["class_id"])["has_curriculum"] is False


def test_another_teacher_cannot_touch_a_classs_units(room):
    unit_id = _save(room, ("Module 6", [room["fractions"]]))[0]["calendar_id"]
    other = _register("ownother")
    headers = _auth(other)
    responses = [
        httpx.get(_url(room, "/catalog"), headers=headers, timeout=15),
        httpx.post(_url(room, "/own-units/draft"), headers=headers, json={"text": "Module 1"}, timeout=15),
        httpx.post(_url(room, "/own-units"), headers=headers, json={"units": [{"name": "X"}]}, timeout=15),
        httpx.put(_url(room, f"/own-units/{unit_id}"), headers=headers, json={"name": "X"}, timeout=15),
        httpx.put(_url(room, "/own-units/order"), headers=headers, json={"calendar_ids": [unit_id]}, timeout=15),
        httpx.delete(_url(room, f"/own-units/{unit_id}"), headers=headers, timeout=15),
    ]
    assert [r.status_code for r in responses] == [403] * 6
    assert _names(room) == ["Module 6"]


def test_a_unit_from_another_class_cannot_be_changed(room):
    unit_id = _save(room, ("Module 6", [room["fractions"]]))[0]["calendar_id"]
    second_class = _new_class(room["teacher"])
    url = f"{API}/api/v1/classes/{second_class}/intelligence/curriculum/own-units/{unit_id}"
    assert httpx.delete(url, headers=_auth(room["teacher"]), timeout=15).status_code == 404
    assert _names(room) == ["Module 6"]
