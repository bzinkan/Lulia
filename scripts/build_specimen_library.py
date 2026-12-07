"""
Build the specimen photo library (Phase 177): real photographs of the specimens a science class looks at most, kept in
src/lms_agents/assets/specimens/ and read by tools/specimen_photos.py.

Nothing here runs when a sheet is made, and nothing here goes to the network. A person found each photo on Wikimedia
Commons, checked its licence on its own file page (public domain or CC0, or CC BY; never share-alike, non-commercial or
no-derivatives), downloaded one copy, looked at it and wrote down what a student can see in it. Those copies are the
input; this script crops each one where the table says, makes it at most 1000 px on its longest side, and writes the
photos, manifest.json and README.md (the full credits).

    python scripts/build_specimen_library.py --from <folder of downloaded copies, one <source>.jpg each>
    python scripts/build_specimen_library.py --check     # the library as it is: files, hashes, licences, credits

To add a photo: find it, check its licence on its Commons page, download one copy, look at it, add a row to PICKS
(what it shows is written by the person who looked), build, and look at the result before committing.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.lms_agents.tools import specimen_photos  # noqa: E402

LONGEST = 1000
QUALITY = 82
MAX_BYTES = 200_000
COMMONS = "https://commons.wikimedia.org/wiki/File:"
CC0 = ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/")
CC_BY_2 = ("CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/")
CC_BY_4 = ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/")
BCC = ("Berkshire Community College Bioscience Image Library", "Berkshire Community College")
JSJ = ("James St. John", "James St. John")

CELLS = ["cell", "cells", "cell wall", "cell membrane", "nucleus", "organelle", "organelles", "microscope",
         "cell theory", "animal cell", "animal cells", "plant cell", "plant cells"]
PLANT = ["chloroplast", "chloroplasts", "photosynthesis", "plant", "plants"]
LIVING = ["single celled", "unicellular", "multicellular", "protist", "protists", "microorganism", "microorganisms",
          "microbe", "microbes", "pond water", "pond life", "cilia", "living things", "organism", "organisms"]
DIVIDING = ["mitosis", "cell division", "cell cycle", "dividing cells", "growth", "chromosome", "chromosomes"]
TISSUE = ["tissue", "tissues", "organ", "organs", "body system", "body systems", "levels of organization",
          "epithelial", "epithelium", "human body"]
MUSCLE = TISSUE + ["muscle", "muscles", "muscular system", "muscle tissue"]
BONE = TISSUE + ["bone", "bones", "skeleton", "skeletal system"]
BLOOD = TISSUE + ["blood", "circulatory system", "circulation", "heart", "immune system"]
NERVE = TISSUE + ["nerve", "nerves", "nervous system", "brain", "spinal cord"]
LEAF = ["leaf", "leaves", "photosynthesis", "stomata", "plant structure", "plant structures", "plant tissue",
        "plant tissues"]
IGNEOUS = ["rock", "rocks", "rock cycle", "igneous", "lava", "magma", "volcano", "volcanoes", "volcanic", "cooling"]
SEDIMENTARY = ["rock", "rocks", "rock cycle", "sedimentary", "sediment", "sediments", "weathering", "erosion",
               "deposition", "layers"]
MINERALS = ["mineral", "minerals", "crystal", "crystals", "rock", "rocks", "luster", "cleavage", "hardness"]

# One row a photo: id, what to call it, kind, view, the copy's file name in --from, Commons title, (author, short
# author), licence, crop (fractions of width and height: left, top, right, bottom), ink mode, what it shows, the words
# that name it, and the words that make it worth offering to a week.
PICKS = [
    dict(id="cheek_cells", name="Cheek cells", kind="microscope", view="under a microscope, stained blue",
         source="cheek_cells", title="Human epithelial cells stained with methylene blue dye.jpg",
         by=("Daliasalloum", "Daliasalloum"), licence=CC_BY_4, ink="light",
         shows="Three flat, blue-stained cells from the inside of a human cheek. Each has a thin, wrinkled outer edge "
               "and a darker oval nucleus; part of a fourth cell is at the bottom right.",
         match=["cheek cell", "cheek cells", "cheek epithelial", "inside of the cheek", "inside of a cheek",
                "cheek swab", "human cheek"], topics=CELLS),
    dict(id="onion_skin", name="Onion skin cells", kind="microscope", view="under a microscope (300×)",
         source="onion_skin_b", title="Living cells of onion epidermis (34062338020).jpg", by=BCC, licence=CC0,
         shows="Many long, brick-shaped cells from the thin skin of an onion, packed side by side in rows like a wall. "
               "Each has a clear outline (its cell wall) and a small round, brownish nucleus. The cells are pale grey, almost "
               "clear, with no green.",
         match=["onion skin", "onion epidermis", "onion cell", "onion cells", "onion peel", "onion skin cells"],
         topics=CELLS + PLANT),
    dict(id="elodea_leaf", name="Elodea leaf cells", kind="microscope", view="under a microscope (400×), not stained",
         source="elodea_leaf", title="Anacharis Magnified.jpg", by=("Lilyviolet", "Lilyviolet"), licence=CC_BY_4,
         crop=(0.33, 0.47, 0.90, 0.88),
         shows="Rows of long, rectangular cells in an Elodea (pondweed) leaf, filled with small green grains "
               "(chloroplasts), with dark lines between the cells. It is a little out of focus.",
         match=["elodea", "anacharis", "pondweed"], topics=CELLS + PLANT),
    dict(id="paramecium", name="Paramecium", kind="microscope", view="under a microscope, alive",
         source="paramecium", title="Paramécium caudátum.jpg", by=("MTadey", "MTadey"), licence=CC_BY_4,
         shows="A Paramecium, a single-celled living thing from pond water, shaped like a long slipper or oval, with "
               "many small grains inside it; parts of two or three more are at the edges.",
         match=["paramecium", "paramecia"], topics=LIVING + ["cell", "cells", "microscope"]),
    dict(id="root_tip", name="Onion root tip cells", kind="microscope", view="under a microscope (400×), stained",
         source="root_tip", title="Mitotic Stages in Apical Meristem of Allium Root Tip (37385548016).jpg", by=BCC,
         licence=CC0,
         shows="Box-shaped cells in rows from the growing tip of an onion root, each with a dark pink-purple nucleus; "
               "in a few cells the nucleus is a dense clump, where the cell is dividing.",
         match=["root tip", "onion root", "dividing plant cells", "cells dividing in a root", "root tip cells"],
         topics=DIVIDING + ["cell", "cells", "microscope"]),
    dict(id="stratified_squamous", name="Layered lining tissue", kind="microscope",
         view="a stained slice under a microscope (100×)", source="stratified_squamous",
         title="Epithelial Tissues Stratified Squamous Epithelium (40230837610).jpg", by=BCC, licence=CC0,
         shows="Many layers of cells stacked along a curved edge beside an empty white space. The cells near the open "
               "space are flatter; the deeper ones are rounder and more crowded.",
         match=["stratified squamous", "stratified epithelium", "layered epithelium", "layers of skin cells",
                "lining of the mouth", "lining of the esophagus", "esophagus lining"], topics=TISSUE + ["skin"]),
    dict(id="simple_squamous", name="Flat lining cells", kind="microscope",
         view="under a microscope (400×), seen from above, stained", source="simple_squamous",
         title="Epithelial Tissues Simple Squamous Epithelium (41722161301).jpg", by=BCC, licence=CC0,
         shows="A sheet of flat cells seen from above, fitted together like paving stones, each with one pale oval "
               "nucleus.",
         match=["simple squamous", "flat epithelial cells", "flat lining cells", "lining of blood vessels"],
         topics=TISSUE),
    dict(id="simple_columnar", name="Column-shaped lining cells", kind="microscope",
         view="a stained slice of the gut lining under a microscope (400×)", source="simple_columnar",
         title="Epithelial Tissues Simple Columnar Epithelium (27854452618).jpg", by=BCC, licence=CC0,
         shows="One row of tall, column-shaped cells side by side, each with a dark, long nucleus near its base.",
         match=["simple columnar", "columnar epithelium", "columnar cells", "lining of the intestine",
                "intestinal lining", "lining of the stomach", "lining of the small intestine"],
         topics=TISSUE + ["digestive system", "intestine", "small intestine"]),
    dict(id="skeletal_muscle", name="Skeletal muscle", kind="microscope", view="stained, under a microscope (200×)",
         source="skeletal_muscle", title="Muscle Tissue Skeletal Muscle Fibers (40153601630).jpg", by=BCC,
         licence=CC0,
         shows="Long, straight pink fibers side by side, with fine stripes across each and small dark nuclei along "
               "their edges.",
         match=["skeletal muscle", "striated muscle", "voluntary muscle", "skeletal muscle tissue"], topics=MUSCLE),
    dict(id="cardiac_muscle", name="Heart muscle", kind="microscope", view="stained, under a microscope (400×)",
         source="cardiac_muscle", title="Muscle Tissue Cardiac Muscle (28184529378).jpg", by=BCC, licence=CC0,
         shows="Pink fibers that run side by side and join or branch, with dark oval nuclei; small round red blood "
               "cells sit in thin channels between them.",
         match=["cardiac muscle", "heart muscle", "heart tissue", "cardiac muscle tissue"], topics=MUSCLE + ["heart"]),
    dict(id="smooth_muscle", name="Smooth muscle", kind="microscope", view="stained, under a microscope (400×)",
         source="smooth_muscle", title="Muscle Tissue Smooth (40087100490).jpg", by=BCC, licence=CC0,
         shows="Many spindle-shaped cells packed tightly, each with a long, thin, dark nucleus. There are no stripes.",
         match=["smooth muscle", "smooth muscle tissue"], topics=MUSCLE),
    dict(id="neuron", name="A nerve cell", kind="microscope", view="stained, under a microscope (400×)",
         source="neuron", title="Nervous Tissue Spinal Cord Motor Neuron (41850850692).jpg", by=BCC, licence=CC0,
         ink="light",
         shows="One large nerve cell stained purple: a big cell body with a dark nucleus and several long branches. "
               "The small dark dots around it are other cells.",
         match=["neuron", "neurons", "nerve cell", "nerve cells", "nervous tissue", "motor neuron"], topics=NERVE),
    dict(id="compact_bone", name="Bone", kind="microscope", view="a thin slice under a microscope (40×)",
         source="compact_bone", title="Connective Tissue Compact Bone (39978304590).jpg", by=BCC, licence=CC0,
         crop=(0.26, 0.20, 0.72, 0.76),
         shows="Rings of layers around small dark holes (canals), like tree rings, packed together, with tiny dark "
               "specks between the layers.",
         match=["bone tissue", "compact bone", "bone cells", "osteon", "osteons", "haversian", "bone under a microscope"],
         topics=BONE),
    dict(id="blood", name="Blood", kind="microscope", view="a stained drop of blood under a microscope (400×)",
         source="blood", title="Connective Tissue Human Blood Leukocyte Survey (41854907371).jpg", by=BCC, licence=CC0,
         ink="red",
         shows="Hundreds of round, pink-red cells with no nucleus, and a few larger cells with dark purple nuclei.",
         match=["blood cells", "blood cell", "red blood cells", "white blood cells", "blood smear", "human blood",
                "blood under a microscope", "blood tissue", "drop of blood"], topics=BLOOD),
    dict(id="fat", name="Fat tissue", kind="microscope", view="a stained slice under a microscope (100×)",
         source="fat", title="Connective Tissues Adipose (26915768267).jpg", by=BCC, licence=CC0,
         crop=(0.0, 0.0, 1.0, 0.70),
         shows="Large, empty-looking round cells packed like bubbles in foam, with thin purple walls.",
         match=["fat tissue", "fat cells", "fat cell", "adipose"], topics=TISSUE),
    dict(id="cartilage", name="Cartilage", kind="microscope", view="a stained slice under a microscope (200×)",
         source="cartilage", title="Connective Tissue Hyaline Cartilage (26989336187).jpg", by=BCC, licence=CC0,
         shows="Smooth, glassy pink material with many small cells sitting in little hollows, and a darker band "
               "along one edge.",
         match=["cartilage"], topics=BONE),
    dict(id="leaf_section", name="A leaf, cut across", kind="microscope",
         view="a stained slice across a lilac leaf under a microscope (100×)", source="leaf_section",
         title="Mesophyte leaf Syringia (34850169936).jpg", by=BCC, licence=CC0, crop=(0.0, 0.30, 1.0, 0.86),
         shows="A leaf cut across, seen from the side: thin top and bottom skin layers, a row of tall, packed cells "
               "under the top, looser cells with air spaces below, and a thick vein in the middle bulging downward.",
         match=["leaf cross section", "cross section of a leaf", "inside of a leaf", "leaf cut across",
                "leaf section", "palisade", "mesophyll", "slice of a leaf", "leaf tissue", "leaf tissues"],
         topics=LEAF),
    dict(id="granite", name="Granite", kind="rock", view="a polished piece, close up", source="granite",
         title='"Salisbury Pink Granite" (monzogranite, Salisbury Pluton, 411 Ma, Early Devonian; near Salisbury, '
               'North Carolina, USA) (14782500906).jpg', by=JSJ, licence=CC_BY_2,
         shows="Polished pink granite up close: interlocking crystals big enough to see, fitted together with no "
               "spaces between them. Most are pink; others are glassy grey-brown, a few are small and dark, and thin "
               "green streaks run through it.",
         match=["granite"], topics=IGNEOUS + MINERALS),
    dict(id="basalt", name="Basalt", kind="rock", view="a broken piece, close up", source="basalt",
         title="Basalt 8 (48674617291).jpg", by=JSJ, licence=CC_BY_2,
         shows="Dark grey, fine-grained rock with crystals too small to see and a rough broken surface.",
         match=["basalt"], topics=IGNEOUS),
    dict(id="vesicular_basalt", name="Basalt with gas holes", kind="rock", view="a piece, close up",
         source="vesicular_basalt", title="Vesicular basalt (16128028613).jpg", by=JSJ, licence=CC_BY_2,
         shows="Dark basalt full of round and oval holes left by gas bubbles.",
         match=["vesicular basalt", "basalt with gas holes", "basalt with holes", "gas bubbles in rock",
                "gas holes"], topics=IGNEOUS),
    dict(id="obsidian", name="Obsidian", kind="rock", view="a piece, close up", source="obsidian",
         title="Obsidian 4.jpg", by=JSJ, licence=CC_BY_2,
         shows="Black, smooth, shiny and glassy, with curved, shell-like broken surfaces and sharp edges, and no "
               "crystals.",
         match=["obsidian", "volcanic glass"], topics=IGNEOUS),
    dict(id="sandstone", name="Sandstone", kind="rock", view="a piece, close up", source="sandstone",
         title="Quartzose sandstone (lower Pottsville Group, Pennsylvanian; northwestern Pennsylvania, USA) 6.jpg",
         by=JSJ, licence=CC_BY_2,
         shows="Pale tan rock made of many tiny sand grains stuck together, with orange-brown patches.",
         match=["sandstone", "quartzose sandstone"], topics=SEDIMENTARY),
    dict(id="conglomerate", name="Conglomerate", kind="rock", view="a piece from Ohio, close up",
         source="conglomerate",
         title="Quartz-pebble conglomerate (Berne Conglomerate, Lower Mississippian; Dugway Outcrop, Newark, Ohio, USA) "
               "10 (32767725275).jpg", by=JSJ, licence=CC_BY_2, crop=(0.0, 0.12, 0.58, 1.0),
         shows="Rounded pebbles of different sizes and colours set in finer, darker sand and mud.",
         match=["conglomerate", "quartz pebble conglomerate"], topics=SEDIMENTARY),
    dict(id="shale", name="Shale", kind="rock", view="a piece from Ohio, close up", source="shale",
         title="Black shale (Sunbury Shale, Lower Mississippian; Tener Mountain roadcut, southern Ohio, USA) 17.jpg",
         by=JSJ, licence=CC_BY_2,
         shows="A flat, dark grey to black piece with a smooth, fine surface and straight broken edges.",
         match=["shale", "black shale"], topics=SEDIMENTARY),
    dict(id="limestone", name="Limestone with a fossil", kind="rock", view="a piece from Ohio, close up",
         source="limestone",
         title="Fossiliferous limestone (Columbus Limestone, Middle Devonian; Sullivant Quarry, Columbus, Ohio, USA) "
               "43 (40307722820).jpg", by=JSJ, licence=CC_BY_2,
         shows="A grey limestone surface with a white, horn-shaped fossil coral in the middle.",
         match=["limestone", "fossiliferous", "fossil coral", "fossil in limestone"],
         topics=SEDIMENTARY + ["fossil", "fossils"]),
    dict(id="quartz", name="Quartz crystal", kind="mineral", view="close up", source="quartz",
         title="Quartz crystal (32511707075).jpg", by=JSJ, licence=CC_BY_2,
         shows="A clear, six-sided crystal column ending in a point, with smooth flat faces, and smaller crystals at "
               "its side.",
         match=["quartz", "quartz crystal"], topics=MINERALS),
    dict(id="mica", name="Mica", kind="mineral", view="close up", source="mica",
         title="Red muscovite mica (North Bay area, Ontario.jpg", by=JSJ, licence=CC_BY_2,
         shows="Many thin, flat, shiny flakes stacked like the pages of a book (red muscovite).",
         match=["mica", "muscovite"], topics=MINERALS),
]


def _page(title: str) -> str:
    from urllib.parse import quote
    return COMMONS + quote(title.replace(" ", "_"), safe="(),;!'_-.")


def _prepare(path: Path, crop) -> tuple[bytes, int, int]:
    with Image.open(path) as im:
        im = im.convert("RGB")
        if crop:
            w, h = im.size
            im = im.crop((round(crop[0] * w), round(crop[1] * h), round(crop[2] * w), round(crop[3] * h)))
        # Small enough to sit inside a slide or a page: a lower quality first, then a smaller picture.
        for longest, quality in ((LONGEST, QUALITY), (LONGEST, 78), (LONGEST, 74), (900, 76), (800, 76), (700, 72)):
            shown = im.copy()
            shown.thumbnail((longest, longest), Image.LANCZOS)
            out = io.BytesIO()
            shown.save(out, format="JPEG", quality=quality, optimize=True)      # no EXIF or other metadata is copied
            if out.tell() <= MAX_BYTES:
                break
        return out.getvalue(), shown.width, shown.height


def entry_for(pick: dict, w: int, h: int, sha: str) -> dict:
    (author, short), (licence, licence_url) = pick["by"], pick["licence"]
    return {
        "name": pick["name"], "kind": pick["kind"], "view": pick["view"], "shows": pick["shows"],
        "match": pick["match"], "topics": list(dict.fromkeys(pick["topics"])), "ink": pick.get("ink", "grey"),
        "file": f"{pick['id']}.jpg", "w": w, "h": h, "sha256": sha,
        "credit": {"title": pick["title"].removesuffix(".jpg"), "author": author, "short_author": short,
                   "licence": licence, "licence_url": licence_url, "page": _page(pick["title"]),
                   "source": "Wikimedia Commons", "changes": "cropped and resized" if pick.get("crop") else "resized"},
    }


def readme(entries: dict) -> str:
    lines = [
        "# Specimen photos",
        "",
        "Real photographs of specimens a science class looks at, printed on Lulia's sheets, slides and teacher guides",
        "(Phase 177, `tools/specimen_photos.py`). Each was chosen and looked at by a person, and its licence was checked",
        "on its own Wikimedia Commons page: public domain or CC0, or CC BY with the credit below. Nothing share-alike,",
        "non-commercial or no-derivatives is kept, because Lulia is sold. Every photo prints with its credit.",
        "",
        "Built by `scripts/build_specimen_library.py` from one downloaded copy of each: cropped where noted, made at most",
        f"{LONGEST} px on its longest side, saved as JPEG. A sheet prints a grey copy made by code from the colour photo.",
        "",
        "| Photo | What it is | Title, author and source | Licence | Changed |",
        "|---|---|---|---|---|",
    ]
    for pid, e in entries.items():
        c = e["credit"]
        lines.append(f"| `{e['file']}` | {e['name']} | [{c['title']}]({c['page']}) by {c['author']}, "
                     f"{c['source']} | [{c['licence']}]({c['licence_url']}) | {c['changes']} |")
    lines += ["", "The CC0 photos are from the Berkshire Community College Bioscience Image Library, which dedicated",
              "them to the public domain; Lulia credits them anyway."]
    return "\n".join(lines) + "\n"


def build(source_dir: Path) -> dict:
    out_dir = specimen_photos.ASSET_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = {}
    for pick in PICKS:
        if not specimen_photos.licence_ok(pick["licence"][0]):
            raise SystemExit(f"{pick['id']}: licence {pick['licence'][0]} may not be used")
        path = source_dir / f"{pick['source']}.jpg"
        if not path.exists():
            raise SystemExit(f"{pick['id']}: no copy at {path}")
        image, w, h = _prepare(path, pick.get("crop"))
        (out_dir / f"{pick['id']}.jpg").write_bytes(image)
        entries[pick["id"]] = entry_for(pick, w, h, hashlib.sha256(image).hexdigest())
        print(f"{pick['id']:<20} {w}x{h} {round(len(image) / 1024)} KB  {pick['licence'][0]}")
    kept = {f"{pid}.jpg" for pid in entries}
    for stale in out_dir.glob("*.jpg"):
        if stale.name not in kept:
            stale.unlink()
            print("removed", stale.name)
    (out_dir / specimen_photos.MANIFEST_NAME).write_text(
        json.dumps({"specimens": entries}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "README.md").write_text(readme(entries), encoding="utf-8")
    specimen_photos.library.cache_clear()
    return entries


def check() -> int:
    entries = specimen_photos.read_manifest_file().get("specimens") or {}
    wrong = [p for pid, e in entries.items() for p in specimen_photos.problems(pid, e)]
    for line in wrong:
        print(line)
    total = sum((specimen_photos.ASSET_DIR / e["file"]).stat().st_size for e in entries.values()
                if (specimen_photos.ASSET_DIR / e["file"]).exists())
    print(f"{len(entries)} photos, {round(total / 1024)} KB, {len(wrong)} problems")
    return 1 if wrong else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="source", type=Path, help="folder with the downloaded copies")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.source:
        build(args.source)
    raise SystemExit(check())


if __name__ == "__main__":
    main()
