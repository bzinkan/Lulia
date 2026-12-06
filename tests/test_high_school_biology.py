"""Regressions for the stored high-school Biology worksheets."""
from xml.etree import ElementTree as ET

import pytest

from src.lms_agents.tools import mermaid_renderer as mr
from src.lms_agents.tools import visual_renderer as vr


def test_mendelian_square_is_blank_until_the_key_and_uses_both_parents():
    visual = {"type": "punnett_square", "parents": ["aa", "Aa"]}
    student = ET.fromstring(vr.render_visual(visual))
    teacher = ET.fromstring(vr.render_visual(vr.for_answer_key(visual)))
    def labels(svg):
        return [n.text for n in svg.iter() if n.tag.rsplit("}", 1)[-1] == "text"]

    assert labels(student) == ["a", "a", "A", "a"]
    assert labels(teacher) == ["a", "a", "A", "a", "Aa", "Aa", "aa", "aa"]
    assert "reveal" not in visual


@pytest.mark.parametrize("parents", [None, ["Aa", "Bb"], ["AA", "AAA"], ["Bb", "b<html>"]])
def test_unsupported_parent_pairs_have_no_misleading_grid(parents):
    from src.lms_agents.tools.punnett_square import valid_parents
    visual = {"type": "punnett_square", "parents": parents}
    assert not valid_parents(visual)
    assert "<svg" not in vr.render_visual(visual)


def test_flow_chart_breaks_the_sheet_09_label_at_a_word_boundary():
    visual = {"type": "flow_chart", "nodes": ["Light-dependent reactions", "Calvin cycle"]}
    code = mr.code_for(visual)
    assert 'n0["Light-<br/>dependent<br/>reactions"]' in code
    assert 'n1["Calvin cycle"]' in code
    assert "Light-dependent reactions" in mr.fallback_html(visual)


def test_offline_draft_tool_knows_all_six_high_school_subjects():
    from scripts.build_diagram_library import SUBJECTS
    subjects = {"animal_cell", "mitosis", "dna", "cell_membrane", "chloroplast", "mitochondrion"}
    assert subjects <= SUBJECTS.keys()
    for topic in subjects:
        assert SUBJECTS[topic]["size"] and SUBJECTS[topic]["prompt"]


def test_candidate_drawings_have_sound_files_and_anchor_plans(monkeypatch):
    from src.lms_agents.tools import diagram_library as dl
    active_dir = dl.ASSET_DIR
    active = dl.read_manifest_file()["diagrams"]
    monkeypatch.setattr(dl, "ASSET_DIR", active_dir / "candidates")
    proposals = dl.read_manifest_file()
    assert "awaiting human inspection" in proposals["review_status"]
    assert dl.check_manifest(proposals) == []
    for subject_id, entry in proposals["diagrams"].items():
        assert subject_id not in active
        drawing = dl.plan(entry["title"], list(entry["parts"]))
        assert drawing and len(drawing["callouts"]) == len(entry["parts"])
