"""Build grade-appropriate 16:9 slide HTML (one slide per question) from generated
content — reusing the pedagogy brief's layout_directives, visual_renderer SVG, and
the theme palette. Each returned HTML string is rasterized to a full-bleed PNG.

Design goals (each slide should look *designed*, not like a worksheet question on a
canvas): fill the frame, big prominent visuals, balanced composition, grade-styled.
Layout is chosen per question:
  - prominent visual (graph/fraction bar/ten-frame/…) → two-column: prompt left, big visual right
  - choice visual (picture_choice/word options)       → prompt + a row of large answer cards
  - writing visual (handwriting_lines)                → prompt + big writing lines
  - no visual                                          → large centered prompt + answer line
"""
from __future__ import annotations

import html as _html
import re

from src.lms_agents.tools.template_renderer import THEMES
from src.lms_agents.tools.mermaid_renderer import MERMAID_TYPES
from src.lms_agents.tools.visual_renderer import LABEL_TASK_TYPES, choices_are_drawn, for_answer_key, get_visual_css, render_visual
from src.lms_agents.tools import sheet_looks as looks, slide_layout, slide_practice as practice, subject_themes


def _fit_svg(svg_html: str) -> str:
    """Make a visual_renderer SVG scale to fill its container.

    The renderer emits fixed pixel sizes (e.g. width="280" height="280"), which is
    why visuals look tiny on a 1080px slide. We strip those, set width/height 100%,
    and add preserveAspectRatio so the viewBox content scales up to fill the box
    without distortion.

    A picture-choice row is HTML cards holding several small drawings, not one
    SVG: it is returned as it is and enlarged by the slide CSS (.pc-row).
    """
    if 'class="pc-row' in svg_html:
        return svg_html

    def fix(m: re.Match) -> str:
        tag = m.group(0)
        tag = re.sub(r'\s(width|height)="[^"]*"', "", tag)
        tag = re.sub(r'\sstyle="max-width:[^"]*"', "", tag)   # Mermaid caps at its natural size
        add = ' width="100%" height="100%" style="overflow:visible"'
        if "preserveAspectRatio" not in tag:
            add += ' preserveAspectRatio="xMidYMid meet"'
        return "<svg" + add + tag[4:]
    return re.sub(r"<svg\b[^>]*>", fix, svg_html, count=1)

SLIDE_W, SLIDE_H = 1920, 1080

# Visuals that deserve a big dedicated column.
_BIG_VISUALS = {
    "ten_frame", "number_bond", "counting_objects", "base_ten_blocks", "equation_box",
    "fraction_bar", "fraction_circle", "array", "bar_model", "area_model", "number_line",
    "coordinate_grid", "function_table", "polygon", "angle", "data_table", "labeled_diagram",
    "letter_box", "word_box", "cycle_diagram", "flow_chart", "timeline", "concept_map",
    "clock", "shapes", "pictures", "science_drawing",
}
_CHOICE_VISUALS = {"picture_choice", "picture_options"}
_WRITING_VISUALS = {"handwriting_lines"}


def _band(grade: str) -> str:
    g = str(grade or "").upper()
    return ("k2" if g in {"K", "1", "2"} else "g35" if g in {"3", "4", "5"}
            else "g68" if g in {"6", "7", "8"} else "g912")


def _theme_vars(theme: str) -> str:
    t = THEMES.get(theme) or THEMES.get("modern_clean") or {}
    g = lambda k, d: t.get(k, d)  # noqa: E731
    return (
        ":root{"
        f"--t-primary:{g('primary', '#D86C52')};--t-primary-light:{g('primary_light', '#E89478')};"
        f"--t-primary-lighter:{g('primary_lighter', '#F2C4B3')};--t-primary-lightest:{g('primary_lightest', '#FBE9E2')};"
        f"--t-primary-bg:{g('primary_bg', '#FEF6F1')};--t-primary-dark:{g('primary_dark', '#B5512F')};"
        f"--t-primary-darkest:{g('primary_darkest', '#7A3520')};"
        "--t-text:#1C1917;--t-border:#E7E5E4;--t-bg:#FFFFFF;--t-bg-tint:#FEF9F2;}"
    )


def _choice_options(visual: dict) -> list[str]:
    """Word options of a choice visual; [] when any option is drawn (a picture,
    a shape or a clock), which the caller shows through the visual renderer's
    own cards."""
    if choices_are_drawn(visual):
        return []
    for k in ("options", "choices", "words", "items"):
        v = visual.get(k)
        if isinstance(v, list) and v:
            return [str(x.get("label") or x.get("picture") or x.get("text") or "") if isinstance(x, dict) else str(x)
                    for x in v]
    return []


