"""The figures a week of science shares, drawn once and lettered (Phase 175).

Brian, 2026-12-06, after reading a week Astra 6.2 made by hand ("analyze it before building", then "Yes, start
item 1"): its warm-ups, worksheets, exit tickets, slides and teacher guide all point at the same few drawings, lettered A
to F, so a student who traced Figure B on Monday reads it again on Tuesday. Each Lulia material had drawn its own
pictures, so Monday's warm-up cell and Monday's worksheet cell were two different cells.

When a science week is approved, before any of its materials are written:

1. One model call chooses 2 to 6 figures for the week's lessons: what each drawing shows, a short caption, its job
   (look closely, compare, or "after": the same drawing as an earlier figure with one change) and the days that use
   it. Code holds the answer to what can be drawn and printed (`settle`): letters in order, at most two figures a day,
   an "after" only of an earlier figure, only days that have materials.
2. Sunburst draws each figure once, checked by the judge as a science picture is (decision 86): it shows what was
   asked, correctly, with no writing in it. An "after" figure is an edit of its earlier figure's very painting, checked
   for being the same drawing with only that change, and both are cut from the paper with the same box, so they line
   up line for line. A figure that cannot be drawn is left out, and its days simply have fewer.
3. The drawn figures are kept on the plan (``plan_data.figures``). Every warm-up, worksheet, exit ticket, quiz, student
   slides and teacher guide of a day gets that day's figures on its work order; code copies them onto the material's
   content JSON (decision 27) and prints them at the top of the page as lettered plates. The writer is told to use
   them by letter, the checker is shown what each one shows, and a fixed rule sends back a sheet that names a figure
   it does not have, or uses none of its figures.

A figure has no labels: the student marks it, and every word beside it (its letter and caption) is code's. No student
data reaches the model or Sunburst: the week's words pass the teacher's class lists first (decision 10).

Since Phase 177 a figure may be a real photo from the specimen library (``specimen_photos``) instead of a drawing: the
chooser is offered the photos the week's words name or touch, a photo figure is never painted, changed or the base of an
"after", and it prints with its credit wherever it prints.
"""
from __future__ import annotations

from src.lms_agents.tools.image_usage import get_image_client, image_call, image_enabled, image_review
from src.lms_agents.tools.llm_usage import usage_context

from src.lms_agents.tools.model_roles import model_for
import base64
import io
import json
import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor
from html import escape
from typing import Any, Iterable, Optional

log = logging.getLogger(__name__)

FIELD = "figures"               # on plan_data and on a material's content_json
VERSION = 1
AGENT = "week_figures"
MAX_FIGURES = 6
MIN_FIGURES = 2
MAX_PER_DAY = 2
LETTERS = "ABCDEF"
JOBS = ("look", "compare", "after")
# What a figure is printed on: the effective templates of a week's materials (student slides and a textbook job's
# worksheet are worksheets underneath, Phases 85 and 127).
TAKES = frozenset({"worksheet", "warm_up", "exit_ticket", "quiz_test", "teacher_guide"})
_DAYS = ("mon", "tue", "wed", "thu", "fri")
_DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday"}
_KINDS = {"warm_up": "warm-up", "worksheet": "worksheet", "exit_ticket": "exit ticket", "quiz_test": "quiz",
          "teacher_guide": "teacher guide", "student_slides": "student slides"}
_SCIENCE = re.compile(r"scien|biolog|chemis|physic|earth|life|ecolog|geolog|astronom|anatom|environment", re.I)
# "Figure B", "figure b", "Figures A and C", "Figures A, B, and D", "Figures E–F"
_NAMED = re.compile(r"\b[Ff]igures?\s+((?:[A-Z]\b(?:\s*(?:,|and|&|or|to|[-–—])\s*)?)+)")
_ONE = re.compile(r"\b([A-Z])\b")
NOT_SAME_SCALE = "Simple drawings. They are not shown at the same scale."
PHOTOS_NOT_SAME_SCALE = "Real photos. They are not shown at the same scale."
MIXED_NOT_SAME_SCALE = "Real photos and simple drawings. They are not shown at the same scale."
SAME_LETTERS = "Each figure keeps its letter all week."


# ---------------------------------------------------------------------------
# Which weeks, days and materials
# ---------------------------------------------------------------------------
def applies(subject: Any) -> bool:
    """Whether a week of this subject gets figures. Science first: its lessons are about things students can see."""
    return bool(_SCIENCE.search(str(subject or "")))


def day_key(value: Any) -> str:
    return str(value or "").strip().lower()[:3]


def takes(template_id: Any) -> bool:
    return str(template_id or "") in TAKES


def previous_review(mode, day, previous):
    """A unit warm-up reviews the preceding lesson when both days belong to this package."""
    topic = (day.get("warm_up_review") or {}).get("topic")
    if (mode in ("lesson", "unit") and previous and topic
            and all((d.get("package_request") or {}).get("mode") == mode for d in (previous, day))
            and topic == (previous.get("topic") or previous.get("title"))):
        return previous
    return None


def prints_diagram(template, variant=None):
    return ((takes(template) or template in ("student_slides", "challenge", "fluency"))
            and (not variant or takes(variant) or variant in ("student_slides", "challenge", "fluency")))


def _kind(order: dict) -> str:
    if (order.get("delivery") or order.get("output_template_id")) == "student_slides":
        return "student_slides"
    return str(order.get("variant") or order.get("output_template_id") or "worksheet")


def _clean(value: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "")).strip()[:limit].strip()


