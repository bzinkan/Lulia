"""Mermaid-drawn diagrams for worksheets and slides: cycles, flow charts,
timelines and concept maps.

The Content Agent never writes Mermaid. It emits a structured visual, the same
way it emits a fraction bar:

    {"type": "cycle_diagram", "nodes": ["Evaporation", "Condensation", "Precipitation", "Collection"], "blanks": [1]}
    {"type": "flow_chart", "nodes": ["Grass", "Rabbit", "Hawk"], "edges": [[0, 1, "eaten by"], [1, 2]]}
    {"type": "timeline", "events": [{"date": "1775", "label": "Battles of Lexington and Concord"}]}
    {"type": "concept_map", "center": "Mammals", "nodes": ["hair or fur", {"label": "breathe air", "children": ["lungs"]}]}

`code_for()` turns that into Mermaid text deterministically (labels escaped,
`blanks` drawn as fill-in lines unless the visual carries `reveal`, which the
answer key sets). `svg_for()` renders the text to an inline SVG with the
Mermaid browser build in headless Chromium (Playwright, already in the api
image) and caches it in memory and on disk by (version, theme, code), so a
stored sheet re-renders without a browser and the same diagram is drawn once.
`warm()` renders every diagram of a content JSON in one browser session before
a template renders. When Chromium or the Mermaid build is unavailable the
visual degrades to a plain HTML version of the same content, never an error.

Playwright runs on a worker thread of its own: the Inngest steps that render
sheets are async functions, and Playwright's sync API refuses to run on a
thread with a running event loop.

The Mermaid build (MIT, 5.5 MB) is not committed. The Docker image bakes it
into /opt/mermaid (`python -m src.lms_agents.tools.mermaid_renderer fetch
--dest /opt/mermaid`); elsewhere it is fetched once from the npm registry into
MERMAID_CACHE_DIR (default: the system temp dir). Either way the tarball is
checked against the pinned sha512 and the extracted file against the pinned
sha256 before it is used.
"""
from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import logging
import os
import re
import tarfile
import tempfile
import textwrap
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterable, Optional

log = logging.getLogger(__name__)

MERMAID_VERSION = "12.3.0"
TARBALL_URL = f"https://registry.npmjs.org/mermaid/-/mermaid-{MERMAID_VERSION}.tgz"
TARBALL_SHA512 = "4113TdXeLAsMruJ79OpFL5O8+LTFXhQqZ260rF3tgUmiNAtRm4Uume04I+65PRN6yZ69J4f8rVYWW8zRk65UYw=="
JS_SHA256 = "336df803d87a38b70a01e736e666c8f7601d2ce42f5e47c8fafe5d721074b9a3"
JS_MEMBER = "package/dist/mermaid.min.js"
LICENSE_MEMBER = "package/LICENSE"
JS_NAME = f"mermaid-{MERMAID_VERSION}.min.js"
BAKED_DIR = Path("/opt/mermaid")

# Visual type -> diagram kind. The first name of each kind is the one the
# prompt teaches; the others are aliases a model might reach for.
MERMAID_TYPES: dict[str, str] = {
    "cycle_diagram": "cycle",
    "cycle": "cycle",
    "flow_chart": "flow",
    "flowchart": "flow",
    "sequence_chart": "flow",
    "timeline": "timeline",
    "concept_map": "concept",
    "mind_map": "concept",
    "web_diagram": "concept",
}
CANONICAL_TYPES = ("cycle_diagram", "flow_chart", "timeline", "concept_map")

BLANK = "________"
MAX_LABEL = 60
MAX_NODES = 12
RENDER_TIMEOUT_S = 90
BACKOFF_S = 300                    # after the browser itself fails, draw HTML fallbacks for a while

_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mermaid")
_mem: dict[str, str] = {}          # key -> svg ("" = this code failed to render in this process)
_verified_js: Optional[Path] = None
_down_until = 0.0


class MermaidUnavailable(RuntimeError):
    """The Mermaid build could not be found or fetched and verified."""


