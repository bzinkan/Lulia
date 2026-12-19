"""A teacher guide on paper, and its pictures for the board (Phase 119).

Both are drawn from the stored guide with no model, so a guide looks the same every time. The guide prints on letter
paper in the workbook look; the board pictures are 16:9. Every part of a picture is placed and counted here: Sunburst
supplies a scene, a bare square and the same square with one thing in it.
"""
from __future__ import annotations

import os
import re
import tempfile
from datetime import date
from html import escape
from typing import Optional

from src.lms_agents.tools import sheet_looks, subject_themes, week_figures, week_story
from src.lms_agents.tools.fraction_worksheet import fraction_text as _t
from src.lms_agents.tools.math_notation import plain_math
from src.lms_agents.tools.teacher_guide import MAX_STRIP, slide_artwork_ok
from src.lms_agents.tools.visual_renderer import for_answer_key, get_visual_css, render_visual

TEAL, DARK, CORAL, INK = "#2F7F8C", "#12414B", "#D86C52", "#111"
W, H = 1280, 720
DAYS = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday"}

BASE = f"""
@import url('https://fonts.googleapis.com/css2?family=Lexend:wght@300;400;600;800&display=swap');
:root{{--t-text:{INK};--t-text-secondary:#4b5a5d;--t-primary:{TEAL};--t-primary-dark:{DARK};--t-primary-light:#6FB1BB;
--t-primary-lighter:#A9D1D6;--t-primary-lightest:#DCEDEF;--t-border:#7c8c8f;--t-bg:#fff;--t-bg-tint:#F1F8F9;--t-secondary-tint:#FCEDE8}}
*{{box-sizing:border-box;margin:0;padding:0;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
body{{font:300 10.2pt/1.45 'Lexend',sans-serif;color:{INK};background:#fff}}
b,strong{{font-weight:600}}
.math-fraction{{display:inline-flex;flex-direction:column;text-align:center;vertical-align:middle;line-height:1.02;font-size:.86em;font-weight:600;margin:0 .1em}}
.math-fraction>span:first-child{{border-bottom:1.3px solid currentColor;padding:0 .18em .04em}} .math-fraction>span:last-child{{padding:.06em .18em 0}}
.tiles{{display:grid;border:4px solid {DARK};border-radius:5px;background:{DARK};gap:3px;overflow:hidden}}
.cell{{aspect-ratio:1;position:relative;background:#E6F1F2}} .cell em{{position:absolute;inset:0;background-size:cover}}
.cell .dot{{border-radius:50%;inset:17%;background:{TEAL}}}
.cell.removed .thing{{opacity:.38}}
.cell.removed i{{position:absolute;inset:0;background:linear-gradient(to top right,transparent 46%,{CORAL} 46%,{CORAL} 54%,transparent 54%),linear-gradient(to bottom right,transparent 46%,{CORAL} 46%,{CORAL} 54%,transparent 54%)}}
.cell.added::after{{content:"";position:absolute;inset:0;border:3.5px solid #FFD86B}}
.marks{{display:grid;padding:3px 4px 0;gap:3px}} .marks span{{text-align:center;font-size:8.2pt}} .marks .math-fraction{{font-weight:400}}
.bar{{display:grid;gap:8px}} .strip{{display:flex;border:1.6px solid {DARK};height:.3in}} .strip div{{flex:1;border-right:1.2px solid {DARK}}} .strip div:last-child{{border-right:0}}
.slabel{{font-size:9.2pt;color:#4b5a5d;margin:2px 0 6px}}
.beside{{display:grid;grid-template-columns:2.6em 1fr;align-items:center;margin-bottom:5px}} .beside .slabel{{margin:0;font-size:10.5pt;text-align:center}}
.question-visual{{margin:0;padding:0;align-items:center}} .question-visual svg{{max-width:100%}}
"""


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------
def _tile_css(art: dict) -> str:
    """The bare square and the filled one, each put in the page once."""
    out = ""
    for name in ("base", "filled"):
        if slide_artwork_ok(art.get(name)):
            out += f".cell .{name}{{background-image:url(data:image/jpeg;base64,{art[name]})}}"
    return out


def _tiles(picture: dict, art: dict, denominators: set[int], large: bool) -> str:
    painted = slide_artwork_ok(art.get("base")) and slide_artwork_ok(art.get("filled"))
    thing = '<em class="thing filled"></em>' if painted else '<em class="thing dot"></em>'
    floor = '<em class="base"></em>' if painted else ""
    rows, columns = picture["rows"], picture["columns"]
    total = rows * columns
    marks = [("filled", picture["filled"]), ("removed", picture["removed"]), ("added", picture["added"])]
    kinds = [kind for kind, n in marks for _ in range(n)]
    cells = []
    for i in range(total):
        kind = kinds[i] if i < len(kinds) else "empty"
        inside = floor if kind == "empty" else floor + thing + ("<i></i>" if kind == "removed" else "")
        cells.append(f'<div class="cell {kind}">{inside}</div>')
    grid = f"grid-template-columns:repeat({columns},1fr)"
    labels = ""
    if rows == 1 and total in denominators:
        labels = f'<div class="marks" style="{grid}">' + "".join(f"<span>{_t(f'1/{total}')}</span>" for _ in range(columns)) + "</div>"
    # A few parts are not blown up to fill the page: a part is at most a sixth of its width.
    width = f"width:{min(100, round(columns * 100 / (6 if not large else max(6, rows * 2.6))))}%"
    return f'<div class="tilebox" style="{width}"><div class="tiles" style="{grid}">{"".join(cells)}</div>{labels}</div>'


