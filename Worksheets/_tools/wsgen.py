#!/usr/bin/env python3
"""Lulia worksheet generator — builds Lesson/Review/Quiz + unit Tests from content modules.

Usage (from Worksheets/_tools/):
    python3 wsgen.py [--img-art] mod1 mod2 ...
--img-art swaps scene SVG helpers for AI-generated illustrations (img_overrides.py)
--emit-json writes <CODE>__<type>.json (structured source: items, answers, notes) next to
where the HTML would go and writes NO HTML; HTML output is untouched by this flag.
before content modules load. Diagram helpers always stay SVG.

Each content module defines: GRADE, GRADE_LABEL, SUBJECT, OUT_DIR (relative to Worksheets/),
W = [worksheet dicts], TESTS = [test dicts] (optional).
Item types: tchoice, pchoice, yesno, write, drawbox, countbox, match, html, art.
Any item may also carry art=<svg>, img=<asset name>, imgw=<px>, hint, pts, ans.
"""
import html as _html
import importlib
import json
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
WORKSHEETS = os.path.dirname(TOOLS)
IMG_DIR = os.path.join(WORKSHEETS, "assets", "img")

CSS = """
:root{--coral:#D86C52;--sage:#6BA08A;--teal:#4E8C96;--mustard:#DAB04E;--pink:#E8A0A8;
 --brown:#9C6B4A;--bg:#F5EDE0;--ink:#3A322C;--paper:#FFFCF6;--line:#D9CDBA}
*{box-sizing:border-box}html,body{margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font-family:'Nunito',system-ui,sans-serif;font-size:17px;line-height:1.5}
.sheet{background:var(--paper);max-width:820px;margin:22px auto;padding:0 0 26px;box-shadow:0 6px 26px rgba(58,50,44,.14);border-radius:14px;overflow:hidden}
.band{color:#fff;padding:18px 30px 16px}
.band.lesson{background:var(--teal)}.band.review{background:var(--sage)}.band.quiz{background:var(--coral)}.band.test{background:#9C6B4A}.band.tband{background:#3A322C}
.band .kicker{font-size:12px;letter-spacing:.16em;text-transform:uppercase;opacity:.92;font-weight:800;margin:0 0 4px}
.band h1{font-family:'DM Serif Display',Georgia,serif;font-weight:400;font-size:29px;margin:0 0 8px;line-height:1.05}
.band .meta{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:12.5px;font-weight:700}
.band .chip{background:rgba(255,255,255,.20);padding:3px 10px;border-radius:20px}
.namebar{display:flex;gap:26px;padding:11px 30px;background:var(--mustard);color:#4a3b16;font-weight:800;font-size:14px}
.namebar .fill{flex:1;border-bottom:2px dotted #4a3b16;min-width:80px}
.body{padding:22px 30px 4px}
.intro{background:#fff;border-left:5px solid var(--coral);padding:11px 16px;border-radius:6px;margin:0 0 18px;font-size:15.5px}
.intro b{color:var(--coral)}
.q{margin:0 0 16px;padding:0 0 14px;border-bottom:1px dashed var(--line)}.q:last-child{border-bottom:none}
.qnum{display:inline-flex;align-items:center;justify-content:center;width:29px;height:29px;background:var(--coral);color:#fff;border-radius:50%;font-weight:800;font-size:15px;margin-right:9px;vertical-align:middle}
.testsheet .qnum{background:#9C6B4A}
.qtext{font-weight:700}
.pts{float:right;color:#9c8f7c;font-size:12px;font-weight:800}
.hint{color:var(--teal);font-size:13px;font-weight:700;margin:4px 0 0 38px}
.section-h{font-family:'DM Serif Display',serif;font-size:19px;color:var(--teal);margin:6px 0 12px;border-bottom:3px solid var(--sage);padding-bottom:5px}
.choices{margin:10px 0 0 38px;display:flex;flex-wrap:wrap;gap:12px}
.choice{border:2px solid var(--sage);border-radius:10px;padding:7px 15px;font-weight:800;background:#fff;min-width:50px;text-align:center}
.pchoice{border:2.5px solid var(--sage);border-radius:14px;padding:10px 14px 8px;background:#fff;text-align:center;min-width:96px}
.pchoice .plabel{font-weight:800;font-size:13.5px;margin-top:4px}
.pchoice img{border-radius:8px}
.writeline{height:32px;border-bottom:2px solid var(--line);margin:12px 0 0 38px}
.drawbox{border:2.5px dashed var(--sage);border-radius:12px;background:#fff;margin:12px 0 0 38px}
.artwrap{margin:10px 0 0 38px;background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px;display:inline-block}
.countbox{display:inline-block;width:64px;height:48px;border:2.5px solid var(--teal);border-radius:10px;background:#fff;vertical-align:middle;margin-left:14px}
.matchwrap{display:flex;gap:90px;margin:12px 0 0 38px}
.matchcol{display:flex;flex-direction:column;gap:16px}
.mitem{display:flex;align-items:center;gap:10px;background:#fff;border:2px solid var(--line);border-radius:12px;padding:6px 12px;font-weight:800;font-size:14.5px}
.mitem img{border-radius:8px}
.mdot{width:12px;height:12px;border-radius:50%;background:var(--coral);flex:none}
.foot{margin:18px 30px 0;padding-top:10px;border-top:1px solid var(--line);color:#9c8f7c;font-size:12px;font-weight:700}
.key{background:#FFF6E8;border:2px solid var(--mustard);border-radius:10px;padding:14px 20px;margin:0 0 14px}
.key h2{font-family:'DM Serif Display',serif;font-size:20px;margin:0 0 8px;color:var(--brown)}
.key ol{margin:0;padding-left:22px}.key li{margin:0 0 7px}
.tnotes{background:#fff;border-left:5px solid var(--teal);padding:11px 16px;border-radius:6px;font-size:14.5px}
@media print{body{background:#fff}.sheet{box-shadow:none;margin:0 auto;border-radius:0}.keypage{page-break-before:always}}
""".strip()

