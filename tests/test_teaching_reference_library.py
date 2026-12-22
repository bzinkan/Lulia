"""Synthetic approvals are isolated in memory, never source edits to the review ledger."""
from dataclasses import replace
from datetime import date
import hashlib
import json

import pytest

from src.lms_agents.config.teaching_cases import CASES
from src.lms_agents.config import reference_diagrams as diagrams
from src.lms_agents.tools import teaching_examples as lib
from src.lms_agents.tools.visual_renderer import render_visual

ORDER = {"subject": "Math", "grade_level": "7", "topic": "Unit rates", "output_template_id": "worksheet"}
EXAMPLE = "math.g68.flow"
FAILURE = "math.g68.reversed"
VISUAL = "math.g68.refill"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(lib, "_HUMAN_REVIEWS", {})
    monkeypatch.setenv("LULIA_TEACHING_EXAMPLES_ENABLED", "1")
    monkeypatch.setattr(lib, "_REFERENCES", dict(lib._REFERENCES))


def approve(key):
    packet = lib.review_packet(*key.split("."))
    lib._HUMAN_REVIEWS[key] = lib.Review(True, "fixture", date.today(), packet["content_sha256"], "Test only")
    return packet


def test_legacy_digests_and_independent_decisions():
    for family, band in CASES:
        packet = lib.review_packet(family, band)
        assert packet.pop("reviewed") is False
        digest = packet.pop("content_sha256")
        assert "kind" not in packet
        raw = json.dumps(packet, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        assert digest == hashlib.sha256(raw.encode()).hexdigest()
    assert not lib.reviewed_example(ORDER)
    old = approve("math.g68")
    assert lib.reviewed_example(ORDER)["id"] == old["id"]
    first = approve(EXAMPLE)
    assert first["content_sha256"] != old["content_sha256"]
    assert lib.reviewed_example({**ORDER, "topic": "Unit rates and water flow"})["id"] == EXAMPLE
    lib._REFERENCES[EXAMPLE] = replace(lib._REFERENCES[EXAMPLE], criteria="changed")
    assert lib.reviewed_example(ORDER)["id"] == old["id"]


def test_context_facets_are_specific_and_do_not_leak_into_generation():
    lib._REFERENCES[EXAMPLE] = replace(lib._REFERENCES[EXAMPLE], course="Integrated Math",
                                      objective="compute a unit rate", standards=("7.RP.A.1",), style="workbook")
    approve(EXAMPLE)
    scoped = {**ORDER, "course_name": "Integrated Math", "objective": "Compute a unit rate",
              "standards_ids": ["7.RP.A.1"], "design_theme": "workbook"}
    assert set(lib.reviewed_example(scoped)) == {"id", "task", "criteria"}
    for field, value in (("course_name", "Geometry"), ("objective", "Compare areas"), ("standards_ids", ["7.RP.A.10"]),
                         ("design_theme", "illustrated"), ("output_template_id", "video"), ("subject", "Science"),
                         ("grade_level", "2"), ("humanities_sources", ["private"]), ("reader_source", True),
                         ("holdout", True), ("private", True), ("topic", "reaction rates")):
        assert lib.reviewed_example({**scoped, field: value}) is None, field
    assert lib.reviewed_example({**scoped, "delivery": "student_slides"}) is None


def test_approved_failure_is_offline_only_and_not_counted_again_as_a_good_task():
    bad = approve(FAILURE)
    assert bad["weak_response"] and bad["assessment"]
    assert not lib.reviewed_example({**ORDER, "topic": bad["topics"][0]})
    report = lib.coverage()
    assert report["cells"]["math.g68"]["approved"] == {"exemplar": 0, "failure": 1, "visual": 0}
    assert report["remaining"] == 383
    assert bad["weak_response"] not in str(report)
    packet = approve("math.g68")
    selected = lib.reviewed_example(ORDER)
    assert packet["weak_response"] not in str(selected)
    assert packet["assessment"] not in str(selected)
    assert lib.coverage()["remaining"] == 382


def test_approved_visual_is_renderable_and_digest_covers_every_cell():
    packet = approve(VISUAL)
    target = {**ORDER, "topic": packet["topics"][0]}
    selected = lib.reviewed_example(target)
    assert selected["id"] == VISUAL and "<table" in render_visual(selected["visual"])
    assert "weak_response" not in selected and "reviewer_id" not in selected
    assert lib.reviewed_visual(target) == selected
    assert not lib.reviewed_visual({**ORDER, "topic": "unit circles"})
    entry = lib._REFERENCES[VISUAL]
    lib._REFERENCES[VISUAL] = replace(entry, visual=replace(entry.visual, rows=(("3", "997"),)))
    assert not lib.reviewed_visual(target)
    assert not lib.reviewed_example(target)


def test_offline_coverage_counts_distinct_approved_entries_and_shortfalls_by_cell():
    report = lib.coverage()
    assert len(report["cells"]) == 48 and report["remaining"] == 384
    assert report["cells"]["math.g68"]["awaiting_review"] == {"exemplar": 5, "failure": 3, "visual": 4}
    assert report["cells"]["math.g68"]["needed"] == {"exemplar": 5, "failure": 3}
    for key in ["math.g68", *[key for key in lib._REFERENCES if key.startswith("math.g68.")]]:
        approve(key)
    assert lib.coverage()["cells"]["math.g68"]["needed"] == {"exemplar": 0, "failure": 0}
    assert lib.coverage()["remaining"] == 376
    lib._REFERENCES["math.g35.copy"] = lib._REFERENCES[EXAMPLE]
    approve("math.g35.copy")
    assert lib.coverage()["remaining"] == 376


@pytest.mark.parametrize("origin", ["private", "holdout", "teacher", "unknown"])
def test_nonoriginal_entries_are_not_even_in_offline_inventory(origin):
    approve(EXAMPLE)
    lib._REFERENCES[EXAMPLE] = replace(lib._REFERENCES[EXAMPLE], origin=origin)
    with pytest.raises(KeyError):
        lib.review_packet(*EXAMPLE.split("."))
    assert EXAMPLE not in lib.coverage()["cells"]["math.g68"]["drafts"]
    assert not lib.reviewed_example({**ORDER, "example_id": EXAMPLE, "reviewed": True})


@pytest.mark.parametrize("setting", [None, "0", "off", "invalid"])
def test_launch_keeps_reviewed_examples_and_visuals_out_of_generation(monkeypatch, setting):
    from types import SimpleNamespace
    from src.lms_agents.tools import pedagogy_director

    if setting is None:
        monkeypatch.delenv("LULIA_TEACHING_EXAMPLES_ENABLED")
    else:
        monkeypatch.setenv("LULIA_TEACHING_EXAMPLES_ENABLED", setting)
    lib._REFERENCES[VISUAL] = replace(lib._REFERENCES[VISUAL], topics=("unit rates",))
    reviewed = [approve("math.g68"), approve(VISUAL)]
    order = {**ORDER, "illustrate_worksheet": True, "teaching_examples_enabled": True}
    assert lib.reviewed_example(order) is None
    assert lib.reviewed_visual(order) is None
    assert lib.review_packet(*VISUAL.split("."))["reviewed"]  # Offline inspection still works.
    sent = {}

    def record(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text='{"pedagogy_notes":"test"}')])

    client = SimpleNamespace(messages=SimpleNamespace(create=record))
    brief = pedagogy_director.generate_brief(order, {}, client=client)
    assert brief and "_teaching_example_id" not in brief
    assert all(packet["task"] not in str(sent) for packet in reviewed)


