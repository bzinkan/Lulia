import pytest

from src.lms_agents.tools import pedagogy_director as pd, assignment_docx, assignment_pptx, visual_images


@pytest.mark.parametrize("grade,band", [("K","k2"), ("4","g35"), ("7","g68"), ("11","g912")])
def test_learning_design_covers_every_discipline(grade, band):
    labels = dict(math="Math", science="Science", ela="ELA", social="Social Studies", computing="Computer Science",
                  arts="Visual Arts", music="Music", pe="Physical Education", health="Health", business="Business",
                  drama="Drama", languages="Spanish")
    for family, subject in labels.items():
        pack = pd.load_pack(grade, subject)
        assert pack["_pack_id"] == f"{band}_{family}"
        design = pack["instructional_design"]
        assert design["visual"] and design["misconception"] and design["verification"]
        assert design["example"] and design["evidence"] and design["method"]


def test_mandatory_figure_blocks_broken_office_exports(monkeypatch):
    monkeypatch.setattr(visual_images, "draw", lambda *a, **kw: [None])
    q = {"number": 3, "visual": {"type": "bar_chart", "values": [1, 2]}}
    with pytest.raises(assignment_docx.DocxUnavailable, match="3"):
        assignment_docx._pictures_for({"groups": [{"questions": [q]}]}, {})
    with pytest.raises(assignment_pptx.PptxUnavailable, match="1"):
        assignment_pptx._deck_pictures([q], {}, {})
