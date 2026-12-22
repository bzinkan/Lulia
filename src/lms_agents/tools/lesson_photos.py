"""Photo-style pictures Sunburst paints for what students look at while they are taught (Phase 174).

Brian, 2026-12-06: "I need a better tutorial for the google slides with a photorealistic pic for each slide for the
students to look at", and the teacher guide "needs better visuals". The slides tutorial, the teaching slides and the
teacher guide's board pictures ask for pictures in words; this module paints them, checks them and keeps them.

1. Each description is painted once by Sunburst as a realistic, textbook-style picture with no writing in it. A cell or a
   tissue is shown as it looks under a classroom microscope; a past place is a reconstruction of it.
2. The judge (another model family, decision 1) looks at every picture: it must show what was asked, correctly, and have
   no writing in it. A refused request or a picture that fails is painted once more; after that there is no picture,
   and the slide or the step stands on its words. A picture nobody could check is never used.
3. The picture is kept in the generated bucket under ``photos/<hash>.jpg`` with a note beside it, so the same words never
   paint twice, and a material keeps only {key, w, h}.

A picture is an illustration, never evidence: every place that shows one says "Illustration", and no slide may call it a
real photograph or a real micrograph. Descriptions pass the teacher's class lists before Sunburst or the judge sees them
(decision 10).

Since Phase 177 a science description that names one specimen of the photo library (``specimen_photos.match``: cheek
cells, onion skin, a tissue, blood, a leaf cut across, a Paramecium, a rock) gets that real photo instead of a painting,
once the judge has looked at the photo beside the description and said it fits; the answer is kept beside the
paintings, so it is asked once. A material keeps {photo, w, h}, and every place that shows it prints the photo's credit
(``caption``) where a painting says "Illustration". A teacher who chose Lulia's standard images gets paintings as before.
"""
from __future__ import annotations

from src.lms_agents.tools.image_usage import get_image_client, image_call, image_enabled, image_review

import base64
import hashlib
import io
import json
import logging
import os
import re
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Iterable, Optional

log = logging.getLogger(__name__)

VERSION = 1                 # raise when the painting or the check changes, so a description is painted anew
PREFIX = "photos/"
AGENT = "lesson_photo"
SIZE = "1536x1024"
_KEY = re.compile(r"^photos/[0-9a-f]{32}\.jpg$")
_LONGEST = 1100
_ART_LIMIT = 300_000        # what a stored picture may be as base64 (``slide_artwork.encoded_art``)
CAPTION = "Illustration"

_STYLES = {
    "photo": ("A realistic picture for a school lesson, like a good textbook photograph: natural light, true colours, "
              "true shapes and proportions, sharp focus on the subject, and a plain, uncluttered background."),
    # A teacher who chose Lulia's standard images on Create gets them here too.
    "illustration": ("A clear, accurate educational illustration for a school lesson, like a good textbook drawing: "
                     "clean shapes, true proportions, soft flat colours and a plain background."),
}
_SUBJECT = {
    "science": " When the subject is too small to see, show it the way it looks through a classroom light microscope, "
               "stained as in a textbook micrograph.",
    "social": " For a past time or place, a realistic reconstruction of that place and period, with nothing modern in it.",
    "math": " A real-world scene where this is used. Nothing in it has to be counted or measured.",
    "ela": " A realistic scene.",
}
_NO_TEXT = (" No letters, words, numbers, labels, arrows, captions, logos or watermarks anywhere, no recognisable real "
            "person, and nothing frightening or gory: it is for children.")

_LOOK = (
    "This picture was painted for a {subject} lesson for grade {grade}. It was meant to show: {show}\n"
    "Answer three questions about it. shows_it: would a teacher of this subject say it shows that, correctly, with "
    "nothing in it that is wrong? has_writing: is there any letter, word, number or label anywhere in it? "
    "for_children: is it suitable to show children in class? Then say in a few words what is wrong, if anything.\n"
    'JSON only: {{"shows_it": true|false, "has_writing": true|false, "for_children": true|false, "problem": "..."}}'
)

_FITS = (
    "This is a real photograph of {name}, {view}. A {subject} lesson for grade {grade} asked for a picture of: {show}\n"
    "fits: would a teacher of this subject say this photo shows that: the same thing, seen the way the description "
    "asks? A different colour, angle or number of cells does not matter; a different specimen, a different view (cut "
    "across or whole, before or after something happens), or something the description needs that the photo does not "
    "show, does. Then say in a few words what does not fit, if anything.\n"
    'JSON only: {{"fits": true|false, "problem": "..."}}'
)

