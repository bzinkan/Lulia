"""A teacher in a state Lulia does not have is told so, and Common Core fills in where it can (Phase 204).

Brian asked (2026-12-13) whether a teacher who signs up in any state gets their state's standards. They did
not: the live site holds Ohio and Common Core, and for every other state

  - Curriculum showed no math at all, because every Common Core math standard was read as a "lettered part"
    of its cluster heading and dropped with it;
  - a grade 6-8 science or social studies class was handed Common Core's reading standards for science and
    history texts as if they were its science or history standards;
  - Create attached Common Core codes with no word that they were not the state's.

No network and no database: rows are copied from the national table, and every query is stubbed.

    docker compose exec api pytest tests/test_state_standards_honest.py -q
"""
from __future__ import annotations

import pytest

from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import curriculum_units as units
from src.lms_agents.tools import custom_units
from src.lms_agents.tools import standards_match as sm
from src.lms_agents.tools.curriculum_units import clean_standards, group_units

FRACTIONS = "Number and Operations—Fractions"


def row(rid, code, description, domain, parent=None, *, subject="Math", grade="4", tier="national"):
    return {
        "standard_id": rid, "parent_id": parent, "code": code, "description": description, "domain": domain,
        "grade_level": grade, "subject": subject, "framework_name": "Common Core State Standards", "tier": tier,
        "state_code": None,
    }


def common_core_math():
    """Grade 4 fractions as the national table holds them: a domain, its clusters, their standards, their parts."""
    return [
        row("d", "[0]", "Number and Operations—Fractions", FRACTIONS),
        row("a", "CCSS.Math.Content.4.NF.A", "Extend understanding of fraction equivalence and ordering.", FRACTIONS, "d"),
        row("a1", "CCSS.Math.Content.4.NF.A.1", "Explain why a fraction a/b is equivalent to (n × a)/(n × b).", FRACTIONS, "a"),
        row("a2", "CCSS.Math.Content.4.NF.A.2", "Compare two fractions with different numerators.", FRACTIONS, "a"),
        row("b", "CCSS.Math.Content.4.NF.B", "Build fractions from unit fractions.", FRACTIONS, "d"),
        row("b3", "CCSS.Math.Content.4.NF.B.3", "Understand a fraction a/b with a > 1 as a sum of fractions 1/b.", FRACTIONS, "b"),
        row("b3a", "CCSS.Math.Content.4.NF.B.3a", "Understand addition of fractions as joining parts.", FRACTIONS, "b3"),
        row("b3c", "CCSS.Math.Content.4.NF.B.3c", "Add and subtract mixed numbers with like denominators.", FRACTIONS, "b3"),
        row("p", "[0]", "Standards for Mathematical Practice", "Standards for Mathematical Practice"),
        row("mp1", "CCSS.Math.Practice.MP1", "Make sense of problems.", "Standards for Mathematical Practice", "p"),
    ]


# ---------------------------------------------------------------------------
# 1. The cleaner reads Common Core the way it is coded
# ---------------------------------------------------------------------------
def test_common_core_math_standards_are_kept_and_their_parts_stay_with_them():
    kept = clean_standards(common_core_math(), "Math")
    # Before: []. A standard under a cluster was dropped as a "part" of the cluster, and the cluster as a heading.
    assert [s["code"] for s in kept] == [
        "CCSS.Math.Content.4.NF.A.1", "CCSS.Math.Content.4.NF.A.2", "CCSS.Math.Content.4.NF.B.3",
    ]
    assert [(u["name"], u["standards_count"]) for u in group_units(kept)] == [(FRACTIONS, 3)]


def test_a_state_that_holds_its_math_in_both_spellings_keeps_its_own():
    """Ohio's set, like about twenty others, has each math standard twice: 4.NF.1 and CCSS.Math.Content.4.NF.A.1.
    Reading Common Core's spelling as real standards must not double such a list (Ohio's 4th grade went 27 -> 55)."""
    own = [
        row("od", "[0]", "Number and Operations—Fractions", FRACTIONS, tier="state"),
        row("o1", "4.NF.1", "Explain why a fraction a/b is equivalent to (n × a)/(n × b).", FRACTIONS, "od", tier="state"),
        row("o2", "4.NF.2", "Compare two fractions with different numerators.", FRACTIONS, "od", tier="state"),
    ]
    both = clean_standards(own + common_core_math(), "Math")
    assert [s["code"] for s in both] == ["4.NF.1", "4.NF.2"]
    assert all("_common_core_spelling" not in s for s in both)                # a working mark, never handed on
    assert all("_common_core_spelling" not in s for s in clean_standards(common_core_math(), "Math"))


