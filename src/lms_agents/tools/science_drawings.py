"""Science drawings painted by Sunburst for one sheet (Phase 173).

A `science_drawing` visual names what to draw ("show": a nerve cell with its cell
body, dendrites and long axon) and, for a labelling task, the parts to number
("labels"). The writer gives only words. When the sheet is made (and when a
refine adds or changes such a question) this module:

1. paints the picture once with Sunburst, asked for no words at all, and trims
   the white paper round it;
2. with no labels, has the checker look at it: does it show what was asked, and
   is there any writing in it? One more painting when it fails, else no picture;
3. with labels, has one model put a dot on each part, draws numbered dots on the
   picture, and has a model of the other family say which part each number sits
   on. Only when every number is read back as its own part does the sheet print
   the numbers (code draws them, as for the hand-anchored diagram library);
   otherwise one more placing for the parts that failed, and then the task
   becomes "draw a line from each word to its part", which needs no position.

So the student copy never carries a number on the wrong part, and nothing written
in a picture is ever the model's spelling: every word on the page is code's.

The picture is kept in the generated bucket under `drawings/<hash>.jpg`, named
by what was asked, with what was learned about it beside it as JSON; the same
request again (a refine, another sheet) reuses both with no call at all. The
visual keeps only `drawn` (the key, the size and the placed dots) and the
renderer reads the picture back as a data URI, the way a file quiz picture is
read (decision 79). A subject the diagram library draws (decision 48) is drawn
from the library and never painted.

No student data reaches Sunburst or the checkers: the words of `show` and the
labels pass the teacher's class lists first (decision 10).
"""
from __future__ import annotations

from src.lms_agents.tools.image_usage import get_image_client, image_call, image_enabled, image_review
from src.lms_agents.tools.llm_usage import usage_context

from src.lms_agents.tools.model_roles import model_for
import base64
import hashlib
import io
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

log = logging.getLogger(__name__)

TYPE = "science_drawing"
TYPES = frozenset({TYPE, "labeled_diagram", "diagram"})     # what this module may paint
DRAWN = "drawn"
PREFIX = "drawings/"
VERSION = 2                 # raise when the painting or the placing changes, so a request is made anew
MAX_PER_SHEET = 4           # different pictures on one sheet
MAX_LABELS = 8
MIN_SHOW = 8
_KEY = re.compile(r"^drawings/[0-9a-f]{32}\.jpg$")
_LONGEST = 900              # px, the stored picture's longest side
_NEAR_WHITE = 236
_PAPER = 244                # a grey this light is the paper, not the drawing
_SOLID = 5                  # a dot sits where a square this many px across is all drawing
_REACH = 0.035              # how far, of the picture's longest side, a dot may be moved onto the drawing
AGENT = "science_drawing"

STYLE = (
    " A clean, accurate science textbook drawing for a school worksheet, on a plain white background: crisp dark "
    "outlines, flat soft colours, true to the real structure and its proportions. Show only what was asked, centred "
    "and filling most of the picture, every part distinct and easy to point at. No letters, words, numbers, labels, "
    "arrows, leader lines, captions, faces of real people or watermarks anywhere in the picture."
)
_BANDS = {
    "k2": " Keep it simple and friendly, the way a picture book for young children draws it.",
    "35": " Draw it the way an upper-elementary science book does: clear, with the main parts only.",
    "68": " Draw it the way a middle school science textbook does.",
    "912": " Draw it with the detail of a high school biology or earth science textbook.",
}

MODES = ("picture", "numbers", "lines")
NOT_DRAWN = {             # the second sentence of ``missing_note``: {q} is "that question" or "those questions"
    "limit": "Lulia has drawn all the science pictures it can for you today. Ask again tomorrow to remake {q}.",
    "failed": "Ask to remake {q} to try again.",
    "off": "Science pictures are turned off here.",
}


def bucket() -> str:
    return os.environ.get("S3_BUCKET_GENERATED", "lulia-generated")


def day_limit() -> int:
    try:
        return int(os.environ.get("SCIENCE_ART_DAILY_LIMIT") or 40)
    except ValueError:
        return 40


