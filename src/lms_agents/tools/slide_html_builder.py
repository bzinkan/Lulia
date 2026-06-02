"""Build grade-appropriate 16:9 slide HTML (one slide per question) from generated
content — reusing the pedagogy brief's layout_directives, visual_renderer SVG, and
the theme palette. Each returned HTML string is rasterized to a full-bleed PNG by
slide_image_renderer; the grade look (K-2 big/playful/manipulatives vs HS dense/clean)
comes straight from the brief, with no per-grade code.
"""
from __future__ import annotations

import html as _html

from src.lms_agents.tools.template_renderer import THEMES
from src.lms_agents.tools.visual_renderer import render_visual, get_visual_css

SLIDE_W, SLIDE_H = 1920, 1080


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


def build_slide_htmls(content: dict, brief: dict | None, work_order: dict,
                      theme: str = "modern_clean") -> list[str]:
    questions = content.get("questions") or []
    grade = str(work_order.get("grade_level", ""))
    subject = work_order.get("subject", "")
    course = work_order.get("course") or subject
    std = (work_order.get("standards_ids") or [""])[0]
    band = _band(grade)
    ld = (brief or {}).get("layout_directives", {}) or {}

    body_pt = int(ld.get("body_font_size_pt") or
                  {"k2": 30, "g35": 24, "g68": 20, "g912": 16}[band])
    mascot = bool(ld.get("mascot_required")) or band == "k2"
    q_size = max(int(body_pt * 2.2), 64 if band == "k2" else 42)
    head_size = 30 if band == "k2" else 24
    pad = 90 if band == "k2" else 70
    bg = "var(--t-primary-bg)" if band == "k2" else "#FFFFFF"

    css = _theme_vars(theme) + get_visual_css() + f"""
    html,body{{margin:0;padding:0;width:{SLIDE_W}px;height:{SLIDE_H}px;overflow:hidden;
      font-family:'DM Sans','Segoe UI',system-ui,sans-serif;color:var(--t-text);}}
    *{{box-sizing:border-box;}}
    .slide{{position:relative;width:{SLIDE_W}px;height:{SLIDE_H}px;padding:{pad}px;
      display:flex;flex-direction:column;background:{bg};}}
    .shead{{font-size:{head_size}px;font-weight:700;color:var(--t-primary-dark);letter-spacing:.3px;
      {'' if band == 'k2' else 'border-bottom:2px solid var(--t-border);padding-bottom:12px;'}}}
    .qnum{{color:var(--t-primary);font-weight:800;}}
    .qtext{{font-size:{q_size}px;font-weight:{800 if band == 'k2' else 700};line-height:1.2;
      color:var(--t-primary-darkest);margin:{34 if band == 'k2' else 24}px 0;}}
    .qvisual{{display:flex;justify-content:center;margin:14px 0;flex:0 1 auto;min-height:0;}}
    .qvisual svg{{max-height:{460 if band == 'k2' else 360}px;height:auto;width:auto;}}
    .ans{{margin-top:auto;font-size:{int(q_size * 0.66)}px;color:var(--t-text);}}
    .title-slide{{justify-content:center;}}
    .title-main{{font-size:{96 if band == 'k2' else 70}px;font-weight:800;
      color:var(--t-primary-darkest);line-height:1.1;}}
    .title-sub{{font-size:34px;color:var(--t-primary-dark);margin-top:20px;}}
    .mascot{{position:absolute;right:60px;bottom:44px;font-size:96px;}}
    """

    def wrap(inner: str, cls: str = "") -> str:
        m = '<div class="mascot">🦊</div>' if (mascot and cls != "title-slide") else ""
        return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head>'
                f'<body><div class="slide {cls}">{inner}{m}</div></body></html>')

    title = content.get("title") or f"{course}: {std}"
    slides = [wrap(
        f'<div class="title-main">{_html.escape(title)}</div>'
        f'<div class="title-sub">Grade {grade} · {_html.escape(subject)} · {_html.escape(std)}</div>',
        "title-slide")]

    for i, q in enumerate(questions, 1):
        qt = _html.escape(q.get("question_text", "") or "")
        vis = render_visual(q.get("visual"))
        inner = (
            f'<div class="shead"><span class="qnum">Q{i}</span> &nbsp; '
            f'Grade {grade} · {_html.escape(subject)} · {_html.escape(std)}</div>'
            f'<div class="qtext">{qt}</div>'
            + (f'<div class="qvisual">{vis}</div>' if vis else "")
            + '<div class="ans">Answer: ______________________________</div>'
        )
        slides.append(wrap(inner))

    return slides
