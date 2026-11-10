"""Page layout of the sheet family (Phase 38), from the 2026-11-09 review set.

What the review found on paper and these tests pin: margins on every page (the
first line of page two sat 0.07in from the paper's edge), a white page, no sheet
ending on a page of footer alone, no write-on line where nothing is written,
compact sheets two across, packets that hold to a page a night, and slide
diagrams that fit their slide.

Unit tests render through the Python templates (no LLM, no DB). The Playwright
tests at the bottom print real PDFs and measure them; they skip without Chromium.

Run: docker compose exec api pytest tests/test_sheet_layout.py -v
"""
from __future__ import annotations

import re

import pytest

from src.lms_agents.tools import slide_html_builder as sb
from src.lms_agents.tools import template_renderer as tr
from src.lms_agents.tools import visual_renderer as vr


def _q(n: int, text: str = "", visual: dict | None = None, code: str = "K.CC.A.1") -> dict:
    q = {"question_number": n, "question_text": text or f"Count the stars in group {n}.", "answer": str(n),
         "difficulty": "easy", "standard_code": code}
    if visual:
        q["visual"] = visual
    return q


def _picture(n: int) -> dict:
    return _q(n, f"Which picture starts with /m/? Circle it. ({n})",
              {"type": "picture_choice", "options": ["mop", "sun", "pig"], "label": "Circle the picture."})


def _content(questions: list, **scaffolds) -> dict:
    return {"title": "Layout Sheet", "instructions": "Look. Count. Write.", "questions": questions, "scaffolds": scaffolds}


COMPACT = [_q(i, visual={"type": "counting_objects", "count": i, "object": "star"}) for i in range(1, 9)]
LONG_STEM = "Read paragraph 3 again. " + "Explain in your own words why the character changed her mind about the garden. " * 2


# ---------------------------------------------------------------------------
# 1. Paper: margins on every page, white, band inside the margins
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("template", ["worksheet", "exit_ticket", "quiz_test", "task_cards", "homework_packet", "study_guide"])
def test_sheet_family_prints_with_page_margins_on_white(template):
    questions = [_q(i) for i in range(1, 21)] if template == "homework_packet" else COMPACT[:4]
    html = tr.render_template(template, _content(questions))
    assert "@page { size: letter; margin: 0.45in 0.5in; }" in html
    sheet_css = html[html.index("@page { size: letter; margin: 0.45in 0.5in; }"):]
    assert "background: #fff" in sheet_css and "min-height: 0" in sheet_css
    # the sheet's own rule comes after the shared `margin: 0` one, so it wins
    assert html.index("@page { margin: 0; size: letter; }") < html.index("@page { size: letter; margin: 0.45in 0.5in; }")


def test_other_templates_keep_their_own_page_rules():
    html = tr.render_template("flashcards", _content(COMPACT))
    assert "margin: 0.45in 0.5in" not in html and "@page { margin: 0; size: letter; }" in html


# ---------------------------------------------------------------------------
# 2. Two across for compact sheets only
# ---------------------------------------------------------------------------
def test_two_column_rule():
    assert tr.two_column(COMPACT)
    assert not tr.two_column(COMPACT[:5])                                            # too few to be worth it
    assert not tr.two_column(COMPACT[:7] + [_q(8, LONG_STEM)])                       # a reading question needs the width
    assert not tr.two_column(COMPACT[:7] + [_q(8, visual={"type": "data_table", "headers": ["a"], "rows": [["1"]]})])
    assert not tr.two_column(COMPACT[:7] + [_q(8, visual={"type": "flow_chart", "nodes": ["a", "b"]})])
    six = {"type": "picture_choice", "options": list("abcdef")}
    assert not tr.two_column(COMPACT[:7] + [_q(8, visual=six)])                      # six pictures do not fit half a page
    assert tr.two_column([_picture(i) for i in range(1, 9)])