def figure_days(plan_data: dict) -> dict[str, dict]:
    """{day: what the model is told about it} for every day of the plan that has a material figures print on."""
    days: dict[str, dict] = {}
    for dp in plan_data.get("daily_plans") or []:
        if not isinstance(dp, dict):
            continue
        day = day_key(dp.get("day"))
        if day not in _DAYS:
            continue
        sheets = []
        for order in dp.get("work_orders") or []:
            if not isinstance(order, dict):
                continue
            kind = _kind(order)
            template = order.get("output_template_id") or "worksheet"
            if takes(template) or takes(order.get("variant")) or kind == "student_slides" or template in (
                    "challenge", "fluency"):
                sheets.append(_KINDS.get(kind, kind.replace("_", " ")))
        if not sheets:
            continue
        objective = dp.get("objective") or next(iter(dp.get("learning_objectives") or []), "")
        days[day] = {
            "title": _clean(dp.get("title"), 160),
            "topic": _clean(dp.get("topic"), 200),
            "objective": _clean(objective, 240),
            "codes": [str(c) for c in (dp.get("standards") or dp.get("standards_ids") or []) if c][:4],
            "sheets": list(dict.fromkeys(sheets)),
        }
    return days


# ---------------------------------------------------------------------------
# Choosing the figures (one model call; code settles the answer)
# ---------------------------------------------------------------------------
_SYSTEM = (
    "You choose the figures a week of science lessons shares. A figure is one simple, accurate drawing that students "
    "look at on their sheets and on the board, and that questions point to by its letter (\"in Figure B\"). The same "
    "figures come back on several days, so students build on what they saw before: they trace a cell on Monday and "
    "compare it with a tissue on Tuesday. Answer with JSON only."
)

_ASK = """GRADE: {grade}    SUBJECT: {subject}
THE WEEK (each day: what it teaches, and the materials students get):
{days}

Choose {low} to {high} figures for the whole week.
Each figure:
- "show": exactly what is drawn, plainly, for an illustrator: the one thing, the view (face-on, cut across, side view,
  as seen under a classroom microscope, from above) and the parts that must be visible. A drawing carries no words,
  labels, numbers or arrows, so never ask for any.
- "caption": what students read under it, 2 to 7 words ("Shed cheek cell, face-on"). It never gives away an answer.
- "job": "look" (one thing to look at closely), "compare" (meant to sit beside another figure), or "after" (the same
  drawing as an earlier figure with one change: a break, a later stage, something added or taken away).
- an "after" figure also has "of": the letter of the earlier figure it changes, and "change": that one change in words
  an illustrator can paint ("a deep break running down through every layer in the middle").
- "days": the days that use it, from: {day_list}. A day uses at most {per_day} figures. Put a figure on every day whose
  lesson it helps, and on the next day too when that day's warm-up reviews it.

Choose what a student of this grade can see, trace, mark, count or compare: a cell, a tissue cut across, a leaf, a seed
cut open, layers of rock, a simple circuit, the Moon in its phases, a food chain's living things, a plant before and
after a week without light. A process that moves (a heartbeat, a wave, erosion) is drawn as one moment, or as before and
after. Never a figure that only words could give (a definition, a rule), a chart or table of numbers, a map with names,
or a real person. Keep to what the week teaches.{photos}
JSON only: {{"figures": [{{"letter": "A", "show": "...", "caption": "...", "job": "look", "days": ["mon", "tue"]}},
{{"letter": "B", "show": "...", "caption": "...", "job": "after", "of": "A", "change": "...", "days": ["wed"]}}]}}"""

_PHOTOS = """

REAL PHOTOS: a figure may be one of these photographs instead of a drawing. Give it "photo": the name in quotes, a
"caption" and its "days", and no "show". Use a photo when the lesson is about that very specimen and students should see
it as it really is; use a drawing when they need a simpler view, one part made clear, or a change. A photo is never an
"after", and no "after" changes a photo. A photo's caption names what it is, never what students should find in it.
{lines}"""


def _week_text(days: dict[str, dict]) -> str:
    lines = []
    for day, d in days.items():
        bits = [d["title"] or d["topic"] or "a lesson"]
        if d["topic"] and d["topic"] != d["title"]:
            bits.append(f"Topic: {d['topic']}")
        if d["objective"]:
            bits.append(f"Objective: {d['objective']}")
        if d["codes"]:
            bits.append("Standards: " + ", ".join(d["codes"]))
        bits.append("Materials: " + ", ".join(d["sheets"]))
        lines.append(f"- {day} ({_DAY_NAMES[day]}): " + ". ".join(b.rstrip(".") for b in bits))
    return "\n".join(lines)


def photos_for(days: dict[str, dict]) -> list[str]:
    """The library photos worth offering for these days: those the week's words name, then those its topics touch."""
    from src.lms_agents.tools import specimen_photos

    return specimen_photos.offer(_week_text(days))


def prompt(days: dict[str, dict], grade: Any, subject: Any, photos: Iterable[str] = ()) -> str:
    from src.lms_agents.tools import specimen_photos

    lines = specimen_photos.catalog_lines(photos)
    return _ASK.format(grade=_clean(grade, 20) or "?", subject=_clean(subject, 60) or "Science", days=_week_text(days),
                       low=MIN_FIGURES, high=min(MAX_FIGURES, max(MIN_FIGURES, 2 * len(days))),
                       day_list=", ".join(days), per_day=MAX_PER_DAY,
                       photos=_PHOTOS.format(lines=lines) if lines else "")