def _slide_css(theme: str, band: str, *, standalone: bool = True, look_band: str | None = None) -> str:
    """CSS for a 1920x1080 slide. `standalone` sizes html/body to the slide (one
    document per slide, for PNG rasterizing); the deck renderer stacks many
    .slide blocks in one document and passes False. `band` sets the sizes;
    `look_band` is the band whose look the deck wears when that differs (a
    grade 6 deck is sized as 6-8 and wears the 3-5 workbook look)."""
    q_full = {"k2": 76, "g35": 60, "g68": 50, "g912": 42}[band]
    q_split = {"k2": 60, "g35": 50, "g68": 44, "g912": 38}[band]
    chip = 28 if band == "k2" else 24
    pad = 96 if band == "k2" else 80
    bg = "var(--t-primary-bg)" if band == "k2" else "#FFFFFF"
    frame = (f"html,body{{margin:0;padding:0;width:{SLIDE_W}px;height:{SLIDE_H}px;overflow:hidden;}}"
             if standalone else "")
    teach_title = {"k2": 84, "g35": 72, "g68": 64, "g912": 58}[band]
    bullet = {"k2": 52, "g35": 44, "g68": 38, "g912": 34}[band]
    base = "@import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Nunito:wght@400;700;800&display=swap');" + _theme_vars(theme) + get_visual_css() + f"""
    /* fonts: imported at the top of this stylesheet (a late import rule is ignored) */
    {frame}
    body{{font-family:'Nunito','DM Sans','Segoe UI',system-ui,sans-serif;color:var(--t-text);}}
    *{{box-sizing:border-box;}}
    .slide{{position:relative;width:{SLIDE_W}px;height:{SLIDE_H}px;background:{bg};
      display:flex;flex-direction:column;overflow:hidden;font-family:'Nunito','DM Sans','Segoe UI',system-ui,sans-serif;color:var(--t-text);}}
    .accent{{height:14px;background:linear-gradient(90deg,var(--t-primary),var(--t-primary-light));}}
    .wrap{{flex:1;display:flex;flex-direction:column;padding:{pad - 26}px {pad}px {pad - 30}px;min-height:0;}}
    .chip{{font-size:{chip}px;font-weight:800;color:var(--t-primary-dark);letter-spacing:.4px;
      text-transform:uppercase;}}
    .chip .q{{color:var(--t-primary);}}
    .body{{flex:1;display:flex;min-height:0;align-items:stretch;gap:72px;margin-top:24px;}}
    .body.center{{flex-direction:column;justify-content:center;align-items:center;text-align:center;}}
    .qcol{{flex:1 1 46%;display:flex;flex-direction:column;justify-content:center;min-width:0;}}
    .vcol{{flex:1 1 54%;min-height:0;display:flex;align-items:center;justify-content:center;}}
    .vcol .question-visual{{width:100%;height:100%;display:flex;align-items:center;justify-content:center;margin:0;padding:0;}}
    .vcol .question-visual svg{{width:100%;height:100%;}}
    /* A Mermaid diagram fits its column both ways (a tall chain was cropped at
       the slide's edge); a wide one sits under the text at full width. */
    .vcol .mermaid-visual{{flex:1 1 auto;min-width:0;height:100%;display:flex;align-items:center;justify-content:center;}}
    .vcol .mermaid-visual svg{{width:100%;height:100%;}}
    /* Library diagrams project in colour: the same drawing coloured in, same
       lines (visual_renderer LOOK HOOKS); its word bank sits under it. */
    .library-diagram .diagram-colour{{display:inline;}}
    .library-diagram .diagram-ink{{display:none;}}
    .vcol .question-visual:has(.library-diagram){{flex-direction:column;}}
    .vcol .question-visual svg.library-diagram{{flex:1 1 0;min-height:0;}}
    .vcol .diagram-word-bank{{font-size:30px;line-height:1.6;}}
    .body.stack{{flex-direction:column;gap:30px;}}
    .body.stack .qcol{{flex:0 0 auto;justify-content:flex-start;}}
    .body.stack .vcol{{flex:1 1 0;width:100%;}}
    .prompt{{white-space:pre-line;font-weight:{800 if band == 'k2' else 700};line-height:1.18;color:var(--t-primary-darkest);}}
    .prompt.full{{font-size:{q_full}px;}}
    .prompt.split{{font-size:{q_split}px;}}
    .cards{{display:flex;gap:34px;justify-content:center;flex-wrap:wrap;margin-top:46px;}}
    .card{{display:flex;flex-direction:column;align-items:center;gap:14px;
      min-width:230px;padding:36px 30px;border-radius:22px;border:3px solid var(--t-primary-lighter);
      background:var(--t-bg);box-shadow:0 6px 0 var(--t-primary-lightest);}}
    .card .lab{{width:54px;height:54px;border-radius:50%;background:var(--t-primary);color:#fff;
      font-weight:800;font-size:30px;display:flex;align-items:center;justify-content:center;}}
    .card .wd{{font-size:{52 if band == 'k2' else 40}px;font-weight:700;color:var(--t-primary-darkest);}}
    /* Picture-choice cards are HTML, not one SVG: enlarge the row, keep each card's own drawing size. */
    .slide .vcol .pc-row,.slide .drawn-choices .pc-row{{zoom:2.4;justify-content:center;}}
    .slide .vcol .pc-row svg,.slide .drawn-choices .pc-row svg{{width:auto;height:auto;}}
    .drawn-choices .question-visual{{margin:0;padding:0;align-items:center;}}
    /* A caption can carry the choices ("Choose: 10:00  10:30  6:10"): readable from the back row. */
    .slide .vcol .visual-label,.slide .drawn-choices .visual-label{{font-size:{chip + 4}px;font-style:normal;font-weight:700;color:var(--t-text);}}
    .writelines{{width:60%;max-width:1000px;margin:54px auto 0;}}
    .writeline{{height:0;border-bottom:4px solid var(--t-text);
      border-top:2px dashed var(--t-primary-lighter);margin:46px 0;}}
    .answer{{font-size:{int(q_full * 0.5)}px;color:var(--t-text);margin-top:24px;}}
    .footer{{display:flex;align-items:flex-end;}}
    .title-main{{font-family:'DM Serif Display',Georgia,serif;font-size:{104 if band == 'k2' else 84}px;font-weight:400;color:var(--t-primary-darkest);line-height:1.08;}}
    .title-sub{{font-size:38px;color:var(--t-primary-dark);margin-top:24px;font-weight:700;}}
    .title-brand{{position:absolute;left:{pad}px;bottom:44px;font-size:24px;font-weight:800;letter-spacing:.14em;
      text-transform:uppercase;color:var(--t-primary);}}
    .mascot{{position:absolute;right:60px;bottom:40px;font-size:104px;}}
    /* Deck slides (Phase 3b) */
    .teach-title{{font-family:'DM Serif Display',Georgia,serif;font-size:{teach_title}px;line-height:1.08;color:var(--t-primary-darkest);margin:18px 0 28px;}}
    .bullets{{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:26px;}}
    .bullets li{{font-size:{bullet}px;line-height:1.25;font-weight:700;color:var(--t-text);padding-left:58px;position:relative;}}
    .bullets li::before{{content:"";position:absolute;left:0;top:.34em;width:26px;height:26px;border-radius:50%;background:var(--t-primary);}}
    .objective{{font-size:{q_full}px;font-weight:800;line-height:1.2;color:var(--t-primary-darkest);max-width:1500px;}}
    .objective .lead{{display:block;font-size:{chip + 6}px;letter-spacing:.14em;text-transform:uppercase;color:var(--t-primary);margin-bottom:22px;}}
    .vocab{{display:flex;flex-wrap:wrap;gap:18px;justify-content:center;margin-top:54px;}}
    .vocab span{{font-size:{bullet - 6}px;font-weight:800;color:var(--t-primary-darkest);background:var(--t-primary-lightest);
      border:3px solid var(--t-primary-lighter);border-radius:40px;padding:10px 30px;}}
    .steps{{margin:0;padding:0 0 0 70px;display:flex;flex-direction:column;gap:18px;font-size:{bullet - 4}px;font-weight:700;line-height:1.3;}}
    .problem, .steps li, .result, .bullets li{{white-space:pre-line;}}
    .steps li::marker{{color:var(--t-primary);font-weight:800;}}
    .problem{{font-size:{q_split}px;font-weight:800;color:var(--t-primary-darkest);line-height:1.2;margin-bottom:26px;}}
    .result{{display:inline-block;margin-top:30px;font-size:{bullet}px;font-weight:800;color:#fff;background:var(--t-primary);border-radius:18px;padding:14px 34px;}}
    .answerbox{{margin-top:34px;min-height:150px;border:4px dashed var(--t-primary-lighter);border-radius:24px;background:var(--t-bg-tint);
      padding:22px 30px;font-size:{chip + 6}px;font-weight:800;color:var(--t-primary-dark);text-transform:uppercase;letter-spacing:.1em;}}
    /* Responsive lessons use the slide's own available column width. Keep each grade's type ceiling. */
    [data-slide-fit]{{overflow-wrap:anywhere;}}
    [data-slide-fit] .body:not(.stack) > .qcol{{flex:0 0 var(--words,50%);}}
    [data-slide-fit] .body:not(.stack) > .vcol{{min-width:0;}}
    /* The visual renderer embeds a 14px worksheet font. Table cells need projection size here. */
    [data-slide-fit] .visual-table{{font-size:44px!important;line-height:1.2;max-width:100%;}}
    [data-slide-fit] .visual-table :is(td,th){{padding:.32em .5em;}}
    /* Unit headings can wrap. Reserve space for row names in a three-column record. */
    [data-slide-fit] .visual-table th:first-child:nth-last-child(3){{min-width:5em;}}
    [data-slide-fit] .visual-table:has(tr:nth-child(7),td:nth-child(4)){{font-size:32px!important;}}
    [data-slide-fit] .visual-table:has(tr:nth-child(10)) :is(td,th){{padding:.12em .4em;}}
    [data-slide-fit] .teach-title{{font-size:min({teach_title}px,var(--heading));margin-bottom:0;text-wrap:balance;}}
    [data-slide-fit] .problem{{font-size:min({q_full}px,var(--heading));margin:20px 0 0;text-wrap:balance;}}
    [data-slide-fit] .bullets{{gap:18px;}}
    [data-slide-fit] .bullets li,[data-slide-fit] .steps,[data-slide-fit] .result{{font-size:min({bullet}px,var(--copy));}}
    [data-slide-fit] .prompt.full{{font-size:min({q_full}px,var(--prompt));}}
    [data-slide-fit] .prompt.split{{font-size:min({q_split}px,var(--prompt));}}
    [data-slide-fit] .answerbox:not(.teacher){{min-height:var(--writing,150px);}}
    [data-slide-fit] .answerbox.teacher{{font-size:min({bullet}px,var(--answer));line-height:1.18;white-space:pre-line;}}
    [data-slide-fit] .key-grid:has(.key-row:last-child:nth-child(-n+5)){{grid-template-columns:1fr;}}
    .math-question{{margin-top:24px;min-height:0;}}
    .math-question .body{{height:100%;margin-top:0;gap:40px;}}
    .math-question .qcol{{justify-content:flex-start;}}
    .math-question .prompt{{white-space:pre-wrap;line-height:1.2;}}
    .math-question .vcol{{max-height:100%;}}
    /* A single measurement record on a math slide shares the upper frame
       with its question. Do not inherit the worksheet's 14px print style. */
    .math-question .visual-table:not([data-counts]):has(tbody tr:only-child):not(:has(td:nth-child(4))){{
      font-size:40px!important;line-height:1.2;max-width:100%;}}

    .answerbox.teacher{{border-style:solid;border-color:var(--t-primary);text-transform:none;letter-spacing:0;font-size:{bullet}px;color:var(--t-primary-darkest);}}
    .answerbox.teacher .lab{{display:block;font-size:{chip}px;letter-spacing:.14em;text-transform:uppercase;color:var(--t-primary);margin-bottom:8px;}}
    .key-grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px 60px;margin-top:30px;}}
    .key-row{{display:flex;gap:22px;align-items:baseline;font-size:{bullet - 4}px;font-weight:700;border-bottom:3px dashed var(--t-primary-lightest);padding-bottom:10px;}}
    .key-row .n{{flex:none;width:72px;height:72px;border-radius:50%;background:var(--t-primary);color:#fff;font-weight:800;display:flex;align-items:center;justify-content:center;font-size:{bullet - 10}px;}}
    .key-row .a{{color:var(--t-primary-darkest);}}
    .passage-title{{font-family:'DM Serif Display',Georgia,serif;font-size:{teach_title - 12}px;color:var(--t-primary-darkest);margin:14px 0 20px;}}
    .passage-text{{font-size:{ {'k2': 46, 'g35': 38, 'g68': 32, 'g912': 28}[band] }px;line-height:1.5;font-weight:600;max-width:1640px;color:var(--t-text);}}
    .passage-text p{{margin:0 0 .6em;}}
    .passage-title,.passage-text{{overflow-wrap:anywhere;white-space:pre-wrap;}}
    .passage-text .pn{{display:inline-block;min-width:1.4em;font-weight:800;color:var(--t-primary);}}
    .closing{{font-size:{q_full}px;font-weight:800;color:var(--t-primary-darkest);line-height:1.2;max-width:1500px;}}
    """
    # A deck wears the look of its grade; the look's fonts must open the stylesheet.
    worn = look_band or band
    return looks.slide_fonts(worn, theme) + base + MATH_WORK_CSS + looks.slide_css(worn, theme)


