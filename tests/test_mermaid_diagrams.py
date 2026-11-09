"""Mermaid-drawn diagram visuals: cycle_diagram, flow_chart, timeline, concept_map.

Unit tests cover the structured visual -> Mermaid text step, the student / key
blanks, the HTML fallback, caching, the verified Mermaid build and the prompt
wiring, with the browser stubbed. The last test draws real diagrams with the
Mermaid build in headless Chromium and skips where either is unavailable.

Run: docker compose exec api pytest tests/test_mermaid_diagrams.py -v
"""
from __future__ import annotations

import copy
import hashlib
import html
import uuid

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import mermaid_renderer as mr
from src.lms_agents.tools import slide_html_builder as shb
from src.lms_agents.tools import template_renderer as tr
from src.lms_agents.tools import visual_renderer as vr

WATER = {"type": "cycle_diagram", "nodes": ["Evaporation", "Condensation", "Precipitation", "Collection"], "blanks": [1]}
WEB = {"type": "flow_chart", "nodes": ["Grass", "Rabbit", "Grasshopper", "Frog", "Hawk"],
       "edges": [[0, 1, "eaten by"], [0, 2], [2, 3], [1, 4], [3, 4], [4, 4], [0, 9]]}
TIMELINE = {"type": "timeline", "events": [{"date": "1775", "label": "Battles of Lexington and Concord"},
                                           {"date": "1776", "label": "Declaration of Independence"},
                                           {"date": "1781", "label": "Victory: Yorktown"}], "blanks": [1]}
MAMMALS = {"type": "concept_map", "center": "Mammals",
           "nodes": ["hair or fur", "breathe air", {"label": "feed milk to young", "children": ["mammary glands"]}],
           "blanks": ["1", 7]}


@pytest.fixture
def echo_svg(monkeypatch):
    """svg_for returns the Mermaid text it was given, so a test can read what
    would have been drawn without a browser."""
    seen = []

    def fake(code, theme=None):
        seen.append(code)
        return f'<svg data-code="{html.escape(code)}"></svg>'

    monkeypatch.setattr(mr, "svg_for", fake)
    monkeypatch.setattr(mr, "warm", lambda content, theme=None: 0)
    return seen


# ---------------------------------------------------------------------------
# 1. Structured visual -> Mermaid text
# ---------------------------------------------------------------------------
def test_cycle_closes_the_loop_and_hides_blanks():
    code = mr.code_for(WATER)
    assert code.splitlines()[0] == "flowchart LR"
    assert '["________"]' in code and "Condensation" not in code
    assert "n3 --> n0" in code and code.count("-->") == 4
    shown = mr.code_for({**WATER, "reveal": True})
    assert '["Condensation"]' in shown and "________" not in shown
    six = mr.code_for({"type": "cycle", "nodes": list("ABCDEF")})
    assert six.splitlines()[0] == "flowchart TB" and "n5 --> n0" in six
    assert mr.code_for({"type": "cycle_diagram", "nodes": ["only one"]}) is None


def test_flow_chart_edges_direction_and_labels():
    code = mr.code_for(WEB)
    assert code.splitlines()[0] == "flowchart TB"                                 # branching flows run top to bottom
    assert 'n0 -->|"eaten by"| n1' in code and "n3 --> n4" in code
    assert "n4 --> n4" not in code and "n9" not in code                          # self-loops and bad indexes dropped
    chain = mr.code_for({"type": "flow_chart", "nodes": ["Seed", "Sprout", "Seedling", "Plant"]})
    assert chain.splitlines()[0] == "flowchart LR" and chain.count("-->") == 3
    assert mr.code_for({**WEB, "direction": "bt"}).splitlines()[0] == "flowchart BT"
    assert mr.code_for({"type": "flowchart", "steps": [{"label": "Mix"}, {"label": "Bake"}]}).count('["') == 2