def _json(text: str) -> Optional[dict]:
    start, end = (text or "").find("{"), (text or "").rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def settle(raw: Any, days: Any, *, hide=None, photos: Iterable[str] = ()) -> list[dict]:
    """The figures code accepts, lettered A.. in the order given: each one drawable (a ``show`` of real length, no
    writing asked for) or a library photo the model was offered (``photos``; each once, its ``show`` the library's own
    words), captioned, on days of this plan that have materials, an "after" only of an earlier plain drawn figure, at
    most ``MAX_PER_DAY`` figures a day and ``MAX_FIGURES`` in all. ``hide`` is the class lists' hide: a figure whose
    words carry a student's name is dropped (decision 10)."""
    from src.lms_agents.tools import specimen_photos

    allowed = list(days) if not isinstance(days, dict) else list(days.keys())
    offered = {p for p in photos if specimen_photos.is_id(p)}
    items = (raw or {}).get("figures") if isinstance(raw, dict) else raw
    out: list[dict] = []
    per_day: dict[str, int] = {}
    letter_of: dict[str, str] = {}          # the model's letter -> ours
    for place, item in enumerate(items if isinstance(items, list) else []):
        if len(out) >= MAX_FIGURES or not isinstance(item, dict):
            continue
        photo = str(item.get("photo") or "").strip().strip('"').strip().lower()
        photo = photo if photo in offered and not any(f.get("photo") == photo for f in out) else ""
        show = specimen_photos.described(photo) if photo else _clean(item.get("show"), 400)
        caption = _clean(item.get("caption"), 60).rstrip(".") or ((specimen_photos.get(photo) or {}).get("name") or "")
        if len(show) < 12 or len(caption) < 3:
            continue
        if hide and (hide(show) != show or hide(caption) != caption):
            continue
        job = str(item.get("job") or "look").strip().lower()
        job = job if job in JOBS else "look"
        if photo and job == "after":            # a photo is never changed: it is something to look at or compare
            job = "compare"
        entry: dict = {"show": show, "caption": caption, "job": job, **({"photo": photo} if photo else {})}
        if job == "after":
            of = letter_of.get(str(item.get("of") or "").strip().upper()[:1])
            base = next((f for f in out if f["letter"] == of), None)
            change = _clean(item.get("change"), 300)
            if (not base or base["job"] == "after" or base.get("photo") or len(change) < 8
                    or (hide and hide(change) != change)):
                continue
            entry.update({"of": of, "change": change})
        wanted = [d for d in dict.fromkeys(day_key(d) for d in (item.get("days") or []) if isinstance(d, str)) if d in allowed]
        on = [d for d in wanted if per_day.get(d, 0) < MAX_PER_DAY]
        if not on:
            continue
        for d in on:
            per_day[d] = per_day.get(d, 0) + 1
        entry["letter"] = LETTERS[len(out)]
        entry["days"] = sorted(on, key=allowed.index)
        # The model's own letter, else the one its place in its list would have had: an "after" points at either.
        mine = str(item.get("letter") or (LETTERS[place] if place < len(LETTERS) else "")).strip().upper()[:1]
        if mine:
            letter_of.setdefault(mine, entry["letter"])
        out.append(entry)
    return out


def choose(days: dict[str, dict], grade: Any, subject: Any, *, client=None, hide=None) -> list[dict]:
    """The week's figures, chosen in one call and settled by code. [] when nothing usable came back."""
    from src.lms_agents.crews.assignment_crew import _call_claude, _get_client

    client = client or _get_client()
    photos = photos_for(days)
    text = _call_claude(client, model_for("visual_planning"), _SYSTEM, prompt(days, grade, subject, photos), max_tokens=2500)
    figures = settle(_json(text), days, hide=hide, photos=photos)
    return figures if len(figures) >= 1 else []


# ---------------------------------------------------------------------------
# Drawing them (Sunburst once each; an "after" is an edit of its figure's painting)
# ---------------------------------------------------------------------------
_PAIR = (
    "Picture 1 and picture 2 were painted for a science worksheet. Picture 2 should be picture 1 with exactly one "
    "change: {change}. Picture 2 should show: {show}\n"
    "same: apart from that change, is picture 2 the same drawing as picture 1 (the same subject, size, place on the "
    "page and style)? shows_it: does picture 2 show the change, correctly, with nothing in it that is scientifically "
    "wrong? has_writing: is there any letter, word, number or label anywhere in picture 2?\n"
    'JSON only: {{"same": true|false, "shows_it": true|false, "has_writing": true|false, "problem": "..."}}'
)
_EDIT = ("Keep this drawing exactly as it is: the same subject, size, position, colours and line style. Change only "
         "this: {change}. No letters, words, numbers, labels, arrows, captions or watermarks anywhere.")


def _ask_pair(client, model: str, first: bytes, second: bytes, text: str) -> Optional[dict]:
    from src.lms_agents.tools.claude_client import response_text
    from src.lms_agents.tools.ocr_processor import _image_block

    with usage_context(operation="verification"):
        response = client.messages.create(model=model, max_tokens=700, messages=[{"role": "user", "content": [
            {"type": "text", "text": "Picture 1:"}, _image_block(first, model, "high"),
            {"type": "text", "text": "Picture 2:"}, _image_block(second, model, "high"),
            {"type": "text", "text": text}]}])
    return _json(response_text(response))


def _trim_together(raws: list[bytes]) -> list[tuple[bytes, int, int]]:
    """Each picture cut from the same box (round all their drawings), so a figure and its "after" line up exactly."""
    from PIL import Image, ImageOps

    from src.lms_agents.tools import science_drawings as sd

    images = [Image.open(io.BytesIO(raw)).convert("RGB") for raw in raws]
    size = images[0].size
    images = [im if im.size == size else im.resize(size) for im in images]
    boxes = [ImageOps.invert(ImageOps.grayscale(im)).point(lambda v: 255 if v > 255 - sd._NEAR_WHITE else 0).getbbox()
             for im in images]
    boxes = [b for b in boxes if b]
    out = []
    for im in images:
        if boxes:
            pad = int(0.04 * max(size))
            box = (max(0, min(b[0] for b in boxes) - pad), max(0, min(b[1] for b in boxes) - pad),
                   min(size[0], max(b[2] for b in boxes) + pad), min(size[1], max(b[3] for b in boxes) + pad))
            im = im.crop(box)
        im.thumbnail((sd._LONGEST, sd._LONGEST))
        for quality in (86, 78, 70):
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=quality, optimize=True)
            if buf.tell() <= 260_000:
                break
        out.append((buf.getvalue(), im.width, im.height))
    return out