# ---------------------------------------------------------------------------
# Structured visual -> Mermaid text
# ---------------------------------------------------------------------------
def kind_of(visual: Any) -> Optional[str]:
    if not isinstance(visual, dict):
        return None
    return MERMAID_TYPES.get(str(visual.get("type") or "").strip().lower())


def _plain(label: Any) -> str:
    if isinstance(label, dict):
        label = label.get("label") or label.get("text") or label.get("name") or ""
    text = re.sub(r"\s+", " ", str(label if label is not None else "")).strip()
    if len(text) > MAX_LABEL:
        text = text[: MAX_LABEL - 1].rstrip() + "…"
    return text


def _esc(label: Any) -> str:
    """A label safe inside a quoted Mermaid node or edge label."""
    out = []
    for ch in _plain(label):
        if ch == "#":
            out.append("#35;")
        elif ch == '"':
            out.append("#34;")
        elif ch == "<":
            out.append("#60;")
        elif ch == ">":
            out.append("#62;")
        elif ch == "|":
            out.append("/")
        elif ch == "`":
            out.append("'")
        else:
            out.append(ch)
    return "".join(out)


def _node_text(label: Any) -> str:
    """Give SVG flowchart nodes a safe break between words or at a hyphen."""
    text = _plain(label)
    if not any(len(word) > 13 for word in text.split()):
        return _esc(text)
    lines = textwrap.wrap(text, width=14, break_long_words=False)
    return "<br/>".join(_esc(line) for line in lines)


def _timeline_text(label: Any) -> str:
    """Timeline lines are `period : event`, so a colon inside a label would split it."""
    return _plain(label).replace(":", ",").replace("#", "no.").replace("`", "'") or "?"


def _blanks(visual: dict, n: int) -> set[int]:
    out: set[int] = set()
    for b in visual.get("blanks") or []:
        try:
            i = int(b)
        except (TypeError, ValueError):
            continue
        if 0 <= i < n:
            out.add(i)
    return out


def _node_labels(visual: dict) -> list[str]:
    nodes = visual.get("nodes") or visual.get("stages") or visual.get("steps") or []
    if not isinstance(nodes, list):
        return []
    return [_plain(n) for n in nodes if _plain(n)][:MAX_NODES]


def _shown(labels: list[str], blanks: set[int], reveal: bool) -> list[str]:
    return [lab if (reveal or i not in blanks) else BLANK for i, lab in enumerate(labels)]


