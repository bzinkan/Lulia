#!/usr/bin/env python3
"""Build the sheet-header art from the shelf's house illustrations.

The Worksheet Library's illustrations (`Worksheets/assets/img/*.png`, made by
`Worksheets/_tools/generate_images.py`, mirrored in S3 by `sync_worksheets.py`)
sit on a cream square. A generated sheet prints on white paper, so each picture
is cut out of its background and saved small:

    src/lms_agents/assets/sheet_art/<name>.webp     420 px, transparent

`tools/sheet_art.py` reads that folder. No model call and no network: this is
PIL only. Run it on the host after pulling or generating art:

    python scripts/build_sheet_art.py            # only what is missing
    python scripts/build_sheet_art.py --force    # rebuild everything
"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Worksheets" / "assets" / "img"
OUT = ROOT / "src" / "lms_agents" / "assets" / "sheet_art"
SIZE = 420
SENTINEL = (255, 0, 255)


def cut_out(im: Image.Image, thresh: int = 26) -> Image.Image:
    """The picture without its flat background: flood from the edges, feather the edge."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    work = rgb.copy()
    for seed in ((2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3), (w // 2, 2), (w // 2, h - 3), (2, h // 2), (w - 3, h // 2)):
        if work.getpixel(seed) != SENTINEL:
            ImageDraw.floodfill(work, seed, SENTINEL, thresh=thresh)
    flooded = ImageChops.difference(work, Image.new("RGB", (w, h), SENTINEL)).convert("L").point(lambda v: 255 if v else 0)
    out = rgb.convert("RGBA")
    out.putalpha(flooded.filter(ImageFilter.GaussianBlur(0.8)))
    box = out.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
    if box:
        pad = 10
        out = out.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(w, box[2] + pad), min(h, box[3] + pad)))
    out.thumbnail((SIZE, SIZE), Image.LANCZOS)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if not SRC.is_dir():
        print(f"No art at {SRC}. Pull it first: python Worksheets/sync_worksheets.py pull")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    made = skipped = 0
    for src in sorted(SRC.glob("*.png")):
        dest = OUT / f"{src.stem}.webp"
        if dest.exists() and not args.force:
            skipped += 1
            continue
        cut_out(Image.open(src)).save(dest, "WEBP", quality=82, method=6)
        made += 1
    total = sum(f.stat().st_size for f in OUT.glob("*.webp"))
    print(f"sheet art: {made} built, {skipped} kept, {len(list(OUT.glob('*.webp')))} in {OUT} ({total / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
