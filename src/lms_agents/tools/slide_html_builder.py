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
from src.lms_agents.tools.visual_renderer import render_visual, get_visual_css


def _fit_svg(svg_html: str) -> str:
    """Make a visual_renderer SVG scale to fill its container.

    The renderer emits fixed pixel sizes (e.g. width="280" height="280"), which is
    why visuals look tiny on a 1080px slide. We strip those, set width/height 100%,
    and add preserveAspectRatio so the viewBox content scales up to fill the box
    without distortion.
    """
    def fix(m: re.Match) -> str:
        tag = m.group(0)
        tag = re.sub(r'\s(width|height)="[^"]*"', "", tag)
        add = ' width="100%" height="100%"'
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
    "letter_box", "word_box",
}
_CHOICE_VISUALS = {"picture_choice"}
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
    for k in ("options", "choices", "words", "items"):
        v = visual.get(k)
        if isinstance(v, list) and v:
            return [str(x) for x in v]
    return []


def build_slide_htmls(content: dict, brief: dict | None, work_order: dict,
                      theme: str = "modern_clean") -> list[str]:
    questions = content.get("questions") or []
    grade = str(work_order.get("grade_level", ""))
    subject = work_order.get("subject", "")
    course = work_order.get("course") or subject
    std = (work_order.get("standards_ids") or [""])[0]
    band = _band(grade)
    ld = (brief or {}).get("layout_directives", {}) or {}

    mascot = bool(ld.get("mascot_required")) or band == "k2"
    # Prompt size: large, scaled by band. Two-column shrinks a touch (less width).
    q_full = {"k2": 76, "g35": 60, "g68": 50, "g912": 42}[band]
    q_split = {"k2": 60, "g35": 50, "g68": 44, "g912": 38}[band]
    chip = 28 if band == "k2" else 24
    pad = 96 if band == "k2" else 80
    bg = "var(--t-primary-bg)" if band == "k2" else "#FFFFFF"

    css = _theme_vars(theme) + get_visual_css() + f"""
    html,body{{margin:0;padding:0;width:{SLIDE_W}px;height:{SLIDE_H}px;overflow:hidden;
      font-family:'DM Sans','Segoe UI',system-ui,sans-serif;color:var(--t-text);}}
    *{{box-sizing:border-box;}}
    .slide{{position:relative;width:{SLIDE_W}px;height:{SLIDE_H}px;background:{bg};
      display:flex;flex-direction:column;}}
    .accent{{height:14px;background:linear-gradient(90deg,var(--t-primary),var(--t-primary-light));}}
    .wrap{{flex:1;display:flex;flex-direction:column;padding:{pad - 26}px {pad}px {pad - 30}px;min-height:0;}}
    .chip{{font-size:{chip}px;font-weight:800;color:var(--t-primary-dark);letter-spacing:.4px;
      text-transform:uppercase;}}
    .chip .q{{color:var(--t-primary);}}
    /* body fills the frame; split = prompt left + big visual right */
    .body{{flex:1;display:flex;min-height:0;align-items:stretch;gap:72px;margin-top:24px;}}
    .body.center{{flex-direction:column;justify-content:center;align-items:center;text-align:center;}}
    .qcol{{flex:1 1 46%;display:flex;flex-direction:column;justify-content:center;}}
    .vcol{{flex:1 1 54%;min-height:0;display:flex;align-items:center;justify-content:center;}}
    .vcol .question-visual{{width:100%;height:100%;display:flex;align-items:center;justify-content:center;}}
    .vcol .question-visual svg{{width:100%;height:100%;}}
    .prompt{{font-weight:{800 if band == 'k2' else 700};line-height:1.18;color:var(--t-primary-darkest);}}
    .prompt.full{{font-size:{q_full}px;}}
    .prompt.split{{font-size:{q_split}px;}}
    .cards{{display:flex;gap:34px;justify-content:center;flex-wrap:wrap;margin-top:46px;}}
    .card{{display:flex;flex-direction:column;align-items:center;gap:14px;
      min-width:230px;padding:36px 30px;border-radius:22px;border:3px solid var(--t-primary-lighter);
      background:var(--t-bg);box-shadow:0 6px 0 var(--t-primary-lightest);}}
    .card .lab{{width:54px;height:54px;border-radius:50%;background:var(--t-primary);color:#fff;
      font-weight:800;font-size:30px;display:flex;align-items:center;justify-content:center;}}
    .card .wd{{font-size:{52 if band == 'k2' else 40}px;font-weight:700;color:var(--t-primary-darkest);}}
    .writelines{{width:60%;max-width:1000px;margin:54px auto 0;}}
    .writeline{{height:0;border-bottom:4px solid var(--t-text);
      border-top:2px dashed var(--t-primary-lighter);margin:46px 0;}}
    .answer{{font-size:{int(q_full * 0.5)}px;color:var(--t-text);margin-top:24px;}}
    .footer{{display:flex;align-items:flex-end;}}
    .title-main{{font-size:{104 if band == 'k2' else 76}px;font-weight:800;color:var(--t-primary-darkest);line-height:1.08;}}
    .title-sub{{font-size:38px;color:var(--t-primary-dark);margin-top:24px;font-weight:600;}}
    .mascot{{position:absolute;right:60px;bottom:40px;font-size:104px;}}
    """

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
                for j, o in enumerate(opts)) or '<div class="answer">(no options)</div>'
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

    return slides