def _clean(value: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "")).strip()[:limit]


# ---------------------------------------------------------------------------
# What a visual asks for
# ---------------------------------------------------------------------------
def labels_of(visual: dict) -> list[str]:
    seen, out = set(), []
    for label in visual.get("labels") or []:
        text = _clean(label, 40)
        if text and text.lower() not in seen:
            seen.add(text.lower())
            out.append(text)
    return out[:MAX_LABELS]


def request(visual: Any) -> Optional[dict]:
    """{"show", "labels", "subject"} for a visual this module paints, or None: another type, nothing to show, or a
    subject the diagram library already draws with every label."""
    if not isinstance(visual, dict):
        return None
    vtype = str(visual.get("type") or "").strip().lower()
    if vtype not in TYPES:
        return None
    subject = _clean(visual.get("subject"), 80)
    labels = labels_of(visual)
    show = _clean(visual.get("show"), 400)
    if not show and subject:
        show = f"a {subject}" + (f" showing its {', '.join(labels)}" if labels else "")
    if len(show) < MIN_SHOW:
        return None
    if subject and in_library(subject, labels):
        return None
    return {"show": show, "labels": labels, "subject": subject}


def in_library(subject: str, labels: list[str]) -> bool:
    """Whether the hand-anchored diagram library draws this subject with every label (the renderer asks the same)."""
    from src.lms_agents.tools import diagram_library
    try:
        return bool(diagram_library.plan(subject, labels))
    except Exception:  # noqa: BLE001 - a library that cannot be read is no library
        return False


def signature(req: dict) -> str:
    """What a drawing was made for: the same request has the same signature."""
    body = json.dumps({"v": VERSION, "show": req["show"], "labels": req["labels"]}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:32]


def drawn_of(visual: Any) -> Optional[dict]:
    """The visual's drawing when it is the drawing for what the visual asks now, else None."""
    req = request(visual)
    drawn = visual.get(DRAWN) if isinstance(visual, dict) else None
    if not req or not isinstance(drawn, dict) or drawn.get("sig") != signature(req):
        return None
    if not _KEY.match(str(drawn.get("key") or "")) or drawn.get("mode") not in MODES:
        return None
    if not (isinstance(drawn.get("w"), int) and isinstance(drawn.get("h"), int) and drawn["w"] > 0 and drawn["h"] > 0):
        return None
    if drawn["mode"] == "numbers":
        points = drawn.get("points")
        if not isinstance(points, dict) or any(not _inside(points.get(l), drawn["w"], drawn["h"]) for l in req["labels"]):
            return None
    return drawn


def _inside(point: Any, w: int, h: int) -> bool:
    return (isinstance(point, (list, tuple)) and len(point) == 2
            and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in point)
            and 0 <= point[0] <= w and 0 <= point[1] <= h)


def visuals(content: Any) -> list[dict]:
    """Every visual of a material that may carry a drawing: each question's, and a deck's teach slides and worked
    example (decks use the same schema, decision 31)."""
    if not isinstance(content, dict):
        return []
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    found = [q.get("visual") for q in content.get("questions") or [] if isinstance(q, dict)]
    found += [t.get("visual") for t in deck.get("teach") or [] if isinstance(t, dict)]
    if isinstance(deck.get("worked_example"), dict):
        found.append(deck["worked_example"].get("visual"))
    return [v for v in found if isinstance(v, dict)]


def _mapped(content: dict, fn) -> dict:
    """The content with ``fn`` applied to every visual ``visuals`` finds; nothing else is touched."""
    def item(x):
        if isinstance(x, dict) and isinstance(x.get("visual"), dict):
            new = fn(x["visual"])
            return x if new is x["visual"] else {**x, "visual": new}
        return x
    out = {**content, "questions": [item(q) for q in content.get("questions") or []]} if "questions" in content else dict(content)
    deck = content.get("deck")
    if isinstance(deck, dict):
        deck = {**deck}
        if isinstance(deck.get("teach"), list):
            deck["teach"] = [item(t) for t in deck["teach"]]
        if isinstance(deck.get("worked_example"), dict):
            deck["worked_example"] = item(deck["worked_example"])
        out["deck"] = deck
    return out