def build_slide_htmls(content: dict, brief: dict | None, work_order: dict,
                      theme: str = "modern_clean") -> list[str]:
    from src.lms_agents.tools.humanities_export import cited_content
    questions = cited_content(content).get("questions") or []
    grade = str(work_order.get("grade_level", ""))
    subject = work_order.get("subject", "")
    course = work_order.get("course") or subject
    std = (work_order.get("standards_ids") or [""])[0]
    band = _band(grade)
    ld = (brief or {}).get("layout_directives", {}) or {}

    mascot = bool(ld.get("mascot_required")) or band == "k2"
    css = _slide_css(theme, band, look_band=look_band_for(grade))

    def page(inner: str, with_mascot: bool = True) -> str:
        m = '<div class="mascot">🦊</div>' if (mascot and with_mascot) else ""
        return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head>'
                f'<body><div class="slide"><div class="accent"></div>{inner}{m}</div></body></html>')

    def header(qn: int) -> str:
        return (f'<div class="chip"><span class="q">Q{qn}</span> &nbsp; '
                f'Grade {_html.escape(grade)} · {_html.escape(subject)} · {_html.escape(std)}</div>')

    # ---- Title slide ----
    title = content.get("title") or f"{course}: {std}"
    title_inner = (
        '<div class="wrap" style="justify-content:center;">'
        f'<div class="title-main">{_html.escape(title)}</div>'
        f'<div class="title-sub">Grade {_html.escape(grade)} · {_html.escape(subject)} · {_html.escape(std)}</div>'
        '</div>'
    )
    slides = [page(title_inner, with_mascot=mascot)]

    # ---- Question slides ----
    for i, q in enumerate(questions, 1):
        qt = _html.escape(q.get("question_text", "") or "")
        visual = q.get("visual") if isinstance(q.get("visual"), dict) else {}
        vtype = (visual.get("type") or "").strip().lower()

        if vtype in _CHOICE_VISUALS:
            opts = _choice_options(visual)
            labels = "ABCDEF"
            cards = "".join(
                f'<div class="card"><div class="lab">{labels[j] if j < 6 else "•"}</div>'
                f'<div class="wd">{_html.escape(str(o))}</div></div>'
                for j, o in enumerate(opts))
            if not cards:   # drawn choices (shapes, clocks): the renderer's own cards, enlarged
                cards = f'<div class="drawn-choices">{render_visual(visual)}</div>'
            inner = (f'<div class="wrap">{header(i)}'
                     f'<div class="body center"><div class="prompt full">{qt}</div>'
                     f'<div class="cards">{cards}</div></div></div>')

        elif vtype in _WRITING_VISUALS:
            n = int(visual.get("lines", 3) or 3)
            lines = "".join('<div class="writeline"></div>' for _ in range(max(1, min(n, 5))))
            inner = (f'<div class="wrap">{header(i)}'
                     f'<div class="body center"><div class="prompt full">{qt}</div>'
                     f'<div class="writelines">{lines}</div></div></div>')

        elif vtype in _BIG_VISUALS:
            svg = _fit_svg(render_visual(visual))
            inner = (f'<div class="wrap">{header(i)}'
                     f'<div class="body"><div class="qcol"><div class="prompt split">{qt}</div>'
                     f'<div class="answer">Answer: ____________________</div></div>'
                     f'<div class="vcol">{svg}</div></div></div>')

        else:
            inner = (f'<div class="wrap">{header(i)}'
                     f'<div class="body center"><div class="prompt full">{qt}</div>'
                     f'<div class="answer">Answer: ______________________________</div></div></div>')

        slides.append(page(inner))

    from src.lms_agents.tools.math_html import typeset_document
    return [typeset_document(page_html) for page_html in slides]


