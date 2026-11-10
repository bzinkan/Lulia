# Picture library

400 small one-colour drawings of everyday things (animals, food, things, clothes,
vehicles, nature and places, people, body, actions and feelings) that worksheets
inline as SVG. `tools/picture_library.py` loads them; `tools/visual_renderer.py`
draws them in `picture_choice`, `pictures` and `counting_objects`.

## Where they come from

A curated subset of [Fluent UI Emoji](https://github.com/microsoft/fluentui-emoji),
"High Contrast" style, copyright (c) Microsoft Corporation, under the MIT licence.
The licence text is in `LICENSE-fluentui-emoji.txt` and must stay with these
files. MIT asks for nothing on the printed sheet: no credit line, no share-alike.

`manifest.json` records the pinned commit (`source.ref`) and, for every picture,
the Fluent folder and file it was taken from.

## What was changed

Each file was passed through `picture_library.normalize_svg`:

- only plain shape elements are kept (`path`, `g`, `circle`, ...); a file with
  anything else (script, style, image, use, text, gradients, masks) is refused;
- dark fills became `currentColor`, so the sheet's ink colour applies, and light
  fills became `#fff`;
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
3. Look at the new drawing at about 80 px. If a child would not name it with
   that word, take the entry out again.
4. Commit the manifest and the `.svg` together. `tests/test_picture_library.py`
   checks every bundled file.
