# Chat-First Creation — Implementation Plan

**Goal:** a K-5 teacher types what they are teaching and gets back a thing they can print or present in under a minute: a ready-made sheet from the shelf, or a fresh worksheet, packet, exit ticket, quiz or slide deck with a checked answer key. They refine it by sending messages, not by filling forms or regenerating. Lulia feels like the Claude app the teacher already uses, except it already knows their state standards and their class, and the reply is an artifact, not prose.
**Written:** 2026-11-07. **Status:** Phase 0 implemented 2026-11-07 (`content_json` / `work_order` / `pack_id` / `renderer` / `version` on `assignments`, topic fix, Python render default + Retro Earth sheet styling, `GET /assignments/{id}/pdf`, preview HTML, detail page print/download, `llm_usage` + prompt caching, chat tenant fixes). Phase 1 implemented 2026-11-07 (`POST /assignments/{id}/refine` in `tools/assignment_refiner.py`: Haiku patch with Sonnet escalation, deterministic checks, untouched questions copied through byte for byte, changed-answer key check, template switch, accommodation profiles; detail-page Refine panel). Phase 2 implemented 2026-11-08 (`/create` page replacing Print & Go, `POST /create/turns` orchestrator in `tools/create_orchestrator.py`, `create_threads`, `assignments.stage` progress, class-less first turn with "Save as a class"). Phase 3a implemented 2026-11-08 (`homework_packet` as cover + one page per night with plain-language day headers and the parent signature, `study_guide` grouped by standard from `scaffolds`, `standards_glossary` on the content JSON, `shape_brief()` shared by the Content Agent and the refine prompt, exit ticket / quiz / task cards on the Retro Earth sheet). Phase 3b implemented 2026-11-08 (`slide_deck` rows from "Make slides for this": Sonnet writes the `deck` section, practice slides derive from the questions, `render_slide_deck` for 16:9 pages and teacher notes pages, `GET /assignments/{id}/pptx` with speaker notes, Gemini JSON fix). Phase 4 implemented 2026-11-08 (passage / CER frame / labeled-diagram task shapes, shelf refine from source JSON with "shaped like this" for fixed copies, trust line + key check before print + report a problem, the free-launch cap, `assignment_events` + `/admin/create` metrics). All phases implemented; "ongoing" work is shelf coverage (`WORKSHEET_PRODUCTION_PLAN.md`), reading the metrics, and the next grade band. Supersedes the single-shot Print & Go flow as the launch front door once Phase 2 ships. Companion docs: `docs/WORKSHEET_LIBRARY_PLAN.md` (the shelf), `docs/WORKSHEET_PRODUCTION_PLAN.md` (how the shelf grows), `docs/slide_generator_spec.md` (slide content rules, partly superseded here), `docs/content_v2_canvas_plan.md` (parked editable canvas; this plan is the cheaper alternative).

---

## 0. Where things stand (verified 2026-11-07)

