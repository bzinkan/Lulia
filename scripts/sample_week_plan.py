"""Generate ONE real sample week plan from the existing planner engine, with the
DB context-fetchers stubbed out (synthetic class + standards), so we can judge the
quality of what's already built — no DB, no class setup. Real LLM (generate_brief +
the Sonnet planning call).

    ANTHROPIC_API_KEY must be in env.
    python -m scripts.sample_week_plan --preset hs_english [--upload]

--upload pushes the rendered PDF into the Lulia Library Shared Drive (needs
GOOGLE_LIBRARY_SA_JSON + GOOGLE_LIBRARY_DRIVE_ID in env).
"""
import argparse
import html as _html
import json
import os
from datetime import date

import src.lms_agents.crews.planning_crew as pc

OUT = "C:/Users/zinka/plansample"

# --- Presets: synthetic class + standards per band (replaces the DB fetches) --
PRESETS = {
    "g4math": {
        "class_name": "Period 3 Math", "subject": "Mathematics", "grade_level": "4", "period_length": 60,
        "material_types": ["worksheet", "slides", "quiz_test", "video", "interactive"],
        "standards": [
            {"code": "4.NF.A.1", "description": "Explain why a fraction a/b is equivalent to a fraction (n*a)/(n*b) by using visual fraction models."},
            {"code": "4.NF.A.2", "description": "Compare two fractions with different numerators and different denominators using symbols >, =, <, and justify the conclusions."},
            {"code": "4.NF.B.3", "description": "Understand a fraction a/b with a>1 as a sum of fractions 1/b; add and subtract fractions with like denominators."},
        ],
    },
    "hs_english": {
        "class_name": "Period 2 English 11", "subject": "English Language Arts", "grade_level": "11", "period_length": 55,
        "material_types": ["reading_comprehension", "writing_prompts", "slides", "quiz_test", "vocab_cards"],
        "standards": [
            {"code": "RL.11-12.1", "description": "Cite strong and thorough textual evidence to support analysis of what the text says explicitly as well as inferences drawn from the text, including determining where the text leaves matters uncertain."},
            {"code": "RL.11-12.2", "description": "Determine two or more themes or central ideas of a text and analyze their development over the course of the text, including how they interact and build on one another to produce a complex account."},
            {"code": "RL.11-12.3", "description": "Analyze the impact of the author's choices regarding how to develop and relate elements of a story or drama (e.g., where a story is set, how the action is ordered, how the characters are introduced and developed)."},
            {"code": "W.11-12.1", "description": "Write arguments to support claims in an analysis of substantive topics or texts, using valid reasoning and relevant and sufficient evidence."},
        ],
    },
    "g3math90": {
        "class_name": "Grade 3 Math Block", "subject": "Mathematics", "grade_level": "3", "period_length": 90,
        "material_types": ["worksheet", "slides", "quiz_test", "interactive"],
        "standards": [
            {"code": "3.OA.A.1", "description": "Interpret products of whole numbers, e.g., interpret 5 x 7 as the total number of objects in 5 groups of 7 objects each."},
            {"code": "3.OA.A.3", "description": "Use multiplication and division within 100 to solve word problems in situations involving equal groups, arrays, and measurement quantities."},
            {"code": "3.OA.C.7", "description": "Fluently multiply and divide within 100, using strategies such as the relationship between multiplication and division."},
        ],
    },
}

_DAY_FULL = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday"}


def _install_stubs(preset: dict):
    """Replace the planner's DB context-fetchers with synthetic data."""
    pc._get_class_info = lambda class_id: {"name": preset["class_name"], "subject": preset["subject"], "grade_level": preset["grade_level"]}
    pc._get_calendar_week = lambda class_id, week_start: []
    pc._get_standards_for_codes = lambda codes: preset["standards"]
    pc.query_history = lambda *a, **k: []
    pc.build_exclusion_prompt = lambda *a, **k: ""
    pc._store_plan = lambda **k: "sample-plan-local"