def _pair_keys(base_text: str, changes: list[str]) -> tuple[str, list[str]]:
    from src.lms_agents.tools import science_drawings as sd
    base = sd.store_key(f"figure-pair|{base_text}")
    return base, [sd.store_key(f"figure-pair|{base_text}|after|{c}") for c in changes]


def _edit(image_client, raw: bytes, change: str) -> bytes:
    from src.lms_agents.tools import slide_artwork

    source = io.BytesIO(raw)
    source.name = "figure.png"
    result = image_call(image_client.images.edit, "image_edit", model=slide_artwork.MODEL, image=source, n=1, size="1024x1024", quality="high",
                                      prompt=_EDIT.format(change=change.rstrip(".")))
    return base64.b64decode(result.data[0].b64_json)


def _draw_pair(base: dict, afters: list[dict], band: str, *, client, image_client, may_paint) -> dict[str, dict]:
    """{letter: {key, w, h}} for a figure and the figures that change it. The base alone when no edit passes; {} when
    the base itself cannot be drawn."""
    from src.lms_agents.tools import science_drawings as sd

    req = {"show": base["show"], "labels": []}
    text = sd.prompt(req, band)
    base_key, after_keys = _pair_keys(text, [a["change"] for a in afters])
    kept = sd._kept(base_key)
    if kept:
        drawn = {base["letter"]: {"key": base_key, "w": int(kept["w"]), "h": int(kept["h"])}}
        for after, key in zip(afters, after_keys):
            if meta := sd._kept(key):
                drawn[after["letter"]] = {"key": key, "w": int(meta["w"]), "h": int(meta["h"])}
        if len(drawn) == 1 + len(afters):
            return drawn
    _, judge = sd._models()
    for attempt in range(2):
        if not may_paint():
            return {}
        with image_review(attempt) as review:
            try:
                raw = sd._paint(image_client, text)
            except Exception as exc:  # noqa: BLE001 - a refusal is common; one more try
                log.warning("[WeekFigures] Sunburst could not paint %s (%s)", base["letter"], type(exc).__name__)
                continue
            trimmed, _, _ = sd.trim(raw)
            if sd.look(client, trimmed, req)["ok"]:
                review.accepted = True
                break
            log.info("[WeekFigures] figure %s did not pass its check (painting %d)", base["letter"], attempt + 1)
    else:
        return {}
    edited: dict[str, bytes] = {}
    for after in afters:
        for attempt in range(2):
            if not may_paint():
                break
            with image_review(attempt) as review:
                try:
                    second = _edit(image_client, raw, after["change"])
                except Exception as exc:  # noqa: BLE001
                    log.warning("[WeekFigures] Sunburst could not change %s into %s (%s)", base["letter"], after["letter"],
                                type(exc).__name__)
                    continue
                first_t, second_t = (t[0] for t in _trim_together([raw, second]))
                got = _ask_pair(client, judge, first_t, second_t, _PAIR.format(change=after["change"], show=after["show"])) or {}
                if got.get("same") is True and got.get("shows_it") is True and got.get("has_writing") is False:
                    review.accepted = True
                    edited[after["letter"]] = second
                    break
                log.info("[WeekFigures] figure %s did not pass its check (%s)", after["letter"], _clean(got.get("problem"), 120))
    letters = [base["letter"], *edited]
    pictures = _trim_together([raw, *edited.values()])
    keys = {base["letter"]: base_key, **{a["letter"]: k for a, k in zip(afters, after_keys)}}
    drawn = {}
    for letter, (image, w, h) in zip(letters, pictures):
        try:
            sd._keep(keys[letter], image, {"w": w, "h": h, "mode": "picture", "points": {}, "labels": [], "made": "figure"})
        except Exception as exc:  # noqa: BLE001
            log.warning("[WeekFigures] figure %s could not be kept (%s)", letter, type(exc).__name__)
            continue
        drawn[letter] = {"key": keys[letter], "w": w, "h": h}
    return drawn


def draw(figures: list[dict], grade: Any, teacher_id: Optional[str] = None, *, client=None, image_client=None) -> tuple[list[dict], dict]:
    """(the figures that were drawn, each with key, w and h, and the library photos, each with w and h; a report
    {"wanted", "drawn", "photos"}). Never raises. A figure that could not be drawn is left out, and so is an "after"
    whose figure was not drawn. A photo needs no painting, so it is kept whatever happens to the drawings."""
    from src.lms_agents.tools import specimen_photos

    report = {"wanted": len(figures), "drawn": 0}
    if not figures:
        return [], report
    drawn: dict[str, dict] = {}
    for f in figures:
        if f.get("photo") and specimen_photos.is_id(f["photo"]):
            w, h = specimen_photos.size(f["photo"])
            drawn[f["letter"]] = {"w": w, "h": h}
    if drawn:
        report["photos"] = len(drawn)
    painted = [f for f in figures if not f.get("photo")]
    if painted:
        drawn.update(_paint_figures(painted, grade, teacher_id, client=client, image_client=image_client, report=report))
    out = [{**f, **drawn[f["letter"]]} for f in figures if f["letter"] in drawn]
    report["drawn"] = len(out)
    return out, report


