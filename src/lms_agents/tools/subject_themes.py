"""A sheet's colours and title type come from what it is about (Phase 178).

Brian, 2026-12-06, showing Gemini 4 Neon's "No More Turquoise Lock-In" themes: every
sheet, guide and slide of grades 3 to 6 wore the same teal, whatever the lesson.
Six themes, taken from that suggestion, are chosen by code from the sheet's subject,
its topic and its standard codes, never by a model and never by a measurement, so a
stored sheet prints the same every time:

  specimen    Field Bio & Specimen: life science (forest green, sand, terracotta)
  atlas       Observatory & Geo Atlas: earth and space science (slate, ochre)
  blueprint   Engineering Blueprint: physical science (cobalt, signal rust)
  studio      Studio Workbook: math, and anything unnamed (charcoal, coral)
  journal     Editorial Journal: reading and writing (espresso, plum)
  archive     Archival Chronicle: social studies (bronze, parchment)

The grade still decides the page's shape (decision 34): the theme recolours a grade
look and, for grades 3 to 6, sets its title type. K-2's cut paper is its own colours.
`recolour` swaps a look's own colours for the theme's, so every rule a look already
has keeps working, and `hue` does the same for a colour a PowerPoint shape is given.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Iterable, Optional


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    primary: str        # numbers, pills, rules, the art's ink
    dark: str           # titles, the heavy rule, a dark slide
    soft: str           # pale panels behind a scaffold or a picture
    accent: str         # the second colour: a mistake to expect, a highlight
    accent_soft: str
    surface: str        # the name card, a tinted page
    muted: str          # small print
    border: str         # hairlines between questions
    night: str          # a dark slide's background
    display: str        # the title type
    font: str           # the Google Fonts family for the title type


THEMES: dict[str, Theme] = {t.id: t for t in (
    Theme("specimen", "Field Bio & Specimen", "#2D6A4F", "#1B4332", "#EAF4EE", "#C05A3B", "#FDF0EB", "#F7F5EF",
          "#52655D", "#C8D6CE", "#12261E", "'Fraunces', Georgia, serif", "Fraunces:opsz,wght@9..144,600;9..144,800"),
    Theme("atlas", "Observatory & Geo Atlas", "#1E4068", "#122742", "#EBF1F8", "#C67D24", "#FCF4E6", "#F4F6F9",
          "#516278", "#C7D3E2", "#0F1D30", "'Space Grotesk', sans-serif", "Space+Grotesk:wght@500;700"),
    Theme("blueprint", "Engineering Blueprint", "#2B4C7E", "#1A3052", "#EDF2F9", "#D95D39", "#FDF0EC", "#F5F7FA",
          "#526071", "#C5D1E0", "#142238", "'Space Grotesk', sans-serif", "Space+Grotesk:wght@500;700"),
    Theme("studio", "Studio Workbook", "#334155", "#0F172A", "#F1F5F9", "#D94E41", "#FEF2F2", "#F8FAFC",
          "#475569", "#CBD5E1", "#111827", "'Plus Jakarta Sans', sans-serif", "Plus+Jakarta+Sans:wght@600;800"),
    Theme("journal", "Editorial Journal", "#7C2D3B", "#4F1B25", "#F9EEF0", "#9A6B2F", "#FBF5EA", "#FAF6F0",
          "#6B5A50", "#DFD3C5", "#2A161B", "'Fraunces', Georgia, serif", "Fraunces:opsz,wght@9..144,600;9..144,800"),
    Theme("archive", "Archival Chronicle", "#7A522B", "#4A3018", "#F7F1E7", "#1D3557", "#EBF0F7", "#F9F5EE",
          "#66584A", "#DACDBE", "#1F1914", "'Fraunces', Georgia, serif", "Fraunces:opsz,wght@9..144,600;9..144,800"),
)}
DEFAULT = "studio"

# A science sheet's branch, from its standard codes first ("6.LS.4", "MS-ESS2-1", "5-PS1-2"), then its words.
_CODE = {"specimen": re.compile(r"(?:^|[.\-\s])LS\d?(?:[.\-\s]|$)", re.I),
         "atlas": re.compile(r"(?:^|[.\-\s])E(?:SS|S)\d?(?:[.\-\s]|$)", re.I),
         "blueprint": re.compile(r"(?:^|[.\-\s])PS\d?(?:[.\-\s]|$)", re.I)}
_WORDS = {
    "specimen": re.compile(
        r"\b(?:cells?|tissues?|organs?|organisms?|nerves?|neurons?|muscles?|blood|bones?|skin|plants?|animals?|"
        r"photosynthesis|ecosystems?|food (?:webs?|chains?)|habitats?|biomes?|genetics|genes|dna|heredity|traits?|"
        r"mitosis|bacteria|fungi|microbes?|adaptations?|body systems?|respiratory|digestive|circulatory|life cycles?|"
        r"living things|biology|life science|seeds?|flowers?|leaf|leaves|roots?|insects?|species|populations?)\b", re.I),
    "atlas": re.compile(
        r"\b(?:rocks?|minerals?|soils?|erosion|weathering|plates?|tectonics?|volcano(?:es)?|earthquakes?|fossils?|"
        r"water cycle|weather|climate|atmosphere|planets?|solar system|moon|orbits?|stars?|galax(?:y|ies)|astronomy|"
        r"earth|landforms?|glaciers?|oceans?|tides?|seasons?|sun|space|earth science)\b", re.I),
    "blueprint": re.compile(
        r"\b(?:forces?|motion|gravity|friction|energy|circuits?|electric(?:ity)?|magnets?|magnetism|waves?|sound|light|"
        r"optics|atoms?|molecules?|matter|chemicals?|reactions?|density|thermal|heat|speed|velocity|newton|"
        r"simple machines?|mass|weight|states of matter|mixtures?|solutions?|physics|chemistry|physical science)\b",
        re.I),
}
_MATH = re.compile(r"\b(?:math|mathematics|algebra|geometry|calculus|statistics|trigonometry|arithmetic)\b", re.I)
_READING = re.compile(r"\b(?:ela|english|reading|writing|literature|language arts|phonics|literacy|grammar)\b", re.I)
_SOCIAL = re.compile(r"\b(?:social|history|civics|geography|economics|government|world cultures?)\b", re.I)
_SCIENCE = re.compile(r"\b(?:science|biology|chemistry|physics|earth|life|physical|anatomy|ecology|astronomy|stem)\b",
                      re.I)


def _science(texts: str, codes: Iterable[Any]) -> Optional[str]:
    for code in codes or ():
        for key, rx in _CODE.items():
            if rx.search(str(code or "")):
                return key
    for key in ("specimen", "atlas", "blueprint"):     # life first: "energy in food chains" is life science
        if _WORDS[key].search(texts):
            return key
    return None


def pick(subject: Any = None, *texts: Any, codes: Iterable[Any] = ()) -> Theme:
    """The theme for a sheet of this subject, these words (topic, title) and these standard codes."""
    subj = " ".join(str(subject or "").split())
    words = " ".join(" ".join(str(t or "").split()) for t in texts)
    if _MATH.search(subj):
        return THEMES["studio"]
    if _READING.search(subj):
        return THEMES["journal"]
    if _SOCIAL.search(subj):
        return THEMES["archive"]
    if _SCIENCE.search(subj):
        return THEMES[_science(f"{subj} {words}", codes) or "specimen"]
    # A subject nobody named ("General"): the words may still say science; otherwise the plain studio.
    return THEMES[_science(words, codes) or DEFAULT]


def for_work_order(work_order: Any, *texts: Any) -> Theme:
    def get(key):
        return work_order.get(key) if isinstance(work_order, dict) else getattr(work_order, key, None)
    if not work_order:
        return pick(None, *texts)
    return pick(get("subject"), get("topic"), get("title"), *texts, codes=get("standards_ids") or ())


def get(theme_id: Any) -> Optional[Theme]:
    return THEMES.get(str(theme_id or ""))


# ---------------------------------------------------------------------------
# Colours: a look's own colours swapped for the theme's
# ---------------------------------------------------------------------------
def mix(colour: str, other: str, share: float) -> str:
    """`share` of the way from `colour` to `other` (both #RRGGBB)."""
    a = [int(colour.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(other.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * share):02X}" for x, y in zip(a, b))


def light(theme: Theme) -> str:
    return mix(theme.primary, "#FFFFFF", 0.42)


# The teal every grade 3-6 sheet, slide and guide wore, and what stands in for each of its colours.
TEAL_LOOK = {
    "#2F7F8C": "primary", "#2F6F78": "primary", "#12414B": "dark", "#6FB1BB": "light", "#A9D1D6": "border",
    "#DCEDEF": "soft", "#F1F8F9": "surface", "#4B5A5D": "muted", "#6B7A7D": "muted", "#D86C52": "accent",
    "#C4553F": "accent", "#FCEDE8": "accent_soft", "#34474A": "muted",
}
# The 7-9 field notes' orange and the 10-12 academic navy, in the theme's colours; their shapes stay.
FIELD_NOTES_LOOK = {"#D9622B": "primary", "#9E3F14": "dark", "#EBA27F": "light", "#F6D3C0": "border",
                    "#FCEDE4": "soft", "#FFF7F2": "surface"}
ACADEMIC_LOOK = {"#1B2A4A": "primary", "#111B30": "dark", "#5B6B8C": "light", "#C9CFDB": "border",
                 "#EEF0F4": "soft", "#F7F7F5": "surface"}


def colour_of(theme: Theme, role: str) -> str:
    return light(theme) if role == "light" else getattr(theme, role)


def recolour(text: str, theme: Optional[Theme], table: dict[str, str] = TEAL_LOOK) -> str:
    """`text` (CSS or a whole page) with each of a look's colours in `table` as the theme's; unchanged with no theme."""
    if not theme or not text:
        return text
    swap = {k.upper(): colour_of(theme, role) for k, role in table.items()}
    rx = re.compile("(?:" + "|".join(re.escape(k) for k in swap) + r")(?![0-9A-Fa-f])", re.I)
    return rx.sub(lambda m: swap[m.group(0).upper()], text)


def fonts_import(theme: Optional[Theme]) -> str:
    """The theme's title type, as an @import that must open its stylesheet."""
    if not theme:
        return ""
    return f"@import url('https://fonts.googleapis.com/css2?family={theme.font}&display=swap');"


# ---------------------------------------------------------------------------
# PowerPoint: one theme while a file is built, read where a shape takes a colour
# ---------------------------------------------------------------------------
_ACTIVE: ContextVar[Optional[Theme]] = ContextVar("lulia_subject_theme", default=None)


def use(theme: Optional[Theme]):
    """Wear `theme` while a file is built; give the token back to `done`."""
    return _ACTIVE.set(theme)


def done(token) -> None:
    _ACTIVE.reset(token)


def active() -> Optional[Theme]:
    return _ACTIVE.get()


@contextmanager
def wearing(theme: Optional[Theme]):
    """`with wearing(theme):` around building a deck, a PowerPoint, student slides or board pictures."""
    token = _ACTIVE.set(theme)
    try:
        yield theme
    finally:
        _ACTIVE.reset(token)


def worn(text: str, table: dict[str, str] = TEAL_LOOK) -> str:
    """`text` in the active theme (`recolour`); unchanged when none is worn."""
    return recolour(text, _ACTIVE.get(), table)


def hue(colour: str) -> str:
    """A colour as PowerPoint wants it (RRGGBB, no #), the teal look's own swapped for the active theme's."""
    raw = str(colour or "").lstrip("#").upper()
    theme = _ACTIVE.get()
    role = TEAL_LOOK.get(f"#{raw}") if theme else None
    return colour_of(theme, role).lstrip("#").upper() if role else raw