def upload_pdf_to_drive(path: str, name: str) -> str:
    """Upload the PDF into the Lulia Library Shared Drive, link-shared viewer."""
    from googleapiclient.http import MediaFileUpload
    from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id
    drive, _ = get_library_services()
    drive_id = os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()
    media = MediaFileUpload(path, mimetype="application/pdf", resumable=False)
    f = drive.files().create(
        body={"name": name, "parents": [drive_id]},
        media_body=media, supportsAllDrives=True, fields="id").execute()
    fid = f["id"]
    drive.permissions().create(fileId=fid, supportsAllDrives=True,
                               body={"type": "anyone", "role": "reader"}).execute()
    return f"https://drive.google.com/file/d/{fid}/view"


def render_plan_html(plan: dict) -> str:
    grade = plan.get("grade_level", "")
    subject = plan.get("subject", "")
    days = plan.get("daily_plans", [])
    all_std = []
    for d in days:
        for s in d.get("standards", []):
            if s not in all_std:
                all_std.append(s)

    css = """
    *{box-sizing:border-box;} body{margin:0;background:#F4F2EE;font-family:'Segoe UI',system-ui,sans-serif;color:#1C1917;}
    .doc{max-width:1000px;margin:0 auto;padding:40px;}
    .top{background:linear-gradient(120deg,#D86C52,#E89478);color:#fff;border-radius:18px;padding:28px 32px;}
    .top h1{margin:0 0 6px;font-size:30px;} .top .meta{font-size:16px;opacity:.95;}
    .arc{background:#fff;border-left:6px solid #D86C52;border-radius:10px;padding:16px 20px;margin:20px 0;font-size:16px;line-height:1.5;}
    .arc b{color:#B5512F;}
    .stdbar{margin:10px 0 24px;font-size:14px;color:#57534E;}
    .chip{display:inline-block;background:#FBE9E2;color:#B5512F;border-radius:20px;padding:3px 12px;font-size:13px;font-weight:600;margin:2px 4px 2px 0;}
    .day{background:#fff;border:1px solid #E7E5E4;border-radius:16px;padding:0;margin:0 0 22px;overflow:hidden;}
    .dayhead{background:#FEF6F1;padding:16px 22px;border-bottom:1px solid #F2C4B3;}
    .dayhead .dt{font-size:13px;text-transform:uppercase;letter-spacing:.5px;color:#D86C52;font-weight:800;}
    .dayhead .ti{font-size:21px;font-weight:800;color:#7A3520;margin-top:2px;}
    .daybody{padding:14px 22px 20px;}
    table{width:100%;border-collapse:collapse;margin-top:6px;}
    th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.4px;color:#A8A29E;padding:6px 8px;border-bottom:2px solid #E7E5E4;}
    td{padding:9px 8px;border-bottom:1px solid #F0EEEB;font-size:14px;vertical-align:top;line-height:1.4;}
    td.ph{font-weight:700;color:#B5512F;white-space:nowrap;} td.mn{color:#78716C;white-space:nowrap;}
    .mats{margin-top:14px;}
    .mats .lbl{font-size:11px;text-transform:uppercase;letter-spacing:.4px;color:#A8A29E;margin-bottom:6px;}
    .mat{display:inline-block;background:#1C1917;color:#fff;border-radius:8px;padding:6px 12px;font-size:13px;font-weight:600;margin:0 6px 6px 0;}
    .mat small{opacity:.7;font-weight:400;}
    """

    def day_block(d):
        rows = ""
        for p in d.get("procedures", []):
            std = " ".join(f'<span class="chip">{_html.escape(str(x))}</span>' for x in p.get("standards_addressed", []))
            rows += (f'<tr><td class="ph">{_html.escape(str(p.get("phase","")))}</td>'
                     f'<td class="mn">{p.get("duration_minutes","")} min</td>'
                     f'<td>{_html.escape(str(p.get("description","")))}</td>'
                     f'<td>{std}</td></tr>')
        mats = ""
        for w in d.get("work_orders", []):
            cfg = w.get("config", {}) or {}
            extra = ""
            if "question_count" in cfg:
                extra = f' <small>· {cfg["question_count"]} Qs</small>'
            elif isinstance(cfg.get("outline"), list):
                extra = f' <small>· {len(cfg["outline"])} slides</small>'
            elif isinstance(cfg.get("questions"), list):
                extra = f' <small>· {len(cfg["questions"])} items</small>'
            mats += f'<span class="mat">{_html.escape(str(w.get("output_template_id","")))}{extra}</span>'
        stds = " ".join(f'<span class="chip">{_html.escape(str(x))}</span>' for x in d.get("standards", []))
        return (f'<div class="day"><div class="dayhead">'
                f'<div class="dt">{_DAY_FULL.get(d.get("day",""), d.get("day",""))} · {_html.escape(str(d.get("date","")))}</div>'
                f'<div class="ti">{_html.escape(str(d.get("title","")))}</div>'
                f'<div style="margin-top:6px;">{stds}</div></div>'
                f'<div class="daybody"><table><tr><th>Phase</th><th>Time</th><th>What students do</th><th>Standards</th></tr>'
                f'{rows}</table>'
                f'<div class="mats"><div class="lbl">Materials generated for this lesson</div>{mats}</div>'
                f'</div></div>')

    std_chips = " ".join(f'<span class="chip">{_html.escape(s)}</span>' for s in all_std)
    body = "".join(day_block(d) for d in days)
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body><div class="doc">'
            f'<div class="top"><h1>Weekly Plan · {_html.escape(subject)}, Grade {_html.escape(grade)}</h1>'
            f'<div class="meta">{_html.escape(str(plan.get("class_name","")))} · Week of {_html.escape(str(plan.get("week_start_date","")))}</div></div>'
            f'<div class="arc"><b>Week arc:</b> {_html.escape(str(plan.get("rationale","")))}</div>'
            f'<div class="stdbar">Standards this week: {std_chips}</div>'
            f'{body}</div></body></html>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="g4math", choices=list(PRESETS))
    ap.add_argument("--upload", action="store_true", help="push the PDF to the Shared Drive")
    args = ap.parse_args()
    preset = PRESETS[args.preset]
    _install_stubs(preset)

    os.makedirs(OUT, exist_ok=True)
    plan = pc.run_planner(
        class_id="sample-class",
        teacher_id="sample-teacher",
        duration_type="week",
        selected_days=["mon", "tue", "wed", "thu", "fri"],
        week_start_date=date(2026, 6, 1),
        material_types=preset["material_types"],
        content_source="standards",
        standards_input=",".join(s["code"] for s in preset["standards"]),
        period_length_minutes=preset.get("period_length"),
    )
    plan["class_name"] = preset["class_name"]
    stem = f"{OUT}/plan_{args.preset}"
    with open(f"{stem}.json", "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    html = render_plan_html(plan)
    with open(f"{stem}.html", "w", encoding="utf-8") as f:
        f.write(html)

    # Screenshot (full page) + PDF for review
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1040, "height": 1400})
        pg.set_content(html, wait_until="networkidle")
        pg.screenshot(path=f"{stem}_full.png", full_page=True)
        pg.pdf(path=f"{stem}.pdf", print_background=True, width="11in", height="17in")
        b.close()

    days = plan.get("daily_plans", [])
    print("PRESET:", args.preset, "| DAYS:", len(days))
    for d in days:
        wos = ",".join(w.get("output_template_id", "") for w in d.get("work_orders", []))
        print(f"  {d.get('day')}: {d.get('title','')[:50]!r}  phases={len(d.get('procedures',[]))}  materials=[{wos}]")
    print("PDF:", f"{stem}.pdf")

    if args.upload:
        name = f"[SAMPLE] Weekly Plan — {preset['subject']} G{preset['grade_level']}.pdf"
        url = upload_pdf_to_drive(f"{stem}.pdf", name)
        print("DRIVE_URL:", url)


if __name__ == "__main__":
    main()