HEAD = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<title>{title}</title>"
        "<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">"
        "<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>"
        "<link href=\"https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Nunito:wght@400;700;800&family=Caveat:wght@700&display=swap\" rel=\"stylesheet\">"
        "<style>{css}</style></head><body>")

TYPE_META = {
    "lesson": ("lesson", "Lesson Worksheet"),
    "review": ("review", "Review Worksheet"),
    "quiz": ("quiz", "Quiz"),
    "test": ("test", "Unit Test"),
}


def esc(s):
    return _html.escape(str(s), quote=False)


def img_tag(name, w=210):
    """Embed assets/img/<name>.png as base64, downscaled + palette-quantized via a
    cached copy in assets/img/_small/. Missing image -> labeled placeholder."""
    base = name if name.endswith(".png") else name + ".png"
    path = os.path.join(IMG_DIR, base)
    if os.path.exists(path):
        emb = path
        try:
            from PIL import Image
            target = min(max(int(w) * 2, 160), 640)
            small_dir = os.path.join(IMG_DIR, "_small")
            os.makedirs(small_dir, exist_ok=True)
            small = os.path.join(small_dir, f"{os.path.splitext(base)[0]}_{target}.png")
            if not os.path.exists(small):
                im = Image.open(path).convert("RGB")
                im.thumbnail((target, target), Image.LANCZOS)
                im = im.convert("P", palette=Image.ADAPTIVE, colors=128)
                im.save(small, optimize=True)
            emb = small
        except Exception:
            pass
        import base64
        b64 = base64.b64encode(open(emb, "rb").read()).decode("ascii")
        return (f'<img src="data:image/png;base64,{b64}" width="{w}" '
                f'style="border-radius:10px;display:block;margin:0 auto" alt="{esc(name)}"/>')
    return (f'<div style="width:{w}px;height:{int(w*.72)}px;border:2px dashed var(--sage);'
            f'border-radius:10px;display:flex;align-items:center;justify-content:center;'
            f'color:#9c8f7c;font-size:12px;font-weight:700;text-align:center;padding:8px">'
            f'[image: {esc(name)}]<br/>run generate_images.py</div>')


