"""House art for sheet headers (Phase 39).

The Worksheet Library's illustrations are one consistent hand: a warm, flat
children's-book style. `scripts/build_sheet_art.py` cuts each one out of its
cream square into `assets/sheet_art/<name>.webp`; this module picks the picture
that fits a sheet and hands it to the renderer as a data URI, so a stored sheet
carries its picture and prints with no network.

Choosing is deterministic and never asks a model: a table of common K-6
topics first, then a distinctive word of a picture's own name, then one of the
subject's own pictures, chosen by the sheet's title (Phase 193), so the same
sheet always prints the same picture and two sheets seldom do. No folder, no
picture: the header simply has none.
"""
from __future__ import annotations

import base64
import hashlib
import io
import re
from functools import lru_cache
from pathlib import Path

ART_DIR = Path(__file__).resolve().parents[1] / "assets" / "sheet_art"

# Phrases a teacher types, and the picture that goes with them. First match wins.
# A third item names the subjects a row belongs to: "sound" is a science topic,
# and in a reading class "beginning sounds" must not get the guitar. A row with
# subjects is skipped only when the sheet's subject is known and is another one.
# A phrase matches the start of a word ("colon" is "colonies"); a phrase ending in
# a space is a whole word ("time " is never "times"). A row may name several
# pictures: the sheet's words choose one, as for a subject's own pictures.
M, S, E, H = ("math",), ("science",), ("ela",), ("social",)
TOPIC_ART: tuple[tuple, ...] = (
    (("food chain", "food web"), "food_web_meadow"),
    (("water cycle",), "water_cycle_scene"),
    (("rock cycle", "igneous"), "volcano_erupting", S),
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
    (("photosynth",), "plant_from_air_water", S),
    (("plant", "seed", "garden"), "plant_healthy_pot"),
    (("habitat", "ecosystem"), "habitat_pond"),
    (("weather", "storm"), "weather_storm"),
    (("recycl", "pollution", "conservation"), "recycle_earth_care"),
    (("fossil",), "fossil_fish_stone"),
    (("sound", "vibrat"), "guitar_strings_vibrating", S),
    (("light", "shadow"), "flashlight_beam_mirror", S),
    (("rock", "soil", "mineral", "sediment"), "canyon_rock_layers", S),
    (("matter", "melt", "freez", "evaporat"), "ice_cube_melting", S),
    (("mixture", "solution", "dissolv", "chemical"), "mixing_beakers", S),
    (("heat", "thermal", "temperature"), "hand_warming_fire", S),
    (("energy", "electric", "circuit", "renewable"), "wind_turbines_field", S),
    (("adaptation", "camouflage"), "moth_bark_camouflage", S),
    (("heredit", "trait", "inherit", "offspring"), "dog_mother_puppy", S),
    (("moon",), "night_sky_moon", S),
    (("star ", "stars ", "constellation"), "star_brightness_night", S),
    # Math (Phase 193): until then three rows, and 36 of 40 common topics got one picture.
    # The `math_` pictures were drawn for these rows, in the house style, with no numbers in them.
    (("fraction", "equal part", "mixed number", "numerator", "denominator"), ("baked_cake", "math_pizza_slices"), M),
    (("probabilit", "chance", "likely", "outcome"), ("math_dice", "math_marble_jar"), M),
    (("money", "coin", "dollar", "cent ", "cents ", "decimal", "profit", "budget"),
     ("piggy_bank_coins", "math_lemonade_stand"), M),
    (("volume", "prism", "cube", "rectangular solid"), "math_cube_stack", M),
    (("shape", "solid", "pyramid", "geometry", "polygon", "hexagon", "tessellat"),
     ("block_tower", "math_pattern_blocks", "math_honeycomb"), M),
    (("telling time", "elapsed", "clock", "hour", "minute", "time "), "school_bell", M),
    (("calendar",), "calendar_seasons", M),
    (("coordinate", "ordered pair", "quadrant"), "math_treasure_map", M),
    (("area", "perimeter"), "neighborhood_aerial", M),
    (("integer", "negative", "absolute value", "opposite", "below zero", "sea level"), "math_above_below_water", M),
    (("inequalit", "greater than", "less than", "compar"), "math_balance_tipped", M),
    (("equation", "expression", "variable", "equal sign", "balanc", "algebra", "unknown"), "math_balance_level", M),
    (("capacity", "liquid", "liter", "litre", "gallon", "quart", "pint", "cup "), ("water_glass", "math_measuring_cups"), M),
    (("ratio", "rate", "percent", "proportion", "recipe", "scale "), ("mixing_beakers", "math_baking_bowl"), M),
    (("number line", "skip count"), "math_hopscotch", M),
    (("pattern",), "kid_playing_drum", M),
    (("data", "line plot", "graph", "mean ", "median", "mode ", "statistic", "survey", "tally"),
     ("tomato_plants_two", "math_sunflowers_heights"), M),
    (("angle", "symmetr", "triangle", "quadrilateral", "parallel", "perpendicular", "lines "), ("kid_sketching", "math_kite"), M),
    (("measure", "length", "height", "convert", "conversion", "metric", "customary", "inch", "feet ", "foot ", "meter",
      "weight", "mass "), ("treehouse_adventure", "math_sunflowers_heights"), M),
    (("add ", "adding", "addition", "subtract", "regroup", "sum "), "bowling_ball_pins", M),
    (("divi", "quotient", "remainder", "equal group", "share", "sharing"), "math_sharing_apples", M),
    (("multipl", "factor", "multiple", "array", "product", "times "), ("math_egg_carton", "farmers_market_goods"), M),
    (("word problem",), ("math_lemonade_stand", "farmers_market_goods"), M),
    # After multiplying and dividing: "multi-digit" is a digit too.
    (("place value", "rounding", "round ", "whole number", "digit", "expanded form", "counting", "count "), "math_kid_abacus", M),
    # Reading and writing: a math "story problem" or "writing expressions" is not reading.
    (("fairy tale", "fable", "folktale", "folk tale", "myth", "legend", "fantasy", "dragon"), "dragon_storybook", E),
    (("friendly letter", "letter writ", "write a letter", "writing a letter"), "letter_in_mailbox", E),
    (("main idea", "character", "theme", "story", "reading", "sounds", "word famil", "phonics"), "kids_reading_together", E),
    (("noun", "verb", "writing", "sentence", "simile", "metaphor"), "girl_writing_journal", E),
    # Social studies: until then most history fell to the community helpers.
    (("colon", "revolution", "independence", "founding father"), "colonial_village", H),
    (("constitution", "bill of rights", "declaration", "congress"), "us_capitol_building", H),
    (("westward", "pioneer", "frontier", "oregon trail", "settler"), "pioneer_covered_wagon", H),
    (("native american", "indigenous", "first nation", "tribe", "tribal"), "native_village_longhouse", H),
    (("vote", "voting", "election", "citizen"), "voting_ballot_box", H),
    (("trade", "import", "export"), "trade_ship_goods", H),
    (("econom", "supply", "demand", "market", "producer", "consumer"), "farmers_market_goods", H),
    (("immigra", "liberty"), "statue_of_liberty", H),
    (("region",), "us_regions_map", H),
    (("ancient", "civilization", "egypt", "greece", "rome", "mesopotamia", "world"), "world_map_continents", H),
)
# When no topic fits, one of these, chosen by the sheet's title. Never the puzzled child
# (`kid_thinking_question`, the math default until Phase 193): on nearly every math sheet he
# said that math is confusing. Pictures much wider than tall print too small to join.
SUBJECT_ART: dict[str, tuple[str, ...]] = {
    "math": ("math_kid_hand_up", "math_kid_abacus", "math_pattern_blocks", "math_marble_jar", "block_tower",
             "kid_sketching", "farmers_market_goods"),
    "ela": ("kids_reading_together", "girl_writing_journal", "dragon_storybook", "treehouse_adventure"),
    "science": ("kid_observing_magnifier", "mixing_beakers", "garden_butterfly_kids", "kid_sketching"),
    "social": ("compass_globe", "world_map_continents", "community_helpers", "family_generations"),
}
# Words in a picture's file name that say nothing about its subject. "system" had put the
# solar system on "Body Systems", "cycle" the water cycle on "Rock Cycle", and "writing" a
# girl's journal on a math sheet about writing expressions.
_GENERIC = {"kid", "kids", "girl", "two", "pair", "red", "yellow", "night", "house", "field", "scene", "aerial", "distant",
            "colored", "healthy", "wilted", "street", "town", "main", "warm", "running", "friendly", "mother", "sun", "shade",
            "system", "cycle", "writing", "reading", "thinking", "question", "together"}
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


