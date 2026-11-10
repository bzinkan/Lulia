"""House art for sheet headers (Phase 39).

The Worksheet Library's illustrations are one consistent hand: a warm, flat
children's-book style. `scripts/build_sheet_art.py` cuts each one out of its
cream square into `assets/sheet_art/<name>.webp`; this module picks the picture
that fits a sheet and hands it to the renderer as a data URI, so a stored sheet
carries its picture and prints with no network.

Choosing is deterministic and never asks a model: a short table of common K-5
topics first, then a distinctive word of a picture's own name, then a friendly
default for the subject. No folder, no picture: the header simply has none.
"""
from __future__ import annotations

import base64
import io
import re
from functools import lru_cache
from pathlib import Path

ART_DIR = Path(__file__).resolve().parents[1] / "assets" / "sheet_art"

# Phrases a teacher types, and the picture that goes with them. First match wins.
# A third item names the subjects a row belongs to: "sound" is a science topic,
# and in a reading class "beginning sounds" must not get the guitar. A row with
# subjects is skipped only when the sheet's subject is known and is another one.
TOPIC_ART: tuple[tuple, ...] = (
    (("food chain", "food web"), "food_web_meadow"),
    (("water cycle",), "water_cycle_scene"),
    (("life cycle", "butterfly", "caterpillar"), "monarch_butterfly"),
    (("community helper", "helpers"), "community_helpers"),
    (("branches of government", "government"), "branches_government"),
    (("explorer",), "explorer_sailing_ship"),
    (("weathering", "erosion", "landform"), "hillside_eroding"),
    (("solar system", "planet"), "solar_system_planets"),
    (("needs and wants", "goods and services"), "needs_wants_basket"),
    (("decomposer",), "decomposers_log"),
    (("magnet",), "horseshoe_magnet_clips"),
    (("force", "motion", "push", "pull"), "kid_pulling_wagon"),
    (("map", "globe", "continent"), "compass_globe"),
    (("plant", "seed", "garden"), "plant_healthy_pot"),
    (("habitat", "ecosystem"), "habitat_pond"),
    (("weather", "storm"), "weather_storm"),
    (("recycl", "pollution", "conservation"), "recycle_earth_care"),
    (("fossil",), "fossil_fish_stone"),
    (("sound", "vibrat"), "guitar_strings_vibrating", ("science",)),
    (("light", "shadow"), "flashlight_beam_mirror", ("science",)),
    (("shape", "solid", "cube", "geometry"), "block_tower", ("math",)),
    (("fraction", "equal part"), "baked_cake"),
    (("money", "coin"), "piggy_bank_coins"),
    (("main idea", "character", "theme", "story", "reading", "sounds", "word famil", "phonics"), "kids_reading_together"),
    (("noun", "verb", "writing", "sentence", "simile", "metaphor"), "girl_writing_journal"),
)
SUBJECT_ART = {"math": "kid_thinking_question", "ela": "kids_reading_together",
               "science": "kid_observing_magnifier", "social": "community_helpers"}
# Words in a picture's file name that say nothing about its subject.
_GENERIC = {"kid", "kids", "girl", "two", "pair", "red", "yellow", "night", "house", "field", "scene", "aerial", "distant",
            "colored", "healthy", "wilted", "street", "town", "main", "warm", "running", "friendly", "mother", "sun", "shade"}
_WORD = re.compile(r"[a-z]+")


@lru_cache(maxsize=1)
def names() -> tuple[str, ...]:
    if not ART_DIR.is_dir():
        return ()
    return tuple(sorted(p.stem for p in ART_DIR.glob("*.webp")))


def subject_key(subject) -> str:
    s = str(subject or "").lower()
    if "math" in s:
        return "math"
    if "science" in s:
        return "science"
    if "social" in s or "history" in s or "civics" in s or "geograph" in s:
        return "social"
    if "ela" in s or "english" in s or "reading" in s or "language" in s or "writing" in s:
        return "ela"
    return ""


def pick(title, topic, subject) -> str | None:
    """The picture for a sheet: its topic, else its subject, else none."""
    have = set(names())
    if not have:
        return None
    text = " " + " ".join(_WORD.findall(f"{topic or ''} {title or ''}".lower())) + " "
    key = subject_key(subject)
    for phrases, name, *only in TOPIC_ART:
        if only and key and key not in only[0]:
            continue
        if name in have and any(f" {p}" in text for p in phrases):
            return name
    words = {w for w in text.split() if len(w) >= 5}
    words |= {w[:-1] for w in words if w.endswith("s")}
    for name in names():
        tokens = [t for t in name.split("_") if len(t) >= 5 and t not in _GENERIC]
        if tokens and any(t in words for t in tokens):
            return name
    fallback = SUBJECT_ART.get(key)
    return fallback if fallback in have else None


@lru_cache(maxsize=512)
def data_uri(name: str, ink: str | None = None) -> str | None:
    """The picture as a data URI. `ink` (a hex colour) prints it in that one ink,
    the way a two-colour workbook prints its art."""
    path = ART_DIR / f"{name}.webp"
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if ink:
        try:
            from PIL import Image, ImageOps
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            gray = ImageOps.autocontrast(ImageOps.grayscale(im.convert("RGB")), cutoff=1)
            r, g, b = (int(ink.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            dark = (r * 2 // 5, g * 2 // 5, b * 2 // 5)
            mid = ((r + 255 * 2) // 3 - 30, (g + 255 * 2) // 3 - 14, (b + 255 * 2) // 3 - 10)
            one = ImageOps.colorize(gray, black=dark, white=(255, 255, 255), mid=mid).convert("RGBA")
            one.putalpha(im.getchannel("A"))
            buf = io.BytesIO()
            one.save(buf, "WEBP", quality=82)
            raw = buf.getvalue()
        except Exception:  # noqa: BLE001 - art is decoration: the colour picture still prints
            pass
    return "data:image/webp;base64," + base64.b64encode(raw).decode()


def img(name: str | None, ink: str | None = None, cls: str = "lk-art") -> str:
    uri = data_uri(name, ink) if name else None
    return f'<img class="{cls}" src="{uri}" alt="">' if uri else ""