| Fact | Detail |
|---|---|
| Shelf | 1,187 prebuilt sheets in `data/prebuilt_worksheets/catalog.json`, all K-5 except three singletons: ELA K-5 (408), Math K-5 (356), Science K-5 (275), Social Studies 3-4 (145). Nothing for 6-12. Queryable by standard code, grade, subject and free text (`routers/prebuilt_worksheets.py:191-261`); preview, download and use work and cost no credits. |
| Print & Go | `dashboard/src/app/print-go/page.jsx` matches standards live and shows the "Ready-made" strip, then `POST /assignments/generate` and polls. The topic the teacher typed is **dropped**: `WorkOrder` (`routers/assignments.py:35-50`) has no `topic` field, so the crew generates from the standard codes alone. The result card links to `/assignments/{id}`, which has no preview, no print, and a Download button that saves a hard-coded placeholder (`app/assignments/[id]/page.jsx:86`). |
| Generation | Inngest flow (`inngest/functions/assignment_generation.py:64-179`): prepare (curriculum + pedagogy brief), attempt-N (Content Sonnet, Rubric Haiku, QA judge), format, store. Ships on `qa_verdict_passes` (score >= 80, no blocking check); `QA_MAX_RETRIES = 1`. Routing: Sonnet 5.5 for brief, content and judge. One worksheet: ~$0.17 and ~70 s when round 1 ships, ~$0.31 and ~2 min with a retry. |
| Storage | `assignments` keeps `questions`, `answer_key`, `qa_report` and inline HTML in `file_paths`. It does **not** keep `instructions`, `scaffolds`, `word_bank`, the work order, the brief or the renderer used (`crews/assignment_crew.py:2031-2114`). A stored sheet cannot be faithfully re-rendered. |
| Rendering | `WORKSHEET_RENDERER` defaults to Gemini (`gemini-2.5-pro`, two calls, 190 s timeout, free-form HTML that differs run to run; `assignment_crew.py:1194,1508`). The Python templates in `tools/template_renderer.py` (22 renderers, dispatcher at `:1502`) are deterministic and instant and already render scaffolds and the 20 visual types. No server-side PDF exists for generated assignments; the only PDFs are the shelf's prebuilt files and lesson-plan PDFs via Playwright (`tools/plan_renderer.py`). Playwright Chromium is in the api image (`Dockerfile:85-91`). |
| Revise today | `POST /assignments/{id}/revise` (`routers/assignments.py:461-528`) regenerates from scratch through the whole crew. The one JSON-in, JSON-out edit in the repo is the interactive refine (`tools/interactive_generator.py:970-1075`): "only change what the request asks", deterministic re-render, new row. That is the pattern to copy. |
| Prompt parsing | `POST /assistant/parse-intent` and `/generate-from-prompt` (`routers/assistant.py:102-326`) turn free text into a work order via Haiku, with `confidence` and `needs_confirmation`. Not wired to any live page for worksheets. |
| Chat sidebar | `components/ChatSidebar.jsx` + `tools/chat_assistant.py`: one Claude call, tool results never returned to the model, no class awareness, no client history, five read-only tools. `find_assignment` has no `teacher_id` filter and `get_class_analytics` no ownership check. `chat_sessions` has no CREATE TABLE anywhere. It is a Q&A widget, not a creation surface. |
| Slides and forms | Google Slides and Forms need teacher OAuth (parked until AWS) and their Gemini content calls return empty because `gemini_client.py:83-93` extracts `{` before `[` on array responses. The only working local deck path is script-only: Content Agent JSON → `tools/slide_html_builder.py` → Playwright PNGs → `tools/deck_assembler.py` PDF + PPTX (image per slide). It is a practice deck, one question per slide; there is no lecture-deck schema. |
| Packets | `homework_packet`, `study_guide`, `sub_plans`, `task_cards`, `quiz_test`, `exit_ticket` renderers all consume the same flat content JSON. `homework_packet` has no page breaks and skips visuals; `reading_comprehension` reads a `passage` the Content Agent never produces. |
| Cost plumbing | No per-call usage is recorded (`_call_claude` ignores `resp.usage`). No prompt caching anywhere. Billing is flat credits per template; billing is off in launch mode and Pro is unlimited generation for $4.99 (`config/pricing.py:7-14`). |
| Flags | `LULIA_PRODUCT_MODE=launch` hides slides, forms, design, videos, calendar, interactive (`dashboard/src/lib/routeModes.js`). `LULIA_MATERIAL_SOURCE=library` makes the Planner shelf-first. `worksheet_library` is a per-teacher DB flag, default off. |
| Onboarding | State is required; the first class is skippable. A teacher who skips lands on `/environments`, where there is no chat and no way to create anything. |

---

## 1. Design decisions