def _paint_figures(figures: list[dict], grade: Any, teacher_id: Optional[str], *, client, image_client,
                   report: dict) -> dict[str, dict]:
    """{letter: {key, w, h}} for the drawn figures Sunburst could paint and the judge passed."""
    from src.lms_agents.tools import science_drawings as sd

    if not image_enabled() and image_client is None:
        report["why"] = "off"
        return {}
    try:
        from src.lms_agents.tools.claude_client import get_client, llm_api_key
        client = client or get_client(api_key=llm_api_key())
        if image_client is None:
            image_client = get_image_client(timeout=120)
    except Exception as exc:  # noqa: BLE001
        log.warning("[WeekFigures] nothing could be drawn (%s)", type(exc).__name__)
        report["why"] = "failed"
        return {}
    band = sd.band_of(grade)
    may_paint = sd._limiter(teacher_id)
    bases = [f for f in figures if f["job"] != "after"]
    from src.lms_agents.tools.llm_usage import current_context
    context = {**current_context(), "agent": AGENT, "teacher_id": teacher_id}

    def one(base: dict) -> dict[str, dict]:
        afters = [f for f in figures if f.get("of") == base["letter"]]
        with usage_context(**context):
            try:
                if afters:
                    return _draw_pair(base, afters, band, client=client, image_client=image_client, may_paint=may_paint)
                made, _ = sd.make({"show": base["show"], "labels": [], "sig": base["letter"]}, band, client=client,
                                  image_client=image_client, may_paint=may_paint)
                return {base["letter"]: {"key": made["key"], "w": made["w"], "h": made["h"]}} if made else {}
            except Exception as exc:  # noqa: BLE001 - one figure's trouble never stops the others
                log.warning("[WeekFigures] figure %s (%s)", base["letter"], type(exc).__name__)
                return {}

    drawn: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for got in pool.map(one, bases):
            drawn.update(got)
    return drawn


# ---------------------------------------------------------------------------
# A plan's figures
# ---------------------------------------------------------------------------
def _roster_hide(teacher_id: Optional[str]):
    if not teacher_id:
        return None
    from src.lms_agents.tools.google_integration_sync import transaction
    from src.lms_agents.tools.roster_privacy import load_roster

    with transaction() as cur:
        roster = load_roster(cur, teacher_id)
    return roster.hide


def _hidden_days(days: dict[str, dict], hide) -> dict[str, dict]:
    """The week's words with every student name hidden and no token left in them (decision 10)."""
    if not hide:
        return days
    from src.lms_agents.tools.week_focus import scrub_students

    return {day: {k: (scrub_students(hide(v)) if isinstance(v, str) else v) for k, v in d.items()}
            for day, d in days.items()}


def choose_for(plan_data: dict, *, teacher_id: Optional[str], grade: Any, subject: Any, client=None) -> dict:
    """What ``plan_data.figures`` holds once the figures are chosen: {version, chosen, items: [], report}. Never raises."""
    days = figure_days(plan_data)
    if not applies(subject) or not days:
        return {"version": VERSION, "chosen": [], "items": [],
                "report": {"why": "not_science" if not applies(subject) else "no_days"}}
    try:
        hide = _roster_hide(teacher_id)
        figures = choose(_hidden_days(days, hide), grade, subject, client=client, hide=hide)
    except Exception as exc:  # noqa: BLE001 - a week without figures is the week as it was
        log.warning("[WeekFigures] the figures could not be chosen (%s)", type(exc).__name__)
        return {"version": VERSION, "chosen": [], "items": [], "report": {"why": "failed"}}
    return {"version": VERSION, "chosen": figures, "items": [], "report": {"wanted": len(figures)}}


def _plan_row(cur, plan_id: str) -> Optional[dict]:
    cur.execute("SELECT p.teacher_id::text AS teacher_id, p.plan_data, c.grade_level, c.subject FROM lesson_plans p "
                "LEFT JOIN classes c ON c.class_id = p.class_id WHERE p.plan_id = %s::uuid", (plan_id,))
    row = cur.fetchone()
    if not row:
        return None
    data = row["plan_data"] or {}
    return {"teacher_id": row["teacher_id"], "data": data, "grade": data.get("grade_level") or row.get("grade_level"),
            "subject": data.get("subject") or row.get("subject")}


def _store(plan_id: str, block: dict) -> None:
    from psycopg2.extras import Json

    from src.lms_agents.tools.google_integration_sync import transaction
    with transaction() as cur:
        cur.execute("UPDATE lesson_plans SET plan_data = plan_data || %s::jsonb WHERE plan_id = %s::uuid",
                    (Json({FIELD: block}), plan_id))


def ensure_for_plan(plan_id: str, *, client=None, image_client=None) -> dict:
    """Choose an approved plan's figures, keep the choice, then draw them and keep the drawings: each half is done once,
    so a job step run again (Inngest retries) neither asks again nor paints again. Returns a short summary. Never
    raises: the week is made either way, with fewer figures or none."""
    from src.lms_agents.tools.google_integration_sync import transaction

    try:
        with transaction() as cur:
            plan = _plan_row(cur, plan_id)
        if not plan:
            return {"figures": 0, "why": "no_plan"}
        block = plan["data"].get(FIELD) if isinstance(plan["data"].get(FIELD), dict) else None
        if block and (block.get("items") or block.get("drawn")):
            return {"figures": len(block.get("items") or []), "kept": True}
        with usage_context(agent=AGENT, teacher_id=plan["teacher_id"]):
            if block is None:
                block = choose_for(plan["data"], teacher_id=plan["teacher_id"], grade=plan["grade"],
                                   subject=plan["subject"], client=client)
                _store(plan_id, block)
            drawn, report = draw(block.get("chosen") or [], plan["grade"], plan["teacher_id"], client=client,
                                 image_client=image_client)
        block = {**block, "items": drawn, "drawn": True, "report": {**(block.get("report") or {}), **report}}
        _store(plan_id, block)
        log.info("[WeekFigures] plan %s: %d of %d figures drawn", plan_id, len(drawn), len(block.get("chosen") or []))
        return {"figures": len(drawn), **({"why": block["report"]["why"]} if block["report"].get("why") else {})}
    except Exception as exc:  # noqa: BLE001
        log.warning("[WeekFigures] plan %s: %s", plan_id, type(exc).__name__)
        return {"figures": 0, "why": "failed"}