def render_item(n, it, test=False):
    pts = it.get("pts", 1)
    out = [f'<div class="q"><span class="qnum">{n}</span><span class="qtext">{it["q"]}</span>'
           f'<span class="pts">{pts} pt{"s" if pts != 1 else ""}</span>']
    if it.get("art"):
        out.append(f'<div class="artwrap">{it["art"]}</div>')
    if it.get("img"):
        out.append(f'<div class="artwrap">{img_tag(it["img"], it.get("imgw", 210))}</div>')
    t = it["type"]
    if t == "tchoice":
        out.append('<div class="choices">' + "".join(f'<span class="choice">{o}</span>' for o in it["opts"]) + "</div>")
    elif t == "pchoice":
        out.append('<div class="choices">' + "".join(
            f'<div class="pchoice">{svg}<div class="plabel">{lab}</div></div>' for svg, lab in it["opts"]) + "</div>")
    elif t == "yesno":
        out.append('<div class="choices"><span class="choice">Yes</span><span class="choice">No</span></div>')
    elif t == "write":
        w = it.get("w", "90%")
        out += [f'<div class="writeline" style="width:{w}"></div>' for _ in range(it.get("lines", 1))]
    elif t == "drawbox":
        out.append(f'<div class="drawbox" style="height:{it.get("h",110)}px;width:88%"></div>')
    elif t == "countbox":
        out.append('<div style="margin:10px 0 0 38px"><span class="countbox"></span></div>')
    elif t == "match":
        left = "".join(f'<div class="mitem">{(svg or "")}<span>{lab}</span><span class="mdot"></span></div>'
                       for svg, lab in it["left"])
        right = "".join(f'<div class="mitem"><span class="mdot"></span>{(svg or "")}<span>{lab}</span></div>'
                        for svg, lab in it["right"])
        out.append(f'<div class="matchwrap"><div class="matchcol">{left}</div><div class="matchcol">{right}</div></div>')
    elif t == "html":
        out.append(it["html"])
    elif t == "art":
        pass
    else:
        raise ValueError(f"unknown item type {t}")
    if it.get("hint"):
        out.append(f'<div class="hint">{it["hint"]}</div>')
    out.append("</div>")
    return "".join(out)


def chips(mod, ws, wtype, extra=None):
    dom_short = ws["domain"].split("—")[-1].strip()
    c = [mod.GRADE_LABEL, mod.SUBJECT, dom_short]
    c += extra if extra else [ws["code"]]
    c.append(TYPE_META[wtype][1].split()[0] if wtype != "test" else "Unit Test")
    return "".join(f'<span class="chip">{esc(x)}</span>' for x in c)


def build_sheet(mod, ws, wtype, items, codes=None):
    cls, kicker = TYPE_META[wtype]
    total = sum(i.get("pts", 1) for i in items)
    title = ws["title"]
    out = [HEAD.format(title=f"{mod.GRADE_LABEL} {mod.SUBJECT} · {ws['code']} · {kicker}", css=CSS)]
    out.append(f'<div class="sheet{" testsheet" if wtype=="test" else ""}">')
    out.append(f'<div class="band {cls}"><p class="kicker">{kicker} &middot; {mod.GRADE_LABEL} {mod.SUBJECT}</p>'
               f'<h1>{title}</h1><div class="meta">{chips(mod, ws, wtype, codes)}</div></div>')
    out.append('<div class="namebar"><span>Name <span class="fill"></span></span>'
               '<span>Date <span class="fill"></span></span></div>')
    out.append('<div class="body">')
    if wtype == "lesson" and ws.get("intro"):
        out.append(f'<div class="intro"><b>Let&rsquo;s learn.</b> {ws["intro"]}</div>')
    if wtype == "review" and ws.get("intro_review"):
        out.append(f'<div class="intro"><b>Remember.</b> {ws["intro_review"]}</div>')
    for n, it in enumerate(items, 1):
        out.append(render_item(n, it, wtype == "test"))
    out.append("</div>")
    std = (f'Standards: {" &middot; ".join(codes)}' if codes else f'Standard: {ws["code"]}')
    out.append(f'<div class="foot">{std} &nbsp;&middot;&nbsp; {total} pts &nbsp;&middot;&nbsp; '
               f'Accommodation: On-level (default)</div></div>')
    key = "".join(f'<li>{i.get("ans","(open response — see notes)")}</li>' for i in items)
    out.append(f'<div class="sheet keypage"><div class="band tband">'
               f'<p class="kicker">Teacher Page &middot; not for students</p>'
               f'<h1>Answer Key &mdash; {title}</h1><div class="meta">'
               f'<span class="chip">{esc(codes and " · ".join(codes) or ws["code"])}</span>'
               f'<span class="chip">{kicker}</span><span class="chip">{total} pts total</span></div></div>'
               f'<div class="body"><div class="key"><h2>Answer Key</h2><ol>{key}</ol></div>')
    if ws.get("notes"):
        out.append(f'<div class="tnotes"><b>Teacher notes.</b> {ws["notes"]}</div>')
    out.append("</div></div></body></html>")
    return "".join(out)