def test_clocks_and_shapes_go_two_across_only_when_the_drawing_is_narrow(monkeypatch):
    from src.lms_agents.tools import visual_renderer
    clocks = [_q(i, "What time is it?", {"type": "clock", "time": "3:30"}) for i in range(1, 9)]
    shapes = COMPACT[:7] + [_q(8, "Circle the triangle.", {"type": "shapes", "shapes": ["circle", "triangle"]})]
    monkeypatch.delattr(visual_renderer, "natural_width", raising=False)
    assert not tr.two_column(clocks) and not tr.two_column(shapes)                   # nothing to measure with
    seen = []
    monkeypatch.setattr(visual_renderer, "natural_width", lambda v: seen.append(v["type"]) or 162.0, raising=False)
    assert tr.two_column(clocks) and tr.two_column(shapes) and set(seen) == {"clock", "shapes"}
    monkeypatch.setattr(visual_renderer, "natural_width", lambda v: 517.0, raising=False)   # three labeled clocks
    assert not tr.two_column(clocks) and not tr.two_column(shapes)
    monkeypatch.setattr(visual_renderer, "natural_width", lambda v: None, raising=False)
    assert not tr.two_column(clocks)
    assert tr.two_column(COMPACT)                                                    # named types are not measured


def test_compact_worksheet_prints_questions_in_rows_of_two():
    html = tr.render_template("worksheet", _content(COMPACT))
    assert html.count('<div class="q-row">') == 4
    rows = re.findall(r'<div class="q-row">(.*?)</div>\s*(?=<div class="q-row">|<div class="keep">|<div class="footer">|</div>)', html, re.S)
    assert rows and all(r.count('class="question"') <= 2 for r in rows)
    key = tr.render_template("worksheet", _content(COMPACT), answer_key=True)
    assert key.count('<div class="q-row">') == 4                                     # the key keeps the sheet's shape


def test_odd_compact_sheet_keeps_the_last_question_half_width():
    html = tr.render_template("worksheet", _content(COMPACT[:7]))
    assert html.count('<div class="q-row">') == 4 and "flex: 0 0 calc(50% - 13px)" in html


def test_reading_sheet_stays_one_column():
    html = tr.render_template("worksheet", _content([_q(i, LONG_STEM) for i in range(1, 9)]))
    assert '<div class="q-row">' not in html


# ---------------------------------------------------------------------------
# 3. A line only where something is written
# ---------------------------------------------------------------------------
def test_no_write_on_line_under_a_picture_question():
    assert tr.answers_on_picture(_picture(1)) and not tr.answers_on_picture(_q(1))
    html = tr.render_template("worksheet", _content([_picture(i) for i in range(1, 5)] + [_q(5, LONG_STEM)]))
    assert html.count('<div class="answer-line"></div>') == 1                        # only the written question
    quiz = tr.render_template("quiz_test", _content([_picture(1), _q(2)]))
    assert quiz.count('<div class="answer-lines-multi">') == 1
    key = tr.render_template("worksheet", _content([_picture(1)]), answer_key=True)
    assert "answer-key-answer" in key                                                # the key still shows the answer


def test_no_write_on_line_under_a_clock_that_holds_its_answer():
    box = _q(1, "What time is it?", {"type": "clock", "time": "7:20", "answer_box": True})
    circle = _q(2, "Circle the time.", {"type": "clock", "time": "10:30", "choices": ["10:00", "10:30", "6:10"]})
    draw = _q(3, "Draw the minute hand to show 5:40.", {"type": "clock", "time": "5:40", "hands": "hour"})
    plain = _q(4, "What is Maya doing at this time? Write a sentence.", {"type": "clock", "time": "3:00"})
    assert all(tr.answers_on_picture(q) for q in (box, circle, draw)) and not tr.answers_on_picture(plain)
    assert not tr.answers_on_picture(None) and not tr.answers_on_picture({"visual": "a clock"})
    html = tr.render_template("worksheet", _content([box, circle, draw, plain]))
    assert html.count('<div class="answer-line"></div>') == 1                        # only the clock with nowhere to answer


# ---------------------------------------------------------------------------
# 3b. No label is cut off at the edge of its drawing
# ---------------------------------------------------------------------------
def _labels(svg: str, font: int) -> list[tuple[float, float, str, str]]:
    found = re.findall(rf'<text x="([-\d.]+)" y="([-\d.]+)" text-anchor="(\w+)" font-size="{font}"[^>]*>([^<]+)</text>', svg)
    return [(float(x), float(y), anchor, label) for x, y, anchor, label in found]