def wanted(content: Any) -> list[dict]:
    """The pictures a material still needs, one per different request, in order."""
    out, seen = [], set()
    for visual in visuals(content):
        req = request(visual)
        if not req or drawn_of(visual):
            continue
        sig = signature(req)
        if sig not in seen:
            seen.add(sig)
            out.append({**req, "sig": sig})
    return out


def _key_of(show: str) -> str:
    return re.sub(r"\W+", " ", show.lower()).strip()


def paintings(reqs: list[dict], drawn: Optional[list[dict]] = None) -> tuple[list[dict], dict[str, str]]:
    """(the requests to paint, {signature: signature of the picture it shares}). A picture with no labels whose words
    are a labelled one's ("use the nerve cell above") is that same painting without numbers. ``drawn``: requests that
    already have a picture on the material, each with its "sig"."""
    labelled: dict[str, str] = {}
    for req in (drawn or []) + reqs:
        if req["labels"]:
            labelled.setdefault(_key_of(req["show"]), req["sig"])
    shared = {r["sig"]: labelled[_key_of(r["show"])] for r in reqs
              if not r["labels"] and _key_of(r["show"]) in labelled}
    return [r for r in reqs if r["sig"] not in shared], shared


def count_different(content: Any) -> int:
    """How many different pictures a sheet asks Sunburst for (a fixed rule holds it to MAX_PER_SHEET)."""
    reqs, seen = [], set()
    for v in visuals(content):
        if (req := request(v)) and (sig := signature(req)) not in seen:
            seen.add(sig)
            reqs.append({**req, "sig": sig})
    return len(paintings(reqs)[0])


# ---------------------------------------------------------------------------
# Reading a stored picture (the renderer)
# ---------------------------------------------------------------------------
_URIS: dict[str, str] = {}


def picture_uri(key: Any, *, ink: bool = False) -> Optional[str]:
    """A stored drawing as a data URI; ``ink`` is the grey copy a sheet prints. Kept in memory: a key never changes."""
    key = str(key or "")
    if not _KEY.match(key):
        return None
    cache = key + ("#ink" if ink else "")
    if cache in _URIS:
        return _URIS[cache]
    data = _read(key)
    if not data:
        return None
    if ink:
        data = _ink(data)
    if len(_URIS) > 200:
        _URIS.clear()
    _URIS[cache] = "data:image/jpeg;base64," + base64.b64encode(data).decode()
    return _URIS[cache]


def _read(key: str, *, quiet: bool = False) -> Optional[bytes]:
    from src.lms_agents.tools import storage
    buf = io.BytesIO()
    try:
        storage.get_to_fileobj(bucket(), key, buf)
    except Exception as exc:  # noqa: BLE001
        if not quiet:
            log.warning("[ScienceDrawing] %s could not be read (%s)", key, type(exc).__name__)
        return None
    return buf.getvalue() or None


