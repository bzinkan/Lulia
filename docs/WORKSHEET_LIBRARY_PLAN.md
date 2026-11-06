# Worksheet Library — Implementation Plan

**Goal:** teachers across K-12 can find, preview, print, assign, and adapt Lulia's prebuilt worksheets inside the app, in their own language, without spending credits.
**Written:** 2026-11-06. **Status:** Phases 0, 1 and 2 implemented 2026-11-06 (catalog + seed, student/teacher split, `/api/v1/prebuilt-worksheets`, `/library/worksheets` page, flag `worksheet_library`; Phase 2: Print & Go "Ready-made for {code}" strip, Planner library-first worksheets via the shared `attach_worksheet_as_assignment` helper, dashboard "Ready-made this week" card backed by `GET /prebuilt-worksheets/week`); Phases 3-6 open. Companion docs: `docs/WORKSHEET_PRODUCTION_PLAN.md` (how the content is produced), `Worksheets/README.md` (where it lives, how to sync).

---

## 0. Where things stand

| Fact | Detail |
|---|---|
| Content | 1,062 worksheets + 125 unit tests over 356 standards. Each standard has lesson / review / quiz as self-contained HTML (inline SVG, base64 art, print CSS) with PDF and DOCX twins. |
| Coverage | K-5 ELA, Math, Science solid; Social Studies only Grades 3-4; Grades 6, 7, 9 one sample each; no Grade 8, 10-12. |
| Storage | `s3://lulia-worksheets` (AWS 135775632425, us-east-1, private, versioned). Generators in git under `Worksheets/`; content gitignored. Sync via `Worksheets/sync_worksheets.py`. |
| App integration | None. No router, page, or crew references the library. `Worksheets/INDEX.html` lists standard codes only. |
| Answer keys | `wsgen.py` renders the student pages as `<div class="sheet">` and the teacher page as `<div class="sheet keypage">` in the **same file**. `make_pdfs.py` prints both, so every PDF ends with the key. |
| Structured source | Content modules (`Worksheets/_tools/*sci_*.py`, `*ss_*.py`, `ksci_*.py`) are Python dicts: `code`, `title`, `domain`, `intro`, `notes`, `items_lesson/review/quiz` with `q`, `type`, `opts`, `ans`, `art` (SVG). Not exported anywhere yet. |
| Existing patterns to reuse | `prebuilt_activities` table + `routers/prebuilt_activities.py` (list, course map, get, preview, use) + `/prebuilt` page (decision 25). Planner library-first hook `planning_crew._attach_library_material()` already queries `prebuilt_activities` by type, grade, subject, standards. `routers/classroom.py push_to_classroom()` + `tools/google_classroom.upload_to_drive()`. `tools/feature_flags.is_feature_enabled()`. `support_tickets`. `GET /standards/match` (Print & Go). |

---

## 1. Design decisions

1. **One catalog, not two.** Worksheets are rows in `prebuilt_activities` with `activity_type` in `worksheet_lesson | worksheet_review | worksheet_quiz | unit_test`. This lights up the Planner's library-first query and the admin import tooling for free. Add columns only if a field has no home (see §3 Phase 0).
2. **Bucket stays private.** Teachers get short-lived presigned URLs for preview and download. On **Use**, the student HTML/PDF is copied into the teacher's normal `lulia-generated` bucket under the new assignment id, exactly like generated assignments; the key goes into `assignments.answer_key` JSONB and the teacher PDF stays presigned from the library bucket. Canonical rows and objects are never mutated (decision 25).
3. **Student and teacher variants are built once, at build time.** A post-processor strips the `.keypage` block to produce `*.student.html` and `make_pdfs.py` renders `*.student.pdf`. Derived objects live under `derived/student/<same path>` in the bucket. No LLM involved, so there is nothing to leak.
4. **Structured source travels with the content.** `wsgen.py --emit-json` writes one JSON per worksheet next to the HTML. This is what makes accommodations, reading-level variants, edits, and future re-rendering possible without re-authoring.
5. **Teacher language first.** Titles (`<h1>`), unit/domain, and plain-language standard descriptions from `Lulia_Content_Catalog.xlsx` are the primary labels; codes are secondary. Search uses `pg_trgm` over title + description + unit + code.
6. **Library costs no credits.** Browsing, using, and downloading prebuilt sheets are free in every tier; only generation and on-demand variants may charge. Decision for Brian (see §6).
7. **Everything behind a flag.** `worksheet_library` feature flag gates the page, the Print & Go panel, and the Planner mapping so it can ship dark.