1. **The conversation is the front door, and every reply is an artifact.** A new `/create` page replaces Print & Go in the launch nav. Left: the thread. Right: the artifact pane (student preview, key toggle, Print, Download, Send to class). Prose is for one clarifying question at most.
2. **Shelf before generation, generation before nothing.** Every turn that names a topic runs the standards matcher, then the shelf query. Shelf hits are offered first and cost nothing. Generation runs only when the teacher asks for a fresh one or the shelf has nothing for the standard.
3. **One content JSON is the source of truth for every artifact.** Worksheet, exit ticket, quiz, homework packet, study guide and slide deck all render from the same Content Agent JSON (`{title, instructions, questions[], scaffolds, word_bank, ...}`). The LLM never writes HTML or pixel positions; renderers are deterministic Python. This is architecture decision 5 applied everywhere, and it is what the parked canvas plan also concluded.
4. **Refine means patch and re-render, never regenerate.** A message like "make 2 and 5 easier" sends the stored JSON to a model with the rule "change only what was asked, copy everything else byte for byte", runs deterministic post-checks, re-renders, and saves a new version linked by `source_assignment_id`. Target under 10 s and under 3 cents. "Start over" is an explicit command.
5. **The teacher is the judge in the loop.** The Sonnet judge still scores the first draft. After a refine, only the changed items are checked, by Haiku, for answer-key correctness. Nothing blocks a teacher from printing except a wrong key.
6. **Deterministic rendering is the default for generated artifacts.** `WORKSHEET_RENDERER` flips to the Python templates for anything the chat creates, so a refine does not reshuffle the page. Gemini's designed render stays available as an explicit "redesign" action later. The template CSS is brought up to the shelf's Retro Earth sheet so plain does not mean ugly.
7. **Everything printable gets a real PDF.** Server-side Playwright render of the stored HTML, student and teacher variants, stored in `lulia-generated` and served through presigned URLs, exactly like the shelf.
8. **Google-free until AWS.** Slide decks ship as PDF and PPTX from the local deck pipeline. The Google Slides and Classroom push are wired to the same content JSON when OAuth lands, not before.
9. **Haiku for turns, Sonnet for drafts, caching for both.** Intent parsing, refines and change checks run on Haiku 5.5. First drafts, the judge and slide narration run on Sonnet 5.5. Static system prompts get `cache_control`. Every call writes a row to `llm_usage` so cost per artifact is a query, not an estimate.
10. **K-5 first, math first inside K-5.** The shelf, the visual renderer and the pedagogy packs are strongest there, and that is where a worksheet must be drawn rather than typed. ELA, science and social studies follow inside K-5; grades 6-8 come after teachers use the K-5 flow daily.
11. **Create works without a class.** If the teacher has no active class, the first turn asks grade and subject once and offers to save them as a class. The `/environments` dead end goes away for new teachers.

---

## 2. Phase map

```
Phase 0 Foundations ──► Phase 1 Refine path ──► Phase 2 Create page ──► Phase 4 Coverage + trust
        │                                              │
        └──► Phase 3a Packets (needs 0)                └──► Phase 3b Slides (needs 0, 1)
Parallel: shelf production waves (WORKSHEET_PRODUCTION_PLAN) keep adding K-5 standards.
Later: Google Slides/Classroom push (post-AWS OAuth), editable canvas, grades 6-8.
```

| Phase | Delivers | Effort |
|---|---|---|
| 0 | Store the full content, fix the dropped topic, deterministic render, PDF endpoint, preview on the detail page, usage table + caching, chat security fixes | 2 sessions |
| 1 | `POST /assignments/{id}/refine` with versioning, changed-item key check, template switch | 2 sessions |
| 2 | `/create` page and thread orchestrator, stage progress, class-less first turn | 2-3 sessions |
| 3a | Homework packet and study guide as real multi-page artifacts from the same JSON | 1 session |
| 3b | Lecture + practice slide deck as PDF/PPTX from the same JSON | 2 sessions |
| 4 | ELA/science/SS content shapes, shelf source JSON exposed for refine, report-a-problem, metrics | 1-2 sessions, then ongoing |

