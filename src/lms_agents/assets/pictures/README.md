# Picture library

400 small drawings of everyday things (animals, food, things, clothes, vehicles,
nature and places, people, body, actions and feelings) that worksheets inline as
SVG. `tools/picture_library.py` loads them; `tools/visual_renderer.py` draws
them in `picture_choice`, `pictures` and `counting_objects`.

Every picture is here twice, the same drawing in two styles:

- `<name>.svg`: one colour, drawn in the sheet's ink. What a sheet shows by
  default, and what a black-and-white copier prints cleanly.
- `flat/<name>.svg`: flat colour. It goes into the page as a hidden second layer
  (`.pic-flat`); a page look shows it from its stylesheet. On a copier it prints
  as greys, and the yellow drawings go pale.

## Where they come from

A curated subset of [Fluent UI Emoji](https://github.com/microsoft/fluentui-emoji),
"High Contrast" style and "Flat" style, copyright (c) Microsoft Corporation, under
the MIT licence.
The licence text is in `LICENSE-fluentui-emoji.txt` and must stay with these
files. MIT asks for nothing on the printed sheet: no credit line, no share-alike.

`manifest.json` records the pinned commit (`source.ref`) and, for every picture,
the Fluent folder and the two files it was taken from (`from`, `flat_from`).

## What was changed

Each file was passed through `picture_library.normalize_svg`:

- only plain shape elements are kept (`path`, `g`, `circle`, ...); a file with
  anything else (script, style, image, use, text, gradients, masks) is refused;
- in a one-colour file dark fills became `currentColor`, so the sheet's ink
  colour applies, and light fills became `#fff`;
- a flat file keeps its colours, written `#rrggbb`. Three needed flattening:
  the violin's gradient fills became their first colour (shading that fades to
  nothing was left out), the teacher's drop shadow was taken off, and the swan,
  drawn on a slightly taller page, is fitted into the one-colour drawing's box;
- a clip the size of the whole drawing (an export artefact) was dropped.

The drawings themselves are not redrawn.

## The vocabulary is closed and curated

Each picture is filed under the one word a child would say for it, with a few
extra words for the same drawing (`also`: "hen" is also "chicken"). The Content
Agent is shown the list and can only ask for these. A word with no picture
prints as a word.

About 30 Fluent drawings were looked at and left out because they do not read at
card size (the plain sun, a stop sign with no word on it, sunglasses that look
like glasses). Fluent has no drawing at all for some K-1 staples: mop, jam,
mail carrier, bus driver, crossing guard, hop, jump.

## Adding or changing a picture

1. Add an entry to `manifest.json`: `"word": {"group": "...", "folder": "<Fluent folder name>"}`.
2. Run `python scripts/build_picture_library.py` (needs network; the app never runs it).
   It writes both styles and refuses the picture unless both pass the file check.
3. Look at both new drawings at about 80 px. If a child would not name them with
   that word, take the entry out again.
4. Commit the manifest and both `.svg` files together. `tests/test_picture_library.py`
   checks every bundled file.