---

## 2. Phase map

```
Phase 0 Foundations ──► Phase 1 Library page ──► Phase 2 Library-first ──► Phase 5 Feedback & demand
        │                       │
        │                       └──► Phase 3 Teacher workflow (Classroom, unit packs)
        ├──► Phase 4 Differentiation (needs Phase 0 JSON export)
        └──► Phase 6 Printing + public sharing
Parallel: content production for 6-12 (production plan waves), steered by Phase 5 demand data.
```

| Phase | Delivers | Covers recommendation | Effort |
|---|---|---|---|
| 0 | Catalog, student/teacher split, storage helper, seed | 1, 4 (groundwork) | 1 session |
| 1 | Worksheet Library page + API | 1, 2, 5 (preview/PDF/DOCX) | 1-2 sessions |
| 2 | Print & Go panel, Planner mapping, dashboard widget | 3 | 1 session |
| 3 | Classroom push, unit packs, "what's inside" + trust line | 5, 7, 8 | 1-2 sessions |
| 4 | Accommodation and reading-level variants, cached | 6 | 2 sessions |
| 5 | Report a problem, ratings, coverage map, request a standard, admin demand view | 8, 9 | 1 session |
| 6 | Self-hosted fonts, student PDFs everywhere, public preview pages | 10, 11 | 1-2 sessions |

"Session" = one focused agent/dev working session with tests. Phases 0-2 are the MVP a teacher would notice; ship them first.

---

## 3. Phases in detail

### Phase 0 — Foundations