# ---------------------------------------------------------------------------
# Chat-first Phase 3b: a lecture + practice deck from the stored content JSON
# ---------------------------------------------------------------------------
ANSWERS_PER_KEY_SLIDE = 10
_CODE_PREFIX_RE = re.compile(r"^CCSS\.(Math\.Content\.|ELA-Literacy\.|Math\.|ELA\.)?", re.IGNORECASE)


def band_for(grade) -> str:
    return _band(str(grade or ""))


def look_band_for(grade) -> str:
    """The band whose look a deck wears (`sheet_looks.look_band`): K-2 and 3-5
    their own, grade 6 the 3-5 workbook look, 7-9 field notes, 10-12 academic.
    A deck's sizes still follow `band_for`."""
    return looks.look_band(grade) or band_for(grade)


def slide_css(theme: str, band: str, *, standalone: bool = True, look_band: str | None = None) -> str:
    return _slide_css(theme, band, standalone=standalone, look_band=look_band)


def _short(code) -> str:
    return _CODE_PREFIX_RE.sub("", str(code or "").strip())


def _esc(s) -> str:
    from src.lms_agents.tools.math_notation import html_math
    return html_math(str(s if s is not None else ""))


def _visual_col(visual, reveal: bool = False, task: bool = False) -> str:
    """The visual column of a slide. `task` is a practice slide: a labeled
    diagram there is the labelling task (numbers and a word bank) unless the
    deck reveals answers; a teach slide shows its labels."""
    if not isinstance(visual, dict) or not visual.get("type"):
        return ""
    if str(visual.get("type") or "").strip().lower() in LABEL_TASK_TYPES and visual.get("labels"):
        visual = {**visual, "hide_labels": bool(task and not reveal)}   # a teach slide names the parts
    if reveal and visual.get("blanks") and str(visual.get("type") or "").lower() in MERMAID_TYPES:
        visual = {**visual, "reveal": True}   # the teacher deck shows a diagram's blanks
    elif reveal:
        visual = for_answer_key(visual)       # ... and a clock's hands and time, a shape's name
    svg = render_visual(visual)
    return f'<div class="vcol">{_fit_svg(svg)}</div>' if svg else ""