def code_for(visual: Any) -> Optional[str]:
    """Mermaid text for a diagram visual, or None when it has nothing to draw."""
    kind = kind_of(visual)
    if not kind:
        return None
    reveal = bool(visual.get("reveal"))

    if kind == "cycle":
        labels = _node_labels(visual)
        if len(labels) < 2:
            return None
        shown = _shown(labels, _blanks(visual, len(labels)), reveal)
        direction = "LR" if len(shown) <= 4 else "TB"
        lines = [f"flowchart {direction}"]
        for i, lab in enumerate(shown):
            lines.append(f'  n{i}["{_node_text(lab)}"]')
        for i in range(len(shown)):
            lines.append(f"  n{i} --> n{(i + 1) % len(shown)}")
        return "\n".join(lines)

    if kind == "flow":
        labels = _node_labels(visual)
        if len(labels) < 2:
            return None
        n = len(labels)
        shown = _shown(labels, _blanks(visual, n), reveal)
        edges = []
        for e in visual.get("edges") or []:
            if isinstance(e, dict):
                e = [e.get("from"), e.get("to"), e.get("label")]
            if not isinstance(e, (list, tuple)) or len(e) < 2:
                continue
            try:
                a, b = int(e[0]), int(e[1])
            except (TypeError, ValueError):
                continue
            if 0 <= a < n and 0 <= b < n and a != b:
                edges.append((a, b, _plain(e[2]) if len(e) > 2 and e[2] else ""))
        branching = bool(edges)
        if not edges:
            edges = [(i, i + 1, "") for i in range(n - 1)]
        direction = str(visual.get("direction") or "").upper()
        if direction not in ("LR", "RL", "TB", "BT"):
            direction = "LR" if (n <= 4 and not branching) else "TB"
        lines = [f"flowchart {direction}"]
        for i, lab in enumerate(shown):
            lines.append(f'  n{i}["{_node_text(lab)}"]')
        for a, b, lab in edges:
            lines.append(f'  n{a} -->|"{_esc(lab)}"| n{b}' if lab else f"  n{a} --> n{b}")
        return "\n".join(lines)

    if kind == "timeline":
        events = visual.get("events") or visual.get("nodes") or []
        rows = []
        for i, ev in enumerate(events if isinstance(events, list) else []):
            if isinstance(ev, dict):
                date, label = ev.get("date") or ev.get("year") or ev.get("time"), ev.get("label") or ev.get("event")
            else:
                date, label = None, ev
            if not _plain(label):
                continue
            rows.append((_timeline_text(date) if date not in (None, "") else str(len(rows) + 1), _plain(label)))
        rows = rows[:MAX_NODES]
        if len(rows) < 2:
            return None
        blanks = _blanks(visual, len(rows))
        lines = ["timeline"]
        if visual.get("title"):
            lines.append(f"  title {_timeline_text(visual['title'])}")
        for i, (date, label) in enumerate(rows):
            text = label if (reveal or i not in blanks) else BLANK
            lines.append(f"  {date} : {_timeline_text(text)}")
        return "\n".join(lines)

    # concept map: a hub and its details (one optional level of children)
    center = _plain(visual.get("center") or visual.get("main_idea") or visual.get("topic"))
    raw = visual.get("nodes") or visual.get("details") or []
    raw = raw if isinstance(raw, list) else []
    items = [(r, _plain(r)) for r in raw if _plain(r)][:MAX_NODES]
    if not center or not items:
        return None
    blanks = _blanks(visual, len(items))
    lines = ["flowchart TB", f'  c(("{_node_text(center)}"))']
    count = 0
    for i, (r, lab) in enumerate(items):
        shown = lab if (reveal or i not in blanks) else BLANK
        lines.append(f'  n{i}["{_node_text(shown)}"]')
        lines.append(f"  c --- n{i}")
        count += 1
        children = r.get("children") if isinstance(r, dict) else None
        for j, ch in enumerate(children if isinstance(children, list) else []):
            if count >= MAX_NODES or not _plain(ch):
                continue
            lines.append(f'  n{i}_{j}["{_node_text(ch)}"]')
            lines.append(f"  n{i} --- n{i}_{j}")
            count += 1
    return "\n".join(lines)


def fallback_html(visual: dict) -> str:
    """The same content as plain HTML, for when no browser can draw it."""
    kind = kind_of(visual)
    reveal = bool(visual.get("reveal"))
    esc = html.escape
    box = ('<div class="mermaid-fallback" style="border:1px solid var(--t-border,#E7E5E4);border-radius:8px;'
           'padding:10px 12px;background:var(--t-bg-tint,#FEF9F2);font-size:0.95em;">{}</div>')
    chip = ('<span style="display:inline-block;border:1.5px solid var(--t-primary,#D86C52);border-radius:6px;'
            'padding:2px 8px;margin:2px 0;background:#fff;">{}</span>')
    if kind in ("cycle", "flow"):
        labels = _node_labels(visual)
        shown = _shown(labels, _blanks(visual, len(labels)), reveal)
        sep = ' <span style="color:var(--t-text-secondary,#78716C)">→</span> '
        body = sep.join(chip.format(esc(s)) for s in shown)
        if kind == "cycle" and shown:
            body += sep + '<span style="font-style:italic">back to ' + esc(shown[0]) + "</span>"
        return box.format(body)
    if kind == "timeline":
        events = [e for e in (visual.get("events") or []) if isinstance(e, (dict, str))]
        blanks = _blanks(visual, len(events))
        rows = []
        for i, ev in enumerate(events):
            date = ev.get("date") or ev.get("year") if isinstance(ev, dict) else ""
            label = (ev.get("label") or ev.get("event")) if isinstance(ev, dict) else ev
            text = _plain(label) if (reveal or i not in blanks) else BLANK
            rows.append(f"<li><strong>{esc(_plain(date))}</strong> {esc(text)}</li>")
        return box.format(f'<ol style="margin:0;padding-left:18px;">{"".join(rows)}</ol>')
    center = _plain(visual.get("center") or visual.get("main_idea") or visual.get("topic"))
    labels = _node_labels(visual)
    shown = _shown(labels, _blanks(visual, len(labels)), reveal)
    items = "".join(f"<li>{esc(s)}</li>" for s in shown)
    return box.format(f'<strong>{esc(center)}</strong><ul style="margin:4px 0 0;padding-left:18px;">{items}</ul>')