**Build-side (in `Worksheets/`, runs on Brian's machine like the other tools):**
- `_tools/wsgen.py --emit-json`: for every sheet also write `<CODE>__<type>.json` with `code, title, domain, grade, subject, type, pts, intro, notes, items[]` (item: `n, q, type, opts, ans, pts, art_svg`). Tests likewise. Keep HTML output byte-identical when the flag is off.
- `_tools/split_student.py`: for every `*.html` under `elementary/`, write `derived/student/<same path>` with the `<div class="sheet keypage">…</div>` block removed and the `<title>` suffixed " (Student)". Deterministic; add a unit test that the output contains no "Answer Key" and no `tnotes`.
- `_tools/make_pdfs.py --student`: render `derived/student/**/*.html` to `*.student.pdf`.
- `build_catalog.py` (new, at `Worksheets/`): walk the local tree (or the bucket listing), join `Lulia_Content_Catalog.xlsx` (export once to `data/prebuilt_worksheets/standards_catalog.csv` so runtime code never parses xlsx), and write `data/prebuilt_worksheets/catalog.json`. One entry per worksheet:
  ```json
  {"activity_id": "ws-3-ESS3-1-lesson", "activity_type": "worksheet_lesson",
   "grade_level": "3", "grade_band": "3-5", "subject": "Science",
   "unit_title": "Earth & Space Science: Earth's Systems (ESS3)", "lesson_title": "Designs That Beat the Weather",
   "standards": ["3-ESS3-1"], "standard_description": "Make a claim about the merit of a design solution that reduces the impacts of a weather-related hazard.",
   "content": {"s3": {"teacher_html": "elementary/Grade 3/Science/3-ESS3-1__lesson.html", "teacher_pdf": "...pdf", "docx": "...docx",
                      "student_html": "derived/student/elementary/Grade 3/Science/3-ESS3-1__lesson.html", "student_pdf": "...student.pdf",
                      "source_json": "...json"},
               "question_count": 10, "points": 30, "visual_types": ["labeled_diagram"], "art": "ai_scenes",
               "size_bytes": 260000},
   "estimated_minutes": 25, "tags": ["weather", "hazards", "engineering"], "status": "published", "source": "lulia_worksheet_library", "version": 1}
  ```
  Unit tests map to `activity_type: unit_test` with `standards` = all codes in the unit.
- Sync: `sync_worksheets.py push` already mirrors `derived/`; document the batch sequence in `Worksheets/README.md`: generate → split → pdfs → build_catalog → push → seed.

**App-side:**
- Migration + `init.sql`: add to `prebuilt_activities` only what is missing: `standard_description TEXT`, and a GIN trigram index for search (`pg_trgm` is enabled) over `lesson_title || unit_title || standard_description`. Everything else fits existing columns.
- `scripts/seed_prebuilt_worksheets.py --dry-run | --status published`: idempotent upsert from `catalog.json` (same shape as `seed_prebuilt_activities.py`).
- `tools/worksheet_library.py`: boto3 client on `AWS_ACCESS_KEY_ID/SECRET` (already used for Bedrock/Polly) and `WORKSHEET_LIBRARY_BUCKET=lulia-worksheets`; `presign_get(key, ttl=900)`, `copy_to_generated(key, dest_bucket, dest_key)`, `head(key)`. Keep it separate from `tools/storage.py` (MinIO in dev) so dev talks to the real bucket read-only.
- `.env.example`: `WORKSHEET_LIBRARY_BUCKET`, `WORKSHEET_LIBRARY_PRESIGN_TTL`.

**Done when:** `seed --dry-run` reports ~356 standards / ~1,187 teacher files / same count of student files; `pytest tests/test_worksheet_library_foundation.py` passes (catalog validates, student variant has no key, presign works against a stub).

### Phase 1 — Worksheet Library in the app

**API** (`routers/prebuilt_worksheets.py`, all `Depends(require_teacher)`, flag-gated):
- `GET /api/v1/prebuilt-worksheets` — filters `grade_level`, `grade_band`, `subject`, `unit_title`, `standard_code`, `activity_type`, `q` (trigram search over title/description/unit/code); paginated; returns cards with `formats` and `whats_inside`.
- `GET /api/v1/prebuilt-worksheets/facets` — counts per grade/subject/unit so the UI shows only shelves with content.
- `GET /api/v1/prebuilt-worksheets/{id}` — full row.
- `POST /api/v1/prebuilt-worksheets/{id}/preview` `{variant: student|teacher}` — presigned HTML URL (15 min).
- `POST /api/v1/prebuilt-worksheets/{id}/download` `{format: pdf|docx|student_pdf}` — presigned URL.
- `POST /api/v1/prebuilt-worksheets/{id}/use` `{class_id?, title?}` — copies student HTML + PDF into `lulia-generated/worksheets/{assignment_id}/`, inserts `assignments` (`output_template_id='worksheet'`, `output_format='html'`, `status='complete'`, `standards_ids`, `answer_key` from source JSON, `file_paths={asset_url, pdf_url, teacher_pdf_key, source:'worksheet_library', prebuilt_activity_id}`), increments `use_count`, returns the assignment. No credits charged.
- Student-safety test: any URL returned to a `use`d assignment's `asset_url` must not contain "Answer Key".

**UI** (`dashboard/src/app/library/worksheets/page.jsx` + components under `components/worksheets/`), Retro Earth:
- Left rail filters: grade band → grade → subject → unit; type chips (Lesson / Review / Quiz / Unit test). Search box placeholder: "fractions on a number line, weather hazards, main idea…".
- Cards: title, unit, grade·subject, code as a small chip, type badges, one-line "What's inside" (questions · points · minutes · art style), buttons **Preview**, **PDF**, **DOCX**, **Use**.
- Preview modal: iframe of the presigned student HTML, toggle "Teacher view (with key)", Print button, "Use with class…" picker.
- Defaults from the active class (`useClass`, `useAuth`); empty shelves hidden via facets; a "Coming soon for Grade 8" note rather than an empty grid.
- Sidebar entry "Worksheets" (3D icon in the existing style), Dashboard Quick Action tile, flag-gated.

**Done when:** a teacher filters to Grade 3 Science, previews "Designs That Beat the Weather", downloads the PDF, clicks Use, and sees it in Calendar/Assignments; smoke tests for browse/get/preview/use/tenant isolation pass.

### Phase 2 — Library first, generation second

- **Print & Go** (`dashboard/src/app/print-go/page.jsx`): after `GET /standards/match` resolves codes, query the library; show "Ready-made for 3.NF.A.2" cards with Use above the Generate button. Generate remains one click away with the same form.
- **Planner**: extend `_TEMPLATE_TO_LIBRARY_TYPES` so `worksheet` → `[worksheet_lesson, worksheet_review]`, `quiz` → `[worksheet_quiz]`, `test` → `[unit_test]`; make `_attach_library_material()` handle worksheet rows by calling the same copy logic as `/use` (shared helper in `tools/worksheet_library.py`) so plan materials point at the teacher's own copy. Prefer standard-code match over grade/subject only; respect `confirmed` work orders.
- **Dashboard widget**: "Ready-made this week" listing library matches for the current plan's standards.
- **Done when:** approving a plan whose standards exist in the library produces library-sourced assignments with `source='library'` and zero generation calls (assert in a test with the LLM client mocked).
- **As built (2026-11-06):** `tools/worksheet_library.attach_worksheet_as_assignment(conn, row, teacher_id, class_id, *, plan_id, work_order_id, day, assigned_date, title)` is the one copy-and-insert path for `/use` and the Planner; it also stores the sheet's items as `assignments.questions` when source JSON exists and suffixes review/quiz titles. `candidate_codes()` matches every spelling of a code (`CCSS.Math.Content.3.NF.A.2a` → `3.NF.A.2`, `3.ESS3.1` → `3-ESS3-1`). Planner mapping: `worksheet` → lesson, review; `quiz` → quiz; `test` → unit test; `quiz_test` → quiz first, unit test when it covers more of the work order's codes. Rows already attached to the plan are skipped (a week gets lesson → review → generate, never the same sheet twice); Worksheet Library rows need a code match and the teacher's flag, otherwise the work order generates. Plan progress logs `source='library'`; `file_paths.source='worksheet_library'` on the assignment. The quality gate treats library artifacts as complete files. Tests: `tests/test_worksheet_library_phase2.py`.

### Phase 3 — Teacher workflow

- **Google Classroom**: `use` returns an assignment, so `POST /classroom/{assignment_id}/push` already applies; add "Push to Classroom" to the preview modal (uploads the student PDF via `upload_to_drive`, attaches it to the coursework).
- **Unit packs**: `GET /api/v1/prebuilt-worksheets/units/{unit_slug}/pack?format=zip|pdf&variant=student|teacher`. ZIP streamed from S3; combined PDF merged with `pypdf` (add to `requirements.txt`). Cache the merged PDF under `derived/packs/` on first request.
- **What's inside + trust line**: computed at catalog build (`question_count`, `points`, `estimated_minutes` = points × band factor, `visual_types` from the `type`/visual helpers, `art`), shown on cards and in the modal with "Aligned to {code}: {description}", "Answer key included", and the grade-band style label ("K-2 picture-rich", "9-12 mature layout").
- **Done when:** a unit pack for Grade 2 Science downloads as one PDF with all sheets in lesson/review/quiz/test order; Classroom push attaches the student PDF.

### Phase 4 — Differentiation on demand

- Input: the per-worksheet source JSON (Phase 0). Transform functions in `tools/accommodation_engine.py` (`apply_modifications`) already express IEP-Reduced, 504-Extended, ELL-Beginner, Gifted-Enriched on question lists; map the worksheet item shape onto them (reduce item count, simplify stems, add word banks, extend). Render with `wsgen.build_sheet` logic ported to a server-side renderer `tools/worksheet_renderer.py` (same CSS, same visual helpers; keep the dignity principle: identical design).
- `POST /api/v1/prebuilt-worksheets/{id}/variants` `{accommodation}` → render, upload to `derived/accommodations/{accommodation}/<path>` (student + teacher), cache in `prebuilt_activities.content.variants`, return presigned URLs. Second request is a cache hit. Reading-level variants for ELA use the same path with a `reading_level` key and a Haiku rewrite of stems only (no student PII involved).
- Credits: variants may cost a small fixed credit; decision for Brian.
- **Done when:** requesting ELL for a Grade 3 Science lesson returns a sheet with the same layout, a word bank, and fewer items; the second request returns in <1 s from cache.

### Phase 5 — Feedback, trust, coverage, demand

- "Report a problem" on every card → `support_tickets` with `prebuilt_activity_id`, surfaced in the admin panel.
- Ratings: after Use, a one-tap rating stored via the per-class intelligence ratings (Phase 19 tables), shown as a quiet "Teachers rate this 4.6" once ≥5 ratings.
- Coverage map page (`/library/worksheets/coverage`): grade × subject grid with counts; "Request this standard" button (`worksheet_requests` table: teacher_id, standard_code, grade, subject, note). Admin view ranks requests to steer the production waves in `docs/WORKSHEET_PRODUCTION_PLAN.md`.
- **Done when:** requests appear in admin ordered by count; problem reports create tickets.

### Phase 6 — Printing robustness and public sharing

- Fonts: DM Serif Display and Nunito are OFL. Self-host woff2 and have `wsgen.py` emit `@font-face` pointing at `https://<lulia domain>/fonts/…` with a system-font fallback stack; regenerate HTML (one batch run + push + catalog rebuild). PDFs are unaffected.
- Student PDFs become the default print target in the UI ("Print" opens the PDF, not the HTML).
- Public preview: `GET /w/{slug}` Next.js page (no login) showing the student HTML in an iframe from a CloudFront distribution over the `derived/student/` prefix (origin access control; bucket stays private), title, grade, standard, "Use this in Lulia" CTA → signup. `robots` allowed; sitemap generated from the catalog. Keys and DOCX stay behind login. Rate-limit via the existing `slowapi` setup.
- **Done when:** a shared link opens on a phone without login and shows no key; Lighthouse SEO basics pass.

---

## 4. Content production track (parallel)

The app work above does not create content. Middle and high school shelves fill through the production plan's waves; Phase 5's request counts decide the order inside a wave. Every batch must end with the Phase 0 build sequence (generate → split → pdfs → build_catalog → push → seed) so the app sees it.

---

## 5. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Answer key leaks to students | Deterministic strip at build time + test on every seed that student objects contain no "Answer Key"; `use` only ever copies student objects to the public bucket. |
| Presigned URL expires in an open tab | Preview fetches a fresh URL on open; downloads are immediate; TTL 15 min. |
| Dev environment points at real S3 | `tools/worksheet_library.py` is read-only except `copy_to_generated`; a `WORKSHEET_LIBRARY_BUCKET=` empty value disables the feature cleanly. |
| Catalog drift after a batch | One documented sequence; `seed --dry-run` diff in CI against `catalog.json`. |
| DOCX fidelity differs from HTML | Label DOCX "editable copy (layout may differ)"; PDF is the print truth. |
| School networks block Google Fonts | Phase 6 self-hosting; until then steer printing to PDFs. |
| 6-12 feels empty | Hide empty shelves, show the coverage map honestly, capture requests. |

---

## 6. Decisions needed from Brian

1. Library free in every tier (recommended) or counted against credits?
2. Should on-demand accommodation variants cost credits?
3. Appetite for public, indexable preview pages (growth channel vs. giving content away)?
4. Keep DOCX at all, or offer "Edit in Lulia" once Phase 4's renderer exists?
5. Should the sample Grade 6/7/9 sheets show now (as "preview of 6-12 style") or stay hidden until coverage exists?