def _art_col(art: str, caption: str = "Illustration") -> str:
    # A painted picture is never passed off as a photograph: it says Illustration, or Lulia's own label on a reading or
    # social studies picture, under it (Phase 174). A real photo from the specimen library says whose it is (Phase 177).
    painted = caption == "Illustration" or caption.startswith("Lulia generated")
    alt = "Instructional illustration" if painted else "Photograph"
    return (f'<div class="vcol" style="flex-direction:column;gap:8px"><img alt="{alt}" '
            f'src="data:image/jpeg;base64,{art}" style="display:block;max-width:100%;max-height:calc(100% - 40px);'
            'width:auto;height:auto;min-height:0;object-fit:contain;border-radius:10px">'
            f'<div style="font-size:18px;color:#7A736C;flex:none">{_esc(caption)}</div></div>') if art else ""


def _figure_col(content: dict, text) -> str:
    """The week's figures a practice question names, with their letters, as the sheet prints them (Phase 175)."""
    from src.lms_agents.tools import week_figures
    art = week_figures.question_art(content, text)
    shown = " and ".join(f"Figure {f['letter']}" for f in week_figures.named(content, text))
    return (f'<div class="vcol"><img alt="{_esc(shown)}" src="data:image/jpeg;base64,{art}" style="display:block;'
            'max-width:100%;max-height:100%;width:auto;height:auto;min-height:0;object-fit:contain;border-radius:10px">'
            '</div>') if art else ""


_VIEWBOX_RE = re.compile(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)\s*"')
WIDE_DIAGRAM = 3.2   # width / height past which a diagram (a chain of boxes) goes under the text


def _is_wide_diagram(vcol: str) -> bool:
    if 'class="mermaid-visual"' not in vcol:
        return False
    m = _VIEWBOX_RE.search(vcol)
    try:
        return bool(m) and float(m.group(2)) > 0 and float(m.group(1)) / float(m.group(2)) >= WIDE_DIAGRAM
    except ValueError:
        return False


def _body(text_col: str, vcol: str) -> str:
    """Text beside its visual. A wide diagram (a chain of boxes) goes under the
    text at the slide's full width, where its labels are large enough to read.
    So does a library diagram: its numbered callouts sit beside the drawing
    and only read from the back of a room at full width."""
    cls = "body stack" if (_is_wide_diagram(vcol) or 'class="library-diagram"' in vcol) else "body"
    return f'<div class="{cls}"><div class="qcol">{text_col}</div>{vcol}</div>'


FIT_MARKER = 'data-slide-fit="2"'


def _lesson_body(chip: str, heading: str, lines: list[str], vcol: str, *, worked=False, result="") -> str:
    # The themed 1920px canvas is two pixels per Office point. Allow for wider display faces.
    title_class, tag, group = ("problem", "ol", "steps") if worked else ("teach-title", "ul", "bullets")
    try:
        marked = [f"{i}.  {line}" if worked else f"•  {line}" for i, line in enumerate(lines, 1)]
        plan = slide_layout.lesson(heading, marked, bool(vcol), result=result)
        css = (f"--heading:{plan.title_size * 1.8:.1f}px;--copy:{plan.size * 1.7:.1f}px;"
               f"--words:{plan.body[2] / slide_layout.WIDTH * 100:.1f}%")
    except slide_layout.SlideTooFull:
        # Keep a dense saved deck available for editing. The picture export checks actual Chromium bounds.
        css = "--heading:44px;--copy:30px;--words:60%"
    bullets = "".join(f"<li>{_esc(line)}</li>" for line in lines)
    body = f'<{tag} class="{group}">{bullets}</{tag}>' if lines else ""
    if result:
        body += f'<div class="result">{_esc(result)}</div>'
    body = _body(body, vcol) if vcol else f'<div class="body" style="flex-direction:column;gap:0">{body}</div>'
    return (f'<div class="wrap" {FIT_MARKER} style="{css}">{chip}'
            f'<div class="{title_class}">{_esc(heading)}</div>{body}</div>')


