from copy import deepcopy
import pytest
from src.lms_agents.tools import lesson_collection as packs
from src.lms_agents.tools.learning_design import _METHODS


@pytest.mark.parametrize("family", list(_METHODS))
@pytest.mark.parametrize("grade", ["K", "4", "7", "11"])
def test_visual_direction_for_every_band_and_family(family, grade):
    name = {"computing": "Computer science", "languages": "World languages"}.get(family, family)
    plan = packs.visual_plan({"grade_level": grade, "subject": name, "topic": "compare two examples"})
    assert plan["family"] == family and plan["instruction"] and plan["access"]
    assert plan["method"] and "grayscale" in packs.guidance({"subject": name, "grade_level": grade})


def test_exact_and_authentic_visuals_are_never_synthesized():
    for subject, topic, method in [("Math", "Pencils", "structured"),
                                   ("History", "Primary source photograph", "credited_source"),
                                   ("Science", "microscope specimen", "specimen_photo"),
                                   ("Biology", "graph population data", "structured")]:
        assert packs.visual_plan({"subject": subject, "topic": topic})["method"] == method
    assert packs.visual_plan({"subject": "Science", "figures": [{"letter": "A"}]})["method"] == "shared"


def test_plan_revision_locality_and_no_private_payload():
    day = dict(day="mon", date="2026-12-14", topic="Rates", learning_objectives=["Compare unit rates."],
               lesson_connections={"terms": ["per unit"], "example": "6 pencils cost $3.",
                                   "evidence": "Compare equal units", "roster": "SECRET"},
               work_orders=[{"output_template_id": "worksheet"}])
    order = dict(output_template_id="worksheet", subject="Math", grade_level="6",
                 figures=[{"letter": "A", "image": "BASE64"}])
    first = packs.snapshot(day, order)
    assert first and len(first["version"]) >= 16
    assert "SECRET" not in str(first) and "BASE64" not in str(first)
    assert first == packs.snapshot(day, dict(order, output_template_id="student_slides"))
    assert first == packs.snapshot(dict(day, work_orders=[]), order)
    other = deepcopy(day)
    other["lesson_connections"]["terms"] = ["unit price"]
    assert packs.snapshot(other, order)["version"] != first["version"]
    text = packs.guidance(dict(order, lesson_collection=first))
    assert "per unit" in text and "equal units" in text and "BASE64" not in text
    assert not packs.snapshot(day, dict(order, output_template_id="warm_up"))
    assert not packs.snapshot({"day": "mon"}, order)
