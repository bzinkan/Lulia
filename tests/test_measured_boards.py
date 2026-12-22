"""Board marks must match the cells in the approved teacher record."""
from copy import deepcopy

import pytest

from src.lms_agents.tools import teacher_guide_pages as pages


def _example():
    order = dict(package_mode="unit", output_template_id="teacher_guide",
                 lesson_collection=dict(record=[["Patch", "Length in meters", "Width in meters"],
                                                ["Birch", 5, 3], ["Elm", 7, 2]]))
    grid = dict(type="array", rows=3, cols=5)
    guide = dict(steps=[
        dict(name="Count intervals", say="Trace the left edge of Birch from grid point to grid point.",
             write="Each cell edge is one meter.", picture=grid),
        dict(name="Cover Elm", say="Trace one grid square in Elm.", picture=None)],
        mistake=dict(wrong="Four points mean four meters.", pictures=[grid]),
        practice=dict(items=[dict(problem="Find Birch’s area.", picture=grid)]))
    return dict(guide=guide), order


def test_actual_grid_has_endpoints_and_preserves_public_and_private_text():
    content, order = _example()
    before = deepcopy(content)
    prepared = pages.measured_guide(content, order)
    assert content == before
    assert prepared["guide"]["practice"]["items"][0]["picture"]["name"] == "Birch"
    slides = pages.board_slides(prepared)
    assert len(slides) == 3
    assert slides[0]["html"].count("<circle ") == 16  # 2 × (5 + 3) endpoints, corners counted once
    assert "Trace the left" in slides[0]["notes"] and "Trace the left" not in slides[0]["html"]
    assert "Elm" in slides[1]["html"] and "Elm" in slides[1]["description"]
    assert slides[2]["html"].count("<circle ") == 16
    board, count = pages.board_print_document(prepared)
    assert count == 3 and board.count('role="img"') == 3
    assert pages.measured_guide(prepared, order) is prepared


@pytest.mark.parametrize("case", ["counters", "wrong_size", "wrong_name", "ambiguous", "private",
                                   "custom", "no_record", "not_unit", "no_instruction"])
def test_do_not_turn_other_objects_or_guesses_into_a_board_grid(case):
    content, order = _example()
    step = content["guide"]["steps"][0]
    if case == "counters":
        step["say"] = "Place counters on the grid points."
    elif case == "wrong_size":
        step["picture"]["cols"] = 10
    elif case == "wrong_name":
        step["say"] = "Trace the grid points for Elm."
    elif case == "ambiguous":
        order["lesson_collection"]["record"].append(["Oak", 5, 3])
        step["say"] = "Trace a grid point."
    elif case == "private":
        order["lesson_collection"]["teacher_only"] = True
    elif case == "custom":
        step["picture"]["color"] = "red"
    elif case == "no_record":
        order.pop("lesson_collection")
    elif case == "not_unit":
        order.pop("package_mode")
    else:
        for s in content["guide"]["steps"]:
            s["say"] = "Look at this array."
    result = pages.measured_guide(content, order)
    assert result["guide"]["steps"][0]["picture"]["type"] == "array"