_ARTS: "OrderedDict[str, str]" = OrderedDict()     # the pictures read lately, as base64
_ARTS_KEPT = 128


def bucket() -> str:
    return os.environ.get("S3_BUCKET_GENERATED", "lulia-generated")


def day_limit() -> int:
    try:
        return int(os.environ.get("LESSON_PHOTO_DAILY_LIMIT") or 120)
    except ValueError:
        return 120


def kind_of(subject: Any) -> str:
    """science, social, math or ela, from a class's subject."""
    from src.lms_agents.tools.class_fit import subject_kind

    kind = subject_kind(str(subject or ""))
    return kind if kind in ("science", "social", "math") else "ela"


def description(value: Any) -> str:
    """A description Sunburst can paint from: 16 to 320 characters of plain words."""
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if 16 <= len(text) <= 320 else ""


def style_of(work_order: Optional[dict]) -> str:
    """photo, unless the teacher chose Lulia's standard images for these slides on Create."""
    return "illustration" if (work_order or {}).get("slide_image_style") == "standard" else "photo"


def prompt(show: str, subject: Any, style: str = "photo") -> str:
    return f"{_STYLES.get(style, _STYLES['photo'])}{_SUBJECT[kind_of(subject)]} The picture shows: {show.rstrip('.')}.{_NO_TEXT}"


def store_key(text: str) -> str:
    return PREFIX + hashlib.sha256(f"{VERSION}|{text}".encode()).hexdigest()[:32] + ".jpg"


def made_of(value: Any) -> Optional[dict]:
    """A stored picture as a material keeps it ({key, w, h}, or a library photo's {photo, w, h}), or None."""
    if isinstance(value, dict) and value.get("photo"):
        from src.lms_agents.tools import specimen_photos
        if not specimen_photos.is_id(value["photo"]):
            return None
        w, h = specimen_photos.size(value["photo"])
        return {"photo": value["photo"], "w": w, "h": h}
    if not isinstance(value, dict) or not isinstance(value.get("key"), str) or not _KEY.fullmatch(value["key"]):
        return None
    try:
        w, h = int(value.get("w")), int(value.get("h"))
    except (TypeError, ValueError):
        return None
    return {"key": value["key"], "w": w, "h": h} if 0 < w <= 4000 and 0 < h <= 4000 else None


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
def _read(key: str, *, quiet: bool = False) -> Optional[bytes]:
    from src.lms_agents.tools import storage
    buf = io.BytesIO()
    try:
        storage.get_to_fileobj(bucket(), key, buf)
    except Exception as exc:  # noqa: BLE001 - a picture that cannot be read is a picture not shown
        if not quiet:
            log.warning("[LessonPhoto] %s could not be read (%s)", key, type(exc).__name__)
        return None
    return buf.getvalue() or None


def is_photo(made: Any) -> bool:
    return bool((made_of(made) or {}).get("photo"))


def caption(made: Any) -> str:
    """What prints under a picture: a library photo's credit, else "Illustration" (a painting is never a photograph)."""
    made = made_of(made)
    if made and made.get("photo"):
        from src.lms_agents.tools import specimen_photos
        return specimen_photos.credit(made["photo"]) or CAPTION
    return CAPTION


def art(made: Any) -> str:
    """The picture as base64 JPEG, for a slide or a page, or "" when it cannot be read."""
    made = made_of(made)
    if not made:
        return ""
    if made.get("photo"):
        from src.lms_agents.tools import specimen_photos
        code = specimen_photos.b64(made["photo"]) if specimen_photos.credit(made["photo"]) else ""
        return code if len(code) <= _ART_LIMIT else ""
    key = made["key"]
    if key in _ARTS:
        _ARTS.move_to_end(key)
        return _ARTS[key]
    raw = _read(key)
    code = base64.b64encode(raw).decode("ascii") if raw and raw[:3] == b"\xff\xd8\xff" else ""
    if not code or len(code) > _ART_LIMIT:
        return ""
    _ARTS[key] = code
    while len(_ARTS) > _ARTS_KEPT:
        _ARTS.popitem(last=False)
    return code


def _kept(key: str) -> Optional[dict]:
    raw = _read(key[:-4] + ".json", quiet=True)
    try:
        meta = json.loads(raw) if raw else None
    except ValueError:
        return None
    return made_of({"key": key, **meta}) if isinstance(meta, dict) else None