def _ink(data: bytes) -> bytes:
    """The grey copy: the same lines, the colours as greys a copier keeps apart."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(data)) as image:
        grey = ImageOps.autocontrast(ImageOps.grayscale(image.convert("RGB")), cutoff=1)
        out = io.BytesIO()
        grey.convert("RGB").save(out, format="JPEG", quality=85, optimize=True)
        return out.getvalue()


def plan(visual: dict, *, hide: bool) -> Optional[dict]:
    """What the renderer draws for a painted visual, in the diagram library's plan shape (decision 48), or None when
    it has no drawing. ``mode`` says whether numbers are drawn on it."""
    drawn = drawn_of(visual)
    if not drawn:
        return None
    colour = picture_uri(drawn["key"])
    if not colour:
        return None
    labels = labels_of(visual)
    callouts = []
    if drawn["mode"] == "numbers":
        for n, label in enumerate(labels, 1):
            x, y = drawn["points"][label]
            callouts.append({"n": n, "label": label, "part": label, "x": float(x), "y": float(y),
                             "side": "left" if x < drawn["w"] / 2 else "right"})
    box = (380.0, 320.0) if labels else (320.0, 250.0)
    return {"id": drawn["key"], "title": "a picture for this question",     # its subject may be the answer
            "uri": picture_uri(drawn["key"], ink=True) or colour, "colour_uri": colour,
            "width": drawn["w"], "height": drawn["h"], "box": box, "callouts": callouts,
            "mode": drawn["mode"], "labels": labels}


# ---------------------------------------------------------------------------
# Painting
# ---------------------------------------------------------------------------
def band_of(grade: Any) -> str:
    g = str(grade or "").strip().lower()
    if g in ("k", "kindergarten", "0", "1", "2", "pre-k", "prek"):
        return "k2"
    digits = re.match(r"\d+", g)
    n = int(digits.group()) if digits else 5
    return "k2" if n <= 2 else "35" if n <= 5 else "68" if n <= 8 else "912"


def prompt(req: dict, band: str) -> str:
    parts = ""
    if req["labels"]:
        parts = (" Every one of these parts must be drawn clearly and separately, where it really is: "
                 + ", ".join(req["labels"]) + ".")
    show = req["show"].strip().rstrip(".")
    if len(show) > 1 and show[0].isupper() and show[1].islower():
        show = show[0].lower() + show[1:]            # "Draw two cells", never "Draw Two cells"
    return f"Draw {show}.{parts}{STYLE}{_BANDS.get(band, '')}"


def store_key(text: str) -> str:
    return PREFIX + hashlib.sha256(f"{VERSION}|{text}".encode()).hexdigest()[:32] + ".jpg"


def trim(raw: bytes) -> tuple[bytes, int, int]:
    """The picture without the empty paper round it, at most _LONGEST px, as JPEG."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(raw)) as image:
        image = image.convert("RGB")
        mask = ImageOps.invert(ImageOps.grayscale(image)).point(lambda v: 255 if v > 255 - _NEAR_WHITE else 0)
        box = mask.getbbox()
        if box:
            pad = int(0.04 * max(image.size))
            box = (max(0, box[0] - pad), max(0, box[1] - pad),
                   min(image.width, box[2] + pad), min(image.height, box[3] + pad))
            image = image.crop(box)
        image.thumbnail((_LONGEST, _LONGEST))
        for quality in (86, 78, 70):
            out = io.BytesIO()
            image.save(out, format="JPEG", quality=quality, optimize=True)
            if out.tell() <= 260_000:
                break
        return out.getvalue(), image.width, image.height


def _paint(image_client, text: str) -> bytes:
    from src.lms_agents.tools import slide_artwork

    result = image_call(image_client.images.generate, "image_generate", model=slide_artwork.MODEL, n=1, size="1024x1024", quality="high", prompt=text)
    return base64.b64decode(result.data[0].b64_json)


# ---------------------------------------------------------------------------
# Looking at a picture
# ---------------------------------------------------------------------------
def _json(text: str) -> Optional[dict]:
    start, end = (text or "").find("{"), (text or "").rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _ask(client, model: str, image: bytes, text: str, max_tokens: int = 900) -> Optional[dict]:
    from src.lms_agents.tools.claude_client import response_text
    from src.lms_agents.tools.ocr_processor import _image_block

    with usage_context(operation="verification"):
        response = client.messages.create(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": [
            _image_block(image, model, "high"), {"type": "text", "text": text}]}])
    return _json(response_text(response))


_LOOK = (
    "This picture was painted for a science worksheet. It was meant to show: {show}\n"
    "Answer two questions about it. shows_it: would a teacher of this subject say it shows that, correctly, with "
    "nothing in it that is scientifically wrong? has_writing: is there any letter, word, number or label anywhere "
    "in it{besides}? Then say in a few words what is wrong, if anything.\n"
    'JSON only: {{"shows_it": true|false, "has_writing": true|false, "problem": "..."}}'
)