def _jsonable(v):
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def sheet_json(mod, ws, wtype, items, codes=None, slug=None):
    """Structured source for one sheet: what build_sheet renders, minus layout."""
    total = sum(i.get("pts", 1) for i in items)
    intro = ws.get("intro") if wtype == "lesson" else (ws.get("intro_review") if wtype == "review" else None)
    return {
        "code": ws["code"], "codes": list(codes or [ws["code"]]), "slug": slug,
        "title": ws["title"], "domain": ws.get("domain"),
        "grade": mod.GRADE, "grade_label": mod.GRADE_LABEL, "subject": mod.SUBJECT,
        "type": wtype, "pts": total, "intro": intro, "notes": ws.get("notes"),
        "items": [{
            "n": n, "q": it.get("q"), "type": it.get("type"), "pts": it.get("pts", 1),
            "opts": _jsonable(it.get("opts")), "left": _jsonable(it.get("left")),
            "right": _jsonable(it.get("right")), "ans": it.get("ans"), "hint": it.get("hint"),
            "art_svg": it.get("art"), "img": it.get("img"), "html": it.get("html"),
        } for n, it in enumerate(items, 1)],
    }


def run(modnames, img_art=False, emit_json=False):
    sys.path.insert(0, TOOLS)
    if img_art:
        import img_overrides
        img_overrides.apply()
        print("img-art mode: scene helpers -> AI illustrations")
    written = 0
    for name in modnames:
        mod = importlib.import_module(name)
        outdir = os.path.join(WORKSHEETS, mod.OUT_DIR)
        os.makedirs(outdir, exist_ok=True)
        for ws in mod.W:
            for wtype in ("lesson", "review", "quiz"):
                items = ws[f"items_{wtype}"]
                if emit_json:
                    path = os.path.join(outdir, f'{ws["code"]}__{wtype}.json')
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(sheet_json(mod, ws, wtype, items), f, indent=1, ensure_ascii=False)
                    written += 1
                    continue
                html = build_sheet(mod, ws, wtype, items)
                path = os.path.join(outdir, f'{ws["code"]}__{wtype}.html')
                with open(path, "w", encoding="utf-8") as f:
                    f.write(html)
                written += 1
        for t in getattr(mod, "TESTS", []):
            tdir = os.path.join(outdir, "_unit-tests")
            os.makedirs(tdir, exist_ok=True)
            ws = {"code": t["codes"][0], "domain": t["domain"], "title": t["title"], "notes": t.get("notes")}
            if emit_json:
                path = os.path.join(tdir, f'{t["slug"]}__test.json')
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(sheet_json(mod, ws, "test", t["items"], codes=t["codes"], slug=t["slug"]), f, indent=1, ensure_ascii=False)
                written += 1
                continue
            html = build_sheet(mod, ws, "test", t["items"], codes=t["codes"])
            path = os.path.join(tdir, f'{t["slug"]}__test.html')
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            written += 1
        print(f"{name}: ok")
    print(f"wrote {written} files")


if __name__ == "__main__":
    args = sys.argv[1:]
    img_art = "--img-art" in args
    emit_json = "--emit-json" in args
    mods = [a for a in args if not a.startswith("--")]
    if not mods:
        print(__doc__)
        sys.exit(1)
    run(mods, img_art=img_art, emit_json=emit_json)
