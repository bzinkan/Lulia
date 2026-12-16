"""Automatic filing uses only the selected class's units and visible materials."""

from src.lms_agents.tools.library_units import UnitIndex


def _index():
    return UnitIndex([
        {"id": "a", "name": "Module 10: Rational Numbers", "current": False,
         "codes": ["6.NS.6", "6.NS.7"],
         "lessons": [{"id": "l1", "title": "Opposite values"}, {"id": "l2", "title": "Find distance"}]},
        {"id": "b", "name": "Module 11: The Coordinate Plane", "current": True, "calendar_ids": ["c"],
         "lessons": [{"id": "l3", "title": "L2 Graph polygons", "textbook": {"key": "hmh"},
                      "target_standards": ["6.G.3", "6.NS.6", "6.NS.8"]},
                     {"id": "l4", "title": "L3 Find distance"}, {"id": "l5", "title": "Review"}]},
    ])


def _sheet(key, **extra):
    return {"id": key, "title": "Class practice", "template": "worksheet", "plan_id": None, "assigned_date": None,
            "book_key": None, "book_title": None, "terms": None, "topic": "", "source_assignment_id": None, **extra}


def test_unmistakable_unit_or_lesson_words_only():
    index = _index()
    assert index.match("Coordinate Planes Quiz") == "b"
    assert index.match("Find Distance on the Coordinate Plane") == "b"
    assert index.match("Mod 11 Review") == "b"
    assert index.match("Graph Polygons: Exit Ticket") == "b"
    assert index.match("Module 1") is None
    assert index.match("The coordinate grid") is None
    assert index.match("Find distance") is None
    assert index.match("Module 10 and Module 11") is None
    assert index.match("Module 11 and Module 12", codes=["6.G.3"]) is None
    assert index.match("Rational Numbers", "Coordinate Planes") is None
    assert index.match("Review") is None


def test_standards_only_if_each_points_to_the_same_unit_and_the_words_are_neutral():
    index = _index()
    assert index.match("Missing Vertex", codes=["6.G.3", "CCSS.Math.Content.6.NS.8"]) == "b"
    assert index.match("Review", codes=["6.NS.6"]) is None
    assert index.match("Review", codes=["6.G.3", "6.NS.7"]) is None
    assert index.match("Review", codes=["6.G.3", "unknown"]) is None
    assert index.match("Find distance", codes=["6.G.3"]) is None
    assert index.match("Module 10 and Module 11", codes=["6.G.3"]) is None


def test_mixed_week_is_split_by_linked_lesson_and_warm_up_follows_its_own_topic():
    plans = [{"id": "week", "lessons": [{"lesson_id": "l1", "date": "2026-12-07"},
                                        {"lesson_id": "l3", "date": "2026-12-08"}]},
             {"id": "focus", "lessons": [], "focus_id": "c"}]
    sheets = [_sheet("mon", plan_id="week", assigned_date="2026-12-07"),
              _sheet("tue", plan_id="week", assigned_date="2026-12-08"),
              _sheet("warm", plan_id="week", assigned_date="2026-12-08", template="warm_up",
                     topic="Opposite values. Learning objective: Is it the opposite?"),
              _sheet("other", assigned_date="2026-12-08"), _sheet("quiz", plan_id="focus")]
    assert _index().file_work(sheets, plans, []) == {
        "week": None, "focus": "b", "mon": "a", "tue": "b", "warm": "a", "other": None, "quiz": "b"}


def test_revisions_slides_and_games_follow_their_sources_within_this_class():
    sheets = [_sheet("deck", source_assignment_id="v2"), _sheet("v2", source_assignment_id="v1"),
              _sheet("v1", book_key="hmh"), _sheet("other", terms="Rational Numbers"),
              _sheet("external", source_assignment_id="foreign")]
    games = [{"id": "game", "sheets": ["v1", "v2"], "assignment_id": None},
             {"id": "mixed", "sheets": ["v1", "other"], "assignment_id": None}]
    assert _index().file_work(sheets, [], games) == {
        "deck": "b", "v2": "b", "v1": "b", "other": "a", "external": None, "game": "b", "mixed": None}
