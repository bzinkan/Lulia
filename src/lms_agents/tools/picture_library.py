"""
Picture library: small one-colour drawings of everyday things (cat, sun,
firefighter) that the visual renderer inlines into worksheets.

The pictures are a curated subset of Microsoft's Fluent UI Emoji, High Contrast
style (MIT licence, see assets/pictures/LICENSE-fluentui-emoji.txt), bundled in
the repo under src/lms_agents/assets/pictures/. Nothing is fetched at render
time and nothing is generated: a picture is a file, so a stored sheet
re-renders the same and prints on a black-and-white copier.

It is a CLOSED vocabulary. `manifest.json` lists every picture under the one
word a child would say for it (plus a few other words for the same drawing);
the Content Agent is shown that list (`vocabulary_brief`) and can only ask for
what exists. A word that is not in the vocabulary has no picture and the caller
falls back to printing the word.

Bundled files are normalised by `normalize_svg` when they are built
(scripts/build_picture_library.py): only plain shape elements survive, dark
fills become `currentColor` so the sheet's ink colour applies, and anything
that could carry script or reach the network is refused.
"""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "pictures"
MANIFEST_PATH = ASSET_DIR / "manifest.json"

_SVG_NS = "http://www.w3.org/2000/svg"
_ALLOWED_TAGS = {"svg", "g", "path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}
_ALLOWED_ATTRS = {
    "d", "fill", "fill-rule", "clip-rule", "fill-opacity", "opacity", "stroke", "stroke-width", "stroke-linecap",
    "stroke-linejoin", "stroke-miterlimit", "stroke-opacity", "transform", "cx", "cy", "r", "rx", "ry", "x", "y",
    "width", "height", "points", "x1", "y1", "x2", "y2", "viewBox",
}
_PAINT_ATTRS = {"fill", "stroke"}
_NAMED = {"black": (0, 0, 0), "white": (255, 255, 255)}
MAX_SVG_BYTES = 60_000


def _paint(value: str) -> str | None:
    """A fill or stroke as this library stores it: `none`, `currentColor` for
    any dark colour, `#fff` for any light one. None when it is not a plain
    colour (a gradient, a pattern, a url)."""
    v = value.strip().lower()
    if v in ("none", "transparent"):
        return "none"
    if v == "currentcolor":
        return "currentColor"
    rgb = _NAMED.get(v)
    if rgb is None:
        m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v)
        if not m:
            return None
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    luminance = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return "#fff" if luminance > 150 else "currentColor"


def normalize_svg(text: str) -> tuple[str, list[str]]:
    """(the picture as this library stores it, problems). A file with problems
    is not bundled. Kept: the viewBox and plain shape elements with geometry
    and paint. Refused: a doctype or entity, any other element (script, style,
    image, use, text, foreignObject, defs, gradients, filters), event
    attributes, urls, ids and references."""
    problems: list[str] = []
    if len(text.encode("utf-8", "replace")) > MAX_SVG_BYTES:
        return "", [f"larger than {MAX_SVG_BYTES} bytes"]
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        return "", ["has a doctype or entity declaration"]
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        return "", [f"not well-formed XML: {exc}"]

    def local(tag: str) -> str | None:
        if tag.startswith("{"):
            ns, name = tag[1:].split("}", 1)
            return name if ns == _SVG_NS else None
        return tag

    # Design tools wrap a drawing in a clip the size of the page:
    #   <g clip-path="url(#c)">...</g><defs><clipPath id="c"><rect width="32" height="32"/></clipPath></defs>
    # That clip changes nothing, so it is dropped with its <defs>. Any other
    # clip, mask or definition is still refused below.
    box = (root.get("viewBox") or "").replace(",", " ").split()
    page_clips: set[str] = set()
    empty_defs: set[int] = set()
    for child in root:
        if isinstance(child.tag, str) and local(child.tag) == "defs":
            ids = []
            for clip in child:
                rects = list(clip)
                rect = rects[0] if len(rects) == 1 else None
                whole_page = (
                    isinstance(clip.tag, str) and local(clip.tag) == "clipPath" and clip.get("id") and rect is not None
                    and isinstance(rect.tag, str) and local(rect.tag) == "rect" and len(box) == 4
                    and float(rect.get("x") or 0) == 0 and float(rect.get("y") or 0) == 0 and not rect.get("transform")
                    and (rect.get("width"), rect.get("height")) == (box[2], box[3])
                )
                if not whole_page:
                    ids = None
                    break
                ids.append(clip.get("id"))
            if ids:
                page_clips.update(ids)
                empty_defs.add(id(child))

    def write(el: ET.Element, is_root: bool = False) -> str:
        if id(el) in empty_defs:
            return ""
        name = local(el.tag) if isinstance(el.tag, str) else None
        if name not in _ALLOWED_TAGS or (name == "svg") != is_root:
            problems.append(f"element <{el.tag}> is not allowed")
            return ""
        attrs = []
        for key, value in el.attrib.items():
            k = key.split("}", 1)[-1] if key.startswith("{") else key
            if k in ("xmlns", "version") or (is_root and k in ("width", "height")):
                continue
            if k == "clip-path" and re.fullmatch(r"url\(#([^)]+)\)", value.strip()) and value.strip()[5:-1] in page_clips:
                continue
            if k not in _ALLOWED_ATTRS or (k == "viewBox" and not is_root):
                problems.append(f"attribute {k} on <{name}> is not allowed")
                continue
            if re.search(r"url\s*\(|javascript:|data:|<|&#", value, re.IGNORECASE):
                problems.append(f"attribute {k} on <{name}> holds a reference")
                continue
            if k in _PAINT_ATTRS:
                paint = _paint(value)
                if paint is None:
                    problems.append(f"{k}={value!r} is not a plain colour")
                    continue
                value = paint
            attrs.append(f' {k}="{html.escape(value.strip(), quote=True)}"')
        if (el.text or "").strip() or (el.tail or "").strip():
            problems.append(f"<{name}> holds text")
        inner = "".join(write(child) for child in el)
        if is_root:
            return f'<svg xmlns="{_SVG_NS}"{"".join(sorted(attrs))}>{inner}</svg>'
        return f"<{name}{''.join(attrs)}>{inner}</{name}>" if inner else f"<{name}{''.join(attrs)}/>"

    out = write(root, is_root=True)
    if not re.search(r'viewBox="[-\d. ]+"', out):
        problems.append("no viewBox")
    if "<path" not in out and "<circle" not in out and "<rect" not in out and "<polygon" not in out:
        problems.append("draws nothing")
    return (out if not problems else ""), problems