def _practice_body(chip: str, text: str, vcol: str, answer: str | None, extra_space: bool) -> str:
    stacked = _is_wide_diagram(vcol) or 'class="library-diagram"' in vcol
    try:
        plan = slide_layout.question(text, bool(vcol), answer=f"Answer: {answer}" if answer is not None else "",
                                     extra_space=extra_space)
        writing = 150 if stacked else round(plan.response[3] * 110)
        css = (f"--prompt:{plan.size * 1.65:.1f}px;--answer:{plan.response_size * 1.55:.1f}px;"
               f"--words:{plan.prompt[2] / slide_layout.WIDTH * 100:.1f}%;--writing:{writing}px")
    except slide_layout.SlideTooFull:
        css = "--prompt:32px;--answer:29px;--words:60%;--writing:150px"
    box = (f'<div class="answerbox teacher"><span class="lab">Answer</span>{_esc(answer)}</div>'
           if answer is not None else '<div class="answerbox">Your answer</div>')
    prompt = f'<div class="prompt {"split" if vcol else "full"}">{_esc(text)}</div>'
    body = (_body(prompt + box, vcol) if vcol else
            f'<div class="body" style="flex-direction:column;justify-content:center;gap:0">{prompt}{box}</div>')
    return f'<div class="wrap" {FIT_MARKER} style="{css}">{chip}{body}</div>'


def _chip(label: str, meta: str) -> str:
    return f'<div class="chip"><span class="q">{_esc(label)}</span>' + (f' &nbsp; {_esc(meta)}' if meta else "") + "</div>"


MATH_WORK_CSS = """
.math-work{position:absolute;inset:0;container-type:inline-size;pointer-events:none;color:#2B2622}
.math-work-item{position:absolute;box-sizing:border-box;display:flex;align-items:center;
  line-height:1.18;font:400 1.67cqw/1.18 Arial,Helvetica,sans-serif}
.math-work-title{color:#2F6F78;font-size:1.9cqw;font-weight:700}
.math-work-input{border:.2cqw solid #2F6F78;border-radius:.48cqw;background:#fff}
.math-work-symbol{justify-content:center;font-size:2.07cqw;font-weight:700}
.math-work-bar{background:#2B2622}
"""


def math_work_html(layout: practice.MathWork) -> str:
    """Mirror the export's geometry and keep the preview response areas blank."""
    def item(x, y, width, height, css, text="", field=""):
        position = (f'left:{x / practice.SLIDE_W:.5%};top:{y / practice.SLIDE_H:.5%};'
                    f'width:{width / practice.SLIDE_W:.5%};height:{height / practice.SLIDE_H:.5%}')
        meta = f' data-field="{field}" aria-label="{field.removeprefix("math-").replace("-", " ")}"' if field else ""
        return f'<div class="math-work-item {css}" style="{position}"{meta}>{_esc(text)}</div>'

    margin, label_width = practice.WORK_MARGIN, practice.LABEL_WIDTH
    html = [item(margin, layout.heading_top, label_width, 0.38, "math-work-title", practice.WORK_HEADING)]
    for row in layout.rows:
        css = "math-work-title" if row.label == practice.FINAL_ANSWER else "math-work-label"
        html.append(item(margin, row.y, label_width, row.height, css, row.label))
        for part in row.parts:
            if part.symbol is None:
                css = "math-work-input"
            else:
                css = "math-work-symbol" if part.symbol else "math-work-bar"
            html.append(item(part.x, part.y, part.width, part.height, css, part.symbol or "", part.name))
    return f'<div class="math-work" {practice.MATH_LAYOUT_MARKER}>' + "".join(html) + "</div>"


def _math_practice_body(label: str, meta: str, question: str, visual: str, topic: str, grade: str) -> str:
    layout = practice.math_work_layout(question, topic, grade=grade)
    width = 5.5 if visual else 11.5
    height = layout.question_bottom - 1.03
    prompt_height = height * 0.56 if _is_wide_diagram(visual) else height
    size = practice.math_prompt_size(question, width, prompt_height) * 2
    prompt = f'<div class="prompt" style="font-size:{size}px">{_esc(question)}</div>'
    question_html = _body(prompt, visual) if visual else prompt
    pixels = round(height * SLIDE_H / practice.SLIDE_H)
    return (f'<div class="wrap">{_chip(label, meta)}'
            f'<div class="math-question" style="height:{pixels}px">{question_html}</div>'
            + math_work_html(layout) + "</div>")


def shown_subject(subject) -> str:
    """A subject as a slide prints it. "General" is what code says when there is none."""
    text = str(subject or "")
    return "" if text.lower() == "general" else text


def deck_slides(content: dict, work_order: dict, theme: str = "retro_earth", *, teacher: bool = False) -> list[dict]:
    """Build slide bodies with a palette scoped to this deck."""
    from src.lms_agents.tools.template_renderer import using_theme

    with using_theme(theme):
        return _deck_slides(content, work_order, teacher=teacher)


