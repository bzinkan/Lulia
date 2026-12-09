r"""Draw house-style pictures with OpenAI's Sunburst, from image_manifest.json (Phase 193).

The house illustrations were first made by Replicate Flux (`generate_images.py`). The
twenty `math_*` pictures for sheet headers were made with this script instead, because
no Replicate key was at hand: each call sends three house pictures as style examples
with the manifest's subject and style, so the new pictures keep the set's outlines,
palette, cream background and ground shadow.

    set OPENAI_API_KEY=...            (never printed, never written anywhere)
    python generate_images_sunburst.py --only math_kite,math_dice [--quality medium]

Writes Worksheets/assets/img/<name>.png (1024 px) and one line a call to
Worksheets/assets/img/_sunburst_ledger.jsonl (seconds, usage, cost). Then cut them out
for headers with `python scripts/build_sheet_art.py`, look at every one, and add it to a
row of `src/lms_agents/tools/sheet_art.py`. Medium quality cost about $0.075 a picture
on 2026-12-09 and is plenty for a header 0.9 to 1.2 inches wide.
"""
import argparse
import base64
import io
import json
import os
import sys
import time
from pathlib import Path

from openai import OpenAI
from PIL import Image

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
ASSETS = ROOT / "Worksheets" / "assets" / "img"
ART = ROOT / "src" / "lms_agents" / "assets" / "sheet_art"
MODEL = "gpt-image-2.6-sunburst"
CREAM = (245, 237, 224)
REFS = ("kid_sketching", "block_tower", "baked_cake")    # a child, an object, a food: the style, not the subject
OUT_PER_MTOK, TEXT_IN_PER_MTOK, IMAGE_IN_PER_MTOK = 30.0, 5.0, 10.0   # as scripts/build_diagram_library.py counts


def ref_png(name: str) -> io.BytesIO:
    """A house picture back on its cream square, as the originals were drawn."""
    im = Image.open(ART / f"{name}.webp").convert("RGBA")
    bg = Image.new("RGBA", (512, 512), CREAM + (255,))
    im.thumbnail((440, 440))
    bg.alpha_composite(im, ((512 - im.width) // 2, (512 - im.height) // 2))
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, "PNG")
    buf.seek(0)
    buf.name = f"{name}.png"
    return buf


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", required=True, help="comma-separated image names from the manifest")
    ap.add_argument("--quality", default="medium", choices=("low", "medium", "high"))
    ap.add_argument("--force", action="store_true", help="draw again a picture that already exists")
    args = ap.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY is not set")
    man = json.loads((TOOLS / "image_manifest.json").read_text(encoding="utf-8"))
    prompts = {e["name"]: e["prompt"] for e in man["images"]}
    names = [n.strip() for n in args.only.split(",") if n.strip()]
    unknown = [n for n in names if n not in prompts]
    if unknown:
        sys.exit(f"not in image_manifest.json: {', '.join(unknown)}")
    ASSETS.mkdir(parents=True, exist_ok=True)
    client = OpenAI(timeout=180, max_retries=1)
    for name in names:
        target = ASSETS / f"{name}.png"
        if target.exists() and not args.force:
            print(f"{name}: kept")
            continue
        prompt = (
            "The three images are examples from one illustration set for children's worksheets. "
            "Draw a new, original illustration in exactly that style: the same flat shapes, soft rounded forms, "
            "gentle dark-brown outlines, the same warm earthy palette and the same soft ground shadow, "
            "on a plain flat cream background (#F5EDE0) that reaches every edge. "
            f"Subject: {prompts[name]}. One clear subject, centered, filling most of the square. "
            f"Style notes: {man['style']}"
        )
        t0 = time.time()
        resp = client.images.edit(model=MODEL, image=[ref_png(r) for r in REFS], prompt=prompt,
                                  size="1024x1024", quality=args.quality, n=1)
        Image.open(io.BytesIO(base64.b64decode(resp.data[0].b64_json))).convert("RGB").save(target)
        usage = resp.usage.model_dump() if getattr(resp, "usage", None) else {}
        details = usage.get("input_tokens_details") or {}
        cost = (usage.get("output_tokens", 0) * OUT_PER_MTOK + details.get("text_tokens", 0) * TEXT_IN_PER_MTOK
                + details.get("image_tokens", 0) * IMAGE_IN_PER_MTOK) / 1e6
        line = {"name": name, "model": MODEL, "quality": args.quality, "seconds": round(time.time() - t0, 1),
                "cost": round(cost, 4), "usage": usage}
        with open(ASSETS / "_sunburst_ledger.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")
        print(f"{name}: {line['seconds']} s, ${line['cost']}")


if __name__ == "__main__":
    main()