_PLACE = (
    "This is a science drawing of {show}. It is {w} pixels wide and {h} pixels high, origin at the top left. "
    "For each part named below give one point (x, y) clearly INSIDE that part, away from its edges, where the dot "
    "of a label should go. Give null for a part that is not drawn or that you cannot find for certain.{note}\n"
    "Parts: {parts}\n"
    'JSON only: {{"points": {{"<part exactly as named>": [x, y] or null}}}}'
)

_READ = (
    "Each white circle with a number on this science drawing of {show} has its centre on one part of the drawing. "
    "For each number, say which part its centre is on, choosing from this list, or \"unsure\" when it is not clearly "
    "on one of them: {parts}.\n"
    "Then: shows_it: would a teacher of this subject say the drawing shows {show}, correctly? has_writing: apart "
    "from the numbered circles, is there any letter, word, number or label in it?\n"
    'JSON only: {{"numbers": {{"1": "<part or unsure>", ...}}, "shows_it": true|false, "has_writing": true|false}}'
)


def _models() -> tuple[str, str]:
    """(the model that places dots, the model that reads them back): the writer's tier and the judge (decision 1)."""
    from src.lms_agents.crews.assignment_crew import QA_MODEL
    return model_for("visual_planning"), QA_MODEL


def look(client, image: bytes, req: dict) -> dict:
    """The checker's word on a picture with nothing to label."""
    _, judge = _models()
    got = _ask(client, judge, image, _LOOK.format(show=req["show"], besides="")) or {}
    return {"ok": got.get("shows_it") is True and got.get("has_writing") is False,
            "problem": _clean(got.get("problem"), 200)}


def place(client, image: bytes, w: int, h: int, req: dict, labels: list[str], note: str = "") -> dict[str, list]:
    placer, _ = _models()
    got = _ask(client, placer, image, _PLACE.format(show=req["show"], w=w, h=h, parts=", ".join(labels),
                                                   note=(" " + note) if note else "")) or {}
    points = got.get("points") if isinstance(got.get("points"), dict) else {}
    lower = {str(k).strip().lower(): v for k, v in points.items()}
    out = {}
    for label in labels:
        p = points.get(label, lower.get(label.lower()))
        if _inside(p, w, h):
            out[label] = [round(float(p[0]), 1), round(float(p[1]), 1)]
    return on_ink(image, out)


def on_ink(image: bytes, points: dict[str, list]) -> dict[str, list]:
    """Each dot on the drawing itself: a dot on the white paper beside a part is moved to the nearest place where the
    drawing is solid, a few pixels at most, and a dot with no drawing near it is dropped. A placer often puts the dot
    for a membrane or a thin branch just outside it, and a reader shown a numbered circle over the edge still reads
    it as that part: on paper the line then points at nothing."""
    from PIL import Image, ImageFilter

    if not points:
        return {}
    with Image.open(io.BytesIO(image)) as im:
        solid = im.convert("L").point(lambda v: 255 if v < _PAPER else 0).filter(ImageFilter.MinFilter(_SOLID))
    w, h = solid.size
    reach = max(8, round(_REACH * max(w, h)))
    px = solid.load()
    out = {}
    for label, (fx, fy) in points.items():
        x, y = int(round(fx)), int(round(fy))
        if 0 <= x < w and 0 <= y < h and px[x, y]:
            out[label] = [float(fx), float(fy)]
            continue
        best, far = None, reach * reach + 1
        for yy in range(max(0, y - reach), min(h, y + reach + 1)):
            for xx in range(max(0, x - reach), min(w, x + reach + 1)):
                d = (xx - x) ** 2 + (yy - y) ** 2
                if d < far and px[xx, yy]:
                    best, far = (xx, yy), d
        if best:
            out[label] = [float(best[0]), float(best[1])]
    return out