def test_matching_visual_uses_the_real_brief_and_never_carries_offline_failure_notes():
    from types import SimpleNamespace
    from src.lms_agents.tools import pedagogy_director

    bad = approve(FAILURE)
    # Same topic, so the failure would compete if eligibility were only a similarity search.
    lib._REFERENCES[VISUAL] = replace(lib._REFERENCES[VISUAL], topics=("unit rates",))
    approve("math.g68")
    visual = approve(VISUAL)
    sent = {}

    def record(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text='{"pedagogy_notes":"test"}')])

    client = SimpleNamespace(messages=SimpleNamespace(create=record))
    brief = pedagogy_director.generate_brief({**ORDER, "illustrate_worksheet": True}, {}, client=client)
    assert brief["_teaching_example_id"] == VISUAL
    prompt = sent["messages"][0]["content"]
    assert visual["task"] in prompt and "Liters added" in prompt
    assert bad["weak_response"] not in prompt and bad["assessment"] not in prompt
    assert "reviewer_id" not in prompt


def test_malformed_or_external_visual_is_unavailable_even_with_a_ledger_entry():
    approve(VISUAL)
    ref = lib._REFERENCES[VISUAL]
    for rows in [(("missing a cell",),), (("https://example.invalid/image", "1"),), (("<script>", "2"),)]:
        lib._REFERENCES[VISUAL] = replace(ref, visual=replace(ref.visual, rows=rows))
        with pytest.raises(KeyError):
            lib.review_packet(*VISUAL.split("."))
        assert not lib.reviewed_visual({**ORDER, "topic": "refill station"})