# ---------------------------------------------------------------------------
# The Mermaid build: baked, cached, or fetched and verified
# ---------------------------------------------------------------------------
def cache_dir() -> Path:
    return Path(os.environ.get("MERMAID_CACHE_DIR") or (Path(tempfile.gettempdir()) / "lulia-mermaid"))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download_verified(dest_dir: Path) -> Path:
    """Fetch the pinned tarball from the npm registry, check its sha512, extract
    the browser build (checked against the pinned sha256) and the license."""
    with urllib.request.urlopen(TARBALL_URL, timeout=60) as resp:  # noqa: S310 - fixed https URL
        data = resp.read()
    got = base64.b64encode(hashlib.sha512(data).digest()).decode()
    if got != TARBALL_SHA512:
        raise MermaidUnavailable("the Mermaid tarball did not match its pinned sha512")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        js = tar.extractfile(JS_MEMBER)
        lic = tar.extractfile(LICENSE_MEMBER)
        if js is None:
            raise MermaidUnavailable(f"{JS_MEMBER} is missing from the tarball")
        js_bytes = js.read()
        lic_bytes = lic.read() if lic else b""
    if hashlib.sha256(js_bytes).hexdigest() != JS_SHA256:
        raise MermaidUnavailable("the Mermaid build did not match its pinned sha256")
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / JS_NAME
    tmp = dest_dir / f".{JS_NAME}.{os.getpid()}.tmp"
    tmp.write_bytes(js_bytes)
    os.replace(tmp, target)
    if lic_bytes:
        (dest_dir / f"mermaid-{MERMAID_VERSION}.LICENSE").write_bytes(lic_bytes)
    log.info(f"[mermaid] fetched and verified Mermaid {MERMAID_VERSION} into {dest_dir}")
    return target


def ensure_js(dest_dir: Optional[Path] = None) -> Path:
    """Path of a verified Mermaid build: MERMAID_JS_PATH, the baked copy, the
    cache, or a fresh verified download. Raises MermaidUnavailable."""
    global _verified_js
    if dest_dir is None and _verified_js is not None and _verified_js.exists():
        return _verified_js
    if dest_dir is not None:
        candidates = [Path(dest_dir) / JS_NAME]          # `fetch --dest`: that folder only
    else:
        candidates = [Path(os.environ["MERMAID_JS_PATH"])] if os.environ.get("MERMAID_JS_PATH") else []
        candidates += [BAKED_DIR / JS_NAME, cache_dir() / JS_NAME]
    for path in candidates:
        try:
            if path.is_file() and _sha256(path) == JS_SHA256:
                if dest_dir is None:
                    _verified_js = path
                return path
        except OSError:
            continue
    try:
        path = _download_verified(Path(dest_dir) if dest_dir is not None else cache_dir())
    except MermaidUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - network, disk
        raise MermaidUnavailable(f"could not fetch Mermaid {MERMAID_VERSION}: {exc}") from exc
    if dest_dir is None:
        _verified_js = path
    return path


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def enabled() -> bool:
    return (os.environ.get("MERMAID_ENABLED") or "1").strip().lower() not in ("0", "false", "no", "off")


def current_theme() -> str:
    try:
        from src.lms_agents.tools import template_renderer
        return template_renderer._current_theme or "retro_earth"
    except Exception:  # noqa: BLE001
        return "retro_earth"