def check_svg(text: str) -> list[str]:
    """Problems with a bundled picture: everything normalize_svg refuses, and
    anything it would still change (a bundled file is stored normalised)."""
    out, problems = normalize_svg(text)
    if not problems and out != text.strip():
        problems.append("not stored in normalised form")
    return problems


# ---------------------------------------------------------------------------
# The vocabulary
# ---------------------------------------------------------------------------
def _key(word) -> str:
    key = re.sub(r"[^a-z0-9]+", " ", str(word or "").lower()).strip()
    for article in ("a ", "an ", "the "):
        if key.startswith(article):
            key = key[len(article):]
    return key


@lru_cache(maxsize=1)
def _manifest() -> dict:
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"pictures": {}}
    return data if isinstance(data.get("pictures"), dict) else {"pictures": {}}


@lru_cache(maxsize=1)
def _index() -> dict[str, str]:
    """Every word that names a picture -> the picture's canonical name."""
    index: dict[str, str] = {}
    pictures = _manifest()["pictures"]
    for name in pictures:
        index[_key(name)] = name
    for name, entry in pictures.items():
        for other in entry.get("also") or []:
            index.setdefault(_key(other), name)
    return index


def resolve(word) -> str | None:
    """The canonical picture name for a word ("Cat", "the dogs", "chicken"),
    or None when the library has no picture for it. Exact words only, plus a
    plain plural: nothing is guessed, so a picture never stands for a word it
    was not chosen for."""
    index = _index()
    key = _key(word)
    if not key:
        return None
    if key in index:
        return index[key]
    if key.endswith("s") and key[:-1] in index:
        return index[key[:-1]]
    return None


def has_picture(word) -> bool:
    return resolve(word) is not None


def picture_names() -> list[str]:
    """Canonical names, in manifest order (grouped)."""
    return list(_manifest()["pictures"])


def groups() -> dict[str, list[str]]:
    """{group: [canonical names]} in manifest order."""
    out: dict[str, list[str]] = {}
    for name, entry in _manifest()["pictures"].items():
        out.setdefault(str(entry.get("group") or "other"), []).append(name)
    return out


@lru_cache(maxsize=1024)
def _drawing(name: str) -> tuple[str, str] | None:
    """(viewBox, inner markup) of a bundled picture, or None when its file is
    missing or is not a stored, normalised picture."""
    entry = _manifest()["pictures"].get(name)
    if not entry:
        return None
    try:
        text = (ASSET_DIR / str(entry.get("file") or f"{name}.svg")).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    m = re.fullmatch(r'<svg xmlns="[^"]+"([^>]*)>(.*)</svg>', text, re.DOTALL)
    box = re.search(r'viewBox="([-\d. ]+)"', m.group(1)) if m else None
    if not box or "<script" in text.lower():
        return None
    return box.group(1), m.group(2)


def picture_svg(word, size: float = 72, *, x: float | None = None, y: float | None = None,
                color: str = "var(--t-text, #1C1917)") -> str | None:
    """Inline SVG for the picture a word names, `size` px square, or None when
    there is none. With x / y it is positioned for nesting inside another SVG."""
    name = resolve(word)
    drawing = _drawing(name) if name else None
    if not drawing:
        return None
    box, inner = drawing
    place = f' x="{x:.1f}" y="{y:.1f}"' if x is not None and y is not None else ""
    return (
        f'<svg{place} width="{size:.0f}" height="{size:.0f}" viewBox="{box}" fill="none" '
        f'xmlns="{_SVG_NS}" style="color:{color}">{inner}</svg>'
    )


def short_words() -> list[str]:
    """The three-letter picture names (cat, hen, bus). Kindergarten phonics
    wants short words, and the prompt lists these so the model plans its
    sounds around words that have a picture."""
    return [n for n in picture_names() if re.fullmatch(r"[a-z]{3}", n)]


def vocabulary_brief() -> str:
    """The picture names by group, for the Content Agent's prompt."""
    lines = []
    for group, names in groups().items():
        lines.append(f"  {group}: " + ", ".join(names))
    return "\n".join(lines)