def test_asking_for_parts_still_gives_parts():
    codes = [s["code"] for s in clean_standards(common_core_math(), "Math", include_parts=True)]
    assert "CCSS.Math.Content.4.NF.B.3a" in codes and "CCSS.Math.Content.4.NF.B.3c" in codes
    assert "CCSS.Math.Content.4.NF.A" not in codes and "CCSS.Math.Practice.MP1" not in codes


def test_a_states_own_lettered_parts_are_still_parts():
    """Ohio's layout, which the cleaner was built on, reads as it did."""
    rows = [
        row("d", "[0]", "Ratios and Proportional Relationships", "Ratios and Proportional Relationships", tier="state"),
        row("c", "6.RP.A", "Understand ratio concepts.", "Ratios and Proportional Relationships", "d", tier="state"),
        row("s", "6.RP.3", "Use ratio reasoning.", "Ratios and Proportional Relationships", "c", tier="state"),
        row("sa", "6.RP.3.a", "Make tables of equivalent ratios.", "Ratios and Proportional Relationships", "s", tier="state"),
        row("sb", "6.RP.3b", "Solve unit rate problems.", "Ratios and Proportional Relationships", "s", tier="state"),
    ]
    assert [s["code"] for s in clean_standards(rows, "Math")] == ["6.RP.3"]


def test_reading_standards_for_science_and_history_are_not_those_subjects():
    """The national table files these under Science and Social Studies, beneath headings such as "Key Ideas and
    Details:" that say nothing of literacy. An unloaded state's grade 7 science class was shown 19 of them."""
    science = [
        row("h", "[0]", "Key Ideas and Details:", "Key Ideas and Details:", subject="Science", grade="6-8"),
        row("r1", " CCSS.ELA-LITERACY.RST.6-8.1", "Cite specific textual evidence to support analysis of science texts.",
            "Key Ideas and Details:", "h", subject="Science", grade="6-8"),
        row("w", "[0]", "Text Types and Purposes", "Text Types and Purposes", subject="Science", grade="6-8"),
        row("w2", "CCSS.ELA-Literacy.WHST.6-8.2", "Write informative texts, including scientific procedures.",
            "Text Types and Purposes", "w", subject="Science", grade="6-8"),
    ]
    assert clean_standards(science, "Science") == []
    history = [
        row("h", "[0]", "Craft and Structure:", "Craft and Structure:", subject="Social Studies", grade="6-8"),
        row("r4", "CCSS.ELA-LITERACY.RH.6-8.4", "Determine the meaning of words in a history text.",
            "Craft and Structure:", "h", subject="Social Studies", grade="6-8"),
    ]
    assert clean_standards(history, "Social Studies") == []
    # A real science standard beside them is kept, and an English class keeps its reading standards.
    ngss = row("ls", "MS-LS1-1", "Conduct an investigation to provide evidence that living things are made of cells.",
               "Life Science", subject="Science", grade="6-8")
    assert [s["code"] for s in clean_standards(science + [ngss], "Science")] == ["MS-LS1-1"]
    reading = [
        row("h", "[0]", "Key Ideas and Details:", "Reading: Informational Text", subject="ELA", grade="6"),
        row("ri", "CCSS.ELA-Literacy.RI.6.1", "Cite textual evidence.", "Reading: Informational Text", "h", subject="ELA", grade="6"),
    ]
    assert [s["code"] for s in clean_standards(reading, "ELA")] == ["CCSS.ELA-Literacy.RI.6.1"]


# ---------------------------------------------------------------------------
# 2. Curriculum says which of two things is true
# ---------------------------------------------------------------------------
class _NoDb:
    def cursor(self, **_kw):
        return self

    def close(self):
        pass


@pytest.fixture
def lists(monkeypatch):
    """Stub the two queries `load_state_units` makes, and whether the state is loaded."""
    world = {"state": [], "national": [], "loaded": False}
    monkeypatch.setattr(units, "get_connection", lambda: _NoDb())
    monkeypatch.setattr(units, "state_is_loaded", lambda cur, state: world["loaded"])
    monkeypatch.setattr(units, "_fetch_rows",
                        lambda cur, grade, subject, where, params, **kw: world["national" if "national" in where else "state"])
    return world


