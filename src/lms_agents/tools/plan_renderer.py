"""Render a lesson_plans row as a clean, printable teacher document (HTML + PDF).

The plan IS the product in planning mode, so a teacher needs to print/share it.
Reuses the styled weekly-plan layout proven in scripts/sample_week_plan.py. Handles
both a single week (plan_data.daily_plans) and a multi-week unit (plan_data.weeks[]).
PDF is produced via the Chromium already in the API image (Playwright).
"""
from __future__ import annotations

import html as _html

_DAY_FULL = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday",
             "fri": "Friday", "sat": "Saturday", "sun": "Sunday"}


def _day_block(d: dict) -> str:
    rows = ""
    for p in d.get("procedures", []):
        std = " ".join(f'<span class="chip">{_html.escape(str(x))}</span>'
                       for x in (p.get("standards_addressed") or []))
        rows += (f'<tr><td class="ph">{_html.escape(str(p.get("phase", "")))}</td>'
                 f'<td class="mn">{p.get("duration_minutes", "")} min</td>'
                 f'<td>{_html.escape(str(p.get("description", "")))}</td>'
                 f'<td>{std}</td></tr>')
    mats = ""
    for w in d.get("work_orders", []):
        cfg = w.get("config", {}) or {}
        extra = ""
        if "question_count" in cfg:
            extra = f' <small>· {cfg["question_count"]} Qs</small>'
        elif isinstance(cfg.get("outline"), list):
            extra = f' <small>· {len(cfg["outline"])} slides</small>'
        mats += f'<span class="mat">{_html.escape(str(w.get("output_template_id", "")))}{extra}</span>'
    stds = " ".join(f'<span class="chip">{_html.escape(str(x))}</span>' for x in (d.get("standards") or []))
    day_label = _DAY_FULL.get(d.get("day", ""), d.get("day", ""))
    return (f'<div class="day"><div class="dayhead">'
            f'<div class="dt">{day_label} · {_html.escape(str(d.get("date", "")))}</div>'
            f'<div class="ti">{_html.escape(str(d.get("title", "")))}</div>'
            f'<div style="margin-top:6px;">{stds}</div></div>'
            f'<div class="daybody"><table><tr><th>Phase</th><th>Time</th>'
            f'<th>What students do</th><th>Standards</th></tr>{rows}</table>'
            f'<div class="mats"><div class="lbl">Materials</div>{mats or "<span class=\'muted\'>—</span>"}</div>'
            f'</div></div>')


def render_plan_html(plan: dict) -> str:
    """plan = the lesson_plans row merged with its plan_data (grade_level, subject,
    class_name, week_start_date, rationale, and either daily_plans or weeks)."""
    grade = str(plan.get("grade_level", ""))
    subject = str(plan.get("subject", ""))
    duration = str(plan.get("duration_type", "week"))
    css = """
    *{box-sizing:border-box;} body{margin:0;background:#F4F2EE;font-family:'Segoe UI',system-ui,sans-serif;color:#1C1917;}
    .doc{max-width:1000px;margin:0 auto;padding:36px;}
    .top{background:linear-gradient(120deg,#D86C52,#E89478);color:#fff;border-radius:18px;padding:26px 30px;}
    .top h1{margin:0 0 6px;font-size:28px;} .top .meta{font-size:15px;opacity:.95;}
    .arc{background:#fff;border-left:6px solid #D86C52;border-radius:10px;padding:14px 18px;margin:18px 0;font-size:15px;line-height:1.5;}
    .arc b{color:#B5512F;}
    .weekhd{font-size:20px;font-weight:800;color:#7A3520;margin:26px 0 10px;}
    .chip{display:inline-block;background:#FBE9E2;color:#B5512F;border-radius:20px;padding:2px 10px;font-size:12px;font-weight:600;margin:1px 3px 1px 0;}
    .muted{color:#A8A29E;}
    .day{background:#fff;border:1px solid #E7E5E4;border-radius:14px;margin:0 0 18px;overflow:hidden;}
    .dayhead{background:#FEF6F1;padding:14px 18px;border-bottom:1px solid #F2C4B3;}
    .dayhead .dt{font-size:12px;text-transform:uppercase;letter-spacing:.5px;color:#D86C52;font-weight:800;}
    .dayhead .ti{font-size:19px;font-weight:800;color:#7A3520;margin-top:2px;}
    .daybody{padding:12px 18px 16px;}
    table{width:100%;border-collapse:collapse;margin-top:4px;}
    th{text-align:left;font-size:10px;text-transform:uppercase;letter-spacing:.4px;color:#A8A29E;padding:5px 6px;border-bottom:2px solid #E7E5E4;}
    td{padding:8px 6px;border-bottom:1px solid #F0EEEB;font-size:13px;vertical-align:top;line-height:1.4;}
    td.ph{font-weight:700;color:#B5512F;white-space:nowrap;} td.mn{color:#78716C;white-space:nowrap;}
    .mats{margin-top:12px;} .mats .lbl{font-size:10px;text-transform:uppercase;letter-spacing:.4px;color:#A8A29E;margin-bottom:5px;}
    .mat{display:inline-block;background:#1C1917;color:#fff;border-radius:8px;padding:5px 11px;font-size:12px;font-weight:600;margin:0 5px 5px 0;}
    .mat small{opacity:.7;font-weight:400;}
    """
    # Days come from weeks[] (unit) or daily_plans (week/day).
    weeks = plan.get("weeks")
    if weeks:
        body = ""
        for wi, wk in enumerate(weeks, 1):
            body += f'<div class="weekhd">Week {wk.get("week_number", wi)}</div>'
            body += "".join(_day_block(d) for d in (wk.get("daily_plans") or []))
    else:
        body = "".join(_day_block(d) for d in (plan.get("daily_plans") or []))

    title = plan.get("title") or f"{duration.title()} Plan"
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body><div class="doc">'
            f'<div class="top"><h1>{_html.escape(str(title))} · {_html.escape(subject)}, Grade {_html.escape(grade)}</h1>'
            f'<div class="meta">{_html.escape(str(plan.get("class_name", "")))} · '
            f'{duration.title()} starting {_html.escape(str(plan.get("week_start_date", "")))}</div></div>'
            f'<div class="arc"><b>Overview:</b> {_html.escape(str(plan.get("rationale", "")))}</div>'
            f'{body}</div></body></html>')


def render_plan_pdf(plan: dict) -> bytes:
    """Render the plan document to PDF (multi-page Letter). SYNC — call via
    asyncio.to_thread from async endpoints so it doesn't block the event loop."""
    html = render_plan_html(plan)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.set_content(html, wait_until="networkidle")
        pdf = pg.pdf(format="Letter", print_background=True,
                     margin={"top": "0.4in", "bottom": "0.4in", "left": "0.3in", "right": "0.3in"})
        b.close()
    return pdf