def test_rectangle_side_labels_fit_and_sit_outside_the_shape():
    svg = vr.render_visual({"type": "polygon", "vertices": [[0, 0], [6, 0], [6, 2], [0, 2]],
                            "side_labels": ["6 units", "2 units", "6 units", "2 units"]})
    height, x0, y0, vw, vh = (float(v) for v in re.search(
        r'<svg width="[\d.]+" height="([\d.]+)" viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', svg).groups())
    pts = [tuple(float(c) for c in p.split(",")) for p in re.search(r'<polygon points="([^"]+)"', svg).group(1).split()]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    top, right, bottom, left = _labels(svg, 11)
    assert (top[3], right[3], bottom[3], left[3]) == ("6 units", "2 units", "6 units", "2 units")
    assert top[1] < min(ys) and bottom[1] - 11 > max(ys)                              # above and below it, never inside
    assert right[2] == "start" and right[0] > max(xs) and left[2] == "end" and left[0] < min(xs)
    for x, y, anchor, label in (top, right, bottom, left):                           # every label inside the drawing
        w = len(label) * 11 * 0.6
        start = x - w if anchor == "end" else (x - w / 2 if anchor == "middle" else x)
        assert x0 <= start and start + w <= x0 + vw and y0 <= y - 11 and y <= y0 + vh
    assert height < 120                                                              # a flat shape leaves no empty band
    assert "<polygon" in vr.render_visual({"type": "polygon", "sides": 6, "angle_labels": ["120°"] * 6})


def test_fraction_bar_labels_are_not_cut_off():
    def bars(a: str, b: str) -> str:
        return vr.render_visual({"type": "fraction_bar", "bars": [{"numerator": 5, "denominator": 6, "label": a},
                                                                  {"numerator": 3, "denominator": 4, "label": b}]})
    short, long = bars("5/6", "3/4"), bars("Priya 5/6", "Theo 3/4")
    width = float(re.search(r'<svg width="(\d+)"', long).group(1))
    x = float(re.search(r'<text x="([\d.]+)"', long).group(1))
    assert 'width="360"' in short and width > 360 and x + len("Priya 5/6") * 8 <= width
    cell = r'<rect x="6.0" y="6" width="([\d.]+)"'
    assert re.search(cell, short).group(1) == re.search(cell, long).group(1)         # the bars keep their length
    one = vr.render_visual({"type": "fraction_bar", "label": "Shade 5 of the 6 parts", "numerator": 0, "denominator": 6})
    assert one.count("Shade 5 of the 6 parts") == 1 and "<text" not in one           # a single bar's label is its caption


def test_organizer_lines_only_when_it_asks_questions():
    story_map = ["Who is in the story?", "Detail 1: What does Maya do?", "Central message: What is the big lesson?"]
    strategy = ["Look at the picture.", "Add the tens and the ones.", "Write the number."]
    chart = ["Number 1 = 5 minutes", "Blue = hour hand.", "Teacher note: show each time on a demonstration clock first."]
    mostly = ["Trait: Which trait fits Mateo?", "Evidence: What does he do? Write the paragraph number.", "What changed because of it?"]
    assert tr.organizer_wants_lines(story_map) and tr.organizer_wants_lines(mostly)
    assert not tr.organizer_wants_lines(strategy) and not tr.organizer_wants_lines(chart) and not tr.organizer_wants_lines([])

    def organizer(steps):
        html = tr.render_template("worksheet", _content([_q(1, LONG_STEM)], graphic_organizer={"title": "Plan", "steps": steps}))
        box = html[html.index(">Plan<"):html.index('class="question"')]
        return box.count('class="answer-line"')

    assert organizer(story_map) == 3 and organizer(strategy) == 0 and organizer(chart) == 0


# ---------------------------------------------------------------------------
# 4. The end of a sheet prints as one block
# ---------------------------------------------------------------------------
def _keep_block(html: str) -> str:
    start = html.rindex('<div class="keep">')
    return html[start:]


def test_worksheet_keeps_last_question_check_and_footer_together():
    content = _content([_q(i, LONG_STEM) for i in range(1, 5)], self_check_prompt="Did I check my work?")
    html = tr.render_template("worksheet", content)
    assert html.count('<div class="keep">') == 1 and ".sheet .keep { break-inside: avoid;" in html
    block = _keep_block(html)
    assert '<span class="qnum">4</span>' in block and '<span class="qnum">3</span>' not in block
    assert "Check Yourself" in block and "Made with Lulia Lesson Lab" in block
    assert html.count("Made with Lulia Lesson Lab") == 1


