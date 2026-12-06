"""
Diagram library: unlabelled science line drawings (a plant cell, the parts of a
flowering plant, the water cycle, the layers of the Earth) that a
`labeled_diagram` visual draws when its `subject` names one.

The drawings were made OFFLINE with the OpenAI Images API by
scripts/build_diagram_library.py, looked at by a person, and kept as files in
src/lms_agents/assets/diagrams/. The model was asked for no text at all. Each
drawing's entry in `manifest.json` lists its parts with an (x, y) anchor in
the drawing's own pixels, placed by hand from the picture; the visual renderer
draws the numbered callouts, leader lines and labels over it in SVG, so a
label is always spelled the way the content JSON spells it and always agrees
with the answer key.

At render time this module only reads files: no model and no network call, so
a stored sheet re-renders the same. A subject that is not in the library, a
label that names no part of the drawing, a missing file or a file whose hash
does not match the manifest all return None, and the caller keeps the word-bank
task it printed before the library existed.

manifest.json:

    {"diagrams": {
       "plant_cell": {
         "title": "plant cell",                 # the subject a sheet names
         "aliases": ["plant cell", "parts of a plant cell", ...],
         "file": "plant_cell.png", "width": 900, "height": 600, "sha256": "...",
         "made_with": {"model": ..., "quality": ..., "cost_usd": ..., "date": ...},
         "parts": {
           "nucleus": {"anchor": [412, 288], "side": "right", "aliases": ["nuclei"]},
           ...
         }}}}

`side` is the side of the drawing the part's callout goes to (left or right);
anchors are pixels of the kept PNG, origin top left. Optional per drawing:

    "box": [380, 300]       the largest size it is drawn at, CSS px (default
                            340 x 300; a detailed drawing gets more room)
    "colour": {"file": "plant_cell.colour.png", "sha256": "...", "made_with": {...}}
                            the same drawing coloured in by the Images edit
                            endpoint from the same draft, kept only when its
                            lines stayed within 3 px, so the anchors fit it
                            too. Drawn as a hidden second layer that a page
                            look or a slide deck switches on; the ink layer
                            is what a sheet prints.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import struct
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "diagrams"
MANIFEST_NAME = "manifest.json"
SIDES = ("left", "right")

_ARTICLES = {"a", "an", "the"}
_NOISE = {"diagram", "labeled", "labelled", "picture", "drawing", "model"}


# ---------------------------------------------------------------------------
# Reading and writing the manifest (the build script uses these)
# ---------------------------------------------------------------------------

def read_manifest_file() -> dict:
    """The manifest as stored, or an empty one when there is none."""
    path = ASSET_DIR / MANIFEST_NAME
    if not path.exists():
        return {"diagrams": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("diagrams", {})
    return data


def write_manifest_file(manifest: dict) -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest, indent=1, ensure_ascii=False) + "\n"
    # One line per anchor: "anchor": [412, 288]
    text = re.sub(r'"anchor": \[\s*([-\d.]+),\s*([-\d.]+)\s*\]', r'"anchor": [\1, \2]', text)
    (ASSET_DIR / MANIFEST_NAME).write_text(text, encoding="utf-8")
    clear_cache()


def clear_cache() -> None:
    _library.cache_clear()
    _data_uri.cache_clear()


# ---------------------------------------------------------------------------
# Matching words
# ---------------------------------------------------------------------------

def _singular(word: str) -> str:
    if len(word) <= 3 or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("ves"):
        return word[:-3] + "f"
    if word.endswith("s"):
        return word[:-1]
    return word


def normalize(text) -> str:
    """A subject or label reduced for matching: lower case, no punctuation, no
    articles, no "diagram" / "labeled", a leading "parts of" dropped, the last
    word singular. "The Parts of a Plant Cell (diagram)" -> "plant cell",
    "Earth's layers" -> "earth layer"."""
    t = str(text or "").lower().replace("’", "'")
    t = re.sub(r"'s\b", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    words = [w for w in t.split() if w not in _ARTICLES and w not in _NOISE]
    while len(words) > 2 and words[0] in ("part", "parts") and words[1] == "of":
        words = words[2:]
    if words:
        words[-1] = _singular(words[-1])
    return " ".join(words)


# ---------------------------------------------------------------------------
# The library as the renderer sees it
# ---------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _library(asset_dir: str) -> tuple[dict, dict]:
    """(entries by id, id by normalized subject). Entries with a problem are
    left out, so the renderer falls back for them. Keyed on the asset folder
    so a test that points ASSET_DIR elsewhere gets its own copy."""
    try:
        manifest = read_manifest_file()
    except (OSError, ValueError) as exc:
        log.warning("[DiagramLibrary] manifest unreadable: %s", exc)
        return {}, {}
    entries: dict = {}
    names: dict = {}
    for did, entry in (manifest.get("diagrams") or {}).items():
        problems = _entry_problems(did, entry, check_file=False)
        if problems:
            log.warning("[DiagramLibrary] %s left out: %s", did, "; ".join(problems))
            continue
        entries[did] = entry
        for name in [entry.get("title", ""), *(entry.get("aliases") or [])]:
            key = normalize(name)
            if key:
                names.setdefault(key, did)
    return entries, names


def _current() -> tuple[dict, dict]:
    return _library(str(ASSET_DIR))


def subjects() -> list[str]:
    """The subjects the library can draw, as a sheet would name them."""
    entries, _ = _current()
    return sorted(e.get("title", did) for did, e in entries.items())


def labeling_guide() -> str:
    """Supported subject titles and part names for the drawing prompt."""
    entries, _ = _current()
    rows = []
    for entry in sorted(entries.values(), key=lambda item: item["title"]):
        title = entry["title"]
        if entry.get("parts") and plan(title, []):
            rows.append(f'{title}: {", ".join(entry["parts"])}')
    return "\n".join(rows)


def find(subject) -> str | None:
    """The id of the library drawing a subject names, or None."""
    _, names = _current()
    return names.get(normalize(subject))


def part_for(diagram_id: str, label) -> str | None:
    """The part of a drawing a label names (by part name or alias), or None."""
    entries, _ = _current()
    entry = entries.get(diagram_id) or {}
    key = normalize(label)
    if not key:
        return None
    for name, part in (entry.get("parts") or {}).items():
        if key == normalize(name) or key in {normalize(a) for a in part.get("aliases") or []}:
            return name
    return None


@lru_cache(maxsize=16)
def _data_uri(path: str, sha256: str) -> str | None:
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if hashlib.sha256(data).hexdigest() != sha256:
        log.warning("[DiagramLibrary] %s does not match its manifest hash; not drawn", path)
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def plan(subject, labels) -> dict | None:
    """What to draw for a labeled_diagram, or None for the word-bank fallback.

    {"id", "title", "uri", "width", "height",
     "callouts": [{"n": 1, "label": <the label as given>, "part": <part name>,
                   "x": .., "y": .., "side": "left" | "right"}, ...]}

    Callouts are numbered in the order of `labels` (the order the key lists
    them). Every label must name a different part of the drawing; one that
    does not, or two that name the same part, and the whole visual falls back,
    because a number with nothing to point at would be a question the student
    cannot answer. No labels draws the drawing with no callouts."""
    did = find(subject)
    if not did:
        return None
    entries, _ = _current()
    entry = entries[did]
    uri = _data_uri(str(ASSET_DIR / entry["file"]), entry["sha256"])
    if not uri:
        return None
    callouts = []
    used: set[str] = set()
    for n, label in enumerate(labels or [], 1):
        part = part_for(did, label)
        if part is None or part in used:
            return None
        used.add(part)
        spec = entry["parts"][part]
        x, y = spec["anchor"]
        callouts.append({"n": n, "label": str(label), "part": part, "x": float(x), "y": float(y),
                         "side": spec.get("side") or ("left" if x < entry["width"] / 2 else "right")})
    colour = entry.get("colour") or {}
    colour_uri = _data_uri(str(ASSET_DIR / colour["file"]), colour["sha256"]) if colour.get("file") else None
    box = entry.get("box")
    return {"id": did, "title": entry.get("title", did), "uri": uri, "colour_uri": colour_uri,
            "width": int(entry["width"]), "height": int(entry["height"]),
            "box": (float(box[0]), float(box[1])) if isinstance(box, (list, tuple)) and len(box) == 2 else None,
            "callouts": callouts}


# ---------------------------------------------------------------------------
# Checks (tests and the build script)
# ---------------------------------------------------------------------------

def _png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def _entry_problems(did: str, entry: dict, check_file: bool = True) -> list[str]:
    problems = []
    for key in ("title", "file", "width", "height", "sha256"):
        if not entry.get(key):
            problems.append(f"{did}: no {key}")
    if problems:
        return problems
    w, h = int(entry["width"]), int(entry["height"])
    if check_file:
        path = ASSET_DIR / entry["file"]
        if not path.exists():
            problems.append(f"{did}: {entry['file']} missing")
        else:
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                problems.append(f"{did}: {entry['file']} does not match its sha256")
            if _png_size(data) != (w, h):
                problems.append(f"{did}: {entry['file']} is {_png_size(data)}, manifest says {(w, h)}")
        colour = entry.get("colour") or {}
        if colour:
            cpath = ASSET_DIR / str(colour.get("file") or "")
            if not colour.get("file") or not cpath.exists():
                problems.append(f"{did}: colour file {colour.get('file')} missing")
            else:
                cdata = cpath.read_bytes()
                if hashlib.sha256(cdata).hexdigest() != colour.get("sha256"):
                    problems.append(f"{did}: {colour['file']} does not match its sha256")
                if _png_size(cdata) != (w, h):
                    problems.append(f"{did}: {colour['file']} is {_png_size(cdata)}, the drawing is {(w, h)}")
    seen: dict[str, str] = {}
    for name, part in (entry.get("parts") or {}).items():
        anchor = part.get("anchor")
        if not (isinstance(anchor, (list, tuple)) and len(anchor) == 2
                and 0 <= anchor[0] <= w and 0 <= anchor[1] <= h):
            problems.append(f"{did}/{name}: anchor {anchor} is not inside {w}x{h}")
        if part.get("side") not in (None, *SIDES):
            problems.append(f"{did}/{name}: side {part.get('side')!r}")
        for word in [name, *(part.get("aliases") or [])]:
            key = normalize(word)
            if key in seen and seen[key] != name:
                problems.append(f"{did}: {word!r} names both {seen[key]} and {name}")
            seen[key] = name
    return problems


def check_manifest(manifest: dict | None = None) -> list[str]:
    """Every problem with the manifest and its files; empty when it is sound.
    A subject name used by two drawings is a problem too."""
    manifest = manifest if manifest is not None else read_manifest_file()
    problems: list[str] = []
    owner: dict[str, str] = {}
    for did, entry in (manifest.get("diagrams") or {}).items():
        problems += _entry_problems(did, entry)
        for name in [entry.get("title", ""), *(entry.get("aliases") or [])]:
            key = normalize(name)
            if key in owner and owner[key] != did:
                problems.append(f"subject {name!r} names both {owner[key]} and {did}")
            owner[key] = did
    return problems
