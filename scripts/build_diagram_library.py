"""
Build the science diagram library: unlabelled line drawings made OFFLINE with
the OpenAI Images API, kept as files in src/lms_agents/assets/diagrams/, and
labelled by code at render time (tools/diagram_library.py,
visual_renderer._render_library_diagram).

Nothing here runs when a sheet is rendered. A drawing is made once, looked at
by a person, given part anchors in manifest.json, and only then used. The
model is asked for NO text at all: every label, number and leader line on a
printed sheet is drawn by code, so it is always spelled right and always
agrees with the answer key.

Run it inside the api image so the key in .env.development is used and no
secret is copied anywhere (paths are the container's):

    docker run --rm --network lulia_default --env-file C:/GitHub/lulia/.env.development \
        -v <worktree>/src:/app/src -v <worktree>/scripts:/app/scripts -v <scratch>:/work \
        -w /app lulia-api:latest python scripts/build_diagram_library.py <command> ...

Use --library-dir /work/candidates before the command to keep and inspect
new drawings away from the bundled library until a person verifies their anchors.

Commands:
    draft  --subject plant_cell --model gpt-image-2.6-flare --quality medium --n 2
           Make drafts into --work/drafts/ and log each call's tokens and cost
           to --work/ledger.jsonl. Refuses a call that could take the total
           spend over --budget (default $5).
    keep   --subject plant_cell --draft /work/drafts/<file>.png
           Clean the draft (ink on transparent, trimmed, at most 900 px) into
           the library and write its manifest entry, keeping any part anchors
           already there.
    grid   --subject plant_cell
           A copy of the library drawing with a labelled 50 px grid, for
           reading part anchors off the picture.
    check  [--subject plant_cell]
           Verify the manifest (file present, hash, anchors inside the
           drawing) and draw every anchor as a numbered dot on a copy in
           --work/check/ to look at.
    colour --subject plant_cell
           A colour copy of the kept drawing from the Images edit endpoint (the
           same draft goes in, so the lines stay where the anchors are). Kept
           only when at least 95% of the lines are still within 3 px; cut to
           the line drawing's frame, outside paper transparent.
    spend  Print the ledger: every call, its tokens and cost, and the total.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import io
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.lms_agents.tools import diagram_library  # noqa: E402

# OpenAI's price for both gpt-image-2.6 models: $30 per million image output
# tokens. The text input price is not in the brief this was built from; the
# figure below is an assumption (a 300-token prompt costs well under a cent at
# any plausible price), and the ledger keeps the raw token counts.
OUTPUT_PRICE_PER_MTOK = 30.0
INPUT_TEXT_PRICE_PER_MTOK = 5.0   # assumed
INPUT_IMAGE_PRICE_PER_MTOK = 10.0  # assumed; no image inputs are sent
GUARD_PER_IMAGE_USD = 0.40        # assumed worst case for one image before any call has been measured

MAX_SIDE = 900          # px of a kept drawing's longer side (about 250 dpi at the size a sheet prints it)
WHITE_CUTOFF = 238      # grey above this is paper, not ink

STYLE = (
    "A black-and-white line drawing for a printed grade 5 science worksheet that will be run through a "
    "black-and-white photocopier. Clean, even black outlines on a plain white background, like a science "
    "textbook line diagram or a colouring-book page. No colour, no grey fills, no gradients, no photographic "
    "shading; simple stippling or hatching in black only where it helps tell two parts apart.\n"
    "VERY IMPORTANT: the picture must contain NO text of any kind. No words, no letters, no numbers, no labels, "
    "no title, no caption, no legend, no label lines or leader lines, no callout boxes, no arrows pointing at "
    "parts. A teacher will add the labels later.\n"
    "Centre the drawing with a wide empty white margin on every side. Every part listed below must be drawn "
    "clearly, large enough to point to with a pencil, and easy to tell from the parts next to it."
)

SUBJECTS: dict[str, dict] = {
    "animal_cell": {
        "title": "animal cell", "size": "1536x1024", "grade": "high school",
        "prompt": "An animal cell in cross-section with a thin plasma membrane, cytoplasm, round "
                  "nucleus with nucleolus, folded rough ER with ribosomes, a curved stack of Golgi "
                  "cisternae and two mitochondria with cristae. Separate structures for leader lines. "
                  "No wall, chloroplasts or large central vacuole.",
    },
    "mitosis": {
        "title": "phases of mitosis", "size": "1536x1024", "grade": "high school",
        "prompt": "Four equal-sized animal-cell diagrams from left to right in a single strip. "
                  "Draw prophase (condensed doubled chromosomes), metaphase (doubled chromosomes "
                  "aligned at the equator), anaphase (sister chromatids separated towards opposite poles), "
                  "telophase (two reforming nuclei, beginning cleavage furrow). Use a small consistent "
                  "chromosome count throughout. No arrows, lettering, or extra cells.",
    },
    "dna": {
        "title": "DNA double helix", "size": "1024x1536", "grade": "high school",
        "prompt": "Close-up molecular schematic of double-stranded DNA. Show two sugar-phosphate "
                  "backbones with alternating pentagonal deoxyribose and small circular phosphates, "
                  "inward paired nitrogenous bases connected by dashed hydrogen bonds. Twist the "
                  "antiparallel backbones and keep a central base pair in frontal view. No letters.",
    },
    "cell_membrane": {
        "title": "cell membrane", "size": "1536x1024", "grade": "high school",
        "prompt": "A short side-on section of a fluid mosaic membrane, with two layers of phospholipids. "
                  "Round hydrophilic heads face the aqueous sides; paired hydrophobic tails face inward. "
                  "One transmembrane channel spans the bilayer with an open aqueous pore. A short "
                  "branched carbohydrate projects from one protein on the outer surface.",
    },
    "chloroplast": {
        "title": "chloroplast", "size": "1536x1024", "grade": "high school",
        "prompt": "An individual chloroplast cut away with distinct outer and inner envelope membranes. "
                  "Inside the stroma show three grana as coin-like stacks of flattened thylakoid sacs, "
                  "one exposed thylakoid, and stroma lamellae linking stacks. Leave open space around "
                  "stacks and between membranes for pointing.",
    },
    "mitochondrion": {
        "title": "mitochondrion", "size": "1536x1024", "grade": "high school",
        "prompt": "A single mitochondrion in longitudinal section. Smooth uninterrupted outer "
                  "membrane, inner membrane folded inward as cristae continuous with the inner "
                  "membrane, visible intermembrane space and broad open matrix. Leave room for "
                  "a leader to end within each compartment.",
    },
    "plant_cell": {
        "title": "plant cell",
        "size": "1536x1024",
        "prompt": (
            "Subject: one plant cell, drawn flat as a cross-section, shaped like a slightly rounded rectangle "
            "that is wider than it is tall. Parts to show:\n"
            "- the cell wall: a thick double outer line all the way round;\n"
            "- the cell membrane: a thin single line just inside the cell wall, following it;\n"
            "- one large central vacuole: a big smooth-edged sac filling the middle of the cell;\n"
            "- the nucleus: a round body with a double outline and a small dark dot (the nucleolus) inside, "
            "pressed against the side of the vacuole;\n"
            "- about six chloroplasts: small ovals with short stacked lines inside, spread around the edge of "
            "the cell;\n"
            "- three or four mitochondria: small bean shapes with a wavy folded line inside;\n"
            "- the cytoplasm: the space between the vacuole and the membrane, with a few tiny dots."
        ),
        # Brian, 2026-11-18: the first cell was too plain ("needs to be more
        # detailed and represent the organelles better"). Textbook organelles:
        "variants": {
            "detailed": (
                "Subject: one plant cell drawn flat as a cross-section, a slightly rounded rectangle that is wider "
                "than it is tall, drawn the way a middle-school life science textbook draws it. Every organelle "
                "below must look the way textbooks draw it and sit apart from the others with a little space "
                "around it:\n"
                "- cell wall: a thick double outer line all the way round;\n"
                "- cell membrane: a thin single line just inside the cell wall, following it;\n"
                "- central vacuole: one large smooth sac with its own thin outline, about a third of the cell, "
                "off to one side;\n"
                "- nucleus: a large round body with a double outline (the nuclear envelope) broken by a few small "
                "gaps (nuclear pores), a solid dark round nucleolus inside it, and fine speckles of chromatin;\n"
                "- rough endoplasmic reticulum: four or five wavy, folded, parallel flattened tubes curving around "
                "one side of the nucleus, with tiny ribosome dots along their outer edges;\n"
                "- smooth endoplasmic reticulum: a small network of smooth, branching, rounded tubes with no dots, "
                "next to the rough endoplasmic reticulum;\n"
                "- Golgi apparatus: a stack of four or five curved, flattened sacs like a stack of bent pancakes, "
                "with a few small round vesicles budding off its ends;\n"
                "- chloroplasts (about five): ovals with a double outline, each holding several small stacks of "
                "coin-like discs (grana) joined by thin lines;\n"
                "- mitochondria (three or four): bean shapes with a smooth outer outline and an inner line folded "
                "into finger-like ridges (cristae);\n"
                "- ribosomes: many tiny dots scattered through the cytoplasm;\n"
                "- cytoplasm: the space between everything, inside the membrane."
            ),
        },
    },
    "flowering_plant": {
        "title": "parts of a flowering plant",
        "size": "1024x1536",
        "prompt": (
            "Subject: one whole flowering plant drawn from the side, standing upright, with the ground cut away "
            "so the roots show. Parts to show:\n"
            "- one large open flower at the top, seen from the side, with five clearly separate petals;\n"
            "- one closed flower bud on a short side stalk below the flower;\n"
            "- one straight stem from the ground to the flower;\n"
            "- four leaves with a centre vein and side veins, attached in pairs along the stem;\n"
            "- a straight horizontal line for the ground, with a band of soil below it shown with sparse dots;\n"
            "- a branching root system spreading down into the soil, with a main root and many thin side roots."
        ),
    },
    "water_cycle": {
        "title": "the water cycle",
        "size": "1536x1024",
        "prompt": (
            "Subject: a simple landscape that shows the water cycle. Parts to show:\n"
            "- the sun in the upper left corner, a circle with short rays;\n"
            "- an ocean along the bottom left with a few wave lines;\n"
            "- mountains on the right with a little snow on the peaks;\n"
            "- a river that runs down from the mountains across the land into the ocean;\n"
            "- three or four clouds across the top;\n"
            "- rain falling as short slanted lines from a dark cloud over the mountains;\n"
            "- three wavy upward arrows rising from the ocean surface toward the clouds (water evaporating);\n"
            "- one curved arrow along the clouds from the left side toward the cloud over the mountains;\n"
            "- a few small trees on the land between the mountains and the ocean.\n"
            "The arrows are plain drawn arrows with nothing written on or near them."
        ),
    },
    "earth_layers": {
        "title": "layers of the Earth",
        "size": "1024x1024",
        "prompt": (
            "Subject: planet Earth as a globe with a wedge cut out (like a slice removed from an orange) so the "
            "inside layers show as nested curved bands. Parts to show:\n"
            "- the crust: a very thin outer layer, with the continents drawn as outlines on the outside of the "
            "globe;\n"
            "- the mantle: a thick layer under the crust, filled with sparse dots;\n"
            "- the outer core: a layer under the mantle, filled with fine wavy lines;\n"
            "- the inner core: a solid ball at the very centre, filled with dense dots.\n"
            "Each inside layer must have its own pattern so the layers can be told apart on a black-and-white copy."
        ),
        # The wedge cutaway came out with the core off the Earth's centre from
        # both models; a flat cross-section is geometry the models keep right.
        "variants": {
            "cross_section": (
                "Subject: the Earth cut in half, seen flat and straight on, as a cross-section: four circles that "
                "share the same centre point, like the rings of a cut onion, filling a big round disc. Parts to "
                "show, from the outside in:\n"
                "- the crust: a very thin outer ring, plain white, between two close black circles;\n"
                "- the mantle: the thickest ring, filled with sparse dots;\n"
                "- the outer core: a ring filled with fine wavy lines;\n"
                "- the inner core: the solid round centre, filled with dense dots.\n"
                "The inner core's width is about one fifth of the whole disc. Each ring must have its own pattern so "
                "the layers can be told apart on a black-and-white copy. No globe, no continents, no perspective, no "
                "background."
            ),
        },
    },
}


# ---------------------------------------------------------------------------
# Ledger and costs
# ---------------------------------------------------------------------------

def _ledger_path(work: Path) -> Path:
    return work / "ledger.jsonl"


def _ledger(work: Path) -> list[dict]:
    p = _ledger_path(work)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _spent(work: Path) -> float:
    return round(sum(r.get("cost_usd", 0.0) for r in _ledger(work)), 4)


def _cost(usage: dict) -> float:
    details = usage.get("input_tokens_details") or {}
    text_in = details.get("text_tokens", usage.get("input_tokens", 0) if not details else 0) or 0
    image_in = details.get("image_tokens", 0) or 0
    out = usage.get("output_tokens", 0) or 0
    return round(
        out * OUTPUT_PRICE_PER_MTOK / 1e6
        + text_in * INPUT_TEXT_PRICE_PER_MTOK / 1e6
        + image_in * INPUT_IMAGE_PRICE_PER_MTOK / 1e6,
        5,
    )


def _guess_per_image(work: Path, model: str, quality: str, size: str) -> float:
    """The most one more image could cost: the dearest one already logged for
    this model, quality and size (with 25% slack), else the fixed guard."""
    seen = [r["cost_usd"] / max(1, r.get("n", 1)) for r in _ledger(work)
            if r.get("model") == model and r.get("quality") == quality and r.get("size") == size]
    return max(seen) * 1.25 if seen else GUARD_PER_IMAGE_USD


# ---------------------------------------------------------------------------
# Image clean-up
# ---------------------------------------------------------------------------

def _on_paper(raw: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    paper = Image.new("RGBA", im.size, (255, 255, 255, 255))
    paper.alpha_composite(im)
    return paper.convert("RGB")


def _frame(grey: Image.Image) -> tuple[tuple[int, int, int, int], tuple[int, int]]:
    """(crop box, final size) of a draft: the drawing with a small margin, the
    longer side at most MAX_SIDE. The colour copy reuses the line drawing's
    frame so the part anchors fit both."""
    ink = grey.point(lambda p: 255 if p < WHITE_CUTOFF else 0)
    box = ink.getbbox() or (0, 0, grey.width, grey.height)
    pad = max(6, round(0.015 * max(grey.size)))
    box = (max(0, box[0] - pad), max(0, box[1] - pad), min(grey.width, box[2] + pad), min(grey.height, box[3] + pad))
    w, h = box[2] - box[0], box[3] - box[1]
    scale = min(1.0, MAX_SIDE / max(w, h))
    return box, (round(w * scale), round(h * scale))


def clean_drawing(raw: bytes) -> Image.Image:
    """The draft as the library keeps it: black ink whose opacity is how dark
    the drawing was (so it prints on any page colour), trimmed to the drawing
    with a small margin, the longer side at most MAX_SIDE, 16 levels of ink."""
    grey = _on_paper(raw).convert("L")
    box, size = _frame(grey)
    grey = grey.crop(box)
    if grey.size != size:
        grey = grey.resize(size, Image.LANCZOS)
    alpha = grey.point(lambda p: 0 if p >= WHITE_CUTOFF else min(255, round((255 - p) * 255 / (255 - 20))))
    alpha = alpha.point(lambda a: min(255, round(a / 17) * 17))
    black = Image.new("L", grey.size, 0)
    return Image.merge("LA", (black, alpha))


def clean_colour(raw: bytes, line_draft: bytes) -> Image.Image:
    """The colour copy as the library keeps it: cut to the line drawing's frame
    and size, the paper around the drawing made transparent (white reached
    from the edges only, so white inside the drawing stays), a 64-colour
    palette."""
    from PIL import ImageDraw
    rgb = _on_paper(raw)
    line = _on_paper(line_draft)
    if rgb.size != line.size:
        rgb = rgb.resize(line.size, Image.LANCZOS)
    box, size = _frame(line.convert("L"))
    rgb = rgb.crop(box)
    if rgb.size != size:
        rgb = rgb.resize(size, Image.LANCZOS)
    # Mark the outside paper by flooding from every edge pixel that is near white.
    mask_src = rgb.convert("L").point(lambda p: 255 if p >= WHITE_CUTOFF else 0).convert("RGB")
    for x in range(0, mask_src.width, 4):
        for y in (0, mask_src.height - 1):
            if mask_src.getpixel((x, y)) == (255, 255, 255):
                ImageDraw.floodfill(mask_src, (x, y), (255, 0, 0))
    for y in range(0, mask_src.height, 4):
        for x in (0, mask_src.width - 1):
            if mask_src.getpixel((x, y)) == (255, 255, 255):
                ImageDraw.floodfill(mask_src, (x, y), (255, 0, 0))
    r, g, _ = mask_src.split()
    from PIL import ImageChops
    alpha = ImageChops.invert(ImageChops.subtract(r, g))   # flooded (255, 0, 0) -> 0, everything else -> 255
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    # A palette image with transparency stays a fraction of the size of RGBA.
    return out.quantize(colors=64, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)


def line_drift(line_draft: bytes, colour: bytes) -> tuple[float, float]:
    """(share of the line drawing's lines that still have a dark pixel within
    3 px in the colour copy, share of the colour copy's dark pixels with no
    line within 3 px). A colour copy is only usable when its lines did not
    move, because the part anchors were placed on the line drawing."""
    from PIL import ImageFilter
    a = _on_paper(line_draft).convert("L")
    c = _on_paper(colour).convert("L").resize(a.size)
    la, lc = (im.point(lambda p: 255 if p < 110 else 0) for im in (a, c))
    na, nc = (im.filter(ImageFilter.MaxFilter(7)) for im in (la, lc))
    pa, pc, qa, qc = (list(im.getdata()) for im in (la, lc, na, nc))
    kept = sum(1 for x, y in zip(pa, qc) if x and y) / max(1, sum(1 for x in pa if x))
    new = sum(1 for x, y in zip(pc, qa) if x and not y) / max(1, sum(1 for x in pc if x))
    return kept, new


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_draft(args) -> None:
    from openai import OpenAI, BadRequestError

    spec = SUBJECTS[args.subject]
    work = Path(args.work)
    (work / "drafts").mkdir(parents=True, exist_ok=True)
    size = args.size or spec["size"]
    body = spec["variants"][args.variant] if args.variant else spec["prompt"]
    style = STYLE.replace("grade 5", spec.get("grade", "grade 5"))
    prompt = f"{style}\n\n{body}"
    if args.extra:
        prompt += f"\n{args.extra}"

    per = _guess_per_image(work, args.model, args.quality, size)
    spent = _spent(work)
    if spent + per * args.n > args.budget:
        sys.exit(f"refused: spent ${spent:.4f}, this call could cost ${per * args.n:.4f}, budget ${args.budget:.2f}")

    client = OpenAI()
    params = {"model": args.model, "prompt": prompt, "size": size, "quality": args.quality, "n": args.n,
              "output_format": "png", "background": "opaque"}
    dropped: list[str] = []
    t0 = time.time()
    while True:
        try:
            resp = client.images.generate(**params)
            break
        except BadRequestError as exc:
            # Drop a parameter this model does not take and try again (never the prompt or model).
            bad = getattr(exc, "param", None)
            if bad not in ("background", "output_format", "quality", "n", "size") or bad not in params:
                raise
            dropped.append(f"{bad}={params.pop(bad)}")
            print(f"  model refused {dropped[-1]}: {str(exc)[:160]}")
    seconds = round(time.time() - t0, 1)

    usage = resp.usage.model_dump() if getattr(resp, "usage", None) else {}
    cost = _cost(usage)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    short = args.model.rsplit("-", 1)[-1] + (f"_{args.variant}" if args.variant else "")
    files = []
    for i, item in enumerate(resp.data):
        raw = base64.b64decode(item.b64_json)
        name = f"{args.subject}__{short}_{args.quality}__{stamp}_{i}.png"
        (work / "drafts" / name).write_bytes(raw)
        files.append(name)
    row = {
        "when": stamp, "subject": args.subject, "model": args.model, "quality": args.quality, "size": size,
        "n": len(files), "dropped": dropped, "usage": usage, "cost_usd": cost, "seconds": seconds, "files": files,
        "extra": args.extra or "", "variant": args.variant or "",
    }
    with _ledger_path(work).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    print(f"{args.subject} {args.model} {args.quality} {size} x{len(files)}: "
          f"in {usage.get('input_tokens')} out {usage.get('output_tokens')} tokens, ${cost:.4f}, {seconds}s "
          f"(total ${_spent(work):.4f} of ${args.budget:.2f})")
    for f in files:
        print(f"  drafts/{f}")


def cmd_keep(args) -> None:
    spec = SUBJECTS[args.subject]
    work = Path(args.work)
    draft = Path(args.draft)
    raw = draft.read_bytes()
    im = clean_drawing(raw)
    data = _png(im)
    diagram_library.ASSET_DIR.mkdir(parents=True, exist_ok=True)
    out = diagram_library.ASSET_DIR / f"{args.subject}.png"
    out.write_bytes(data)

    call = next((r for r in _ledger(work) if draft.name in r.get("files", [])), {})
    manifest = diagram_library.read_manifest_file()
    entry = manifest["diagrams"].get(args.subject, {})
    old_size = (entry.get("width"), entry.get("height"))
    entry.update({
        "title": spec["title"],
        "file": out.name,
        "width": im.width,
        "height": im.height,
        "sha256": hashlib.sha256(data).hexdigest(),
        "made_with": {
            "model": call.get("model"), "quality": call.get("quality"), "size": call.get("size"),
            "cost_usd": round(call.get("cost_usd", 0.0) / max(1, call.get("n", 1)), 4),
            "date": dt.date.today().isoformat(), "draft": draft.name,
        },
    })
    entry.setdefault("aliases", [spec["title"]])
    entry.setdefault("parts", {})
    if old_size != (im.width, im.height) and entry["parts"] and old_size != (None, None):
        print(f"  WARNING: the drawing changed size {old_size} -> {(im.width, im.height)}; re-place every anchor")
    manifest["diagrams"][args.subject] = entry
    diagram_library.write_manifest_file(manifest)
    print(f"kept {out} {im.width}x{im.height} {len(data) // 1024} KB")


COLOUR_PROMPT = (
    "Colour in this black-and-white science line drawing for a classroom slide. Keep EVERY black line exactly "
    "where it is, the same shape and thickness: do not move, redraw, add or remove any line, dot or shape. Only "
    "fill the spaces between the lines with soft, flat, friendly colours, like a textbook diagram ({hints}). Plain "
    "white background. No text, letters, numbers, labels or shading."
)
COLOUR_HINTS = {
    "plant_cell": "cell wall light brown, cytoplasm pale yellow, central vacuole light blue, nucleus light purple "
                  "with a darker purple nucleolus, rough and smooth endoplasmic reticulum pink, Golgi apparatus "
                  "light orange, vesicles light orange, chloroplasts green, mitochondria orange, ribosome dots "
                  "left black",
    "water_cycle": "sky left white, sun yellow, clouds very light grey with the rain cloud a darker blue-grey, "
                   "ocean and river blue, land and hills light green, trees green with brown trunks, mountains "
                   "brown-grey with white snow, arrows left black",
    "flowering_plant": "petals pink, centre of the flower yellow, bud pink and green, stem and leaves green, "
                       "soil light brown, roots tan",
    "earth_layers": "crust brown, mantle orange-red, outer core orange, inner core yellow",
}
MIN_LINES_KEPT = 0.95


def cmd_colour(args) -> None:
    """A colour copy of a kept drawing, made by the Images edit endpoint from
    the same draft, kept only when its lines did not move."""
    from openai import OpenAI, BadRequestError

    work = Path(args.work)
    manifest = diagram_library.read_manifest_file()
    entry = manifest["diagrams"][args.subject]
    draft = work / "drafts" / entry["made_with"]["draft"]
    size = entry["made_with"].get("size") or SUBJECTS[args.subject]["size"]
    if args.reuse:
        # Clean the colour draft already made again (no call): its cost is in the ledger.
        name = entry["colour"]["made_with"]["draft"]
        raw = (work / "drafts" / name).read_bytes()
        cost = entry["colour"]["made_with"]["cost_usd"]
        kept, new = line_drift(draft.read_bytes(), raw)
        print(f"{args.subject} colour (reused drafts/{name}): lines kept {kept:.1%}, new lines {new:.1%}")
    else:
        ledger_model = f"{args.model}:edit"
        per = _guess_per_image(work, ledger_model, args.quality, size)
        if _spent(work) + per > args.budget:
            sys.exit(f"refused: spent ${_spent(work):.4f}, budget ${args.budget:.2f}")
        params = {"model": args.model, "prompt": COLOUR_PROMPT.format(hints=COLOUR_HINTS[args.subject]),
                  "size": size, "quality": args.quality}
        t0 = time.time()
        while True:
            try:
                with draft.open("rb") as fh:
                    resp = OpenAI().images.edit(image=fh, **params)
                break
            except BadRequestError as exc:
                bad = getattr(exc, "param", None)
                if bad not in ("quality", "size") or bad not in params:
                    raise
                params.pop(bad)
        seconds = round(time.time() - t0, 1)
        usage = resp.usage.model_dump() if getattr(resp, "usage", None) else {}
        cost = _cost(usage)
        raw = base64.b64decode(resp.data[0].b64_json)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"{args.subject}__{args.model.rsplit('-', 1)[-1]}_colour_{args.quality}__{stamp}.png"
        (work / "drafts" / name).write_bytes(raw)
        with _ledger_path(work).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"when": stamp, "subject": args.subject, "model": ledger_model, "quality": args.quality,
                                 "size": size, "n": 1, "dropped": [], "usage": usage, "cost_usd": cost,
                                 "seconds": seconds, "files": [name], "extra": "colour", "variant": "colour"}) + "\n")
        kept, new = line_drift(draft.read_bytes(), raw)
        print(f"{args.subject} colour {args.model} {args.quality}: ${cost:.4f}, {seconds}s; lines kept {kept:.1%}, "
              f"new lines {new:.1%} (total ${_spent(work):.4f})")
    if kept < MIN_LINES_KEPT:
        print(f"  NOT KEPT: lines moved (need {MIN_LINES_KEPT:.0%}); drafts/{name}")
        return
    im = clean_colour(raw, draft.read_bytes())
    data = _png(im)
    out = diagram_library.ASSET_DIR / f"{args.subject}.colour.png"
    out.write_bytes(data)
    entry["colour"] = {"file": out.name, "sha256": hashlib.sha256(data).hexdigest(),
                       "made_with": {"model": args.model, "quality": args.quality, "cost_usd": cost,
                                     "date": dt.date.today().isoformat(), "draft": name,
                                     "lines_kept": round(kept, 4)}}
    diagram_library.write_manifest_file(manifest)
    print(f"  kept {out} {im.width}x{im.height} {len(data) // 1024} KB")


def _font(size: int):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _on_white(subject: str) -> Image.Image:
    entry = diagram_library.read_manifest_file()["diagrams"][subject]
    im = Image.open(diagram_library.ASSET_DIR / entry["file"]).convert("RGBA")
    paper = Image.new("RGBA", im.size, (255, 255, 255, 255))
    paper.alpha_composite(im)
    return paper


def cmd_grid(args) -> None:
    work = Path(args.work)
    (work / "grid").mkdir(parents=True, exist_ok=True)
    im = _on_white(args.subject)
    draw = ImageDraw.Draw(im)
    font = _font(14)
    step = args.step
    for x in range(0, im.width, step):
        major = x % (step * 2) == 0
        draw.line([(x, 0), (x, im.height)], fill=(0, 120, 255, 255) if major else (120, 190, 255, 255), width=1)
        if major:
            draw.text((x + 2, 2), str(x), fill=(0, 80, 220, 255), font=font)
    for y in range(0, im.height, step):
        major = y % (step * 2) == 0
        draw.line([(0, y), (im.width, y)], fill=(255, 80, 0, 255) if major else (255, 170, 120, 255), width=1)
        if major:
            draw.text((2, y + 2), str(y), fill=(220, 60, 0, 255), font=font)
    out = work / "grid" / f"{args.subject}_grid.png"
    im.convert("RGB").save(out)
    print(out)


def cmd_check(args) -> None:
    work = Path(args.work)
    (work / "check").mkdir(parents=True, exist_ok=True)
    manifest = diagram_library.read_manifest_file()
    problems = diagram_library.check_manifest(manifest)
    for p in problems:
        print(f"PROBLEM {p}")
    subjects = [args.subject] if args.subject else sorted(manifest["diagrams"])
    for sid in subjects:
        entry = manifest["diagrams"][sid]
        if not (diagram_library.ASSET_DIR / entry["file"]).exists():
            continue
        im = _on_white(sid)
        draw = ImageDraw.Draw(im)
        font = _font(16)
        for i, (name, part) in enumerate(entry.get("parts", {}).items(), 1):
            x, y = part["anchor"]
            draw.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(230, 40, 40, 255), outline=(255, 255, 255, 255), width=2)
            draw.text((x + 10, y - 9), f"{i} {name}", fill=(200, 0, 0, 255), font=font,
                      stroke_width=3, stroke_fill=(255, 255, 255, 255))
        out = work / "check" / f"{sid}_anchors.png"
        im.convert("RGB").save(out)
        print(f"{sid}: {len(entry.get('parts', {}))} parts -> {out}")
    if not problems:
        print("manifest OK")


def cmd_spend(args) -> None:
    rows = _ledger(Path(args.work))
    by_model: dict[str, list[float]] = {}
    for r in rows:
        u = r.get("usage") or {}
        print(f"{r['when']} {r['subject']:<16} {r['model']:<24} {r['quality']:<7} {r['size']:<10} x{r['n']} "
              f"out {u.get('output_tokens')} in {u.get('input_tokens')} ${r['cost_usd']:.4f} {r['seconds']}s")
        by_model.setdefault(r["model"], []).append(r["cost_usd"])
    for m, costs in by_model.items():
        print(f"{m}: {len(costs)} calls ${sum(costs):.4f}")
    print(f"TOTAL ${sum(r['cost_usd'] for r in rows):.4f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default=os.environ.get("DIAGRAM_WORK_DIR", "/work"))
    ap.add_argument("--library-dir", type=Path, help="separate library for drafts awaiting human anchor review")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("draft")
    d.add_argument("--subject", required=True, choices=sorted(SUBJECTS))
    d.add_argument("--model", default="gpt-image-2.6-flare")
    d.add_argument("--quality", default="medium")
    d.add_argument("--size", default="")
    d.add_argument("--n", type=int, default=1)
    d.add_argument("--extra", default="", help="one more line for the prompt (a fix after looking at a draft)")
    d.add_argument("--variant", default="", help="a named prompt variant of the subject (SUBJECTS[...]['variants'])")
    d.add_argument("--budget", type=float, default=5.0)

    k = sub.add_parser("keep")
    k.add_argument("--subject", required=True, choices=sorted(SUBJECTS))
    k.add_argument("--draft", required=True)

    g = sub.add_parser("grid")
    g.add_argument("--subject", required=True)
    g.add_argument("--step", type=int, default=25)

    c = sub.add_parser("check")
    c.add_argument("--subject", default="")

    co = sub.add_parser("colour")
    co.add_argument("--subject", required=True, choices=sorted(SUBJECTS))
    co.add_argument("--model", default="gpt-image-2.6-sunburst")
    co.add_argument("--quality", default="high")
    co.add_argument("--budget", type=float, default=5.0)
    co.add_argument("--reuse", action="store_true", help="clean the colour draft already made again, with no call")

    sub.add_parser("spend")

    args = ap.parse_args()
    if args.library_dir:
        diagram_library.ASSET_DIR = args.library_dir
    {"draft": cmd_draft, "keep": cmd_keep, "grid": cmd_grid, "check": cmd_check, "spend": cmd_spend,
     "colour": cmd_colour}[args.cmd](args)


if __name__ == "__main__":
    main()