def test_timeline_and_concept_map():
    code = mr.code_for(TIMELINE)
    assert code.splitlines() == ["timeline", "  1775 : Battles of Lexington and Concord", "  1776 : ________",
                                 "  1781 : Victory, Yorktown"]                     # a colon would split the event
    undated = mr.code_for({"type": "timeline", "events": ["Sprout", "Bloom"], "title": "A plant: a year"})
    assert "  title A plant, a year" in undated and "  1 : Sprout" in undated and "  2 : Bloom" in undated
    cmap = mr.code_for(MAMMALS)
    assert 'c(("Mammals"))' in cmap and 'n1["________"]' in cmap and "c --- n2" in cmap
    assert 'n2_0["mammary glands"]' in cmap and "n2 --- n2_0" in cmap
    assert mr.code_for({"type": "concept_map", "nodes": ["x"]}) is None          # no hub, nothing to draw


def test_labels_are_escaped_and_bounded():
    code = mr.code_for({"type": "flow_chart", "nodes": ['He said "hi" #1 <b>', "x | y `z`", "a" * 90]})
    assert "#34;hi#34; #35;1 #60;b#62;" in code and "x / y 'z'" in code
    assert "a" * 59 + "…" in code and "a" * 61 not in code
    assert mr.code_for({"type": "pie_chart", "nodes": ["a", "b"]}) is None and mr.code_for("nope") is None
    assert mr.kind_of({"type": " Mind_Map "}) == "concept"


# ---------------------------------------------------------------------------
# 2. Through the visual renderer and the templates
# ---------------------------------------------------------------------------
def test_render_visual_uses_mermaid_then_falls_back(echo_svg, monkeypatch):
    out = vr.render_visual(WATER)
    assert out.startswith('<div class="question-visual"><div class="mermaid-visual"><svg data-code=')
    assert "Evaporation" in out and "Condensation" not in out
    monkeypatch.setattr(mr, "svg_for", lambda code, theme=None: None)
    fb = vr.render_visual(WATER)
    assert "mermaid-fallback" in fb and "<svg" not in fb and "back to Evaporation" in fb and "________" in fb
    assert "1776" in vr.render_visual(TIMELINE) and "________" in vr.render_visual(TIMELINE)
    assert "<strong>Mammals</strong>" in vr.render_visual(MAMMALS)
    assert "nothing to draw" in vr.render_visual({"type": "timeline", "events": ["one"]})
    for t in mr.CANONICAL_TYPES:
        assert t in vr.VISUAL_HANDLERS and t in vr.supported_visual_types()
    assert vr.VISUAL_HANDLERS["diagram"] is vr._render_labeled_diagram            # the old alias is unchanged


def test_student_copy_keeps_blanks_and_the_key_fills_them(echo_svg):
    content = {
        "title": "Water Cycle", "instructions": "Use the diagram.",
        "questions": [{"question_number": 1, "question_text": "Which stage is missing?", "answer": "the stage after evaporation",
                       "difficulty": "easy", "standard_code": "5-ESS2-1", "visual": copy.deepcopy(WATER)}],
    }
    for template in ("worksheet", "quiz_test", "exit_ticket", "homework_packet"):
        student = tr.render_template(template, content)
        key = tr.render_template(template, content, answer_key=True)
        assert "Condensation" not in student, template
        assert "Condensation" in key, template
    assert content["questions"][0]["visual"] == WATER                             # the stored content is never mutated


def test_render_template_warms_every_diagram_first(monkeypatch):
    calls = []
    monkeypatch.setattr(mr, "warm", lambda content, theme=None: calls.append((content, theme)) or 0)
    monkeypatch.setattr(mr, "svg_for", lambda code, theme=None: None)
    content = {"title": "t", "questions": [{"question_number": 1, "question_text": "q", "answer": "a", "visual": WATER}]}
    tr.render_template("worksheet", content, theme="retro_earth")
    assert calls and calls[0][0] is content and calls[0][1] == "retro_earth"