def _one_of(choices, have: set[str], text: str) -> str | None:
    """One of the pictures that exist, chosen by the sheet's words. A hash of the words,
    not Python's hash(): the same sheet gets the same picture in every process."""
    pool = [name for name in ((choices,) if isinstance(choices, str) else choices) if name in have]
    if not pool:
        return None
    seed = hashlib.sha256(text.strip().encode()).digest()
    return pool[int.from_bytes(seed[:4], "big") % len(pool)]


def pick(title, topic, subject) -> str | None:
    """The picture for a sheet: its topic, else one of its subject's, else none."""
    have = set(names())
    if not have:
        return None
    text = " " + " ".join(_WORD.findall(f"{topic or ''} {title or ''}".lower())) + " "
    key = subject_key(subject)
    for phrases, choices, *only in TOPIC_ART:
        if only and key and key not in only[0]:
            continue
        if any(f" {p}" in text for p in phrases) and (name := _one_of(choices, have, text)):
            return name
    words = {w for w in text.split() if len(w) >= 5}
    words |= {w[:-1] for w in words if w.endswith("s")}
    for name in names():
        # The math pictures are placed by their rows only: "water" or "level" on a
        # science sheet must not bring the boat or the balance.
        if name.startswith("math_"):
            continue
        tokens = [t for t in name.split("_") if len(t) >= 5 and t not in _GENERIC]
        if tokens and any(t in words for t in tokens):
            return name
    return _one_of(SUBJECT_ART.get(key, ()), have, text)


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