def test_each_cell_has_five_distinct_exemplar_and_three_diagnostic_drafts():
    from collections import Counter

    seen = set()
    digests = set()
    report = lib.coverage()
    for key, cell in report["cells"].items():
        items = [lib.review_packet(*item.split(".")) for item in cell["drafts"]]
        counts = Counter(item.get("kind","exemplar") for item in items)
        assert counts["exemplar"] == 5 and counts["failure"] == 3, key
        for item in items:
            assert not item["reviewed"] and item["task"].strip() and item["criteria"].strip()
            if item.get("kind") == "failure":
                assert item["weak_response"].strip() and item["assessment"].strip()
            task = " ".join(item["task"].casefold().split())
            assert task not in seen and item["content_sha256"] not in digests
            seen.add(task)
            digests.add(item["content_sha256"])
    assert len(seen) == 434 + len(diagrams.DRAFTS) and report["remaining"] == 384


def test_every_subject_and_band_has_an_original_renderable_table_with_a_separate_key():
    from xml.etree import ElementTree

    from src.lms_agents.config.reference_visuals import DRAFTS

    assert set(DRAFTS) == {f"{family}.{band}" for family, band in CASES}
    visual_ids = {key for key, ref in lib._REFERENCES.items() if isinstance(ref.visual, lib.Table)}
    assert visual_ids == {"math.g68.refill", "science.g35.shade"} | {f"{cell}.table" for cell in DRAFTS}
    distinct = set()
    for key in sorted(visual_ids):
        packet = lib.review_packet(*key.split("."))
        assert not packet["reviewed"] and packet["origin"] == "original"
        assert not packet["weak_response"] and not packet["assessment"]
        visual = packet["visual"]
        assert set(visual) == {"type", "headers", "rows"} and visual["type"] == "data_table"
        headers, rows = visual["headers"], visual["rows"]
        assert 2 <= len(headers) <= 5 and 2 <= len(rows) <= 5
        assert len(set(headers)) == len(headers) and all(len(r) == len(headers) for r in rows)
        assert (headers, rows) not in distinct, key
        distinct.add((headers, rows))
        # Match the JSON transport used by a dashboard or offline specialist viewer.
        markup = render_visual(json.loads(json.dumps(visual)))
        root = ElementTree.fromstring(markup)
        assert tuple(th.text for th in root.findall(".//thead/tr/th")) == headers
        assert tuple(tuple(td.text for td in tr) for tr in root.findall(".//tbody/tr")) == rows
        assert packet["criteria"] not in markup and packet["content_sha256"] not in markup

    # An unrelated ledger entry should not allow a draft, even with an exact topic match.
    approve("math.g68.flow")
    target = {**ORDER, "topic": DRAFTS["math.g68"][0], "visual_type": "data_table", "reviewed": True}
    assert not lib.reviewed_example(target) and not lib.reviewed_visual(target)