def test_warm_asks_for_both_variants_once(monkeypatch):
    asked = []
    monkeypatch.setattr(mr, "render_many", lambda codes, theme=None: asked.append(list(codes)) or {})
    content = {"questions": [{"visual": WATER}, {"visual": {"type": "flow_chart", "nodes": ["a", "b"]}}],
               "deck": {"teach": [{"visual": WATER}]}}
    assert mr.warm(content) == 3                                                  # water x2 variants, flow x1 (no blanks)
    assert len(asked) == 1 and len(asked[0]) == 3
    monkeypatch.setattr(mr, "render_many", lambda codes, theme=None: (_ for _ in ()).throw(RuntimeError("boom")))
    assert mr.warm(content) == 0                                                  # never raises


def test_slides_fill_the_column_and_the_teacher_deck_reveals(echo_svg):
    assert {"cycle_diagram", "flow_chart", "timeline", "concept_map"} <= shb._BIG_VISUALS
    fitted = shb._fit_svg('<div><svg width="100%" style="max-width: 523px;" viewBox="0 0 10 10"></svg></div>')
    assert "max-width" not in fitted and 'width="100%" height="100%"' in fitted
    content = {"title": "Water", "questions": [{"question_number": 1, "question_text": "Which stage is missing?",
                                                 "answer": "x", "visual": copy.deepcopy(WATER)}],
               "deck": {"objective": "I can name the stages.", "teach": [], "worked_example": {}}}
    wo = {"grade_level": "5", "subject": "Science"}
    student = [s for s in shb.deck_slides(content, wo) if s["kind"] == "practice"][0]["body"]
    teacher = [s for s in shb.deck_slides(content, wo, teacher=True) if s["kind"] == "practice"][0]["body"]
    assert "Condensation" not in student and "Condensation" in teacher


# ---------------------------------------------------------------------------
# 3. Caching, the browser backoff, the verified build
# ---------------------------------------------------------------------------
def test_cache_draws_once_and_backs_off_when_the_browser_fails(monkeypatch, tmp_path):
    monkeypatch.setenv("MERMAID_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(mr, "_mem", {})
    monkeypatch.setattr(mr, "_down_until", 0.0)
    batches = []

    def fake_batch(codes, theme):
        batches.append(list(codes))
        return {c: f"<svg id='{len(batches)}'>{c}</svg>" for c in codes}

    monkeypatch.setattr(mr, "_render_batch", fake_batch)
    code = mr.code_for(WATER)
    first = mr.svg_for(code, "retro_earth")
    assert first.startswith("<svg") and len(batches) == 1
    assert mr.svg_for(code, "retro_earth") == first and len(batches) == 1            # memory
    monkeypatch.setattr(mr, "_mem", {})
    assert mr.svg_for(code, "retro_earth") == first and len(batches) == 1            # disk
    assert mr.svg_for(code, "galaxy_space") != first and len(batches) == 2           # the theme is part of the key

    monkeypatch.setattr(mr, "_render_batch", lambda codes, theme: (_ for _ in ()).throw(RuntimeError("no chromium")))
    other = mr.code_for(TIMELINE)
    assert mr.svg_for(other, "retro_earth") is None and mr._down_until > 0
    monkeypatch.setattr(mr, "_render_batch", fake_batch)
    assert mr.svg_for(other, "retro_earth") is None and len(batches) == 2            # still backing off
    monkeypatch.setenv("MERMAID_ENABLED", "0")
    monkeypatch.setattr(mr, "_down_until", 0.0)
    assert mr.svg_for(mr.code_for(MAMMALS), "retro_earth") is None and len(batches) == 2


def test_ensure_js_accepts_only_the_pinned_build(monkeypatch, tmp_path):
    monkeypatch.setattr(mr, "_verified_js", None)
    monkeypatch.setattr(mr, "BAKED_DIR", tmp_path / "baked")
    monkeypatch.delenv("MERMAID_JS_PATH", raising=False)
    monkeypatch.setenv("MERMAID_CACHE_DIR", str(tmp_path / "cache"))
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / mr.JS_NAME).write_bytes(b"not mermaid")
    downloads = []

    def no_network(dest):
        downloads.append(dest)
        raise mr.MermaidUnavailable("offline")

    monkeypatch.setattr(mr, "_download_verified", no_network)
    with pytest.raises(mr.MermaidUnavailable):
        mr.ensure_js()
    assert downloads == [tmp_path / "cache"]                                        # the tampered copy was not trusted
    good = b"pretend build"
    monkeypatch.setattr(mr, "JS_SHA256", hashlib.sha256(good).hexdigest())
    (tmp_path / "cache" / mr.JS_NAME).write_bytes(good)
    assert mr.ensure_js() == tmp_path / "cache" / mr.JS_NAME and len(downloads) == 1
    assert mr.TARBALL_URL.endswith(f"mermaid-{mr.MERMAID_VERSION}.tgz") and len(mr.TARBALL_SHA512) == 88