def test_compact_worksheet_keeps_its_last_row():
    html = tr.render_template("worksheet", _content(COMPACT, self_check_prompt="Did I count each one?"))
    block = _keep_block(html)
    assert block.startswith('<div class="keep"><div class="q-row">')
    assert '<span class="qnum">7</span>' in block and '<span class="qnum">8</span>' in block and "Check Yourself" in block


def test_writing_frame_keeps_the_footer_not_the_last_question():
    cer = {"question": "Why do plants need light?", "claim_starter": "Plants need light because",
           "evidence_starter": "I saw that", "reasoning_starter": "This matters because"}
    html = tr.render_template("worksheet", _content([_q(i, LONG_STEM) for i in range(1, 4)], cer_frame=cer))
    block = _keep_block(html)
    assert "cer-row" in block and "Made with Lulia Lesson Lab" in block and 'class="qnum"' not in block


def test_quiz_and_study_guide_keep_their_endings():
    quiz_key = tr.render_template("quiz_test", _content([_q(1), _q(2)]), answer_key=True)
    block = _keep_block(quiz_key)
    assert '<span class="qnum">2</span>' in block and "Total:" in block and "Made with Lulia Lesson Lab" in block
    guide = tr.render_template("study_guide", _content([_q(1), _q(2)], self_check_prompt="Can I explain it?"))
    block = _keep_block(guide)
    assert "Check Yourself" in block and "Made with Lulia Lesson Lab" in block


def test_empty_worksheet_still_renders():
    html = tr.render_template("worksheet", _content([]))
    assert "Made with Lulia Lesson Lab" in html and '<div class="q-row">' not in html


# ---------------------------------------------------------------------------
# 5. Packets: a one-page cover and a page a night
# ---------------------------------------------------------------------------
def _packet(n: int) -> str:
    vocab = [{"term": "area", "definition": "the squares that cover a shape"}]
    return tr.render_template("homework_packet", _content([_q(i) for i in range(1, n + 1)],
                                                           self_check_prompt="Did I label my units?", vocabulary_box=vocab))


def _night_pages(html: str) -> list[str]:
    return html.split('<div class="page sheet multi packet-page')[2:]                # [0] is the head, [1] the cover


def test_packet_cover_prints_in_two_columns():
    html = _packet(16)
    cover = html.split('<div class="page sheet multi packet-page')[1]
    cols = cover[cover.index('<div class="cover-cols">'):]
    assert "This week" in cols and "The standards, in plain words" in cols and "Vocabulary" in cols
    assert ".sheet .cover-cols { column-count: 2;" in html


def test_odd_last_night_puts_the_signature_in_the_empty_cell():
    nights = _night_pages(_packet(16))                                               # 4, 3, 3, 3, 3
    assert len(nights) == 5 and nights[-1].startswith(" last-night")
    last = nights[-1]
    cell = last[last.index('<div class="question closing-cell">'):]
    assert "Check Yourself" in cell and "Parent/Guardian Signature" in cell and "Teacher note" in cell
    assert last.count("Parent/Guardian Signature") == 1 and 'class="question wide"' not in last
    assert last.index('<div class="keep">') < last.index("closing-cell") < last.index("Made with Lulia Lesson Lab")


def test_odd_night_gives_its_last_question_the_whole_row():
    nights = _night_pages(_packet(16))
    assert nights[0].count('class="question wide"') == 0                             # Monday has four
    for night in nights[1:4]:                                                        # three each
        assert night.count('class="question wide"') == 1 and "closing-cell" not in night
        keep = night[night.index('<div class="keep">'):]
        assert 'class="question wide"' in keep and "Made with Lulia Lesson Lab" in keep


def test_even_last_night_signs_under_the_grid():
    nights = _night_pages(_packet(20))                                               # 4 a night
    last = nights[-1]
    assert "closing-cell" not in last and 'class="question wide"' not in last
    keep = last[last.index('<div class="keep">'):]
    assert keep.count('class="question"') == 2 and "Parent/Guardian Signature" in keep and "Check Yourself" in keep
    assert sum(n.count('class="qnum"') for n in nights) == 20                        # every question printed once