def marked(image: bytes, points: dict[str, list], order: list[str]) -> bytes:
    """The picture with a numbered white circle on each point, as the reader sees it."""
    from PIL import Image, ImageDraw, ImageFont

    with Image.open(io.BytesIO(image)) as im:
        im = im.convert("RGB")
        draw = ImageDraw.Draw(im)
        try:
            font = ImageFont.load_default(size=17)
        except TypeError:       # Pillow before 10.1
            font = ImageFont.load_default()
        for n, label in enumerate(order, 1):
            if label not in points:
                continue
            x, y = points[label]
            draw.ellipse([x - 13, y - 13, x + 13, y + 13], fill="white", outline="black", width=3)
            draw.text((x, y), str(n), fill="black", font=font, anchor="mm")
        out = io.BytesIO()
        im.save(out, format="JPEG", quality=90)
        return out.getvalue()


def read_back(client, image: bytes, req: dict, points: dict[str, list], order: list[str]) -> dict:
    """{"right": [labels read back as themselves], "ok": the picture itself passes}."""
    _, judge = _models()
    shown = [l for l in order if l in points]
    if not shown:
        return {"right": [], "ok": False}
    got = _ask(client, judge, marked(image, points, shown), _READ.format(show=req["show"], parts=", ".join(req["labels"]))) or {}
    numbers = got.get("numbers") if isinstance(got.get("numbers"), dict) else {}
    right = [label for n, label in enumerate(shown, 1)
             if str(numbers.get(str(n)) or "").strip().lower() == label.lower()]
    return {"right": right, "ok": got.get("shows_it") is True and got.get("has_writing") is False}


def label_points(client, image: bytes, w: int, h: int, req: dict) -> tuple[dict, bool]:
    """(points proved by the read-back, the picture passed). Two placings at most."""
    labels = req["labels"]
    points = place(client, image, w, h, req, labels)
    check = read_back(client, image, req, points, labels)
    proved = {l: points[l] for l in check["right"]}
    missing = [l for l in labels if l not in proved]
    if missing and check["ok"]:
        note = ("An earlier dot for " + ", ".join(missing) + " was not on that part. Look again carefully.")
        again = place(client, image, w, h, req, missing, note)
        if again:
            second = read_back(client, image, req, {**proved, **again}, labels)
            proved = {l: {**proved, **again}[l] for l in second["right"]}
    return proved, check["ok"]


# ---------------------------------------------------------------------------
# Making one picture
# ---------------------------------------------------------------------------
def _kept(key: str) -> Optional[dict]:
    raw = _read(key[:-4] + ".json", quiet=True)      # not there yet: a request never painted
    try:
        meta = json.loads(raw) if raw else None
    except ValueError:
        return None
    return meta if isinstance(meta, dict) and meta.get("mode") in MODES else None


def _keep(key: str, image: bytes, meta: dict) -> None:
    from src.lms_agents.tools import storage
    storage.put_bytes(bucket(), key, image, content_type="image/jpeg")
    storage.put_bytes(bucket(), key[:-4] + ".json", json.dumps(meta).encode(), content_type="application/json")


def make(req: dict, band: str, *, client, image_client, may_paint) -> tuple[Optional[dict], str]:
    """(the drawing, "") or (None, why): ``why`` is a key of NOT_DRAWN. ``may_paint`` takes one from the day's limit."""
    text = prompt(req, band)
    key = store_key(text)
    meta = _kept(key)
    if meta is None:
        for attempt in range(2):
            if not may_paint():
                return None, "limit"
            with image_review(attempt) as review:
                try:
                    image, w, h = trim(_paint(image_client, text))
                except Exception as exc:  # noqa: BLE001 - one refusal of a request it then paints is common
                    log.warning("[ScienceDrawing] Sunburst could not paint (%s %s %s); %s", type(exc).__name__,
                                getattr(exc, "status_code", ""), getattr(exc, "code", ""),
                                "asking again" if attempt == 0 else "giving up")
                    if attempt == 0:
                        continue
                    return None, "failed"
                try:
                    if req["labels"]:
                        proved, ok = label_points(client, image, w, h, req)
                    else:
                        proved, ok = {}, look(client, image, req)["ok"]
                except Exception as exc:  # noqa: BLE001 - a picture nobody could check is not printed
                    log.warning("[ScienceDrawing] the picture could not be checked (%s)", type(exc).__name__)
                    return None, "failed"
                if ok:
                    mode = "picture" if not req["labels"] else "numbers" if len(proved) == len(req["labels"]) else "lines"
                    meta = {"w": w, "h": h, "mode": mode, "points": proved if mode == "numbers" else {},
                            "labels": req["labels"], "made": "sunburst"}
                    try:
                        _keep(key, image, meta)
                    except Exception as exc:  # noqa: BLE001
                        log.warning("[ScienceDrawing] the picture could not be kept (%s)", type(exc).__name__)
                        return None, "failed"
                    review.accepted = True
                    break
                log.info("[ScienceDrawing] painting %d did not pass its check; %s", attempt + 1,
                         "painting again" if attempt == 0 else "giving up")
        else:
            return None, "failed"
    return {"sig": req["sig"], "key": key, "w": int(meta["w"]), "h": int(meta["h"]), "mode": meta["mode"],
            **({"points": meta["points"]} if meta["mode"] == "numbers" else {})}, ""