# ---------------------------------------------------------------------------
# 4. The prompts know the types; the refiner accepts them
# ---------------------------------------------------------------------------
def test_prompts_teach_the_diagram_types():
    rules = crew._CONTENT_STATIC_RULES
    for t in ("cycle_diagram", "flow_chart", "timeline", "concept_map"):
        assert f'"type": "{t}"' in rules
    assert '"blanks"' in rules and "eaten by" in rules and "Events in order" in rules
    assert "never by position" in rules                     # the live run's judge flagged "the second box"
    assert "cycle_diagram" in tr.shape_brief("worksheet", 8, subject="Science", grade="4", codes=["4-ESS2-1"])
    old = {"questions": [{"question_number": 1, "question_text": "Which stage is missing?", "answer": "Condensation",
                          "difficulty": "easy", "standard_code": "5-ESS2-1"}]}
    new = copy.deepcopy(old)
    new["questions"][0]["visual"] = copy.deepcopy(WATER)
    _, _, errors = refiner.normalize_and_check(old, new, refiner.parse_intent("give question 1 a diagram", "worksheet", 1))
    assert not [e for e in errors if "visual" in e]


# ---------------------------------------------------------------------------
# 5. Real drawings (Chromium + the Mermaid build; skips without them)
# ---------------------------------------------------------------------------
def test_real_mermaid_drawings():
    pytest.importorskip("playwright")
    try:
        mr.ensure_js()
    except mr.MermaidUnavailable as exc:
        pytest.skip(f"no Mermaid build here: {exc}")
    tag = uuid.uuid4().hex[:6]                                                      # unique labels: no cache hits
    visuals = [
        {"type": "cycle_diagram", "nodes": [f"Egg {tag}", "Larva", "Pupa", "Adult"], "blanks": [2]},
        {"type": "flow_chart", "nodes": [f"Sun {tag}", "Grass", "Rabbit"], "edges": [[0, 1, "energy"], [1, 2]]},
        {"type": "timeline", "events": [{"date": "1492", "label": f"Voyage {tag}"}, {"date": "1607", "label": "Jamestown"}]},
        {"type": "concept_map", "center": f"Plants {tag}", "nodes": ["roots", "stem", "leaves"]},
    ]
    codes = [mr.code_for(v) for v in visuals]
    svgs = mr.render_many(codes, "retro_earth")
    if not all(svgs.values()):
        pytest.skip("Chromium could not draw here")
    for v, code in zip(visuals, codes):
        svg = svgs[code]
        assert svg.lstrip().startswith("<svg") and tag in svg and "foreignObject" not in svg
    assert "Pupa" not in svgs[codes[0]] and "________" in svgs[codes[0]]
    ids = {s.split('id="', 1)[1].split('"', 1)[0] for s in svgs.values()}
    assert len(ids) == 4                                                            # distinct ids, safe on one page