"Session" = one focused agent/dev working session with tests. Phases 0-2 are what a teacher notices; 3a and 3b are what Brian asked for on 2026-11-07 (slides, presentations, packets) and come right behind.

---

## 3. Phases in detail

### Phase 0 — Foundations: make a generated artifact re-renderable and printable

- **Store the whole content.** Alembic migration adds to `assignments`: `content_json JSONB` (the full Content Agent output), `work_order JSONB`, `pack_id TEXT`, `renderer TEXT`, `version INT DEFAULT 1`. `_store_assignment` (`assignment_crew.py:2031`) and `finalize_assignment` write them. Backfill is not needed; old rows stay read-only.
- **Fix the dropped topic.** Add `topic` and `original_prompt` to `WorkOrder` in `routers/assignments.py:35-50` and pass them through `create_pending_assignment`. Print & Go starts generating what the teacher typed the same day.
- **Deterministic render by default.** `WORKSHEET_RENDERER=python` for the chat path (env default flips; Gemini stays selectable). Port the shelf's sheet CSS (`Worksheets/_tools/wsgen.py` styles: coral question circles, word bank box, Retro Earth header) into `template_renderer.py` so generated sheets and shelf sheets look like one product.
- **PDF endpoint.** `GET /assignments/{id}/pdf?variant=student|teacher` renders the stored HTML with Playwright (reuse `tools/plan_renderer.py`'s page setup), stores under `lulia-generated/assignments/{id}/{variant}.pdf`, returns a presigned URL, and caches by `(id, version, variant)`. `GET /assignments/{id}/preview` returns the HTML instead of the stub (`routers/assignments.py:531-550`).
- **Detail page can print.** `app/assignments/[id]/page.jsx` gets the same preview iframe, Student/Key toggle, Print and Download buttons as `WorksheetPreviewModal`. The placeholder download goes.
- **Usage and caching.** New `llm_usage` table (`assignment_id`, `thread_id`, `agent`, `model`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cost_usd`, `ms`). `_call_claude` and the pedagogy director write it from `resp.usage`. `cache_control: ephemeral` on the Content Agent and QA system prompts.
- **Chat security fixes** (small, do them here): `find_assignment` filters by `teacher_id`; `get_class_analytics` checks ownership; add the `chat_sessions` CREATE TABLE migration the code assumes.
- **Tests:** content round-trip (store → render → identical HTML), topic reaches the crew, PDF endpoint returns a URL and the file ends with the key, usage rows written per call.

### Phase 1 — Refine path: patch and re-render

- **Endpoint.** `POST /assignments/{id}/refine {message, class_id?}` → new assignment row (`source_assignment_id = id`, `version + 1`, same `work_order`), returns `{assignment_id, changed_questions[], summary}`. Modeled on `refine_activity` (`tools/interactive_generator.py:970-1075`).
- **Model and prompt.** Haiku 5.5 by default: input is the stored `content_json`, the pedagogy constraints that matter for edits (banned terms, visual rules, difficulty labels), and the message. Output is the full JSON with only the requested change. Escalate to Sonnet when the request adds questions with visuals or changes more than a third of the items. The byte-copy rule and the QA surgical-patch wording (`assignment_crew.py:532-550`) already exist.
- **Deterministic post-checks** (no LLM): question numbering, `question_count` matches, visual types valid, difficulty labels present, `_recompute_total_points`, no bracketed image text. Failures retry once with the error in the prompt, then return the previous version with a note.
- **Changed-item key check.** Haiku checks only the changed questions for answer correctness (the one blocking failure). Cents, seconds.
- **Supported intents, v1.** Easier/harder for named or all items; add, remove or replace questions; change the count; reword an item; add a word bank, worked example or self-check; a named context ("about pizza"); Spanish or ELL/IEP versions via `accommodation_engine.apply_modifications` profiles; **template switch** (worksheet ↔ exit ticket ↔ quiz ↔ task cards ↔ homework packet ↔ study guide) which re-renders the same JSON through another renderer and extends or trims the question list when the target needs it.
- **Re-render** through `render_template`, store HTML + new version, invalidate PDF cache.
- **Tests:** "make 2 and 5 easier" changes exactly two items and keeps the rest byte-identical; template switch to exit ticket yields 5 items; a wrong changed answer is caught; a refine on a row without `content_json` returns a clear "regenerate first" error.
- **As implemented (2026-11-07):** the byte-identical rule is enforced, not requested: any returned question whose text, answer, difficulty and visual match an original is replaced by the original dict (renumbered), because Haiku's first live run added an empty `solution_work` key to a question nobody named. Intent parsing is deterministic in v1 (named numbers and ranges, "N questions" / "N more", template phrases next to a switch verb, profile words); the Phase 2 orchestrator can pass `target_template` / `accommodation_profile` / `question_count` explicitly. Escalation is decided before the call (adds questions with visuals, rewrites everything, names or changes more than a third of the items, any accommodation profile) and the retry always uses Sonnet. Accommodation versions go through `accommodation_engine.modification_instructions()` inside the same patch prompt rather than `apply_modifications`, which drops visuals and scaffolds. The endpoint is synchronous (Haiku edit plus key check ran in about 7 s live). A refine that fails both attempts returns `applied: false` with a note and stores nothing; the "previous version" is simply the row the teacher is already looking at. Refine usage rows carry the source assignment's id so cost per artifact rolls up.

### Phase 2 — The Create page: conversation in, artifacts out

- **Route and nav.** `dashboard/src/app/create/page.jsx`. In launch mode `Create` replaces Print & Go in `Sidebar.jsx` and the dashboard Quick Actions; `/print-go` redirects to `/create`. Two-pane layout: thread left, artifact right. Mobile stacks them.
- **Orchestrator.** `POST /api/v1/create/turns {thread_id?, message, class_id?}` in a new `routers/create.py`. Not the Q&A chat. Each turn:
  1. Context: active class (grade, subject), teacher `state_code`, the thread's current artifact if any.
  2. Intent (Haiku, reuse `parse-intent`): `{topic, output_type, question_count, action: make|refine|use_shelf|clarify}`. If the thread has an artifact and the message is an edit, route to Phase 1.
  3. Standards: `tools/standards_match.match_topic` with the class grade and state, limit 4.
  4. Shelf: `prebuilt_worksheets` query by the matched codes and grade; up to 3 cards.
  5. Reply: a short line ("4.NF.A.2, comparing fractions"), shelf cards with Preview / Use, and a "Make a fresh {output_type}" button. When confidence is low, one question ("Grade 4 math, right?") and nothing else.
  6. Make: `POST /assignments/generate` as today (Inngest), with the topic and the chosen template, and the thread records `assignment_id`.
- **Progress.** Inngest steps write `assignments.stage` (`brief`, `writing`, `checking`, `rendering`); the page polls every 2 s and shows the stage, not a spinner. SSE later if polling feels slow.
- **Artifact pane.** Preview iframe (student), Key toggle, Print (Phase 0 PDF), Download (PDF, DOCX later), Send to class (creates the assignment on the class and the day), and suggestion chips under the thread: Easier, Harder, Add word problems, Exit ticket version, Spanish version, Homework packet, Slides.
- **Threads.** New `create_threads` table (`thread_id`, `teacher_id`, `class_id`, `messages JSONB`, `artifact_ids UUID[]`, `updated_at`). The last 20 threads appear in a left rail so a teacher can come back to Tuesday's sheet.
- **Class-less first turn.** If no active class, the first reply asks grade and subject and offers "Save as a class". Onboarding's first-class step stays skippable.
- **Tests:** a topic turn returns codes and shelf cards without calling generation; a "make it" turn creates an assignment with the topic in its work order; an edit turn on a thread with an artifact calls refine; threads are tenant-scoped.
- **As implemented (2026-11-08):** buttons send explicit actions (`make` with a template, `use_shelf` with an activity id, `save_class`, `refine` with a target template), so Haiku only reads free text, and only when deterministic patterns do not settle it (grade and subject in the message, "N questions", a format name, edit verbs when a sheet is on screen, "make a fresh one" once a topic exists). Shelf before generation is a rule, not a model choice: a make-phrased first message still stops at the shelf, and generates at once only when the shelf has nothing for the codes. Shelf cards rank the first matched code's sheets first. `assignments.stage` is written by the Inngest step bodies (`set_stage`), with "checking" written inside `run_one_attempt` between the rubric and the judge; the sync crew path does not write it. `/create` is class-optional in `routeModes.js` / `AppChrome.jsx`, and the "create your first class" banner is suppressed there. "Send to class" is `POST /create/threads/{id}/send` (sets `class_id` and `assigned_date`). The Slides chip is left out until Phase 3b. The free-launch cap (decision 4) is not implemented. The live walk-through surfaced two older bugs, both fixed: the standards matcher's subject filter never matched "Mathematics" against the table's "Math", and `UUID[]` columns come back from psycopg2 as literal text.

### Phase 3a — Packets from the same JSON

- `homework_packet` renderer: real page breaks (`page-break-before` per day), visuals rendered, day headers with the standard's plain-language description, Friday review, parent signature; 20 items by default. `study_guide`: vocabulary and worked examples pulled from `scaffolds`, grouped by standard. Both get the Phase 0 PDF.
- "Turn this into a packet" = Phase 1 template switch with an **extend** op: the model adds items over the same standards and difficulty mix until the packet count is met, keeping the originals untouched.
- Tests: packet renders N pages for N days, every page has the header, totals recomputed.
- **As implemented (2026-11-08):** the packet got a cover page on top of the N night pages: the first screenshots showed Monday overflowing a Letter page once the parent note, word bank and scaffolds sat above its questions, so those moved to a cover with the week at a glance (each night's codes, the standards in plain words), and every night page is questions only, laid out as a two-column grid of work boxes (the first live Sonnet packet put four visuals on Monday, 14 in tall in one column; the grid brings it to about 10). Nights are dealt by `template_renderer.packet_day_plan` (extras on the earliest nights, empty nights dropped, the fifth group is the Friday Review). The plain-language description is `content.standards_glossary`: the model may write it, `assignment_crew._attach_standards_glossary` fills gaps from the matched standards at generation, and a refine completes it from the original sheet and then the standards table, so renderers never query. The study guide uses the new optional `scaffolds.worked_examples` (one per `standard_code`) and `standard_code` on vocabulary entries; a switch to it fails its checks (and retries on Sonnet) when they are missing. The "extend" op is the Phase 1 count rule plus `shape_brief()`, the renderer's own description of the shape, which the Content Agent prompt also carries so a fresh packet and a switched-to packet match. The exit ticket, quiz and task cards were brought onto the Retro Earth sheet at the same time; the exit ticket prints two copies per page only when a deterministic height estimate says they fit, otherwise one, because five questions with two visuals never did fit a half page.

### Phase 3b — Slides from the same JSON, Google-free

- **Deck content.** A `deck` section generated by Sonnet 5.5 **from the existing content JSON**, so the deck teaches what the worksheet practices: objective slide, 3-5 teach slides (title ≤ 6 words, bullets ≤ 12 words, depth in speaker notes, the rules from `docs/slide_generator_spec.md` §2), one worked-example slide using the same visual type, then one practice slide per question with its visual and an answer box, and a teacher-only answer slide set. Claude writes it, not GPT-5.5: the spec's provider choice is not adopted, to keep architecture decision 1.
- **Render.** Extend `tools/slide_html_builder.py` with teach-slide layouts, then the existing Playwright → PNG → `deck_assembler` path for PDF and PPTX. The PPTX is image-per-slide in v1; editable text boxes via python-pptx are v2.
- **Delivery.** A deck card in the artifact pane with Preview (PDF in an iframe), Download PDF, Download PPTX. "Make slides for this" is a chip on any worksheet artifact.
- **Fix in passing.** The `{` before `[` bug in `gemini_client.py:83-93`, so the parked Google paths stop serving empty skeletons when they return.
- Tests: deck JSON validates (lengths, counts), builder emits one HTML per slide, PPTX has N slides, a deck from an 8-question sheet has 8 practice slides.
- **As implemented (2026-11-08):** a deck is an `assignments` row (`output_template_id = slide_deck`, `source_assignment_id` = the sheet, `version` + 1) so it rides the thread, the detail page, the PDF path and the version chain like every other artifact; `content_json` is the sheet's content plus the `deck` section, and only that section is model-written (`tools/deck_generator.py`, Sonnet, one retry under deterministic checks with two words of slack on the ceilings). Practice slides derive from the questions, so a deck can never drift from its sheet, and a deck is not refined in place: the chips disappear on a deck and the refiner refuses it, the move is "change the sheet, make slides again". The preview is the stacked HTML in the pane (slides scale to the pane width by media query), not a PDF iframe; the student PDF comes out 16:9 through the existing PDF endpoint because the document sets `@page { size: 13.333in 7.5in }`, and the teacher PDF is Letter notes pages (slide above its notes) rather than a second 16:9 deck. PPTX is image per slide with the speaker notes in the notes pane (`deck_assembler.images_to_pptx(notes=...)`); editable text boxes stay v2. Slides are built only from a sheet: a typed "slides on fractions" with nothing on screen is treated as a topic and goes to the shelf first. The question-slide CSS of the catalog deck pipeline was lifted into `_slide_css` so both pipelines share it; the font import had to move to the top of that stylesheet to take effect in rasterized PNGs.

### Phase 4 — Coverage and trust inside K-5

- **Content shapes beyond math.** Add `passage` (ELA reading comprehension), `labeled_diagram` with label overlay (science), CER frame and data table (science/SS) to the Content Agent schema so the ELA/science/SS renderers stop faking it from `instructions`.
- **Shelf refine.** Expose `source_json` through `GET /prebuilt-worksheets/{id}` for batches that have it, so "Use" followed by "make 3 easier" works on shelf sheets too; older batches offer "make a fresh one shaped like this" (the sheet becomes the reference exemplar).
- **Trust.** Report-a-problem on every artifact (writes to `support_tickets`), the answer-key check before every Print, and a visible "checked" line with the judge score.
- **Metrics** (from `llm_usage`, `create_threads`, `assignments`): time to first print, shelf-hit rate, refine turns per artifact, cost per artifact, 7-day return. These decide the next band.
- **As implemented (2026-11-08):** the shapes went into `shape_brief()` rather than the Content Agent prompt by hand, keyed on the standards (RL / RI → READING SHAPE with the grade's passage length) and the subject (science / social studies → EVIDENCE SHAPE: data tables, CER frame), so the refine prompt gets the same words. The passage is a top-level object the renderers number by paragraph; a labeled diagram is still not drawn (the teacher projects or prints it) but the student copy becomes a labeling task with a word bank instead of a placeholder. Shelf refine converts the generator's source JSON (items with `q`, `type`, `opts`, `left` / `right`, `ans`) into Content Agent questions at Use time, so the refined copy re-renders through the Lulia templates and loses the sheet's drawn art; 366 of 1,062 shelf sheets have a source today, all grade 1 and 3 science / social studies, and the older ELA and math batches get the "shaped like this" path instead. Trust needed one new column nowhere: the judge's score, the refine's partial key check and the pre-print full check all live in `qa_report`. Printing was the natural moment for the check, not every artifact load: Haiku over a 6-question key costs about a tenth of a cent. The cap is enforced where Create and the API meet (`enqueue_generation`), not in the UI, so it cannot be bypassed by calling the API; the Planner's approve path does not pass through it. Metrics come from a small `assignment_events` table written by the PDF, PowerPoint, send, report, key-check and shelf-use paths, so time to first print is a real measurement (first thread → first PDF) rather than a proxy; signup time is not used because `teachers.created_at` is not present in every database the app has run on.

---

## 4. Cost model

| Action | Model | Estimate |
|---|---|---|
| Topic turn (intent + standards + shelf) | Haiku + SQL | < $0.01 |
| Shelf use | none | $0 |
| Fresh worksheet, round 1 | Sonnet brief + content + judge, Haiku rubric | ~$0.17 today; ~$0.12 with caching |
| Fresh worksheet with one retry | same | ~$0.31 |
| Refine | Haiku patch + Haiku check | $0.01-0.03 |
| Template switch / packet extend | Haiku or Sonnet | $0.02-0.08 |
| Slide deck from existing JSON | Sonnet narration + Playwright | ~$0.05 |
| PDF | Playwright | $0 |

A teacher who makes 30 artifacts a month with a 60% shelf-hit rate and two refines each costs roughly $2-3, under the $4.99 Pro price. The lever is shelf coverage, then caching, then rounds. Billing stays off at launch; once it is on, Pro stays unlimited for shelf use and refines, with a soft daily cap on fresh drafts (decision 6.4 below).

---

## 5. Risks

| Risk | Mitigation |
|---|---|
| Deterministic templates look plainer than Gemini's designed sheets | Phase 0 ports the shelf's sheet CSS; the shelf is the visual bar, not Gemini. |
| Refine drifts (model rewrites more than asked) | Byte-copy rule, post-checks, diff shown to the teacher ("changed 2, 5"), one retry, then previous version. |
| Stored content schema keeps growing | `content_json` is schemaless on purpose; renderers tolerate missing keys (they already do). |
| Playwright memory in the api container | Render on demand, cache by version, one browser per process; move to the worker if it contends with requests. |
| Gemini credits are out (402) | This path is Claude plus Python only. Gemini is not on it. |
| Teachers expect Google Slides, not PPTX | PDF and PPTX cover projecting and editing; Google export arrives with OAuth after AWS, from the same JSON. |
| Run-to-run variance in first drafts | The judge still scores drafts; refine is cheap, so a 78 that needs one edit beats a third generation round. |

---

## 6. Decisions for Brian

1. **Replace Print & Go with Create** (redirect), or run both for a while? Recommendation: replace; two front doors confuse.
2. **Deterministic Python render as the default** for generated artifacts, with Gemini as an explicit redesign later? Recommendation: yes.
3. **Slides engine is Claude**, not the GPT-5.5 in `slide_generator_spec.md`? Recommendation: Claude; no fourth provider.
4. **Free launch cap:** unlimited shelf use and refines, soft cap of 10 fresh drafts a day per teacher? Recommendation: yes, with a friendly message, so cost is bounded while billing is off.
5. **Class-less Create** (ask grade and subject in the first turn) instead of making the first class mandatory in onboarding? Recommendation: ask in chat.
6. **Sentence ceilings in the packs** (k2 10, g35 16, g68 20, g912 25) were set on 2026-11-07 without review; confirm or adjust.

---

## 7. Out of scope for now (kept, not deleted)

Google Slides, Forms, Classroom push with files (post-AWS OAuth); the editable canvas (`content_v2_canvas_plan.md`); video; live games; interactive activities beyond the prebuilt library; grades 6-12 generation tuning; the Planner's multi-day refinement flow (unchanged; it keeps calling the same generation and will pick up Phase 0 storage and PDFs for free).