def items_of(plan_data: Any) -> list[dict]:
    block = plan_data.get(FIELD) if isinstance(plan_data, dict) else None
    items = block.get("items") if isinstance(block, dict) else None
    usable = [f for f in items or [] if _usable(f)]
    if isinstance(block, dict) and block.get("source") == "library" and len(usable) != len(items or []):
        raise ValueError("A shared diagram is unavailable. Review the lesson before building.")
    return usable


def _usable(f: Any) -> bool:
    from src.lms_agents.tools import science_drawings as sd
    from src.lms_agents.tools import specimen_photos
    if not isinstance(f, dict) or f.get("letter") not in tuple(LETTERS) or not f.get("caption"):
        return False
    if f.get("diagram"):
        from src.lms_agents.tools.week_diagrams import uri
        return not f.get("photo") and bool(uri(f))
    return specimen_photos.is_id(f.get("photo")) if f.get("photo") else bool(sd._KEY.match(str(f.get("key") or "")))


def is_photo(f: Any) -> bool:
    return isinstance(f, dict) and bool(f.get("photo"))


def for_day(plan_data: Any, day: Any) -> list[dict]:
    """The figures a day's materials print, in letter order, as a work order carries them."""
    day = day_key(day)
    return [{k: f[k] for k in ("letter", "caption", "show", "job", "key", "photo", "w", "h", "of", "diagram", "display") if k in f}
            for f in items_of(plan_data) if day in (f.get("days") or [])]


# ---------------------------------------------------------------------------
# On a material
# ---------------------------------------------------------------------------
def of_content(content: Any) -> list[dict]:
    items = content.get(FIELD) if isinstance(content, dict) else None
    return [f for f in items or [] if _usable(f)]


def attach(content: Any, work_order: Optional[dict]) -> Any:
    """The content with its work order's figures on it (code's copy, never the writer's). Unchanged without any."""
    figures = [f for f in (work_order or {}).get(FIELD) or [] if _usable(f)]
    if isinstance(content, dict) and figures:
        content[FIELD] = [{k: f[k] for k in ("letter", "caption", "show", "key", "photo", "w", "h", "of", "diagram", "display") if k in f}
                          for f in figures]
    return content


def carry(original: Any, revised: Any) -> Any:
    """A changed material keeps the figures it had: they are the week's, never the change's."""
    if isinstance(revised, dict):
        figures = of_content(original)
        if figures:
            revised[FIELD] = figures
        else:
            revised.pop(FIELD, None)
    return revised


def letters_in(text: Any) -> list[str]:
    """The figure letters a piece of wording names, in order."""
    out: list[str] = []
    for m in _NAMED.finditer(str(text or "")):
        for letter in _ONE.findall(m.group(1)):
            if letter not in out:
                out.append(letter)
    return out


def named(content: Any, text: Any) -> list[dict]:
    """The content's figures a question's words name, in the order named."""
    figures = {f["letter"]: f for f in of_content(content)}
    return [figures[l] for l in letters_in(text) if l in figures]


def _texts(q: dict) -> str:
    return " ".join(str(q.get(k) or "") for k in ("question_text", "text"))


def letter_problems(content: Any) -> tuple[list[str], bool]:
    """([a line for each question that names a figure the sheet does not have], whether any question uses one)."""
    have = {f["letter"] for f in of_content(content)}
    bad, used = [], False
    for q in (content.get("questions") or []) if isinstance(content, dict) else []:
        if not isinstance(q, dict):
            continue
        letters = letters_in(_texts(q))
        missing = [l for l in letters if l not in have]
        used = used or any(l in have for l in letters)
        if missing:
            shown = ", ".join(sorted(have)) or "none"
            bad.append(f"Question {q.get('question_number', '?')} names Figure {' and '.join(missing)}, "
                       f"which this page does not print (it prints {shown})")
    return bad, used


def judge_view(content: Any) -> list[dict]:
    """What the checker is told about each figure on the page (``printed_view``)."""
    return [{"figure": f["letter"], "caption": f["caption"],
             ("the_photo_shows" if is_photo(f) else "the_drawing_shows"): f.get("show") or ""}
            for f in of_content(content)]


def _need(work_order: dict) -> str:
    n = int(work_order.get("question_count") or 0) or 5
    least = max(1, math.ceil(n / 2))
    return f"at least {least} of the {n} questions use a figure"


def writer_block(work_order: Optional[dict]) -> str:
    """The Content Agent's lines about the figures on its page, or ""."""
    figures = [f for f in (work_order or {}).get(FIELD) or [] if _usable(f)]
    if not figures:
        return ""
    lines = "\n".join(f"- Figure {f['letter']} ({f['caption']}): {f.get('show') or ''}".rstrip() for f in figures)
    return f"""
FIGURES ON THIS PAGE: code prints these figures at the top of the sheet, each with its letter and caption, and the
class meets the same lettered figures on other days this week. They carry no labels, words or numbers. A figure that
is a real photo shows the specimen as it really looks: ask about what can be seen in it, never about a part it does
not show clearly.
{lines}
Use them: {_need(work_order or {})}. A question about a figure names it by its letter ("in Figure {figures[0]['letter']}")
and asks about something a student can see in that figure: a shape, an arrangement, a part, a difference between two
figures. When a question asks the student to mark a figure (trace, circle, bracket, draw an arrow on it), the same
question also asks for a short written answer, and that written answer is the question's answer in the key. Name only
these letters; never ask a student to read a label off a figure; give a question about a figure no visual of its own,
because the figure is its picture.
"""


def refine_block(content: Any) -> str:
    """What a change by message is told about the figures it cannot change, or ""."""
    figures = of_content(content)
    if not figures:
        return ""
    lines = "\n".join(f"- Figure {f['letter']} ({f['caption']}): {f.get('show') or ''}".rstrip() for f in figures)
    return ("FIGURES ON THIS PAGE (printed by code at the top of the sheet, the same all week; keep them, and name only "
            "these letters):\n" + lines + "\nA question about a figure names it by its letter and has no visual of its own. "
            "When it asks the student to mark a figure, it also asks for a short written answer, which is its key answer.")


