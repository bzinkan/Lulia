# Slide Generator — Spec & Build Plan

Consolidated from the 2026-06-02 prototyping session. Defines how Lulia generates Google Slides
as a per-lesson resource inside the class planner.

## 1. Output contract — TWO versions, always

Every "slides" generation for a lesson produces **both**:

| Artifact | Audience | Contents |
|---|---|---|
| **Student deck** | students | stimulus (when needed) + question slides, each with a **type-able answer box**; **no answers** |
| **Teacher deck** | teacher | the **lecture/presentation** deck for direct instruction |
| **Answer key** | teacher only | model answers — **separate from the student copy** (never in the student deck's speaker notes) |

Student "type-in" works because each student opens **their own copy** (Google Classroom → "make a copy
per student") and types into the answer text boxes. Decks live in the library Shared Drive, link-shared viewer.

## 2. Content generation — OpenAI GPT-5.5

GPT-5.5 (`model="gpt-5.5"`, `chat.completions`, env `OPENAI_API_KEY`) is the content engine. It decisively
beat Gemini: it follows tight length constraints (Gemini wrote paragraphs that overflowed slides).

Prompt rules that made it work:
- **Lecture bullets:** titles ≤6 words; bullets ≤12 words as `"quote/detail" -> effect`; **all depth in speaker_notes**.
- **Student questions:** standard-aligned short-constructed-response; return `{question, answer}` so the answer key is free.
- Grade-exact rigor (DOK: analyze/evaluate, not identify/recall); name specific text/quotes/scenarios.

> **Bug to fix:** `gemini_client.generate_json_with_fallback` scans `{` before `[`, so an array response
> returns only the first object → `gemini_slides.generate_slide_content` rejects it and silently serves a
> static 5-slide skeleton. The live Gemini-slides path has never actually used Gemini. (We bypass it; the
> path should be repointed at GPT-5.5 or the extraction fixed.)

## 3. Adaptive composition — stimulus by standard

Student slides are **not** one template. The generator picks the stimulus that fits grade/subject/standard,
then asks about it:

| Subject / standard | Stimulus | Render path | Difficulty |
|---|---|---|---|
| HS literature (analysis) | quote/excerpt or none | text | easy |
| ELA reading comp | **reading passage** on the slide | text | easy |
| Elementary math | **manipulative** (ten-frame, fraction bar, number line, grid) | `visual_renderer` SVG | done |
| Science / Social Studies (data) | **chart / data table** | render **from data** (matplotlib/SVG) — NOT image-gen, for accuracy | medium |
| Science / SS / lower grades | **labeled diagram / map / photo / illustration** | **image generation** | hard |

Demonstrated this session: question-only (Gatsby), passage→questions (Grade-6 "Urban Trees"),
math-visual→question (redesigned `slide_html_builder`).

## 4. Provider routing

- **Text** → OpenAI **GPT-5.5**.
- **Math manipulatives** → `tools/visual_renderer.py` (deterministic SVG; already covers ~19 types).
- **Charts** → render from the data GPT-5.5 supplies (accuracy matters; never hallucinate a chart).
- **Diagrams / maps / photos / illustrations** → image generation, **best available**. NOTE: OpenAI image
  models are **blocked on the current project** (gpt-image-1 = 403 no access, dall-e-3 = unavailable), so the
  working path is **Replicate** (`replicate-api-token`): lead with **Ideogram v3** (best in-image text),
  then **Imagen-3**, then **Flux** (flux's bfl.ai delivery host is flaky — keep fallbacks). Image → blob
  (public) → `createImage`.
  **CRITICAL FINDING (tested 2026-06-02, water-cycle diagram):** even Ideogram v3 (best-in-class for text)
  garbled several educational labels ("wapor", "Priciptiooe", "gnadderiug", "housed"). **AI image text is not
  reliable for labeled diagrams.** Pattern to use:
  - **Labeled diagrams** → generate the art with **NO text**, then **overlay correct labels ourselves** as
    Slides text boxes (we control the words + positions). Keeps art quality + guarantees accurate labels.
  - **Charts/graphs** → render from data (matplotlib/SVG), never image-gen.
  - **Pure illustrations / photos / scene art** (no critical text) → AI direct is fine.
  - For high-frequency labeled topics (water cycle, cell, plate tectonics…) consider a **templated SVG** library.

## 5. Visual creativity for lecture decks

Plain bullet decks (the default Google template) look unfinished. Lecture/teacher decks should get:
a themed master (fonts, colors, accent bar), and a **relevant generated image or motif per section**
(e.g., for Gatsby: a green-light / 1920s-Art-Deco visual). Image-gen via §4. Keep it tasteful, not noisy.

## 6. Slides assembly (native Google Slides via library SA)

Build natively (editable), targeting the Shared Drive with the library service account:
- Create the presentation via **Drive API** `files.create(mimeType=…presentation, parents=[driveId],
  supportsAllDrives=True)` (Slides `.create()` lands in My Drive — SA has no quota there).
- `createSlide` (BLANK / TITLE_AND_BODY) + `createShape` TEXT_BOX (question + bordered answer box) +
  `createImage` (stimulus) + `insertText` + `updateTextStyle` (fit) + speaker-notes for the key.
- **Gotcha:** all objectIds must be **≥5 chars**.
- Verify layout headlessly via `scripts/thumb_slides.py` (`presentations().pages().getThumbnail`).

## 7. Planner integration

In the planner, a day's `work_order` with `output_template_id='slides'` → run the slide generator →
produce student deck + teacher deck + answer key → store URLs on the `assignments` row (extend
`slides_url` to `student_slides_url` / `teacher_slides_url` / `answer_key_url`) → surface in the lesson's
resources. This is the "generate slides for this lesson" action; the plan stays the spine.

## 8. Build checklist

- [ ] `tools/slide_generator.py` — orchestrates: choose stimulus → GPT-5.5 content → render stimulus → assemble 2 decks + key.
- [ ] Stimulus renderers: text (done), `visual_renderer` (done), chart-from-data (new), image-gen wrapper (extend `routers/images.py` → `gpt-image-1`).
- [ ] Native-deck builder (generalize `scripts/test_activity_slides.py` / `test_passage_slides.py`).
- [ ] Repoint/fix the Gemini-slides path bug; route slides content through GPT-5.5.
- [ ] Planner wiring + `assignments` columns + lesson resource UI.
- [ ] Library SA already creates native + image decks; reuse `google_library_auth`, `storage`, `gemini_slides.create_google_slides_from_images`.

## Prototype scripts (this session)

`scripts/test_gemini_slides.py` (provider-flagged lecture deck), `test_activity_slides.py` (student Q+answer-box),
`test_passage_slides.py` (passage stimulus), `thumb_slides.py` (headless layout verify),
`sample_week_plan.py` (planner sample + `period_length`).
