# Content v2 — AI-generated, EDITABLE worksheets on a canvas

Parked plan for when the content track is switched back on (`LULIA_PRODUCT_MODE=full`
+ `LULIA_MATERIAL_SOURCE=generate`). This is the successor to the v1 content attempts
(slides/worksheets), which failed on visual quality, garbled in-image text, and the
inability for teachers to fix the AI's mistakes.

## The core idea (and why it's the right reframe)

Render AI output onto an **editable canvas** instead of a static PDF/PNG. This fixes the
two things that killed v1:
1. **Text was baked into AI images → garbled.** On a canvas it's a real, editable text node.
2. **Teachers couldn't fix mistakes.** On a canvas they drag/edit/retype the last 10%.

This makes "AI is near, not perfect" *good enough*: the teacher polishes, the AI doesn't
have to be flawless.

## The architecture — DO NOT let the AI emit pixel coordinates

LLMs are bad at precise x/y layout — raw `{"x":100,"y":50}` output produces overlapping,
misaligned messes. Instead:

```
AI (GPT-5.5 / Claude) → SEMANTIC structure  → auto-layout engine (our code) → editable canvas → teacher edits → export PDF/SVG
   (passage, question[type], visual-spec,        (positions/sizes,
    section, answer-space)                         non-overlap, page flow)
```

The AI produces **what** (a reading passage, a question of type X, a fraction-bar visual
spec, an answer box); **our code** decides **where** (positions, page breaks, non-collision).

## We already have half of this

- `tools/visual_renderer.py` — 19 structured visual types (ten_frame, fraction_bar,
  coordinate_grid, number_line, …) → SVG. These become canvas shapes.
- The content agent (`crews/assignment_crew.py::run_content_agent`) already emits structured
  questions with `visual` objects + answers. That structured output is the canvas blueprint.
- The slide/worksheet renderers + `slide_generator_spec.md` patterns carry over.
So v2 = add the **editable canvas + auto-layout** layer onto the existing structured-content
generation. Not a from-scratch build.

## Canvas tech choice

Lulia frontend = **Next.js / React**.
- **Fabric.js** — fixed-page object model. **Best for printable 8.5×11 worksheets** (page-bound, prints cleanly).
- **Tldraw** — React infinite canvas, great programmatic shape API + AI-integration story. Best for whiteboard-y / mind-map / matching-game layouts.
- Excalidraw — hand-drawn aesthetic.
Likely **Fabric.js for worksheets**, Tldraw for free-form activities.

## Open problems carried over (not solved by the canvas)
- **Image sourcing** — diagrams/photos still need generation (garbled-label issue, see
  `slides-library-paused.md`: AI art + our overlaid labels) or stock. The canvas makes labels
  editable, which helps, but where the *art* comes from is unsolved.
- **Content quality/rigor** — editability relocates the quality problem; if the base output is
  weak the teacher just does cleanup. The critic-gate idea (`content-strategy.md`) still applies.
- **Licensing** — grounding corpus is mostly CC BY-NC (`content-strategy.md`); commercial-safe
  re-sourcing still needed.

## Effort
Multi-week build (canvas integration + auto-layout engine + AI-blueprint schema + image
handling + export). Reopens the content track — only pursue when stepping away from the
planning-product focus. The `LULIA_PRODUCT_MODE`/`LULIA_MATERIAL_SOURCE` switches are the hook.