def guide_block(work_order: Optional[dict]) -> str:
    """The teacher guide writer's lines about the figures the day's sheets print, or ""."""
    figures = [f for f in (work_order or {}).get(FIELD) or [] if _usable(f)]
    if not figures:
        return ""
    lines = "\n".join(f"- Figure {f['letter']} ({f['caption']}): {f.get('show') or ''}".rstrip() for f in figures)
    return ("\n\nFIGURES THE CLASS SEES TODAY (printed on their sheets and at the top of this guide, with no labels):\n"
            + lines + "\nWhere a step uses one, say which by its letter (\"Point to the edge of Figure "
            + figures[0]["letter"] + "\"), and never describe a label on it.")


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------
FIGURE_CSS = """<style id="week-figures">
.fig-plates{display:flex;gap:.22in;margin:.1in 0 .06in;break-inside:avoid;page-break-inside:avoid}
.fig-plate{flex:1 1 0;min-width:0;margin:0;border-top:3px solid var(--t-primary,#2F7F8C);display:flex;flex-direction:column}
.fig-plates.n1 .fig-plate{flex:0 1 58%;margin:0 auto}
.fig-img{height:1.75in;display:flex;align-items:center;justify-content:center;padding:.06in .04in}
.fig-img img{max-width:100%;max-height:100%;object-fit:contain;display:block}
.fig-img img.fig-colour{display:none}
.fig-plate figcaption{background:var(--t-bg-tint,#F4F1EA);border-bottom:1px solid var(--t-border-light,#DDD6CA);
  padding:4px 8px;font-size:10pt;line-height:1.25;color:var(--t-text,#222)}
.fig-letter{font-weight:800;color:var(--t-accent,#C4553F);text-transform:uppercase;letter-spacing:.05em;font-size:8.5pt;
  margin-right:8px;white-space:nowrap}
.fig-note{font-style:italic;font-size:8.5pt;color:var(--t-text-muted,#6B6660);margin:0 0 .1in}
.fig-credit{display:block;font-size:6.5pt;line-height:1.2;color:var(--t-text-muted,#6B6660);margin-top:1px}
.half-page .fig-img,.fig-plates.small .fig-img{height:1.2in}
.fig-plates.screen .fig-img{height:auto;flex:1 1 0;min-height:0}
.fig-plates.screen{height:100%;margin:0;gap:24px}
.fig-plates.screen .fig-plate figcaption{font-size:22px;padding:8px 12px}
.fig-plates.screen .fig-letter{font-size:18px}
.fig-plates.screen .fig-credit{font-size:13px}
</style>"""
SCREEN_CSS = ".fig-plates .fig-colour{display:block!important}.fig-plates .fig-ink{display:none!important}"


def plates_html(figures: list[dict], *, size: str = "sheet", note: bool = True, colour: bool = False) -> str:
    """The lettered plates for these figures, with their stylesheet. ``size``: "sheet", "small" (a half page) or
    "screen" (a slide, the board). Both the ink copy and the colour copy are in the page: the ink prints, and a look or
    a screen that shows colour switches them (``SCREEN_CSS``, the full colour look). "" when none can be read."""
    from src.lms_agents.tools import science_drawings as sd
    from src.lms_agents.tools import specimen_photos

    plates, shown = [], []
    for f in figures[:MAX_PER_DAY if size != "screen" else MAX_FIGURES]:
        credit = ""
        if is_photo(f):     # a real photo prints with its credit, wherever it prints (Phase 177)
            colour_uri = specimen_photos.uri(f["photo"])
            ink = specimen_photos.uri(f["photo"], ink=True) or colour_uri
            credit = specimen_photos.credit(f["photo"])
            if not credit:
                continue
        elif f.get("diagram"):
            from src.lms_agents.tools.week_diagrams import uri
            colour_uri, ink = uri(f), uri(f, ink=True)
        else:
            colour_uri = sd.picture_uri(f["key"])
            ink = sd.picture_uri(f["key"], ink=True) or colour_uri
        if not colour_uri:
            continue
        credit_html = f'<span class="fig-credit">{escape(credit)}</span>' if credit else ""
        plates.append(
            f'<figure class="fig-plate"><div class="fig-img"><img class="fig-ink" alt="" src="{ink}">'
            f'<img class="fig-colour" alt="" src="{colour_uri}"></div>'
            f'<figcaption><span class="fig-letter">Figure {escape(f["letter"])}</span>{escape(f["caption"])}'
            f'{credit_html}</figcaption></figure>')
        shown.append(f)
    if not plates:
        return ""
    paired = len(figures) == 2 and (figures[1].get("of") == figures[0]["letter"] or figures[0].get("of") == figures[1]["letter"])
    # A day may print Figures A and C: the letters are the week's, and the page says so (the checker asked about B).
    letters = [f["letter"] for f in shown]
    notes = [scale_note(shown)] if len(plates) > 1 and not paired else []
    if letters != list(LETTERS[:len(letters)]):
        notes.append(SAME_LETTERS)
    shown_note = f'<p class="fig-note">{" ".join(notes)}</p>' if note and notes and size != "screen" else ""
    style = FIGURE_CSS + (f"<style>{SCREEN_CSS}</style>" if colour else "")
    return (f'{style}<div class="fig-plates n{len(plates)}{"" if size == "sheet" else " " + size}">{"".join(plates)}</div>'
            f"{shown_note}")


def scale_note(shown: list[dict]) -> str:
    photos = sum(1 for f in shown if is_photo(f))
    return NOT_SAME_SCALE if not photos else PHOTOS_NOT_SAME_SCALE if photos == len(shown) else MIXED_NOT_SAME_SCALE


def content_plates(content: Any, *, size: str = "sheet", colour: bool = False) -> str:
    return plates_html(of_content(content), size=size, colour=colour)


