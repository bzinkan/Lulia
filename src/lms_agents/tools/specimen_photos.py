"""Real photographs of the specimens a science class looks at most (Phase 177).

Brian, 2026-12-06 ("Start item 4", the real-photo library from the Astra 6.2 analysis): cheek cells, onion skin, the
main tissues, blood, a leaf cut across, pond life and a few rocks are things students should see as they really are,
not as a painting. A small library of photographs, chosen once by a person like the science diagrams (Phase 48), is kept
in the repo under ``src/lms_agents/assets/specimens/``:

- ``<id>.jpg``      the photo, cropped and resized once by ``scripts/build_specimen_library.py``
- ``manifest.json`` what each one is and shows, the words that name it, and its credit
- ``README.md``     the full credits, for a person

Only photos Lulia may use in a product it sells are kept: public domain or CC0 first, CC BY with its credit, and nothing
share-alike, non-commercial or no-derivatives (``licence_ok``). Every photo prints with its credit wherever it prints
(``credit``), and a photo whose credit is incomplete, whose licence is not allowed, or whose file does not match its hash
is never used (``library``).

At render time this module only reads files: no model and no network call. A sheet prints the grey copy (``ink``),
made here from the colour photo, so it survives a copier; a screen and the full colour look show the colour.

manifest.json:

    {"specimens": {
       "cheek_cells": {
         "name": "Cheek cells",                    # what a teacher and a writer call it
         "kind": "microscope" | "rock" | "mineral",
         "view": "under a microscope, stained blue",
         "shows": "...",                            # what a student can see in it, written by a person who looked
         "match": ["cheek cell", ...],              # words that name exactly this specimen
         "topics": ["cell", "cells", ...],          # words that make it worth offering to a week
         "ink": "grey" | "red" | "light",           # how the print copy is made ("red" keeps red cells light,
                                                    # "light" lifts the middle greys of a darkly stained cell)
         "file": "cheek_cells.jpg", "w": 1000, "h": 750, "sha256": "...",
         "credit": {"title": "...", "author": "...", "short_author": "...", "licence": "CC BY 4.0",
                    "licence_url": "...", "page": "https://commons.wikimedia.org/wiki/File:...",
                    "source": "Wikimedia Commons", "changes": "cropped and resized"}}}}
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Optional

log = logging.getLogger(__name__)

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "specimens"
MANIFEST_NAME = "manifest.json"
KINDS = ("microscope", "rock", "mineral")
INKS = ("grey", "red", "light")
LIGHT_GAMMA = 0.5        # "light": the middle greys lifted, so a nucleus shows inside a dark-stained cell
CREDIT_FIELDS = ("title", "author", "short_author", "licence", "licence_url", "page", "source", "changes")
OFFER_LIMIT = 16

# Licences a photo sold inside Lulia may carry: public domain, CC0, or CC BY (with its credit). Never share-alike,
# non-commercial or no-derivatives, and never GFDL.
_ALLOWED = re.compile(r"^(?:CC0(?: 1\.0)?|Public domain|PD|CC BY [1-4]\.0)$", re.I)
_REFUSED = re.compile(r"\bSA\b|\bNC\b|\bND\b|share|non-?commercial|no.?deriv|GFDL", re.I)
# A description that asks for a drawing of a thing, not the thing itself, is painted as before.
# A picture with people in it is a scene, not a specimen; "a person's cheek" or "a student's blood" is still the
# specimen, so a possessive does not count.
_NOT_A_PHOTO = re.compile(r"\b(?:diagram|model|cartoon|drawing|drawn|sketch|labell?ed|cutaway|cut-away|illustration|"
                          r"infographic|chart|map|scene|compare|compared|comparison|before and after|versus|vs)\b|"
                          r"\b(?:students?|teachers?|people|persons?|child|children)\b(?!['\u2019]s\b)", re.I)


def licence_ok(licence: Any) -> bool:
    text = " ".join(str(licence or "").split())
    return bool(_ALLOWED.match(text)) and not _REFUSED.search(text)


def _norm(text: Any) -> str:
    """Lower case, one space, letters and digits only, so "Cross-section" and "cross section" read the same."""
    return " " + re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip() + " "


# ---------------------------------------------------------------------------
# The library
# ---------------------------------------------------------------------------
def read_manifest_file() -> dict:
    path = ASSET_DIR / MANIFEST_NAME
    if not path.exists():
        return {"specimens": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("specimens", {})
    return data


def problems(pid: str, entry: Any, *, check_file: bool = True) -> list[str]:
    """What stops a library entry from being used ([] when nothing does). The build script and the tests ask too."""
    if not isinstance(entry, dict):
        return [f"{pid}: not an entry"]
    out = []
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", pid or ""):
        out.append(f"{pid}: id is not lower_snake_case")
    for field in ("name", "view", "shows", "file"):
        if not str(entry.get(field) or "").strip():
            out.append(f"{pid}: no {field}")
    if entry.get("kind") not in KINDS:
        out.append(f"{pid}: kind {entry.get('kind')!r}")
    if entry.get("ink") not in INKS:
        out.append(f"{pid}: ink {entry.get('ink')!r}")
    if not entry.get("match") or not all(isinstance(m, str) and m.strip() for m in entry.get("match") or []):
        out.append(f"{pid}: no words name it")
    credit = entry.get("credit") if isinstance(entry.get("credit"), dict) else {}
    for field in CREDIT_FIELDS:
        if not str(credit.get(field) or "").strip():
            out.append(f"{pid}: credit has no {field}")
    if credit and not licence_ok(credit.get("licence")):
        out.append(f"{pid}: licence {credit.get('licence')!r} is not one Lulia may use")
    for field in ("licence_url", "page"):
        if credit.get(field) and not str(credit[field]).startswith(("https://", "http://creativecommons.org/")):
            out.append(f"{pid}: credit {field} is not a web address")
    try:
        w, h = int(entry.get("w")), int(entry.get("h"))
        if not (100 <= w <= 2000 and 100 <= h <= 2000):
            out.append(f"{pid}: size {w}x{h}")
    except (TypeError, ValueError):
        out.append(f"{pid}: no size")
    if check_file and entry.get("file"):
        path = ASSET_DIR / str(entry["file"])
        if path.parent != ASSET_DIR or not path.exists():
            out.append(f"{pid}: file {entry['file']} is missing")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("sha256"):
            out.append(f"{pid}: file {entry['file']} does not match its hash")
    return out


@lru_cache(maxsize=1)
def library() -> dict:
    """{id: entry} for every photo that may be used. One that may not is left out and logged."""
    try:
        entries = read_manifest_file().get("specimens") or {}
    except (OSError, ValueError) as exc:
        log.warning("[SpecimenPhotos] the manifest could not be read (%s)", type(exc).__name__)
        return {}
    out = {}
    for pid, entry in entries.items():
        wrong = problems(pid, entry)
        if wrong:
            log.warning("[SpecimenPhotos] %s is not used: %s", pid, "; ".join(wrong))
            continue
        out[pid] = entry
    return out


def ids() -> list[str]:
    return list(library())


def get(pid: Any) -> Optional[dict]:
    return library().get(str(pid or "")) if isinstance(pid, str) else None


def is_id(pid: Any) -> bool:
    return get(pid) is not None


def size(pid: str) -> tuple[int, int]:
    entry = get(pid) or {}
    return int(entry.get("w") or 0), int(entry.get("h") or 0)


# ---------------------------------------------------------------------------
# The pictures
# ---------------------------------------------------------------------------
@lru_cache(maxsize=64)
def _colour(pid: str) -> bytes:
    entry = get(pid)
    if not entry:
        return b""
    try:
        return (ASSET_DIR / entry["file"]).read_bytes()
    except OSError as exc:
        log.warning("[SpecimenPhotos] %s could not be read (%s)", pid, type(exc).__name__)
        return b""


def make_ink(raw: bytes, mode: str = "grey") -> bytes:
    """The print copy of a colour photo: grey, its contrast stretched and its edges a little sharper, so a copier keeps
    what a student must see. "red" takes the red channel instead, which keeps red-stained cells light and the purple
    nuclei dark (a blood smear in plain grey turns into one flat grey). "light" lifts the middle greys, because a cell
    stained deep blue or purple prints nearly black in plain grey and hides the nucleus a question asks about."""
    from PIL import Image, ImageFilter, ImageOps

    with Image.open(io.BytesIO(raw)) as im:
        im = im.convert("RGB")
        grey = im.getchannel("R") if mode == "red" else ImageOps.grayscale(im)
        grey = ImageOps.autocontrast(grey, cutoff=1)
        if mode == "light":
            grey = grey.point(lambda v: round(255 * (v / 255) ** LIGHT_GAMMA))
        grey = grey.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=3))
        out = io.BytesIO()
        grey.save(out, format="JPEG", quality=84, optimize=True)
        return out.getvalue()


@lru_cache(maxsize=64)
def _ink(pid: str) -> bytes:
    raw = _colour(pid)
    if not raw:
        return b""
    try:
        return make_ink(raw, (get(pid) or {}).get("ink") or "grey")
    except Exception as exc:  # noqa: BLE001 - a photo without its print copy prints in colour
        log.warning("[SpecimenPhotos] %s: no print copy (%s)", pid, type(exc).__name__)
        return raw


def raw(pid: Any, *, ink: bool = False) -> bytes:
    """The photo as JPEG bytes: the colour photo, or with ``ink`` the grey copy a sheet prints. b"" when it is not
    in the library."""
    if not is_id(pid):
        return b""
    return _ink(pid) if ink else _colour(pid)


def b64(pid: Any, *, ink: bool = False) -> str:
    data = raw(pid, ink=ink)
    return base64.b64encode(data).decode("ascii") if data else ""


def uri(pid: Any, *, ink: bool = False) -> str:
    code = b64(pid, ink=ink)
    return f"data:image/jpeg;base64,{code}" if code else ""


# ---------------------------------------------------------------------------
# Credits: printed with every photo, wherever it prints
# ---------------------------------------------------------------------------
def credit(pid: Any) -> str:
    """The line printed under a photo: "Photo: James St. John, CC BY 2.0". "" for anything not in the library."""
    entry = get(pid)
    if not entry:
        return ""
    c = entry["credit"]
    return f"Photo: {c['short_author']}, {c['licence']}"


def full_credit(pid: Any) -> str:
    """Title, author, source, licence and what was changed, with their web addresses, for notes and credit pages."""
    entry = get(pid)
    if not entry:
        return ""
    c = entry["credit"]
    return (f"{entry['name']}: “{c['title']}” by {c['author']}, {c['licence']} ({c['licence_url']}), "
            f"from {c['source']} ({c['page']}); {c['changes']}.")


def credits_line(pids: Iterable[Any]) -> str:
    """One line for several photos: "Photos: Berkshire Community College, CC0; James St. John, CC BY 2.0"."""
    pids = [pid for pid in pids if is_id(pid)]
    seen = []
    for pid in pids:
        entry = get(pid)
        if entry:
            c = entry["credit"]
            bit = f"{c['short_author']}, {c['licence']}"
            if bit not in seen:
                seen.append(bit)
    if not seen:
        return ""
    return ("Photo: " if len(set(pids)) == 1 else "Photos: ") + "; ".join(seen)


# ---------------------------------------------------------------------------
# Which photos fit some words
# ---------------------------------------------------------------------------
def _hits(text: Any) -> dict[str, int]:
    """{id: the longest of its words found} for every photo some words name. A phrase inside a longer phrase of
    another photo is not counted ("onion root tip" is the root tip, not onion skin; "vesicular basalt" is not basalt)."""
    norm = _norm(text)
    spans = []
    for pid, entry in library().items():
        for phrase in entry.get("match") or []:
            p = _norm(phrase)
            if len(p) <= 2:
                continue
            start = norm.find(p)
            while start >= 0:
                spans.append((start, start + len(p), pid))
                start = norm.find(p, start + 1)
    kept: dict[str, int] = {}
    for s, e, pid in spans:
        if any(o_pid != pid and os_ <= s and e <= oe and (oe - os_) > (e - s) for os_, oe, o_pid in spans):
            continue
        kept[pid] = max(kept.get(pid, 0), e - s)
    return kept


def find(text: Any) -> list[str]:
    """The photos some words name, longest name first."""
    hits = _hits(text)
    return sorted(hits, key=lambda pid: (-hits[pid], ids().index(pid)))


def match(show: Any) -> Optional[str]:
    """The one photo a picture's description names, or None: when it names none or more than one, or asks for a
    diagram, a model, a scene with people or a comparison, which a photo of one specimen is not."""
    text = " ".join(str(show or "").split())
    if not text or _NOT_A_PHOTO.search(text):
        return None
    found = find(text)
    return found[0] if len(found) == 1 else None


def offer(text: Any, limit: int = OFFER_LIMIT) -> list[str]:
    """The photos worth offering for a week of these words: every one the words name, then those its topics touch."""
    named = find(text)
    norm = _norm(text)
    touched = [pid for pid, entry in library().items() if pid not in named
               and any(_norm(t) in norm for t in entry.get("topics") or [])]
    return (named + touched)[:limit]


def catalog_lines(pids: Iterable[str]) -> str:
    """The lines a model is shown for the photos it may choose: name, view and what can be seen."""
    lines = []
    for pid in pids:
        entry = get(pid)
        if entry:
            lines.append(f'- "{pid}": {entry["name"]}, {entry["view"]}. Shows: {entry["shows"]}')
    return "\n".join(lines)


def described(pid: Any) -> str:
    """What the writer and the checker are told a photo shows."""
    entry = get(pid)
    return f"A real photo of {entry['name'].lower()}, {entry['view']}. {entry['shows']}" if entry else ""