def _strips(picture: dict, wrong: str = "") -> str:
    """``wrong`` is what the mistake says the answer is ("7/12"): that bar is coral."""
    bars = picture["bars"]
    wholes = max(max(1, -(-b["filled"] // b["parts"])) for b in bars)
    out = []
    for bar in bars:
        colour = CORAL if wrong and wrong in (bar["label"].strip(), bar["label"].split(",")[0].split(" ")[0], f"{bar['filled']}/{bar['parts']}") else TEAL
        used = max(1, -(-bar["filled"] // bar["parts"]))
        strips = []
        for whole in range(wholes):
            on = max(0, min(bar["parts"], bar["filled"] - whole * bar["parts"]))
            cells = "".join(f'<div class="on" style="background:{colour}"></div>' if n < on else "<div></div>" for n in range(bar["parts"]))
            strips.append(f'<div class="strip">{cells}</div>' if whole < used else "<div></div>")
        label = f'<div class="slabel">{_t(bar["label"])}</div>' if bar["label"] else ""
        drawn = f'<div class="bar" style="grid-template-columns:repeat({wholes},1fr)">{"".join(strips)}</div>'
        # A short label ("5/8") stands beside its bar, a longer one under it.
        out.append(f'<div class="beside">{label}{drawn}</div>' if 0 < len(bar["label"]) <= 8 else drawn + label)
    return f'<div class="strips">{"".join(out)}</div>'


def picture_html(picture: Optional[dict], art: dict, denominators: set[int] = frozenset(), *, large: bool = False,
                 step: int = 0, wrong: str = "", painted: bool = True, beside: bool = False) -> str:
    if not picture:
        return ""
    if picture["type"] == "tiles":
        return _tiles(picture, art if painted else {}, denominators, large)
    if picture["type"] == "strips":
        return _strips(picture, wrong)
    if picture["type"] == "illustration":
        code = art.get(f"step{step}")
        if not (painted and slide_artwork_ok(code)):
            return ""
        # A painted picture is never passed off as a photograph (Phase 174): a real photo says whose it is (Phase 177),
        # a reading or social studies picture carries Lulia's own label, anything else says Illustration.
        credit = (art.get("credits") or {}).get(f"step{step}") if isinstance(art.get("credits"), dict) else None
        caption = credit if isinstance(credit, str) and credit else (art.get("caption") or "Illustration")
        return (f'<figure class="painted-fig"><img class="painted" alt="{_t(picture.get("show") or "")}" '
                f'src="data:image/jpeg;base64,{code}"><figcaption>{escape(caption)}</figcaption></figure>')
    if large and picture["type"] in ("data_table", "function_table"):     # drawn at a sheet's size, so made readable from the back
        rows = len(picture.get("rows") or [])
        zoom = 2.4 if rows <= 4 else 1.8 if rows <= 6 else 1.35
        # Wordy observation tables otherwise wrap into the heading and board prompt.
        if rows >= 3 and any(len(str(row)) > 56 for row in picture["rows"]):
            zoom = min(zoom, 1.85 if rows <= 4 else 1.6)
        zoom = min(zoom, 1.5) if beside else zoom          # it shares the slide with another picture
        return f'<div class="board-table" style="zoom:{zoom}">{render_visual(picture)}</div>'
    return render_visual(picture if large else for_answer_key(picture))      # the teacher's copy names what the board only shows


def _result(statement: str) -> str:
    """What a wrong number sentence says the answer is."""
    return statement.rsplit("=", 1)[-1].strip(" .”\"") if "=" in statement else ""


def denominators_of(guide: dict) -> set[int]:
    """The parts a guide's fractions are cut into, so a row of that many squares can carry its labels."""
    text = " ".join([*(s.get("write") or "" for s in guide.get("steps") or []), *(s.get("say") or "" for s in guide.get("steps") or [])])
    return {int(n) for n in re.findall(r"\d{1,3}\s?[/⁄]\s?(\d{1,3})", text)}


# ---------------------------------------------------------------------------
# The board pictures
# ---------------------------------------------------------------------------
def _size(text: str, sizes: tuple[tuple[int, int], ...]) -> int:
    return next(px for most, px in sizes if len(text) <= most)


def _slide(heading: str, middle: str, line: str = "") -> str:
    size = _size(heading, ((26, 62), (44, 52), (9999, 42)))
    shown = f'<p class="line" style="font-size:{_size(line, ((24, 64), (40, 52), (64, 40), (9999, 32)))}px">{_t(line)}</p>' if line else ""
    return (f'<div class="slide"><h1 style="font-size:{size}px">{_t(heading)}</h1>'
            f'{_middle(middle)}{shown}</div>')


def _middle(html: str) -> str:
    """The picture of a slide. A drawing takes all the room there is; rows of squares and bars take what they need."""
    if not html:
        return ""
    many = " many" if html.count('class="bar"') > 2 else ""
    return f'<div class="mid{" drawn" if "<svg" in html else many}">{html}</div>'


def _board_description(picture: dict | None) -> str:
    """Equivalent public marks for a step. Speaker cues and expected answers stay private."""
    from src.lms_agents.tools.visual_images import drawing_description
    if not picture:
        return ""
    if picture["type"] == "tiles":
        return (f"Grid of {picture['rows']} by {picture['columns']}. "
                f"{picture['filled']} filled, {picture['removed']} crossed out, {picture['added']} added.")
    if picture["type"] == "strips":
        return " ".join(f"Strip with {b['parts']} equal parts per whole and {b['filled']} shaded. {b['label']}".strip()
                        for b in picture["bars"])
    return drawing_description(picture)


def measured_guide(content: dict, work_order: dict | None) -> dict:
    """A measured cell has edges and corners. A dot array has neither.

    Only use a public, approved rectangle record, with a unique match and
    grid instructions. Leave saved steps, counters and custom pictures alone.
    """
    from copy import deepcopy
    from src.lms_agents.tools import rectangle_plate

    order = work_order or {}
    shared = order.get("lesson_collection")
    if (order.get("package_mode") != "unit" or not isinstance(shared, dict) or shared.get("teacher_only")
            or not (dimensions := rectangle_plate.dimensions(shared))):
        return content
    unit, rows = dimensions
    original = content.get("guide") or {}
    directions = " ".join(s.get("say") or "" for s in original.get("steps") or [])
    if not re.search(r"\b(?:grid (?:square|point)|cell edge|each cell|square (?:unit|meter|foot|yard))", directions, re.I):
        return content
    guide = deepcopy(original)

    def draw(picture, text, *, allow_missing=False):
        if re.search(r"\b(?:counters?|coins?|beads?|buttons?)\b", text, re.I):
            return picture
        named = [row for row in rows if re.search(rf"(?<!\w){re.escape(row[0])}(?!\w)", text, re.I)]
        if picture is None and allow_missing and re.search(r"\b(?:grid square|square on the grid)\b", text, re.I):
            matches = named
        elif (isinstance(picture, dict) and picture.get("type") == "array"
              and set(picture) == {"type", "cols", "rows"}
              and type(picture["cols"]) is int and type(picture["rows"]) is int):
            matches = [row for row in (named or rows) if row[1:] == (picture["cols"], picture["rows"])]
        else:
            return picture
        if len(matches) != 1:
            return picture
        name, columns, height = matches[0]
        grid = dict(type="rectangle_grid", name=name, columns=columns, rows=height, unit=unit)
        if re.search(r"\b(?:points?|intervals?|brackets?|marks?|gaps?)\b", text, re.I):
            grid.update(edge_dots=True)
        return grid

    for step in guide.get("steps") or []:
        text = " ".join(step.get(k) or "" for k in ("name", "say", "write", "ask"))
        if picture := draw(step.get("picture"), text, allow_missing=True):
            step["picture"] = picture
    mistake = guide.get("mistake") or {}
    if mistake.get("pictures"):
        text = " ".join(mistake.get(k) or "" for k in ("wrong", "say", "ask"))
        mistake["pictures"] = [draw(p, text) for p in mistake["pictures"]]
    for item in (guide.get("practice") or {}).get("items") or []:
        if item.get("picture"):
            item["picture"] = draw(item["picture"], item.get("problem") or "")
    return {**content, "guide": guide} if guide != original else content


def board_slides(content: dict) -> list[dict]:
    """The board pictures, their public text and their separate private speaker notes, in order."""
    guide, art = content.get("guide") or {}, content.get("artwork") or {}
    denominators = denominators_of(guide)
    slides: list[dict] = []
    if guide.get("hook") or slide_artwork_ok(art.get("scene")):
        hook, size = guide.get("hook") or (guide.get("lesson") or {}).get("title") or "", 50 if len(guide.get("hook") or "") <= 60 else 40
        if slide_artwork_ok(art.get("scene")):
            caption = f'<small>{_t(art["caption"])}</small>' if art.get("caption") else ""
            html = (f'<div class="slide"><img class="full" alt="" src="data:image/jpeg;base64,{art["scene"]}">'
                    f'<div class="cap"><h1 style="font-size:{size}px">{_t(hook)}</h1>{caption}</div></div>')
        else:
            html = f'<div class="slide plain"><h1 style="font-size:{size + 18}px">{_t(hook)}</h1></div>'
        slides.append({"html": html, "description": plain_math(hook),
                       "notes": "Let the class think about the question before you begin.", "step": 0})
    # The day's question in the week's story, which the class's sheets carry as their title (Phase 176).
    story = week_story.of_content(content)
    if story and not week_story.same_question(guide.get("hook"), story["question"]):      # an opening that asks it already shows it
        line = week_story.step_line(story)
        kick = f'<p class="qkick">{escape(line)}</p>' if line else ""
        slides.append({"html": f'<div class="slide plain"><div>{kick}<h1 style="font-size:66px">{_t(story["question"])}</h1></div></div>',
                       "notes": "Today's question. It is the title of the class's sheets; come back to it at the end, "
                                "when students answer it in their own words.",
                       "description": plain_math(f"{line or ''} {story['question']}".strip()), "step": "question"})
    # The week's figures the day's sheets print, in colour, by their letters (Phase 175).
    if plates := week_figures.content_plates(content, size="screen", colour=True):
        shown = ", ".join(f"Figure {f['letter']}: {f['caption']}" for f in week_figures.of_content(content))
        slides.append({"html": f'<div class="slide"><h1 style="font-size:52px">Today’s figures</h1><div class="mid figs">{plates}</div></div>',
                       "notes": f"The class has these on their sheets. {shown}. Point to a figure by its letter as you teach.",
                       "description": f"Today’s figures. {shown}", "step": "figures"})
    for i, step in enumerate(guide.get("steps") or [], start=1):
        middle = picture_html(step.get("picture"), art, denominators, large=True, step=i)
        if not middle and not step.get("write"):
            continue
        # Notes are plain text (the board view, PowerPoint and Google Slides): math in its plain spelling.
        notes = "\n".join(f"{label}: {plain_math(step[key])}" for label, key in (("Say", "say"), ("Write", "write"), ("Ask", "ask"), ("Listen for", "listen"))
                          if step.get(key))
        description = [step["name"], _board_description(step.get("picture")) if middle else "", step.get("write")]
        slides.append({"html": _slide(step["name"], middle, step.get("write") or ""), "notes": notes, "step": i,
                       "description": plain_math("\n".join(filter(None, description)))})
    mistake = guide.get("mistake")
    if mistake:
        shown = mistake.get("pictures") or []
        middle = "".join(picture_html(p, art, denominators, large=True, wrong=_result(mistake["wrong"]), beside=len(shown) > 1) for p in shown)
        notes = "\n".join(f"{label}: {plain_math(mistake[key])}" for label, key in (("Why they say it", "why"), ("Say", "say"), ("Ask", "ask"), ("Listen for", "listen"))
                          if mistake.get(key))
        line = mistake["wrong"]
        size = _size(line, ((24, 64), (40, 52), (64, 40), (9999, 32)))
        html = (f'<div class="slide"><h1 style="font-size:60px">Is this right?</h1><p class="line first" style="font-size:{size}px">{_t(line)}</p>'
                f'{_middle(middle)}</div>')
        description = ["Is this right?", line, *map(_board_description, shown)]
        slides.append({"html": html, "notes": notes, "step": -1,
                       "description": plain_math("\n".join(filter(None, description)))})
    return slides


_BOARD_CSS = f"""
html,body{{width:{W}px}} body{{font-size:20px}}
.slide{{width:{W}px;height:{H}px;position:relative;overflow:hidden;background:#fff;padding:46px 80px;display:flex;flex-direction:column;justify-content:center;gap:30px}}
.slide.plain{{background:#F1F8F9;align-items:center;text-align:center}}
.slide:has(.board-table){{gap:22px;padding:36px 60px}}
.slide .board-table .question-visual{{margin:0;padding:0}}
.slide .board-table .visual-table :is(th,td){{padding:5px 9px;line-height:1.25}}
.qkick{{font-weight:700;font-size:24px;letter-spacing:.12em;text-transform:uppercase;color:#2F7F8C;margin:0 0 16px}}
.slide h1{{font-weight:800;line-height:1.1;letter-spacing:-.02em}} .full{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.cap{{position:absolute;right:56px;bottom:56px;max-width:640px;background:rgba(255,255,255,.95);border-radius:18px;padding:30px 34px}}
.line{{font-weight:600;line-height:1.2}} .mid{{min-height:0;flex:0 1 auto;display:flex;flex-direction:column;align-items:stretch;justify-content:center;gap:14px}}
.tiles{{border-width:11px;gap:6px;border-radius:12px}} .marks{{padding:9px 11px 0;gap:6px}} .marks span{{font-size:25px}}
.cell.added::after{{border-width:9px}}
.strip{{height:82px;border-width:4px}} .strip div{{border-right-width:3px}} .bar{{gap:26px}} .slabel{{font-size:32px;color:{INK};margin:6px 0 14px}} .beside{{margin-bottom:14px;grid-template-columns:110px 1fr}} .beside .slabel{{font-size:40px}}
.many .strip{{height:54px}} .many .slabel{{font-size:27px;margin:3px 0 8px}} .many .beside{{margin-bottom:9px}} .many .beside .slabel{{font-size:32px;margin:0}} .many .strips+.strips{{margin-top:4px}}
.painted{{display:block;max-width:100%;max-height:430px;margin:0 auto;border-radius:14px;object-fit:contain}}
.painted-fig{{margin:0}} .painted-fig figcaption{{font-size:20px;color:#7A736C;text-align:center;margin-top:6px}}
.question-visual{{font-size:25px}} .question-visual table{{margin:0 auto}} .visual-label{{font-size:24px;font-style:normal}}
.mid.drawn{{flex:1 1 0;flex-direction:row;gap:40px;align-items:stretch}} .mid.drawn>*{{flex:1 1 0;min-width:0}} .mid.drawn .question-visual{{min-width:0;min-height:0;height:100%;display:flex;justify-content:center;align-items:center}}
.mid.drawn .question-visual svg,.mid.drawn .mermaid-visual{{width:100%;height:100%;max-width:100%;min-height:0;flex:1 1 0}} .mid.drawn .mermaid-visual svg{{max-width:100%!important}}
.library-diagram .diagram-colour{{display:inline}} .library-diagram .diagram-ink{{display:none}}
.mid.figs{{flex:1 1 0;min-height:0;display:block}} .mid.figs .fig-plates{{height:100%}} .fig-plates.screen .fig-img img{{max-height:100%}}
"""


def _board_page(body: str, art: dict, extra: str = "") -> str:
    """A board page, in the subject theme the caller wears (`subject_themes.wearing`, Phase 178)."""
    return subject_themes.worn(
        f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{BASE}{get_visual_css()}{_BOARD_CSS}{_tile_css(art)}{extra}</style></head>'
        f"<body>{body}</body></html>")


def board_document(content: dict) -> str:
    """Every board picture in one page, one above another, {W} by {H} each."""
    return _board_page("".join(s["html"] for s in board_slides(content)), content.get("artwork") or {})


def board_print_document(content: dict) -> tuple[str, int]:
    """One projection page per numbered picture in the printed guide, without its spoken cues."""
    slides = board_slides(content)
    if not slides:
        return "", 0
    layout = (f"@page{{size:{W}px {H}px;margin:0}}"
              ".slide{break-inside:avoid}.slide+.slide{break-before:page}")
    return _board_page("".join(s["html"] for s in slides), content.get("artwork") or {}, layout), len(slides)


def board_pptx(content: dict, title: str) -> tuple[bytes, int]:
    """The board pictures as a PowerPoint, with what to say and ask as speaker notes. SYNC."""
    from src.lms_agents.tools.deck_assembler import images_to_pptx
    from src.lms_agents.tools.slide_image_renderer import SLIDE_H, SLIDE_W, slides_html_to_pngs

    slides = board_slides(content)
    if not slides:
        raise ValueError("This guide has no board pictures.")
    scale = f"html{{zoom:{SLIDE_W / W}}}html,body{{height:{H}px;overflow:hidden}}"
    assert SLIDE_H * W == SLIDE_W * H
    with tempfile.TemporaryDirectory(prefix="guide_") as folder:
        pngs = slides_html_to_pngs([_board_page(s["html"], content.get("artwork") or {}, scale) for s in slides], folder, prefix="s")
        path = os.path.join(folder, "board.pptx")
        images_to_pptx(pngs, path, title=title, notes=[s["notes"] for s in slides],
                       descriptions=[s["description"] for s in slides])
        with open(path, "rb") as f:
            return f.read(), len(pngs)


# ---------------------------------------------------------------------------
# The guide
# ---------------------------------------------------------------------------
_GUIDE_CSS = f"""
@page{{size:letter;margin:.45in .5in}}
@media screen{{body{{max-width:8.5in;margin:0 auto;padding:.3in .45in}}}}
.head{{display:flex;gap:14px;align-items:flex-start;border-bottom:3px solid {INK};padding-bottom:9px}}
.tab{{background:{TEAL};color:#fff;text-align:center;border-radius:0 0 9px 9px;width:.9in;padding:13px 4px 9px;margin-top:-.02in;flex:none}} .tab b{{display:block;font:800 25pt/1 'Lexend'}} .tab span{{font:600 8.2pt/1.15 'Lexend';display:block;margin-top:2px}}
.head h1{{font:800 18pt/1.12 'Lexend';letter-spacing:-.015em;margin:2px 0}} .kick{{color:{TEAL};font-weight:400;font-size:10.6pt}}
.head .scene-photo{{margin:0 0 0 auto;max-width:36%}}.scene-photo figcaption{{font-size:7pt;color:#444}}.head .scene{{width:2.05in;height:1.1in;object-fit:cover;border-radius:8px;margin-left:auto;flex:none}}
.facts{{display:grid;grid-template-columns:1.15fr 1fr 1.1fr;gap:16px;padding:8px 0 9px;border-bottom:1.2px solid #A9D1D6;font-size:9.2pt}} .facts h4{{font:600 8.4pt 'Lexend';color:{TEAL};margin-bottom:2px}}
.warn{{border:1.6px solid {CORAL};border-radius:6px;padding:7px 11px;margin-top:9px;font-size:9.4pt;break-inside:avoid}}
.step{{display:grid;grid-template-columns:.55in 1fr 3.2in;gap:12px;padding:8px 0;border-bottom:1.2px solid #A9D1D6;break-inside:avoid}} .step.nopic{{grid-template-columns:.55in 1fr}} .step.wide{{grid-template-columns:.55in 1fr 3.9in}}
.num b{{display:flex;align-items:center;justify-content:center;width:27px;height:27px;border-radius:50%;background:{TEAL};color:#fff;font:800 11pt 'Lexend'}} .num span{{font-size:8.4pt;color:#4b5a5d;display:block;margin-top:4px;white-space:nowrap}}
h3{{font:800 12pt/1.2 'Lexend';margin-bottom:3px}} .talk p{{margin:3px 0}} .tag{{display:inline-block;font:600 7.6pt 'Lexend';border-radius:3px;padding:1.5px 5px;margin-right:6px;color:#fff;vertical-align:1px}}
.say{{background:{TEAL}}} .write{{background:{INK}}} .ask{{background:{CORAL}}} .listen{{color:#34474a;font-size:9.4pt;padding-left:2px}}
.onboard{{font-size:7.8pt;color:#5d6b6e;margin-top:3px;text-align:right}}
h2{{font:800 13.5pt/1.2 'Lexend';margin:0 0 5px}} .sec{{padding:9px 0;border-bottom:1.2px solid #A9D1D6;break-inside:avoid}} .sec:last-of-type{{border-bottom:0}}
.mist{{display:grid;grid-template-columns:1fr 2.9in;gap:18px}} .mist.nopic{{grid-template-columns:1fr}} .quote{{font:600 12pt/1.35 'Lexend';background:#FCEDE8;border-left:5px solid {CORAL};padding:7px 11px;border-radius:0 6px 6px 0;margin-bottom:6px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:14px 20px}} .ans{{font:600 12pt/1.35 'Lexend';margin-bottom:5px}} .ans.long{{font-size:10pt}} .ans em{{font-style:normal;color:{TEAL}}} .note{{margin-top:4px;font-size:9.4pt}}
ul{{padding-left:15px}} li{{margin:2px 0}} .rule{{border-bottom:1px solid #C9D6D8;height:.36in}}
.foot{{font-size:7.8pt;color:#5d6b6e;padding-top:7px;break-inside:avoid}}
.painted{{display:block;max-width:100%;max-height:1.9in;border-radius:8px;margin-left:auto}} .painted-fig{{margin:0}} .painted-fig figcaption{{font-size:7pt;color:#7A736C;text-align:right;margin-top:2px}} .question-visual{{font-size:9pt}} .question-visual svg{{max-height:1.9in;width:auto}}
.end{{break-inside:avoid}}
.cutpage{{break-before:page}} .cut{{border:1.4px dashed #7c8c8f;padding:.13in .12in;margin-bottom:.14in;break-inside:avoid}} .cut .strip{{height:.62in}} .cut .strip div{{display:flex;align-items:center;justify-content:center;font-size:12pt}}
"""
# Ink saver: no painted picture and no solid fill; what is counted is drawn in outline and light grey.
_PLAIN_CSS = """
.plainart .tag{color:#111;background:none;border:1px solid #111} .plainart .quote{background:none;border-left-color:#111}
.plainart .tab{background:none;color:#111;border:2px solid #111;border-top:0} .plainart .num b{background:none;color:#111;border:1.6px solid #111}
.plainart .kick,.plainart .facts h4,.plainart .ans em,.plainart .sec b{color:#111!important}
.plainart .facts,.plainart .step,.plainart .sec{border-color:#111}
.plainart .tiles{background:#111;border-color:#111;border-width:2px;gap:1.5px} .plainart .cell{background:#fff}
.plainart .cell .dot{background:none;border:3px solid #111} .plainart .cell.added::after{border-color:#111;border-style:dashed;border-width:2px;inset:4%}
.plainart .cell.removed .dot{border:1.5px dashed #111;opacity:1}
.plainart .cell.removed i{background:linear-gradient(to top right,transparent 47%,#111 47%,#111 53%,transparent 53%),linear-gradient(to bottom right,transparent 47%,#111 47%,#111 53%,transparent 53%)}
.plainart .strip,.plainart .strip div{border-color:#111} .plainart .strip div.on{background:#CFCFCF!important}
"""


def _when(lesson: dict) -> str:
    try:
        day = date.fromisoformat(str(lesson.get("date") or ""))
        return f"{day.strftime('%A, %B')} {day.day}"
    except ValueError:
        return DAYS.get(str(lesson.get("day") or "")[:3].lower(), "")


def _tagged(kind: str, label: str, text: str, quote: bool = False) -> str:
    if not text:
        return ""
    shown = _t(text)
    if quote and not text.startswith(("“", '"')):
        shown = f"“{shown}”"
    return f'<p><span class="tag {kind}">{label}</span>{shown}</p>'


def _inches(guide: dict) -> float:
    """About how far down the paper a guide reaches, to know whether ruled lines for notes fit on its last page."""
    total = 2.5
    for step in guide.get("steps") or []:
        wide = 52 if step.get("picture") else 100
        lines = sum(-(-len(step.get(k) or "") // wide) for k in ("say", "write", "ask", "listen"))
        pic = step.get("picture") or {}
        tall = 3.2 * pic["rows"] / max(6, pic["columns"]) + 0.5 if pic.get("type") == "tiles" else 2.0 if pic else 0
        total += max(0.55 + 0.21 * lines, tall) + 0.2
    if guide.get("mistake"):
        total += 2.3
    items = (guide.get("practice") or {}).get("items") or []
    tall = [0.8 + (0.6 * len(i["picture"]["bars"]) if (i.get("picture") or {}).get("type") == "strips" else 1.8 if i.get("picture") else 0) for i in items]
    total += sum(max(tall[i:i + 2]) for i in range(0, len(tall), 2)) + (0.5 if items else 0)
    return total + 2.6


def render_guide(content: dict, work_order: dict | None = None) -> str:
    """The guide as a page to print: the lesson, its steps, and everything after them."""
    content = measured_guide(content, work_order)
    guide, art, work_order = content.get("guide") or {}, content.get("artwork") or {}, work_order or {}
    lesson = guide.get("lesson") or {}
    ink_saver = work_order.get("design_theme") == sheet_looks.INK_SAVER
    denominators = denominators_of(guide)
    board = {s["step"]: i for i, s in enumerate(board_slides(content), start=1)}
    grade = sheet_looks._grade_label(work_order.get("grade_level"))
    subject = sheet_looks._SUBJECT_NAMES.get(str(work_order.get("subject") or "").strip().lower(), str(work_order.get("subject") or "")[:18])

    def pic(picture, **kw):
        return picture_html(picture, art, denominators, painted=not ink_saver, **kw)

    steps = []
    for i, step in enumerate(guide.get("steps") or [], start=1):
        drawn = pic(step.get("picture"), step=i)
        onboard = f'<div class="onboard">Board picture {board[i]}</div>' if i in board else ""
        wide = " wide" if (step.get("picture") or {}).get("type") == "labeled_diagram" else ""      # its labels need the room
        steps.append(f"""<section class="step{wide if drawn else ' nopic'}"><div class="num"><b>{i}</b><span>{step['minutes']} min</span></div>
<div class="talk"><h3>{_t(step['name'])}</h3>{_tagged('say', 'Say', step['say'], True)}{_tagged('write', 'Write', step['write'])}{_tagged('ask', 'Ask', step['ask'], True)}
{f'<p class="listen">Listen for: {_t(step["listen"])}</p>' if step['listen'] else ''}{onboard if not drawn else ''}</div>{f'<div class="pic">{drawn}{onboard}</div>' if drawn else ''}</section>""")

    ready = []
    if board:
        ready.append(f"Board pictures 1 to {max(board.values())}." if max(board.values()) > 1 else "The board picture.")
    if guide.get("strips"):
        ready.append("The page of strips at the end, one for each group.")
    ready += guide.get("have_ready") or []
    goals = lesson.get("learning_objectives") or ([lesson["objective"]] if lesson.get("objective") else [])
    codes = guide.get("standards") or [{"code": c, "text": ""} for c in lesson.get("standards") or []]
    story = week_story.of_content(content)      # the day's question in the week's story (Phase 176)
    asked = (_t(story["question"]) + (f'<br><span class="kick">{escape(week_story.step_line(story))}</span>'
                                      if week_story.step_line(story) else "")) if story else ""
    facts = [("Today’s question", asked),
             ("Objectives" if len(goals) != 1 else "Objective", "<br>".join(_t(g) for g in goals)),
             ("Standards" if len(codes) > 1 else "Standard", "<br>".join(escape(c["code"]) + (f": {_t(c['text'])}" if c.get("text") else "") for c in codes)),
             ("Have ready", "<br>".join(_t(r) for r in ready))]
    scene = ""
    if slide_artwork_ok(art.get("scene")) and not ink_saver:
        scene = f'<img class="scene" alt="" src="data:image/jpeg;base64,{art["scene"]}">'
        if art.get("caption"):
            scene = f'<figure class="scene-photo">{scene}<figcaption>{_t(art["caption"])}</figcaption></figure>'
    parts = [f"""<div class="head"><div class="tab"><b>{escape(grade or 'T')}</b><span>{escape(subject)}</span></div>
<div><div class="kick">{escape(' · '.join(p for p in ('Teacher guide', _when(lesson)) if p))}</div><h1>{_t(lesson.get('title') or 'Lesson')}</h1>
<div class="kick">{escape(lesson.get('phase') or 'Direct instruction')} · {sum(s['minutes'] for s in guide.get('steps') or [])} minutes</div></div>
{scene}</div>
<div class="facts">{''.join(f'<div><h4>{name}</h4>{body}</div>' for name, body in facts if body)}</div>"""]
    if guide.get("check_these"):
        parts.append('<div class="warn"><b>Check before you teach.</b> Lulia was not sure of this: '
                     + " ".join(_t(c if c.endswith(".") else c + ".") for c in guide["check_these"]) + "</div>")
    if figures := week_figures.content_plates(content, colour=not ink_saver):     # Phase 175
        onboard = f'<div class="onboard">Board picture {board["figures"]}</div>' if "figures" in board else ""
        parts.append(f'<div class="sec"><h2>Today’s figures</h2><p class="note" style="margin:0 0 4px">The class has these '
                     f'on their sheets, by the same letters.</p>{figures}{onboard}</div>')
    parts += steps

    mistake = guide.get("mistake")
    if mistake:
        drawn = "".join(pic(p, wrong=_result(mistake["wrong"])) for p in mistake.get("pictures") or [])
        onboard = f'<div class="onboard">Board picture {board[-1]}</div>' if -1 in board else ""
        why = f"<p><b>Why they say it.</b> {_t(mistake['why'])}</p>" if mistake["why"] else ""
        listen = f'<p class="listen" style="margin-top:4px">Listen for: {_t(mistake["listen"])}</p>' if mistake["listen"] else ""
        parts.append(f"""<div class="sec"><h2>The mistake to expect</h2><div class="mist{'' if drawn else ' nopic'}"><div class="talk"><div class="quote">“{_t(mistake['wrong'].strip('“”"'))}”</div>
{why}{_tagged('say', 'Say', mistake['say'], True)}{_tagged('ask', 'Ask', mistake['ask'], True)}{listen}</div>{f'<div>{drawn}{onboard}</div>' if drawn else ''}</div></div>""")
    practice = guide.get("practice") or {}
    if practice.get("items"):
        who = f' <span style="font:400 9.6pt \'Lexend\';color:#4b5a5d">{_t(practice["who"])}</span>' if practice.get("who") else ""
        items = "".join(
            f'<div><div class="ans{" long" if len(i["problem"]) + len(i["answer"]) > 60 else ""}">{_t(i["problem"])}{_between(i)}<em>{_t(i["answer"])}</em></div>{pic(i.get("picture"))}'
            f'{f"""<p class="note">{_t(i["note"])}</p>""" if i.get("note") else ""}</div>' for i in practice["items"])
        parts.append(f'<div class="sec"><h2>Guided practice answers{who}</h2><div class="cols">{items}</div></div>')
    stuck, more = guide.get("stuck") or [], guide.get("ready") or []
    if stuck or more:
        left = f'<div><h2>If they’re stuck</h2><ul>{"".join(f"<li>{_t(s)}</li>" for s in stuck)}</ul></div>' if stuck else ""
        lines = "".join(f"<li>{_t(r['ask'])}{f' <b>({_t(r['answer'])})</b>' if r['answer'] else ''}</li>" for r in more)
        right = f'<div><h2>If they’re ready</h2><ul>{lines}</ul></div>' if more else ""
        parts.append(f'<div class="sec"><div class="cols">{left}{right}</div></div>')
    words, check = guide.get("words") or [], guide.get("check") or {}
    if words or check.get("items"):
        lines = "".join(f"<p><b>{_t(w['word'])}:</b> {_t(w['meaning'])}</p>" for w in words)
        left = f"<div><h2>Words</h2>{lines}</div>" if words else ""
        quick = "".join(f'<p style="margin-top:3px">{_t(i["problem"])}{_between(i)}<b style="color:{TEAL}">{_t(i["answer"])}</b></p>' for i in check.get("items") or [])
        right = (f'<div><h2>Before they work alone</h2>{quick}{f"""<p class="note">{_t(check["if_not"])}</p>""" if check.get("if_not") else ""}</div>'
                 if quick else "")
        parts.append(f'<div class="sec"><div class="cols">{left}{right}</div></div>')
    # The guide ends together: its last section, lines for notes when the page has room, and the footer.
    notes = '<div class="sec"><h2>Your notes</h2>' + '<div class="rule"></div>' * 3 + "</div>" if 1.0 < _inches(guide) % 10.1 < 7.0 else ""
    last = parts.pop()
    parts.append(f'<div class="end">{last}{notes}<div class="foot">For the teacher. Not for students, and nothing here is graded.</div></div>')
    if guide.get("strips"):
        strips = "".join(
            '<div class="cut"><div class="strip">' + ("".join(f"<div>{_t(f'1/{n}')}</div>" for _ in range(n)) if n > 1 else "<div><b>1 whole</b></div>") + "</div></div>"
            for n in guide["strips"] if 1 <= n <= MAX_STRIP)
        parts.append(f'<div class="cutpage"><h2>Fraction strips</h2><p style="margin-bottom:.16in">Copy one page for each group. Cut on the dashed lines.</p>{strips}</div>')
    doc = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{escape(content.get("title") or "Teacher guide")}</title>'
           f"<style>{BASE}{get_visual_css()}{_GUIDE_CSS}{_PLAIN_CSS if ink_saver else _tile_css(art)}</style></head>"
           f'<body class="guide{" plainart" if ink_saver else ""}">{"".join(parts)}</body></html>')
    if ink_saver:
        return doc
    # The guide wears its lesson's subject theme (Phase 178): the one being worn, else its work order's.
    worn = subject_themes.active() or sheet_looks.subject_theme(sheet_looks.meta_from(work_order),
                                                                 work_order.get("design_theme") or "retro_earth",
                                                                 content.get("title"))
    return subject_themes.recolour(doc, worn)


def _sum(item: dict) -> bool:
    """Whether an item is a bare sum, whose answer reads after an equals sign."""
    return bool(re.fullmatch(r"[\d\s/⁄+\-−–×x*÷().,]+", item["problem"]))


def _between(item: dict) -> str:
    """What stands between a problem and its answer: "5 + ? = 10" and "5" would read as 105."""
    if _sum(item):
        return " = "
    return " → " if item["problem"].rstrip()[-1:].isalnum() else " "