def _figure(key):
    from xml.etree import ElementTree

    packet = lib.review_packet(*key.split("."))
    assert not packet["reviewed"] and packet["kind"] == "visual"
    assert packet["drawing_description"] and packet["origin"] == "original"
    markup = render_visual(json.loads(json.dumps(packet["visual"])))
    assert markup == '<div class="question-visual">' + packet["drawing_svg"] + '</div>'
    assert packet["criteria"] not in markup and packet["criteria"] not in packet["drawing_description"]
    svg = ElementTree.fromstring(packet["drawing_svg"])
    for node in svg.iter():
        node.tag = node.tag.split("}")[-1]
        assert node.tag in {"svg", "text", "rect", "path", "circle", "line", "polygon"}
        assert not any(k.startswith("on") or "href" in k or "url(" in v for k, v in node.attrib.items())
    return svg


def test_student_clocks_show_correct_distinct_hands_without_a_printed_time():
    from math import atan2, degrees, hypot
    for key, (hour, minute) in {"math.k2.hour": (8, 0), "math.k2.half": (2, 30),
                                "math.g35.elapsed": (10, 45)}.items():
        svg = _figure(key)
        assert [n.text for n in svg.findall("text")] == [str(n) for n in range(1, 13)]
        ring = svg.find("circle")
        hands = []
        for head in svg.findall("polygon"):
            x, y = map(float, head.get("points").split()[0].split(","))
            dx, dy = x - float(ring.get("cx")), y - float(ring.get("cy"))
            hands.append((hypot(dx, dy), degrees(atan2(dx, -dy)) % 360))
        short, long = sorted(hands)
        assert short[0] < long[0]
        assert short[1] == pytest.approx(hour * 30 + minute / 2, abs=.15)
        assert long[1] == pytest.approx(minute * 6, abs=.15)
        assert f"{hour}:{minute:02}" not in lib.review_packet(*key.split("."))["drawing_description"]