def question_art(content: Any, text: Any) -> str:
    """The figures a question names, side by side with their letters (and a photo's credit), as one base64 JPEG for a
    slide or a Google Form. "" when it names none."""
    return compose_figures(named(content, text)[:MAX_PER_DAY])[0]


def sheet_art(content: Any) -> bytes:
    """Every figure the material prints, in grey with its letter and caption (and a photo's credit), as one JPEG for
    a Word copy. b"" when it has none."""
    art, _ = compose_figures(of_content(content)[:MAX_PER_DAY], ink=True)
    return base64.b64decode(art) if art else b""


def _caption_lines(draw, text, font, width, rows):
    """Wrap paired specimen captions below their labels. Always fit the final visible line."""
    lines = []
    rest = text.strip()
    while rest:
        edge = 0
        for end in range(1, len(rest) + 1):
            if draw.textlength(rest[:end], font=font) > width:
                break
            edge = end
        if edge == len(rest):
            lines.append(rest)
            break
        if not edge:
            raise ValueError("The caption column is too narrow")
        if len(lines) + 1 == rows:
            while edge and draw.textlength(rest[:edge] + "…", font=font) > width:
                edge -= 1
            lines.append(rest[:edge].rstrip() + "…")
            break
        space = rest.rfind(" ", 0, edge + 1)
        if space > 0:
            edge = space
        lines.append(rest[:edge])
        rest = rest[edge:].lstrip()
    return lines


def compose_figures(shown: list[dict], *, ink: bool = False) -> tuple[str, list[tuple[str, str, str]]]:
    """JPEG and the letters, captions and credits actually drawn, in left-to-right order."""
    from src.lms_agents.tools import science_drawings as sd
    from src.lms_agents.tools import specimen_photos

    if not shown:
        return "", []
    try:
        from PIL import Image, ImageDraw

        pictures = []
        for f in shown:
            credit = specimen_photos.credit(f["photo"]) if is_photo(f) else ""
            if is_photo(f):
                raw = specimen_photos.raw(f["photo"], ink=ink) if credit else b""
            elif f.get("diagram"):
                from src.lms_agents.tools.week_diagrams import uri
                data = uri(f, ink=ink)
                raw = base64.b64decode(data.split(",", 1)[1]) if data else b""
            else:
                raw = sd._read(f["key"])
                raw = sd._ink(raw) if raw and ink else raw
            if raw:
                with Image.open(io.BytesIO(raw)) as im:
                    if f.get("diagram"):
                        # The line drawing uses a transparent background. Flatten onto paper for JPEG exports.
                        layer = im.convert("RGBA")
                        im = Image.new("RGB", layer.size, "white")
                        im.paste(layer, mask=layer.getchannel("A"))
                    else:
                        im = im.convert("RGB")
                    im.thumbnail((640, 460))
                    pictures.append((f, im.copy(), credit))
        if not pictures:
            return "", []
        # Two photographs share the same screen width as one. Enlarge the
        # identifiers before downsampling, keeping credits legible and uncropped.
        pair = not ink and len(pictures) == 2 and all(credit for _, _, credit in pictures)
        bold, plain, small = ((_font(54, bold=True), _font(34), _font(26)) if pair
                              else (_font(26, bold=True), _font(22), _font(17)))
        measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        # A photo's credit goes with it into a slide, a Form or a Word copy, never cut short (Phase 177).
        slots = [max(im.width, 540 if pair else 0, int(measure.textlength(credit, font=small)) + 4 if credit else 0)
                 for _, im, credit in pictures]
        top = max(im.height for _, im, _ in pictures)
        gap, label_h, pad = 40, 56 + (30 if any(c for *_, c in pictures) else 0), 16
        captions = {}
        if pair:
            for (f, _, _), slot in zip(pictures, slots):
                label = f"Figure {f['letter']}  "
                if measure.textlength(label, font=bold) + measure.textlength(f["caption"], font=plain) > slot:
                    captions[f["letter"]] = _caption_lines(measure, f["caption"], plain, slot, 3)
            label_h = 122 + 44 * max(map(len, captions.values()), default=0)
        width = sum(slots) + gap * (len(pictures) - 1) + 2 * pad
        height = top + label_h + 2 * pad
        sheet = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(sheet)
        x = pad
        printed = []
        for (f, im, credit), slot in zip(pictures, slots):
            sheet.paste(im, (x + (slot - im.width) // 2, pad))
            y = pad + top + 10
            label = f"Figure {f['letter']}"
            draw.text((x, y), label, fill=(40, 40, 40) if ink else (150, 60, 40), font=bold)
            lw = draw.textlength(label + "  ", font=bold)
            caption = f["caption"]
            if lines := captions.get(f["letter"]):
                for i, line in enumerate(lines):
                    draw.text((x, y + 68 + 44 * i), line, fill=(40, 40, 40), font=plain)
                caption = " ".join(lines)
            else:
                while caption and lw + draw.textlength(caption, font=plain) > slot + gap - 8:
                    caption = caption[:-2].rstrip() + "…" if len(caption) > 2 else ""
                draw.text((x + lw, y + (18 if pair else 3)), caption, fill=(40, 40, 40), font=plain)
            if credit:
                offset = label_h - 52 if pair else 36
                draw.text((x, y + offset), credit, fill=(65, 65, 65) if pair else (95, 95, 95), font=small)
            printed.append((f["letter"], caption, credit))
            x += slot + gap
        buf = io.BytesIO()
        sheet.save(buf, format="JPEG", quality=86, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii"), printed
    except Exception as exc:  # noqa: BLE001 - a question without its picture still reads
        log.warning("[WeekFigures] figures could not be put together (%s)", type(exc).__name__)
        return "", []


def _font(size: int, *, bold: bool = False):
    from PIL import ImageFont

    names = (("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf") if bold
             else ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf", "arial.ttf"))
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:       # Pillow before 10.1
        return ImageFont.load_default()
