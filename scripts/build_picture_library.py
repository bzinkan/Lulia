"""Build the bundled picture library from Fluent UI Emoji (High Contrast, MIT).

Reads src/lms_agents/assets/pictures/manifest.json, where each picture names the
Fluent folder it comes from, downloads that drawing from a pinned commit of
https://github.com/microsoft/fluentui-emoji, normalises it with
picture_library.normalize_svg (plain shapes only, dark fills -> currentColor;
anything that could carry script or a reference is refused) and writes
<name>.svg beside the manifest, together with the licence text.

    python scripts/build_picture_library.py              # rebuild every picture at the pinned commit
    python scripts/build_picture_library.py --pin main   # move the pin to today's main, then rebuild
    python scripts/build_picture_library.py --manifest other.json --out some/dir   # a trial set (curation)

Run on a machine with network access. The app never runs this: at render time a
picture is a file in the repo. After changing the manifest, run it, look at the
new drawings, and commit the manifest and the .svg files together.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.lms_agents.tools import picture_library as pl  # noqa: E402

REPO = "microsoft/fluentui-emoji"
AGENT = {"User-Agent": "picture-library-builder"}
STYLE = "High Contrast"


def get(url: str, *, as_json: bool = False):
    req = urllib.request.Request(url, headers={**AGENT, "Accept": "application/vnd.github+json"} if as_json else AGENT)
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read()
    return json.loads(body) if as_json else body.decode("utf-8")


def file_name(word: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in word.lower()).strip("_") + ".svg"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=pl.MANIFEST_PATH)
    ap.add_argument("--out", type=Path, default=None, help="where the .svg files go (default: beside the manifest)")
    ap.add_argument("--pin", default=None, help="a branch or commit to pin the manifest to before building")
    args = ap.parse_args()
    out = args.out or args.manifest.parent
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    source = manifest.setdefault("source", {})
    if args.pin or not source.get("ref"):
        source["ref"] = get(f"https://api.github.com/repos/{REPO}/commits/{args.pin or 'main'}", as_json=True)["sha"]
    ref = source["ref"]
    source.update({"name": f"Fluent UI Emoji, {STYLE}", "repo": f"https://github.com/{REPO}", "license": "MIT"})

    tree = get(f"https://api.github.com/repos/{REPO}/git/trees/{ref}?recursive=1", as_json=True)
    if tree.get("truncated"):
        print("the repository listing came back truncated; cannot resolve paths", file=sys.stderr)
        return 2
    by_folder: dict[str, str] = {}
    for entry in tree["tree"]:
        parts = entry["path"].split("/")
        if parts[0] != "assets" or not entry["path"].endswith(".svg") or STYLE not in parts:
            continue
        # assets/<Folder>/High Contrast/x.svg, or assets/<Folder>/Default/High Contrast/x.svg for people and hands
        if len(parts) == 4 or (len(parts) == 5 and parts[2] == "Default"):
            by_folder.setdefault(parts[1], entry["path"])

    def build(item) -> tuple[str, list[str]]:
        word, entry = item
        path = by_folder.get(str(entry.get("folder") or ""))
        if not path:
            return word, [f"no folder named {entry.get('folder')!r} at {ref[:8]}"]
        raw = get(f"https://raw.githubusercontent.com/{REPO}/{ref}/{urllib.parse.quote(path)}")
        svg, problems = pl.normalize_svg(raw)
        if problems:
            return word, problems
        entry["file"] = entry.get("file") or file_name(word)
        entry["from"] = path
        (out / entry["file"]).write_text(svg, encoding="utf-8", newline="\n")
        return word, []

    pictures = manifest["pictures"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(build, pictures.items()))
    bad = [(w, p) for w, p in results if p]
    for word, problems in bad:
        print(f"REFUSED {word}: {'; '.join(problems)}")
    (out / "LICENSE-fluentui-emoji.txt").write_text(
        get(f"https://raw.githubusercontent.com/{REPO}/{ref}/LICENSE"), encoding="utf-8", newline="\n")
    args.manifest.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    size = sum((out / e["file"]).stat().st_size for w, e in pictures.items() if e.get("file") and (out / e["file"]).exists())
    print(f"{len(pictures) - len(bad)} pictures written to {out} ({size / 1024:.0f} KB) from {REPO}@{ref[:8]}; {len(bad)} refused")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