def _keep(key: str, image: bytes, meta: dict) -> None:
    from src.lms_agents.tools import storage
    storage.put_bytes(bucket(), key, image, content_type="image/jpeg")
    storage.put_bytes(bucket(), key[:-4] + ".json", json.dumps(meta).encode(), content_type="application/json")


def shrink(raw: bytes) -> tuple[bytes, int, int]:
    """The painting at most _LONGEST px across, as a JPEG small enough to put in a slide or a page."""
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as image:
        image = image.convert("RGB")
        image.thumbnail((_LONGEST, _LONGEST))
        for quality in (84, 76, 66, 56):
            out = io.BytesIO()
            image.save(out, format="JPEG", quality=quality, optimize=True)
            if len(base64.b64encode(out.getvalue())) <= _ART_LIMIT:
                break
        return out.getvalue(), image.width, image.height


# ---------------------------------------------------------------------------
# Painting and checking
# ---------------------------------------------------------------------------
def _paint(image_client, text: str) -> bytes:
    from src.lms_agents.tools import slide_artwork

    result = image_call(image_client.images.generate, "image_generate", model=slide_artwork.MODEL, n=1, size=SIZE, quality="high", prompt=text)
    return base64.b64decode(result.data[0].b64_json)


def look(client, image: bytes, show: str, subject: Any, grade: Any) -> dict:
    """The judge's word on one picture."""
    from src.lms_agents.tools import science_drawings

    _, judge = science_drawings._models()
    got = science_drawings._ask(client, judge, image, _LOOK.format(
        subject=str(subject or "school"), grade=str(grade or "school"), show=show)) or {}
    ok = got.get("shows_it") is True and got.get("has_writing") is False and got.get("for_children") is not False
    return {"ok": ok, "problem": " ".join(str(got.get("problem") or "").split())[:200]}


def make(show: str, subject: Any, grade: Any, *, client, image_client, may_paint, style: str = "photo") -> Optional[dict]:
    """{key, w, h} of a checked picture of ``show``, or None. ``may_paint`` takes one from the day's limit."""
    text = prompt(show, subject, style)
    key = store_key(text)
    if kept := _kept(key):
        return kept
    for attempt in range(2):
        if not may_paint():
            log.info("[LessonPhoto] the day's limit is reached")
            return None
        with image_review(attempt) as review:
            try:
                image, w, h = shrink(_paint(image_client, text))
            except Exception as exc:  # noqa: BLE001 - one refusal of a request it then paints is common
                log.warning("[LessonPhoto] Sunburst could not paint (%s %s %s); %s", type(exc).__name__,
                            getattr(exc, "status_code", ""), getattr(exc, "code", ""), "asking again" if attempt == 0 else "giving up")
                continue
            try:
                verdict = look(client, image, show, subject, grade)
            except Exception as exc:  # noqa: BLE001 - a picture nobody could check is not used
                log.warning("[LessonPhoto] the picture could not be checked (%s)", type(exc).__name__)
                return None
            if verdict["ok"]:
                made = {"key": key, "w": w, "h": h}
                try:
                    _keep(key, image, {"w": w, "h": h, "made": "sunburst", "subject": kind_of(subject)})
                except Exception as exc:  # noqa: BLE001
                    log.warning("[LessonPhoto] the picture could not be kept (%s)", type(exc).__name__)
                    return None
                review.accepted = True
                return made
            log.info("[LessonPhoto] painting %d did not pass its check (%s); %s", attempt + 1, verdict["problem"],
                     "painting again" if attempt == 0 else "giving up")
    return None


def fits(client, photo: str, show: str, subject: Any, grade: Any) -> Optional[dict]:
    """The judge's word on whether a library photo is the picture a description asks for: {fits, problem}, or None
    when it gave none."""
    from src.lms_agents.tools import science_drawings, specimen_photos

    entry = specimen_photos.get(photo)
    if not entry:
        return None
    _, judge = science_drawings._models()
    got = science_drawings._ask(client, judge, specimen_photos.raw(photo), _FITS.format(
        name=entry["name"].lower(), view=entry["view"], subject=str(subject or "school"), grade=str(grade or "school"),
        show=show)) or {}
    if not isinstance(got.get("fits"), bool):
        return None
    return {"fits": got["fits"], "problem": " ".join(str(got.get("problem") or "").split())[:200]}