# ---------------------------------------------------------------------------
# A whole sheet
# ---------------------------------------------------------------------------
def _hidden(teacher_id: Optional[str], reqs: list[dict]) -> list[dict]:
    """The requests with every student name hidden, the way a painting prompt leaves Lulia (decision 10)."""
    if not teacher_id:
        return reqs
    from src.lms_agents.tools.google_integration_sync import transaction
    from src.lms_agents.tools.roster_privacy import load_roster
    from src.lms_agents.tools.week_focus import scrub_students

    with transaction() as cur:
        roster = load_roster(cur, teacher_id)
    return [{**r, "show": scrub_students(roster.hide(r["show"])),
             "labels": [scrub_students(roster.hide(l)) for l in r["labels"]]} for r in reqs]


def _limiter(teacher_id: Optional[str]):
    if not teacher_id:
        return lambda: True
    from src.lms_agents.tools import lulia_drafts
    from src.lms_agents.tools.google_integration_sync import transaction

    def take() -> bool:
        with transaction() as cur:
            return lulia_drafts.take(cur, teacher_id, AGENT, lulia_drafts.local_today(cur, teacher_id), day_limit())
    return take


def attach(content: dict, drawings: dict[str, dict]) -> dict:
    """The content with each drawing on every visual that asked for it. Nothing else changes."""
    def put(visual):
        req = request(visual)
        made = drawings.get(signature(req)) if req else None
        return {**visual, DRAWN: made} if made and visual.get(DRAWN) != made else visual
    return _mapped(content, put) if drawings and isinstance(content, dict) else content


def carry(original: Any, revised: Any) -> Any:
    """A changed material keeps every drawing whose request did not change, from anywhere in the original."""
    found = {made["sig"]: made for v in visuals(original) if (made := drawn_of(v))}
    return attach(revised, found)


def _places(content: Any) -> dict[tuple, dict]:
    """Each question (by its number) and each slide part (by its place) that may carry a visual."""
    if not isinstance(content, dict):
        return {}
    out = {("q", q.get("question_number", i)): q for i, q in enumerate(content.get("questions") or []) if isinstance(q, dict)}
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    out.update({("t", i): t for i, t in enumerate(deck.get("teach") or []) if isinstance(t, dict)})
    if isinstance(deck.get("worked_example"), dict):
        out[("w",)] = deck["worked_example"]
    return out


def changed(original: Any, revised: Any) -> set[str]:
    """The pictures a change asked for: those on a question or slide part it wrote or rewrote. A part it left as it
    was keeps what it printed before, so an old word-bank diagram is not painted unasked."""
    before = _places(for_model(original))
    return {signature(req) for place, item in _places(for_model(revised)).items()
            if (req := request(item.get("visual"))) and before.get(place) != item}


def for_model(content: Any) -> Any:
    """The content a text model is shown: no picture's storage key or dots. ``carry`` puts them back afterwards."""
    if not isinstance(content, dict) or not any(DRAWN in v for v in visuals(content)):
        return content
    return _mapped(content, lambda v: {k: x for k, x in v.items() if k != DRAWN} if DRAWN in v else v)