def test_a_state_lulia_does_not_have_gets_common_core_math_and_is_told(lists):
    lists.update(national=common_core_math(), loaded=False)
    got = units.load_state_units("TX", "4", "Mathematics")
    assert got["is_fallback"] and len(got["standards"]) == 3 and got["units"]
    assert got["note"] == "Lulia doesn't have Texas standards yet, so these come from Common Core."   # not "TX standards"
    assert got["framework_name"] == "Common Core State Standards"


def test_a_state_lulia_does_not_have_is_told_when_common_core_has_nothing_either(lists):
    lists.update(national=[], loaded=False)
    got = units.load_state_units("TX", "5", "Science")
    assert got["standards"] == [] and got["units"] == [] and not got["is_fallback"]
    assert got["note"] == (
        "Lulia doesn't have Texas standards yet, and Common Core has none for Science, so there are no standards "
        "to list for this class. Create still makes materials for it from your topic and the grade.")


def test_a_loaded_state_with_nothing_for_one_class_is_not_called_missing(lists):
    """California is loaded and has no social studies rows: that is a gap in one class, not a missing state."""
    lists.update(national=common_core_math(), loaded=True)
    got = units.load_state_units("CA", "4", "Math")
    assert got["is_fallback"]
    assert got["note"] == "Lulia doesn't have California standards for this class yet, so these come from Common Core."
    lists.update(national=[])
    empty = units.load_state_units("CA", "4", "Social Studies")
    assert empty["standards"] == [] and empty["note"] is None and not empty["is_fallback"]


def test_a_states_own_list_carries_no_note(lists):
    lists.update(loaded=True, national=common_core_math(), state=[
        row("d", "[0]", "Number and Operations - Fractions", FRACTIONS, tier="state"),
        row("s", "4.NF.1", "Explain why a fraction is equivalent to another.", FRACTIONS, "d", tier="state"),
    ])
    got = units.load_state_units("OH", "4", "Math")
    assert [s["code"] for s in got["standards"]] == ["4.NF.1"] and not got["is_fallback"] and got["note"] is None


def test_lulia_only_says_a_state_is_missing_when_it_knows():
    class Cur:
        def __init__(self, answer=None, fail=False):
            self.answer, self.fail, self.asked = answer, fail, []

        def execute(self, sql, params=()):
            if self.fail:
                raise RuntimeError("connection lost")
            self.asked.append(params)

        def fetchone(self):
            return self.answer

    yes, no = Cur({"loaded": True}), Cur((False,))
    assert sm.state_is_loaded(yes, "oh") is True and yes.asked == [("OH",)]
    assert sm.state_is_loaded(no, "TX") is False             # a plain tuple cursor reads the same
    assert sm.state_is_loaded(Cur(None), "TX") is None       # no answer
    assert sm.state_is_loaded(Cur(fail=True), "TX") is None  # the question failed
    assert sm.state_is_loaded(None, "TX") is None and sm.state_is_loaded(yes, "") is None


# ---------------------------------------------------------------------------
# 3. A state's list and Common Core are never mixed
# ---------------------------------------------------------------------------
def _units(code, *, fallback):
    standard = {"code": code, "description": f"Standard {code}", "strand": "Algebra", "topic": "", "grade_level": code[0]}
    return {"note": "these come from Common Core" if fallback else None, "is_fallback": fallback,
            "units": [{"unit_id": "algebra", "name": "Algebra", "standards": [standard]}]}


def test_a_grade_beside_the_classs_joins_only_from_the_same_place(monkeypatch):
    by_grade = {"8": _units("8.EE.1", fallback=False), "7": _units("7.EE.1", fallback=False),
                "9": _units("9.CC.1", fallback=True)}       # the state has no grade 9 list, so 9 is Common Core
    monkeypatch.setattr(custom_units, "load_state_units", lambda state, grade, subject: by_grade[grade])
    found = custom_units.grade_catalog("OH", "8", "Math")
    assert [s["code"] for s in found["standards"]] == ["8.EE.1", "7.EE.1"] and not found["fallback"]

    by_grade.update({"8": _units("8.CC.1", fallback=True), "9": _units("9.CC.1", fallback=True)})
    found = custom_units.grade_catalog("TX", "8", "Math")   # Common Core at 8 and 9; one stray state grade is left out
    assert [s["code"] for s in found["standards"]] == ["8.CC.1", "9.CC.1"] and found["fallback"]