def library_photo(show: str, subject: Any, grade: Any, *, client, style: str = "photo") -> Optional[dict]:
    """{photo, w, h} when a science description names one photo of the library and the judge says that photo fits
    it, else None (it is painted as before). The judge's answer is kept, so it is asked once."""
    from src.lms_agents.tools import specimen_photos

    if style != "photo" or kind_of(subject) != "science":
        return None
    photo = specimen_photos.match(show)
    if not photo:
        return None
    key = store_key(f"specimen|{photo}|{show}")[:-4] + ".json"
    raw = _read(key, quiet=True)
    try:
        meta = json.loads(raw) if raw else None
    except ValueError:
        meta = None
    if not isinstance(meta, dict) or meta.get("photo") != photo or not isinstance(meta.get("fits"), bool):
        try:
            verdict = fits(client, photo, show, subject, grade)
        except Exception as exc:  # noqa: BLE001 - a photo nobody could check is not used
            log.warning("[LessonPhoto] the photo could not be checked (%s)", type(exc).__name__)
            return None
        if verdict is None:
            return None
        meta = {"photo": photo, **verdict}
        try:
            from src.lms_agents.tools import storage
            storage.put_bytes(bucket(), key, json.dumps(meta).encode(), content_type="application/json")
        except Exception as exc:  # noqa: BLE001 - asked again next time
            log.warning("[LessonPhoto] the photo's check could not be kept (%s)", type(exc).__name__)
    if meta["fits"] is not True:
        log.info("[LessonPhoto] the %s photo does not fit (%s); painting", photo, meta.get("problem") or "")
        return None
    return made_of({"photo": photo})


def _hidden(teacher_id: Optional[str], shows: list[str]) -> list[str]:
    """The descriptions with every student name hidden (decision 10)."""
    if not teacher_id:
        return shows
    from src.lms_agents.tools.google_integration_sync import transaction
    from src.lms_agents.tools.roster_privacy import load_roster
    from src.lms_agents.tools.week_focus import scrub_students

    with transaction() as cur:
        roster = load_roster(cur, teacher_id)
    return [scrub_students(roster.hide(show)) for show in shows]


def _limiter(teacher_id: Optional[str]):
    if not teacher_id:
        return lambda: True
    from src.lms_agents.tools import lulia_drafts
    from src.lms_agents.tools.google_integration_sync import transaction

    def take() -> bool:
        with transaction() as cur:
            return lulia_drafts.take(cur, teacher_id, AGENT, lulia_drafts.local_today(cur, teacher_id), day_limit())
    return take


def paint(shows: Iterable[Any], *, teacher_id: Optional[str], subject: Any, grade: Any = None, style: str = "photo",
          client=None, image_client=None, library_only: bool = False) -> dict[str, dict]:
    """{description: {key, w, h}} for each description that could be painted and passed its check, painted at the
    same time, or {description: {photo, w, h}} where a real photo of the library fits it (``library_photo``). A
    description that could not be made is left out."""
    from src.lms_agents.tools import specimen_photos

    wanted = list(dict.fromkeys(d for d in (description(s) for s in shows) if d))
    if not wanted:
        return {}
    photos_possible = style == "photo" and kind_of(subject) == "science" and any(specimen_photos.match(d) for d in wanted)
    if library_only and not photos_possible:
        return {}
    if image_client is None and not library_only:
        if image_enabled():
            image_client = get_image_client(timeout=120)
        elif not photos_possible:
            return {}
    if client is None:
        from src.lms_agents.tools.claude_client import get_client, llm_api_key
        if not llm_api_key():
            return {}
        client = get_client(api_key=llm_api_key())
    from src.lms_agents.tools.llm_usage import current_context, usage_context
    context = {**current_context(), "agent": AGENT, "teacher_id": teacher_id}

    hidden = _hidden(teacher_id, wanted)
    may_paint = _limiter(teacher_id)

    def one(show: str) -> Optional[dict]:
        try:
            with usage_context(**context):
                if photo := library_photo(show, subject, grade, client=client, style=style):
                    return photo
                if image_client is None or library_only:
                    return None
                return make(show, subject, grade, client=client, image_client=image_client, may_paint=may_paint,
                            style=style)
        except Exception as exc:  # noqa: BLE001 - one picture never stops the rest
            log.warning("[LessonPhoto] a picture failed (%s)", type(exc).__name__)
            return None

    with ThreadPoolExecutor(max_workers=min(6, len(hidden))) as pool:
        made = list(pool.map(one, hidden))
    out = {show: m for show, m in zip(wanted, made) if m}
    log.info("[LessonPhoto] %d of %d pictures made, %d of them library photos", len(out), len(wanted),
             sum(1 for m in out.values() if m.get("photo")))
    return out
