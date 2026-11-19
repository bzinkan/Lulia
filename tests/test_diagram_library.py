"""The science diagram library: unlabelled line drawings made offline (OpenAI
Images API, scripts/build_diagram_library.py), labelled by code at render time.

A `labeled_diagram` whose subject names a library drawing, and whose labels
all name parts of it, prints the drawing with numbered callouts: write-on
lines and a word bank on the student copy, the labels on the key. Anything
else prints the word-bank task it printed before. These tests build a small
library of their own in a temporary folder, so they do not depend on the
drawings being committed; the last block checks the real manifest when it is
there. No browser, no model and no network.

Run: docker compose exec api pytest tests/test_diagram_library.py -v
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import socket

import pytest
from PIL import Image

from src.lms_agents.tools import diagram_library as dl
from src.lms_agents.tools import template_renderer as tr
from src.lms_agents.tools import visual_renderer as vr

REAL_DIR = dl.ASSET_DIR


def _png(w: int = 200, h: int = 100) -> bytes:
    im = Image.new("LA", (w, h), (0, 0))
    for x in range(20, 180):
        im.putpixel((x, 50), (0, 255))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def lib(tmp_path, monkeypatch):
    """A one-drawing library ("plant cell") in a temporary folder."""
    data = _png()
    (tmp_path / "plant_cell.png").write_bytes(data)
    manifest = {"diagrams": {"plant_cell": {
        "title": "plant cell",
        "aliases": ["plant cell", "parts of a plant cell"],
        "file": "plant_cell.png", "width": 200, "height": 100,
        "sha256": hashlib.sha256(data).hexdigest(),
        "parts": {
            "cell wall": {"anchor": [5, 50], "side": "left"},
            "nucleus": {"anchor": [150, 40], "side": "right", "aliases": ["nuclei"]},
            "vacuole": {"anchor": [80, 60], "side": "left", "aliases": ["central vacuole"]},
            "mitochondrion": {"anchor": [170, 80], "aliases": ["mitochondria"]},
        },
    }}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(dl, "ASSET_DIR", tmp_path)
    dl.clear_cache()
    yield tmp_path
    dl.clear_cache()


def _svg(html: str) -> str:
    m = re.search(r"<svg class=\"library-diagram\".*?</svg>", html, re.S)
    return m.group(0) if m else ""


# ---------------------------------------------------------------------------
# 1. Lookup
# ---------------------------------------------------------------------------
def test_normalize_reduces_a_subject_to_what_matters():
    assert dl.normalize("The Parts of a Plant Cell (diagram)") == "plant cell"
    assert dl.normalize("Earth’s layers") == "earth layer" == dl.normalize("earth layers")
    assert dl.normalize("Roots") == "root" and dl.normalize("leaves") == "leaf" and dl.normalize("nucleus") == "nucleus"


def test_a_subject_finds_its_drawing_by_title_or_alias(lib):
    for subject in ("plant cell", "Plant Cells", "a labeled plant cell diagram", "Parts of a plant cell"):
        assert dl.find(subject) == "plant_cell", subject
    for subject in ("animal cell", "cell", "covered jar of warm water", "", None):
        assert dl.find(subject) is None, subject
    assert dl.subjects() == ["plant cell"]


def test_labels_become_callouts_numbered_in_label_order(lib):
    plan = dl.plan("plant cell", ["Nucleus", "mitochondria", "central vacuole"])
    assert [c["n"] for c in plan["callouts"]] == [1, 2, 3]
    assert [c["label"] for c in plan["callouts"]] == ["Nucleus", "mitochondria", "central vacuole"]  # as the sheet spells them
    assert [c["part"] for c in plan["callouts"]] == ["nucleus", "mitochondrion", "vacuole"]
    assert plan["callouts"][1]["side"] == "right"          # no side in the manifest: from the anchor's x
    assert plan["uri"].startswith("data:image/png;base64,")
    assert dl.plan("plant cell", [])["callouts"] == []      # no labels: the drawing alone


def test_a_label_that_is_not_a_part_or_names_a_part_twice_falls_back(lib):
    assert dl.plan("plant cell", ["nucleus", "chloroplast"]) is None    # not in this drawing
    assert dl.plan("plant cell", ["A", "B"]) is None                     # letters name nothing
    assert dl.plan("plant cell", ["nucleus", "nuclei"]) is None          # one part, two numbers
    assert dl.plan("animal cell", ["nucleus"]) is None


def test_a_missing_or_changed_file_falls_back(lib):
    (lib / "plant_cell.png").write_bytes(_png(201, 100))
    dl.clear_cache()
    assert dl.plan("plant cell", ["nucleus"]) is None
    assert any("sha256" in p for p in dl.check_manifest())
    (lib / "plant_cell.png").unlink()
    dl.clear_cache()
    assert dl.plan("plant cell", ["nucleus"]) is None
    assert any("missing" in p for p in dl.check_manifest())


def test_a_broken_manifest_entry_is_left_out(lib):
    m = json.loads((lib / "manifest.json").read_text(encoding="utf-8"))
    m["diagrams"]["plant_cell"]["parts"]["nucleus"]["anchor"] = [999, 40]
    (lib / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    dl.clear_cache()
    assert any("not inside" in p for p in dl.check_manifest())
    assert dl.find("plant cell") is None


# ---------------------------------------------------------------------------
# 2. Drawing
# ---------------------------------------------------------------------------
def test_student_copy_has_numbers_lines_and_a_word_bank(lib):
    out = vr.render_visual({"type": "labeled_diagram", "subject": "plant cell",
                            "labels": ["nucleus", "cell wall", "vacuole"], "hide_labels": True})
    svg = _svg(out)
    assert '<image href="data:image/png;base64,' in svg
    assert sorted(int(n) for n in re.findall(r">(\d+)</text>", svg)) == [1, 2, 3]
    assert svg.count("<line ") == 3 * 2 + 3                   # a haloed leader each, and a write-on line each
    for label in ("nucleus", "cell wall", "vacuole"):
        assert label not in svg                               # never on the student's drawing
    assert "Word bank" in out and all(f">{w}</span>" in out for w in ("cell wall", "nucleus", "vacuole"))
    assert out.index(">cell wall<") < out.index(">nucleus<") < out.index(">vacuole<")   # bank is alphabetical
    assert "Teacher:" not in out


def test_key_copy_shows_the_labels_on_the_drawing(lib):
    out = vr.render_visual({"type": "labeled_diagram", "subject": "plant cell", "labels": ["nucleus", "cell wall"]})
    svg = _svg(out)
    assert ">nucleus</text>" in svg and ">cell wall</text>" in svg
    assert "Word bank" not in out


def test_student_and_key_share_one_geometry(lib):
    v = {"type": "labeled_diagram", "subject": "plant cell", "labels": ["nucleus", "cell wall", "vacuole", "mitochondria"]}
    stu, key = _svg(vr.render_visual({**v, "hide_labels": True})), _svg(vr.render_visual(v))
    size = r'<svg class="library-diagram" width="([\d.]+)" height="([\d.]+)"'
    assert re.search(size, stu).groups() == re.search(size, key).groups()
    circles = r'<circle cx="([\d.]+)" cy="([\d.]+)" r="10.0"'
    assert re.findall(circles, stu) == re.findall(circles, key) and len(re.findall(circles, key)) == 4


def test_callouts_on_one_side_never_overlap():
    ys = vr._spread_callouts([50, 52, 55, 200, 201], 12, 120, 26)
    assert all(b - a >= 26 for a, b in zip(ys, ys[1:]))
    assert ys == sorted(ys) and ys[0] >= 12


def test_drawing_needs_no_network(lib, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network used at render time")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    assert "<image href=" in vr.render_visual({"type": "labeled_diagram", "subject": "plant cell", "labels": ["nucleus"]})


# ---------------------------------------------------------------------------
# 3. The fallback is unchanged
# ---------------------------------------------------------------------------
def test_anything_else_keeps_the_word_bank_task(lib):
    stu = vr.render_visual({"type": "labeled_diagram", "subject": "animal cell", "labels": ["nucleus", "membrane"], "hide_labels": True})
    assert "Word bank" in stu and "Teacher: print or project the diagram with the numbers 1-2" in stu and "<image" not in stu
    odd = vr.render_visual({"type": "labeled_diagram", "subject": "plant cell", "labels": ["A", "B"], "hide_labels": True})
    assert "Teacher: print or project" in odd and "<image" not in odd
    assert "Teacher: insert" in vr.render_visual({"type": "labeled_diagram", "subject": "volcano"})


def test_no_library_at_all_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(dl, "ASSET_DIR", tmp_path / "nothing here")
    dl.clear_cache()
    try:
        out = vr.render_visual({"type": "labeled_diagram", "subject": "plant cell", "labels": ["nucleus"], "hide_labels": True})
        assert "Teacher: print or project" in out
    finally:
        dl.clear_cache()


# ---------------------------------------------------------------------------
# 4. On a sheet
# ---------------------------------------------------------------------------
def test_on_a_sheet_the_student_writes_on_the_drawing(lib):
    q = {"question_number": 1, "question_text": "Label the plant cell.", "answer": "1 nucleus, 2 vacuole",
         "visual": {"type": "labeled_diagram", "subject": "plant cell", "labels": ["nucleus", "vacuole"]}}
    assert vr.answered_on_drawing(q["visual"]) and tr.answers_on_picture(q)
    assert not vr.answered_on_drawing({"type": "labeled_diagram", "subject": "volcano", "labels": ["vent"]})
    content = {"title": "Cells", "instructions": "Label it.", "questions": [q]}
    meta = {"grade": "5", "subject": "Science", "topic": "plant cells"}
    student = tr.render_template("worksheet", content, answer_key=False, meta=meta)
    key = tr.render_template("worksheet", content, answer_key=True, meta=meta)
    assert "Word bank" in student and ">nucleus</text>" not in student
    assert ">nucleus</text>" in key and ">vacuole</text>" in key and "Word bank" not in key


def test_the_diagram_alias_hides_labels_on_the_student_copy_too(lib):
    q = {"question_number": 1, "question_text": "Label it.", "answer": "",
         "visual": {"type": "diagram", "subject": "plant cell", "labels": ["nucleus"]}}
    student = tr.render_template("worksheet", {"title": "t", "questions": [q]}, answer_key=False)
    assert ">nucleus</text>" not in student and "Word bank" in student


# ---------------------------------------------------------------------------
# 5. The real library, when its files are here
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not (REAL_DIR / dl.MANIFEST_NAME).exists(), reason="diagram library not bundled in this checkout")
def test_the_bundled_library_is_sound(monkeypatch):
    monkeypatch.setattr(dl, "ASSET_DIR", REAL_DIR)
    dl.clear_cache()
    try:
        assert dl.check_manifest() == []
        manifest = dl.read_manifest_file()["diagrams"]
        for did, entry in manifest.items():
            assert len(entry["parts"]) >= 4, did
            assert entry["made_with"]["model"].startswith("gpt-image-"), did
            plan = dl.plan(entry["title"], list(entry["parts"]))
            assert plan and len(plan["callouts"]) == len(entry["parts"]), did
        assert dl.find("the water cycle") == "water_cycle" and dl.find("Layers of the Earth") == "earth_layers"
    finally:
        dl.clear_cache()