def draw_sheet(content: Any, work_order: Optional[dict] = None, *, client=None, image_client=None,
               only: Optional[set[str]] = None) -> tuple[dict, dict]:
    """(the content with its pictures, a report {"wanted", "drawn", "missed": {why: n}}). Never raises: a picture
    that cannot be made is left out, and its question prints a note saying so. ``only``: the signatures a change
    asked for (``changed``); None paints every picture the material still needs."""
    if not isinstance(content, dict):
        return content, {}
    asked = [r for r in wanted(content) if only is None or r["sig"] in only]
    have = [{**request(v), "sig": made["sig"]} for v in visuals(content) if (made := drawn_of(v))]
    reqs, shared = paintings(asked, have)
    reqs = reqs[:MAX_PER_SHEET]
    shared = {sig: of for sig, of in shared.items() if of in {r["sig"] for r in reqs} | {r["sig"] for r in have}}
    if not reqs and not shared:
        return content, {}
    work_order = work_order or {}
    teacher_id = str(work_order.get("teacher_id") or "") or None
    report = {"wanted": len(reqs) + len(shared), "drawn": 0, "missed": {}}
    if not reqs:
        return _shared(content, {}, shared, have, report)
    if not image_enabled() and image_client is None:
        report["missed"]["off"] = report["wanted"]
        return content, report
    try:
        from src.lms_agents.tools.claude_client import get_client, llm_api_key
        client = client or get_client(api_key=llm_api_key())
        if image_client is None:
            image_client = get_image_client(timeout=120)
        hidden = _hidden(teacher_id, reqs)
    except Exception as exc:  # noqa: BLE001
        log.warning("[ScienceDrawing] nothing could be drawn (%s)", type(exc).__name__)
        report["missed"]["failed"] = report["wanted"]
        return content, report
    band = band_of(work_order.get("grade_level"))
    may_paint = _limiter(teacher_id)
    from src.lms_agents.tools.llm_usage import current_context
    context = {**current_context(), "agent": AGENT, "teacher_id": teacher_id}

    def one(pair):
        req, private = pair
        with usage_context(**context):
            try:
                return req["sig"], make({**private, "sig": req["sig"]}, band, client=client,
                                        image_client=image_client, may_paint=may_paint)
            except Exception as exc:  # noqa: BLE001
                log.warning("[ScienceDrawing] %s (%s)", req["sig"][:8], type(exc).__name__)
                return req["sig"], (None, "failed")

    drawings = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for sig, (made, why) in pool.map(one, zip(reqs, hidden)):
            if made:
                drawings[sig] = made
                report["drawn"] += 1
            else:
                report["missed"][why] = report["missed"].get(why, 0) + 1
    return _shared(content, drawings, shared, have, report)


def _shared(content: dict, drawings: dict[str, dict], shared: dict[str, str], have: list[dict], report: dict):
    """Give each picture that shares a painting that painting, without numbers, and attach them all."""
    kept = {v[DRAWN]["sig"]: v[DRAWN] for v in visuals(content) if drawn_of(v)}
    for sig, of in shared.items():
        made = drawings.get(of) or kept.get(of)
        if made:
            drawings[sig] = {"sig": sig, "key": made["key"], "w": made["w"], "h": made["h"], "mode": "picture"}
            report["drawn"] += 1
        else:
            report["missed"]["failed"] = report["missed"].get("failed", 0) + 1
    log.info("[ScienceDrawing] %d of %d drawn (%s)", report["drawn"], report["wanted"], report["missed"] or "none missed")
    return attach(content, drawings), report


def missing_note(report: Any) -> str:
    """One sentence for the teacher about pictures this sheet does not have, or ""."""
    missed = (report or {}).get("missed") if isinstance(report, dict) else None
    if not missed:
        return ""
    n = sum(missed.values())
    why = "limit" if "limit" in missed else "off" if "off" in missed else "failed"
    lead = "1 science picture" if n == 1 else f"{n} science pictures"
    return f"{lead} could not be drawn. " + NOT_DRAWN[why].format(q="that question" if n == 1 else "those questions")