# ---------------------------------------------------------------------------
# 6. Slides: a diagram fits its slide
# ---------------------------------------------------------------------------
def _vcol(width: int, height: int, mermaid: bool = True) -> str:
    svg = f'<svg viewBox="0 0 {width} {height}" width="100%"><g/></svg>'
    inner = f'<div class="mermaid-visual">{svg}</div>' if mermaid else svg
    return f'<div class="vcol"><div class="question-visual">{inner}</div></div>'


def test_wide_diagram_goes_under_the_text():
    assert sb._is_wide_diagram(_vcol(900, 120)) and not sb._is_wide_diagram(_vcol(300, 500))
    assert not sb._is_wide_diagram(_vcol(500, 300)) and not sb._is_wide_diagram(_vcol(900, 120, mermaid=False))
    assert not sb._is_wide_diagram("") and not sb._is_wide_diagram('<div class="mermaid-visual"><svg></svg></div>')
    assert sb._body("<p>text</p>", _vcol(900, 120)).startswith('<div class="body stack"><div class="qcol"><p>text</p></div>')
    assert sb._body("<p>text</p>", _vcol(300, 500)).startswith('<div class="body"><div class="qcol">')


def test_slide_css_fits_a_diagram_both_ways():
    css = sb.slide_css("retro_earth", "g35")
    assert ".vcol .mermaid-visual svg{width:100%;height:100%;}" in css
    assert ".body.stack{flex-direction:column;" in css and ".body.stack .vcol{flex:1 1 0;width:100%;}" in css


# ---------------------------------------------------------------------------
# 7. On paper (Playwright + PyMuPDF; skips without them)
# ---------------------------------------------------------------------------
def _pdf(html: str):
    pytest.importorskip("playwright")
    fitz = pytest.importorskip("fitz")
    from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
    try:
        pdf = html_to_pdf_bytes(html, timeout_ms=30_000)
    except Exception as exc:  # noqa: BLE001 - no browser here
        pytest.skip(f"Chromium not available: {exc}")
    return fitz.open(stream=pdf, filetype="pdf")


def _text_blocks(page) -> list:
    return [b for b in page.get_text("blocks") if str(b[4]).strip()]


def test_printed_worksheet_has_margins_on_every_page_and_no_footer_page():
    content = _content([_q(i, LONG_STEM) for i in range(1, 15)], self_check_prompt="Did I point to a detail?")
    doc = _pdf(tr.render_template("worksheet", content))
    assert doc.page_count >= 2
    for page in doc:
        blocks = _text_blocks(page)
        assert blocks, "no page is blank"
        top = min(b[1] for b in blocks) / 72
        bottom = (page.rect.height - max(b[3] for b in blocks)) / 72
        left = min(b[0] for b in blocks) / 72
        assert top >= 0.4 and bottom >= 0.4 and left >= 0.45                         # words keep off the paper's edge
    last = " ".join(str(b[4]) for b in _text_blocks(doc[-1]))
    assert "Made with Lulia Lesson Lab" in last and "14" in last and "Did I point to a detail?" in last
    pix = doc[-1].get_pixmap(dpi=20)
    assert pix.pixel(2, pix.height - 3)[:3] == (255, 255, 255)                       # white paper, no tint below the sheet


def test_printed_compact_sheet_is_two_pages_not_four():
    pictures = [_picture(i) for i in range(1, 9)]
    content = _content(pictures, self_check_prompt="Did I say each name out loud?",
                       worked_example={"problem": "Which starts with /s/?", "steps": ["Look.", "Say.", "Circle."], "answer": "sun"},
                       vocabulary_box=[{"term": "sound", "definition": "what you hear"}],
                       graphic_organizer={"title": "Sound Steps", "steps": ["Listen.", "Say the first sound.", "Circle."]})
    doc = _pdf(tr.render_template("worksheet", content))
    assert doc.page_count <= 2
    assert "Made with Lulia Lesson Lab" in " ".join(str(b[4]) for b in _text_blocks(doc[-1]))


def test_printed_packet_of_sixteen_is_a_cover_and_five_nights():
    doc = _pdf(_packet(16))
    assert doc.page_count == 6
    assert "Parent/Guardian Signature" in " ".join(str(b[4]) for b in _text_blocks(doc[-1]))
