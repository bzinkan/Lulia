"""The checker receives the same tracing landmarks that students see."""
from src.lms_agents.crews.assignment_crew import printed_view
from src.lms_agents.tools import rectangle_grid


def test_gate_grid_review_uses_actual_renderer_description():
    v = dict(type="rectangle_grid", name="Gate", columns=5, rows=3, unit="m")
    q = dict(question_number=1, question_text="Trace the edge starting at the dot.", visual=v)
    row, = printed_view({"questions": [q]}, {}, "warm_up")["questions"]
    assert row["printed_visual_description"] == rectangle_grid.describe(v)
    assert "top left" in row["printed_visual_description"]
    assert "5 columns and 3 rows" in row["printed_visual_description"]
    assert "<circle" in rectangle_grid.svg(v)
    assert "printed_visual_description" not in q
    q["visual"] = {"type": "rectangle_grid", "name": "Missing"}
    row, = printed_view({"questions": [q]}, {}, "warm_up")["questions"]
    assert "printed_visual_description" not in row