def _deck_slides(content: dict, work_order: dict, *, teacher: bool) -> list[dict]:
    """The slides of a deck, in order, each {kind, title, body, notes}. `body` is
    the inner HTML of a 1920x1080 .slide (after the accent bar).

    Student deck: title, objective, 3-5 teach slides, the worked example, one
    practice slide per question (answer box), an optional closing prompt.
    Teacher deck: the same with answers shown on the practice slides, speaker
    notes on every slide, and answer-key slides at the end."""
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    meta = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
    grade = str(work_order.get("grade_level") or meta.get("grade") or "")
    from src.lms_agents.tools.sheet_text import display_content
    content = display_content(content, grade)
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    from src.lms_agents.tools.humanities_export import cited_content
    content = cited_content(content, teacher=teacher)
    questions = [q for q in content.get("questions") or [] if isinstance(q, dict)]
    subject = shown_subject(work_order.get("subject") or meta.get("subject"))
    codes: list[str] = []
    for q in questions:
        c = _short(q.get("standard_code"))
        if c and c not in codes:
            codes.append(c)
    if not codes:
        codes = [_short(c) for c in (work_order.get("standards_ids") or meta.get("codes") or []) if c]
    band = band_for(grade)
    mascot = band == "k2"
    title = deck.get("title") or content.get("title") or "Today's Lesson"
    sub_bits = [b for b in (f"Grade {grade}" if grade else "", subject, " · ".join(codes[:3])) if b]
    sub = " · ".join(sub_bits)
    chip_meta = " · ".join(b for b in (f"Grade {grade}" if grade else "", subject) if b)
    slides: list[dict] = []

    def add(kind, body, *, title="", notes="", n=None):
        slide = {"kind": kind, "title": title, "body": body, "notes": notes or ""}
        if n is not None:
            slide["n"] = n
        slides.append(slide)

    # Title
    from src.lms_agents.tools.slide_artwork import (
        cover_for, painted_caption, question_art, teaching_art, teaching_caption, teaching_notes)
    art, caption = cover_for(content, work_order, title)
    cover = (f'<img alt="" src="data:image/jpeg;base64,{art}" '
             'style="position:absolute;right:5%;top:14%;width:39%;border-radius:4%;">') if art else ""
    if caption:
        cover += f'<small style="position:absolute;right:4%;bottom:7%;width:42%;text-align:center;font-size:22px">{_esc(caption)}</small>'
    title_width = "width:55%;" if art else ""
    add("title",
        f'<div class="wrap" style="justify-content:center;{title_width}">'
        f'<div class="title-main">{_esc(title)}</div>'
        f'<div class="title-sub">{_esc(sub)}</div></div>'
        '<div class="title-brand">Lulia Lesson Lab</div>'
        + (cover or ('<div class="mascot">🦊</div>' if mascot else "")),
        title=title, notes=deck.get("title_notes") or "")

    # Objective (+ words to know)
    objective = str(deck.get("objective") or "").strip()
    if objective:
        sc = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
        terms = [e.get("term") if isinstance(e, dict) else e for e in (sc.get("vocabulary_box") or [])]
        terms = [str(t) for t in terms if t][:4]
        vocab = ('<div class="vocab">' + "".join(f"<span>{_esc(t)}</span>" for t in terms) + "</div>") if terms else ""
        add("objective",
            f'<div class="wrap">{_chip("Today", chip_meta)}'
            f'<div class="body center"><div class="objective"><span class="lead">Our goal</span>{_esc(objective)}</div>{vocab}</div></div>',
            title="Our goal", notes=deck.get("objective_notes") or "")

    from src.lms_agents.tools.humanities_export import deck_readings, reading_label
    for index, page in enumerate(deck_readings(content, band), 1):
        pieces = []
        for n, line in page["paragraphs"]:
            spacing = "margin:1em 0 0;" if n in page["breaks_before"] else "margin:0;" if page["unit"] == "line" else ""
            pieces.append(f'<p style="{spacing}white-space:pre-wrap;"><span class="pn">{n}</span>{_esc(line)}</p>')
        text_html = "".join(pieces)
        credit = f'<p style="font-size:.65em">{_esc(page["credit"])}</p>' if page["credit"] else ""
        add("passage",
            f'<div class="wrap">{_chip(reading_label(page), chip_meta)}'
            f'<div class="body" style="flex-direction:column;justify-content:center;gap:12px;">'
            f'<div class="passage-title">{_esc(page["heading"])}</div>'
            f'<div class="passage-text">{credit}{text_html}</div></div></div>',
            title=page["heading"], notes=("Read aloud or have students read silently. " + page["credit"]).strip(), n=index)

    # Teach
    teach = [t for t in (deck.get("teach") or []) if isinstance(t, dict)]
    for i, t in enumerate(teach, 1):
        vcol = _visual_col(t.get("visual")) or _art_col(teaching_art(content, t), teaching_caption(content, t, work_order))
        label = str(title) if meta.get("plain") else f"Teach {i} of {len(teach)}"
        body = _lesson_body(_chip(label, chip_meta), str(t.get("title") or ""),
                            [str(b) for b in t.get("bullets") or [] if b], vcol)
        add("teach", body, title=t.get("title") or f"Teach {i}", notes=teaching_notes(content, t), n=i)

    # Worked example
    we = deck.get("worked_example") if isinstance(deck.get("worked_example"), dict) else {}
    if we.get("problem"):
        we_title = str(we.get("title") or "").strip()
        chip = _chip("Try it together", we_title if we_title.lower() != "try it together" else chip_meta)
        body = _lesson_body(chip, str(we["problem"]), [str(step) for step in we.get("steps") or [] if step],
                            _visual_col(we.get("visual")), worked=True, result=str(we.get("answer") or ""))
        add("worked", body, title=we.get("title") or "Try it together", notes=we.get("notes") or "")

    # Practice: one slide per question
    from src.lms_agents.tools.slide_practice import uses_math_work

    math_work = not teacher and uses_math_work(content, work_order)
    practice_notes = deck.get("practice_notes") if isinstance(deck.get("practice_notes"), dict) else {}
    for q in questions:
        n = q.get("question_number")
        prompt = str(q.get("question_text") or q.get("text") or "")
        vcol = (_visual_col(q.get("visual"), reveal=teacher, task=True)
                or _art_col(question_art(content, n),
                            painted_caption(work_order, (content.get("instructional_image") or {}).get("description", "")))
                or _figure_col(content, prompt))
        if math_work:
            body = _math_practice_body(f"Practice {n}", chip_meta, prompt, vcol, str(content.get("title") or ""), grade)
        else:
            body = _practice_body(_chip(f"Practice {n}", chip_meta), prompt, vcol,
                                  str(q.get("answer") or "") if teacher else None,
                                  bool(content.get("_extra_answer_space")))
        note = practice_notes.get(str(n)) or ""
        if teacher:
            note = (f"Answer: {q.get('answer')}. " if q.get("answer") else "") + note
        add("practice", body, title=f"Practice {n}", notes=note.strip(), n=n)

    from src.lms_agents.tools.humanities_export import rubric_pages, rubric_title
    for index, page in enumerate(rubric_pages(content), 1):
        levels = "".join(f"<li>{_esc(line)}</li>" for line in page["lines"])
        add("rubric", f'<div class="wrap">{_chip(rubric_title(content), chip_meta)}'
            f'<div class="body"><div><div class="teach-title">{_esc(page["label"])}</div>'
            f'<ul class="bullets">{levels}</ul></div></div></div>', title=page["label"], n=index)

    # Closing
    closing = deck.get("closing") if isinstance(deck.get("closing"), dict) else {}
    prompt = closing.get("prompt") or ""
    if not prompt:
        sc = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
        sp = sc.get("self_check_prompt")
        prompt = " ".join(sp) if isinstance(sp, list) else (sp or "")
    if prompt:
        body = (_math_practice_body("Before you go", chip_meta, str(prompt), "", str(content.get("title") or ""), grade)
                if math_work else f'<div class="wrap">{_chip("Before you go", chip_meta)}'
                f'<div class="body center"><div class="closing">{_esc(prompt)}</div></div></div>')
        add("closing", body, title=closing.get("title") or "Before you go",
            notes=closing.get("notes") if teacher else "")

    # Teacher-only answer key
    if teacher and questions:
        for start in range(0, len(questions), ANSWERS_PER_KEY_SLIDE):
            chunk = questions[start:start + ANSWERS_PER_KEY_SLIDE]
            rows = "".join(
                f'<div class="key-row"><span class="n">{_esc(q.get("question_number"))}</span><span class="a">{_esc(q.get("answer") or "")}</span></div>'
                for q in chunk
            )
            label = "Answer key" + (f" ({start + 1}-{start + len(chunk)})" if len(questions) > ANSWERS_PER_KEY_SLIDE else "")
            add("answer_key",
                f'<div class="wrap" {FIT_MARKER}>{_chip(label, "teacher only")}<div class="key-grid">{rows}</div></div>',
                title=label, notes="Teacher only: do not show to students.")
    return slides