def _key(code: str, theme: str) -> str:
    # The style knobs are part of the key so a config change never serves a stale drawing.
    return hashlib.sha256(f"{MERMAID_VERSION}|{theme}|{TIMELINE_FONT}|{code}".encode("utf-8")).hexdigest()[:32]


TIMELINE_FONT = os.environ.get("MERMAID_TIMELINE_FONT") or "22px"


def _theme_config(theme: str, code: str = "") -> dict:
    """Mermaid config in the app's palette (Retro Earth by default). Timelines
    get a larger font: Mermaid sizes their boxes around the text, and at the
    default the labels print at about 9 px once the diagram fits the page."""
    try:
        from src.lms_agents.tools.template_renderer import THEMES
        t = THEMES.get(theme) or THEMES["retro_earth"]
    except Exception:  # noqa: BLE001
        t = {}
    primary = t.get("primary", "#D86C52")
    light = t.get("primary_lightest", "#F8E3DB")
    text = t.get("text", "#3A322C")
    muted = t.get("text_secondary", "#6B5E52")
    bg = t.get("bg", "#FFFCF6")
    tint = t.get("bg_tint", "#F5EDE0")
    band, band2, accent2 = t.get("band", primary), t.get("band2", "#DAB04E"), t.get("accent2", "#6BA08A")
    font = "Nunito, system-ui, sans-serif"
    soft = [light, "#E3EEF0", "#F6ECCB", "#E2EFE8"]
    strong = [primary, band, band2, accent2]
    tv = {
        "primaryColor": light, "primaryBorderColor": primary, "primaryTextColor": text,
        "secondaryColor": tint, "tertiaryColor": bg, "lineColor": muted, "textColor": text,
        "edgeLabelBackground": bg, "clusterBkg": tint, "fontFamily": font,
        "fontSize": TIMELINE_FONT if code.lstrip().startswith("timeline") else "16px",
    }
    for i in range(12):
        tv[f"cScale{i}"] = soft[i % 4]
        tv[f"cScaleLabel{i}"] = text
        tv[f"cScaleInv{i}"] = strong[i % 4]
    return {
        "startOnLoad": False, "securityLevel": "strict", "theme": "base", "htmlLabels": False,
        "fontFamily": font, "themeVariables": tv,
        "flowchart": {"htmlLabels": False, "curve": "basis", "useMaxWidth": True, "padding": 12,
                      **({"wrappingWidth": 720} if "<br/>" in code else {})},
        "timeline": {"useMaxWidth": True, "disableMulticolor": False},
    }


_PAGE = ('<!doctype html><html><head><meta charset="utf-8">'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Nunito:wght@400;700;800&display=swap">'
         '</head><body style="margin:0;background:#fff"></body></html>')
_RENDER_JS = """async (items) => {
  const out = {};
  for (const [id, code, config] of items) {
    try {
      mermaid.initialize({...config, deterministicIds: true, deterministicIDSeed: id});
      const r = await mermaid.render(id, code);
      out[id] = r.svg;
    } catch (e) {
      out[id] = 'ERROR: ' + (e && e.message ? e.message : String(e));
    }
  }
  return out;
}"""


def _render_batch(codes: list[str], theme: str) -> dict[str, Optional[str]]:
    """Render with one browser session. SYNC, and must not run on a thread with a
    running event loop (svg_for / render_many take care of that)."""
    from playwright.sync_api import sync_playwright

    js = ensure_js()
    items = [[f"mmd-{_key(code, theme)[:12]}", code, _theme_config(theme, code)] for code in codes]
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--force-color-profile=srgb"])
        try:
            page = browser.new_page()
            page.set_default_timeout(30_000)
            page.set_content(_PAGE, wait_until="load")
            try:  # labels are measured in the font the sheet shows; never block on it
                page.evaluate("Promise.race([document.fonts.load('16px Nunito'), "
                              "new Promise(r => setTimeout(r, 3000))])")
            except Exception:  # noqa: BLE001
                pass
            page.add_script_tag(path=str(js))
            raw = page.evaluate(_RENDER_JS, items)
        finally:
            browser.close()
    out: dict[str, Optional[str]] = {}
    for (rid, code, _config) in items:
        svg = raw.get(rid) if isinstance(raw, dict) else None
        if not svg or not str(svg).lstrip().startswith("<svg"):
            log.warning(f"[mermaid] could not render a diagram ({str(svg)[:160]})")
            out[code] = None
        else:
            out[code] = svg
    return out