def test_number_lines_use_the_stated_scale_and_leave_intermediate_values_for_the_student():
    for key, (_, _, _, model) in diagrams.DRAFTS.items():
        if not isinstance(model, diagrams.NumberLine):
            continue
        svg = _figure(key)
        assert [t.text for t in svg.findall("text")] == [str(model.left), str(model.right)]
        ticks = [float(line.get("x1")) for line in svg.findall("line") if line.get("x1") == line.get("x2")]
        assert len(ticks) == 1 + (model.right - model.left) // model.step
        for i, tick in enumerate(ticks):
            assert tick == pytest.approx(ticks[0] + i * (ticks[-1] - ticks[0]) / (len(ticks) - 1), abs=.06)
        dots = [float(c.get("cx")) for c in svg.findall("circle")]
        assert dots == [ticks[(value - model.left) // model.step] for value in model.dots]


def test_fraction_models_keep_equal_wholes_and_exact_part_counts():
    for key, (_, _, _, model) in diagrams.DRAFTS.items():
        if not isinstance(model, diagrams.Fractions):
            continue
        svg = _figure(key)
        bars = model.shape == "bar"
        divisions = svg.findall("rect" if bars else "path")
        assert not svg.findall("text")
        sizes = []
        for shaded, total in model.portions:
            group, divisions = divisions[:total], divisions[total:]
            assert len(group) == total
            assert ["--t-primary," in n.get("fill") for n in group] == [i < shaded for i in range(total)]
            if bars:
                assert len({n.get("width") for n in group}) == 1
                sizes.append(sum(float(n.get("width")) for n in group))
            else:
                radii = {p.get("d").split(" A")[1].split()[0] for p in group}
                assert len(radii) == 1
                sizes.append(float(radii.pop().split(",")[0]))
        assert not divisions and max(sizes) - min(sizes) < .5


def test_closed_diagram_schema_and_fingerprints_keep_unchecked_models_out_of_prompts():
    keys = set(diagrams.DRAFTS)
    assert {tuple(key.split(".")[:2]) for key in keys} == set(CASES)
    assert keys == {key for key, ref in lib._REFERENCES.items() if ref.kind == "visual"
                    and not isinstance(ref.visual, lib.Table)}
    assert len({lib.review_packet(*key.split("."))["drawing_svg"] for key in keys}) == len(keys)
    approve("math.g68.refill")  # An unrelated synthetic review must never authorize a drawing.
    order = {**ORDER, "topic": "distance between signed numbers", "visual_type": "number_line"}
    assert not lib.reviewed_visual(order) and not lib.reviewed_example(order)
    key = "math.g68.signed"
    original = lib._REFERENCES[key]
    for bad in (diagrams.Clock(13, 30), diagrams.Clock(1, True), diagrams.Clock(2, 61),
                diagrams.NumberLine(0, 10, 0, (1,)), diagrams.NumberLine(-10, 10, 2, (3,)),
                diagrams.NumberLine(0, 12, 1, (1, 1)), diagrams.NumberLine(0, 10, 3, (3,)),
                diagrams.Fractions("circle", ((2, 0),)), diagrams.Fractions("bar", ((5, 4),)),
                diagrams.Fractions("image", ((1, 4),)), {"type": "clock", "reveal": True}):
        lib._REFERENCES[key] = replace(original, visual=bad)
        with pytest.raises(KeyError):
            lib.review_packet(*key.split("."))


def test_student_cues_preserve_spacing_labels_and_counts_without_the_criteria():
    for key, (_, _, _, model) in diagrams.DRAFTS.items():
        svg = _figure(key)
        if isinstance(model, diagrams.Word):
            assert [node.text for node in svg.findall("text")] == [model.text]
        elif isinstance(model, diagrams.DotArray):
            points = [(int(n.get("cx")), int(n.get("cy"))) for n in svg.findall("circle")]
            assert len(set(points)) == len(points) == model.rows * model.columns
            assert len({p[0] for p in points}) == model.columns
            assert len({p[1] for p in points}) == model.rows
        elif isinstance(model, diagrams.PositionGrid):
            circles = svg.findall("circle")
            assert len(circles) == len(model.points)
            assert [t.text for t in svg.findall("text") if t.text in "ABCD"] == list("ABCD"[:len(circles)])
            grid = [n for n in svg.findall("line") if n.get("stroke-width") == "1"]
            xs = sorted({float(n.get("x1")) for n in grid if n.get("x1") == n.get("x2")})
            ys = sorted({float(n.get("y1")) for n in grid if n.get("y1") == n.get("y2")}, reverse=True)
            assert len(xs) == len(ys) == 9
            for node, (x, y) in zip(circles, model.points):
                assert (float(node.get("cx")), float(node.get("cy"))) == (xs[x], ys[y])


def test_review_drawings_reject_untrusted_text_and_invalid_positions():
    for word in ["", "a b", "<b>", "https://school", "overflow" * 6]:
        assert not diagrams.specification(diagrams.Word(word))
    for rows, cols in [(True, 2), (0, 4), (5, 13)]:
        assert not diagrams.specification(diagrams.DotArray(rows, cols))
    for points in [(), ((1, 0),), ((1, 8),), ((1, True),), ((1, 2), (1, 2)), ((3, 1, "A"),)]:
        assert not diagrams.specification(diagrams.PositionGrid(points))