def slide_document(slide: dict, theme: str, band: str, look_band: str | None = None) -> str:
    """One standalone 1920x1080 HTML document (for PNG rasterizing)."""
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{_slide_css(theme, band, look_band=look_band)}</style></head>'
            f'<body><div class="slide"><div class="accent"></div>{slide["body"]}</div></body></html>')


def current_student_deck_preview(row: dict, stored_html: str, *, teacher: bool = False) -> str:
    """Refresh earlier source or math decks from stored content, preserving the saved assignment."""
    from src.lms_agents.tools.assignment_pptx import deck_work_order, slides_export_variant
    from src.lms_agents.tools.template_renderer import render_template

    edition = slides_export_variant(row, "teacher" if teacher else "student")
    # A preview is current when it carries the marker of every change in its edition: source readings their
    # own, math work space and drawn equations the math layout's (a deck of equations alone has none, so it
    # is drawn again from its content).
    needed = (['data-reading-version="2"'] if "-evidence" in edition else []) + (
        [practice.MATH_LAYOUT_MARKER] if practice.MATH_DRIVE_SUFFIX in edition or edition.endswith("-eq1") else [])
    if "-fit2" in edition and 'class="wrap"' in stored_html:
        needed.append(FIT_MARKER)
    already_current = all(marker in stored_html for marker in needed)
    if already_current or edition in ("student", "teacher"):
        return stored_html
    content = row.get("content_json")
    deck = content.get("deck")
    if not isinstance(deck, dict):
        return stored_html
    order = deck_work_order(row)
    meta = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
    meta = {**meta, "grade": order["grade_level"], "subject": order["subject"], "codes": order["standards_ids"]}
    meta.update({k: order[k] for k in ("art_subject", "topic", "humanities_activity") if order.get(k)})
    refreshed = {**content, "deck": {**deck, "meta": meta}}
    theme = looks.base_theme(row.get("design_theme") or "retro_earth")
    return render_template("slide_deck", refreshed, theme=theme, answer_key=teacher)


def deck_documents(content: dict, work_order: dict, theme: str = "retro_earth", *, teacher: bool = False) -> list[dict]:
    """[{kind, title, notes, html}] with a standalone document per slide."""
    meta = (content.get("deck") or {}).get("meta") or {} if isinstance(content.get("deck"), dict) else {}
    grade = work_order.get("grade_level") or meta.get("grade")
    band, worn = band_for(grade), look_band_for(grade)
    # The deck's subject theme (Phase 178): the one set around this build, else the deck's own.
    dressed = subject_themes.active() or looks.subject_theme(
        {"grade": grade, "subject": work_order.get("subject") or meta.get("subject"),
         "topic": work_order.get("topic") or meta.get("topic"), "codes": work_order.get("standards_ids") or meta.get("codes") or ()},
        theme, content.get("title"))
    theme = looks.slide_theme(worn, theme)      # the look the deck wears is the theme its diagrams are drawn in
    from src.lms_agents.tools.mermaid_renderer import warm
    warm(content, theme)
    out = []
    with subject_themes.wearing(dressed):
        for s in deck_slides(content, work_order, theme, teacher=teacher):
            html = looks.wear(slide_document(s, theme, band, worn), looks.LOOK_FOR_BAND.get(worn), dressed)
            out.append({"kind": s["kind"], "title": s["title"], "notes": s["notes"], "html": html})
    return out