# ---------------------------------------------------------------------------
# 4. Create says whose codes they are
# ---------------------------------------------------------------------------
class _Asks:
    """The cursor Create's turn holds: it answers only the "is this state loaded" question."""

    def __init__(self, loaded):
        self.loaded = loaded

    def execute(self, sql, params=()):
        assert "standards_frameworks" in sql

    def fetchone(self):
        return None if self.loaded is None else {"loaded": self.loaded}


NATIONAL = {"standard_id": "id-1", "code": "CCSS.Math.Content.4.NF.A.1", "tier": "national", "state_code": None,
            "description": "Explain why a fraction a/b is equivalent to a fraction (n × a)/(n × b)."}


@pytest.fixture
def matcher(monkeypatch):
    """No clean list of the state's (as for a state Lulia does not have), and a canned answer from the wide search."""
    answer = {"matches": [NATIONAL], "method": "keyword", "fallback": None}
    monkeypatch.setattr(orch.topic_standards, "match", lambda *a, **kw: None)
    monkeypatch.setattr(orch, "match_topic", lambda cur, topic, **kw: dict(answer))
    return answer


def test_create_names_common_core_when_the_state_is_not_loaded(matcher):
    ctx = {"grade": "4", "subject": "Math", "state_code": "TX"}
    codes = orch.match_codes(_Asks(False), "equivalent fractions", ctx, "teacher")
    assert [c["code"] for c in codes] == ["CCSS.Math.Content.4.NF.A.1"]
    # Before: no note at all, so the reply read as if 4.NF.A.1 were a Texas code.
    assert ctx["codes_note"] == "Lulia doesn't have Texas standards yet, so these are Common Core codes."


def test_create_says_why_no_code_is_attached_when_the_state_is_not_loaded(matcher):
    matcher.update(matches=[], method="none", fallback={
        "reason": "no_fit", "topic": "the water cycle", "state_code": "TX", "grade": "5", "used": None})
    ctx = {"grade": "5", "subject": "Science", "state_code": "TX"}
    assert orch.match_codes(_Asks(False), "the water cycle", ctx, "teacher") == []
    note = ctx["codes_note"]
    assert note == "Lulia doesn't have Texas standards yet, so no standard is attached."
    assert orch._note_shown(note) == note        # said in full, never cut to "No standard attached."


def test_create_names_the_grade_when_common_core_is_another_grades(matcher):
    matcher.update(fallback={"reason": "no_fit", "state_code": "TX", "grade": "5", "used": "adjacent_grade", "used_grade": "4"})
    ctx = {"grade": "5", "subject": "Math", "state_code": "TX"}
    orch.match_codes(_Asks(False), "equivalent fractions", ctx, "teacher")
    # Before: "I found no Texas 5th grade standard on equivalent fractions, so these are Texas 4th grade codes."
    assert ctx["codes_note"] == "Lulia doesn't have Texas standards yet, so these are Common Core 4th grade codes."


def test_a_loaded_state_keeps_the_matchers_own_sentence(matcher):
    matcher.update(matches=[], method="none", fallback={
        "reason": "no_fit", "topic": "the water cycle", "state_code": "OH", "grade": "5", "used": None})
    for knows in (True, None):                   # Ohio is loaded, or Lulia could not tell: never "doesn't have"
        ctx = {"grade": "5", "subject": "Science", "state_code": "OH"}
        orch.match_codes(_Asks(knows), "the water cycle", ctx, "teacher")
        assert ctx["codes_note"] == "I found no Ohio 5th grade standard on the water cycle, so the sheet carries no standard code."
    matcher.update(matches=[NATIONAL], method="keyword", fallback=None)
    ctx = {"grade": "4", "subject": "Math", "state_code": "OH", "codes_note": "stale"}
    orch.match_codes(_Asks(True), "equivalent fractions", ctx, "teacher")
    assert "codes_note" not in ctx


def test_a_teachers_own_standards_need_no_word_about_the_state():
    own = {"code": "DIO.4.3", "tier": "custom"}
    assert sm.missing_state_note("TX", [own]) is None
    assert sm.missing_state_note("TX", [own, NATIONAL]) == "Lulia doesn't have Texas standards yet, so these are Common Core codes."
    ngss = {"code": "5-ESS2-1", "tier": "state", "state_code": "MA"}
    assert sm.missing_state_note("tx", [ngss], {"used": "national"}) == "Lulia doesn't have Texas standards yet, so these are NGSS codes."