def _disk_path(key: str) -> Path:
    return cache_dir() / "svg" / f"{key}.svg"


def _cached(code: str, theme: str) -> Optional[str]:
    key = _key(code, theme)
    if key in _mem:
        return _mem[key]
    try:
        path = _disk_path(key)
        if path.is_file():
            svg = path.read_text(encoding="utf-8")
            _mem[key] = svg
            return svg
    except OSError:
        pass
    return None


def _store(code: str, theme: str, svg: Optional[str]) -> None:
    key = _key(code, theme)
    _mem[key] = svg or ""
    if not svg:
        return
    try:
        path = _disk_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(svg, encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        log.warning(f"[mermaid] could not cache a diagram on disk: {exc}")


def render_many(codes: Iterable[str], theme: Optional[str] = None) -> dict[str, Optional[str]]:
    """{code: svg or None} for every code, rendering the uncached ones in one
    browser session on the worker thread. Never raises."""
    theme = theme or current_theme()
    out: dict[str, Optional[str]] = {}
    missing: list[str] = []
    for code in dict.fromkeys(c for c in codes if c):
        hit = _cached(code, theme)
        if hit is None:
            missing.append(code)
        else:
            out[code] = hit or None
    if not missing:
        return out
    global _down_until
    if not enabled() or time.monotonic() < _down_until:
        return {**out, **{c: None for c in missing}}
    with _lock:
        still = [c for c in missing if _cached(c, theme) is None]
        if still:
            try:
                rendered = _executor.submit(_render_batch, still, theme).result(timeout=RENDER_TIMEOUT_S)
            except Exception as exc:  # noqa: BLE001 - no Chromium, no network, timeout
                # The browser (not a diagram) failed: nothing is cached, and for a
                # while every sheet draws the HTML fallback instead of retrying.
                log.warning(f"[mermaid] rendering unavailable ({exc}); diagrams fall back to HTML for {BACKOFF_S}s")
                _down_until = time.monotonic() + BACKOFF_S
                return {**out, **{c: None for c in missing}}
            for c in still:
                _store(c, theme, rendered.get(c))
    for c in missing:
        hit = _cached(c, theme)
        out[c] = hit or None
    return out


def svg_for(code: str, theme: Optional[str] = None) -> Optional[str]:
    if not code:
        return None
    return render_many([code], theme).get(code)


def iter_diagrams(obj: Any) -> Iterable[dict]:
    """Every diagram visual anywhere in a content JSON (questions, scaffolds, deck)."""
    if isinstance(obj, dict):
        if kind_of(obj):
            yield obj
        for value in obj.values():
            yield from iter_diagrams(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from iter_diagrams(value)


def warm(content: Any, theme: Optional[str] = None) -> int:
    """Render every diagram of a content JSON, student and key variants, in one
    browser session. Returns how many codes it asked for. Never raises."""
    try:
        codes: list[str] = []
        for visual in iter_diagrams(content):
            for reveal in (False, True):
                code = code_for({**visual, "reveal": reveal})
                if code and code not in codes:
                    codes.append(code)
        if codes:
            render_many(codes, theme)
        return len(codes)
    except Exception as exc:  # noqa: BLE001
        log.warning(f"[mermaid] warm-up failed: {exc}")
        return 0


def _main(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Fetch and verify the pinned Mermaid build.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    fetch = sub.add_parser("fetch", help="download, verify and store the Mermaid browser build")
    fetch.add_argument("--dest", default=str(BAKED_DIR))
    args = parser.parse_args(argv)
    if args.cmd == "fetch":
        path = ensure_js(Path(args.dest))
        print(json.dumps({"path": str(path), "version": MERMAID_VERSION, "sha256": JS_SHA256}))
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(_main(sys.argv[1:]))
