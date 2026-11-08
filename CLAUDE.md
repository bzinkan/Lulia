# Lulia Lesson Lab — AI-Powered LMS for Individual Teachers

## What This Project Is
Lulia (user-facing brand: **Lulia Lesson Lab**) is an AI-powered LMS that replaces Teachers Pay Teachers. Teachers upload curriculum, approve a weekly plan, and the system generates everything: lesson plans, worksheets, task cards, interactive activities, live games, videos, and more — all standards-aligned, TpT-quality, never repeated.

## Who It's For (and Who It's NOT For)
Lulia sells to **individual teachers** who pay out of pocket — the same audience that pays for TpT. It is **not** sold to schools or districts. When making product, pricing, or roadmap decisions, optimize for individual-teacher acquisition, retention, and value. Skip district-only features (admin dashboards, district-level usage reporting, signed state DPAs, SOC 2 Type II / ISTE Seal pursuit) unless explicitly directed otherwise. Compliance posture: the "student PII never goes to LLMs" rule (architecture decision #10) plus a clear plain-language privacy page is sufficient for the individual-teacher market.

**Current status**: Phases 1-30 complete. All core services run via Docker Compose locally. The Azure dev environment they were deployed to in Phase 30 has been dropped (2026-11-06); the cloud target is now **AWS**, where only the worksheet library bucket exists so far. The full entry flow is live: public landing page → email/password signup (with state capture) → onboarding wizard → dashboard, with real `/me`-based teacher identity replacing the old hardcoded dev teacher. JWT tenant isolation enforced across protected teacher routes; first prebuilt activity library slice in place. See "Cloud Deployment (AWS)" below.

> **Shelved feature: Live Games / Arcade (2026-04-20, reaffirmed 2026-04-29).** The Arcade tab, the 16 game shells, and all `/games` / `/play` / `/join` UI have been removed from the dashboard for the initial launch. Backend remains intentionally intact: `routers/games.py`, `websocket/game_server.py`, `tools/game_session_manager.py`, the `arcade_*` and `game_*` tables, the `/api/v1/games/*` endpoints, and the `game` work-order type all stay because the feature may be reused later. Re-enabling is a frontend-first effort: restore the Arcade nav entry in `Sidebar.jsx`, the Quick Action tile, the Planner material type + `GAME_FORMATS`, the `GameRefiner`, the `outputType === 'game'` branch in `GenerationTabs.jsx`, and the `/games` / `/play/[pin]` / `/join` pages plus `components/games/`. Don't add new launch-critical code paths that depend on the games UI being present.

> **Video strategy is undecided (2026-04-29).** Preserve both directions until the product decision is made. The curated Video Library is the current low-marginal-cost candidate, while `video_crew.generate_video()`, upload processing, and short-clip/Veo code remain available as fallback or experimental paths. Do not delete either path, and do not route the launch plan around generated video or short clips unless explicitly directed.

## Architecture Reference
The complete architecture document is at `docs/architecture-v3.3.docx`. Read the relevant skills in `.claude/skills/` before starting any work — they contain patterns, code examples, and key decisions.

Additional docs:
- `docs/DEVELOPMENT.md` — Local setup, project structure, how to add templates/pages
- `docs/STRIPE_SETUP.md` — Stripe products, webhook setup, test cards
- `docs/PRE_AWS_CHECKLIST.md` — Pre-deployment verification checklist
- `docs/PREBUILT_ACTIVITIES_DISCOVERY.md` - Current interactive flow and prebuilt activity storage decision
- `docs/WORKSHEET_LIBRARY_PLAN.md` — In-app worksheet library plan (Phases 0-2 implemented, 3-6 open)
- `docs/CHAT_FIRST_PLAN.md` — Chat-first Create page plan (2026-11-07; Phases 0-1 implemented, 2-4 open): replies are artifacts, shelf before generation, patch-and-re-render refine, packets and slide decks from one content JSON, K-5 first
- `Worksheets/README.md` — Generated worksheet library: S3 storage layout, `lulia` AWS CLI profile setup, regeneration + sync pipeline
- `CHANGELOG.md` — All phases documented

## Tech Stack
- **AI Orchestration**: 5 agent crews (Assignment, Planning, Grading, Analytics, Video)
- **LLM Providers**: Claude API (reasoning/content), Gemini 3.5 Flash-Lite (Slides/Forms via unified gemini_client.py; `GEMINI_MODEL` env), AWS Bedrock (embedding), AWS Polly (TTS default), ElevenLabs (TTS premium/cloning)
- **Image Generation**: Replicate Flux 1.1 Pro (Lulings avatars, worksheet images)
- **Backend**: FastAPI (Python 3.12+) with 30+ API routers
- **Database**: PostgreSQL 16 + pgvector (40+ tables)
- **Dashboard**: Next.js 14 (App Router) + Tailwind CSS
- **Real-time**: WebSocket (FastAPI native) + Redis for live games
- **Storage**: MinIO (dev) / S3 (prod) — 6 buckets
- **Payments**: Stripe (subscriptions + credit packs)
- **Dev Environment**: Docker Compose (7 services: api, dashboard, db, minio, redis, worker, createbuckets)
- **Cloud Environment**: **AWS** (target, decided 2026-11-06; same account as SchoolPilot, own `lulia` CLI profile). Live today: S3 bucket `lulia-worksheets`. API/dashboard compute, Postgres, Redis, and the app buckets are not yet deployed; Bedrock embeddings, Polly TTS, and Transcribe already run against AWS. See "Cloud Deployment (AWS)". (An Azure dev environment ran 2026-05-30 → 2026-11-06 and was dropped.)

## Cloud Deployment (AWS)

Lulia's cloud target is **AWS** (decided 2026-11-06). Lulia shares AWS account **135775632425** with SchoolPilot and other products, but it is **its own project** inside that account, the same way SchoolPilot is: its own IAM user, its own CLI profile, `lulia-*` resource names, and `Project=Lulia` cost-allocation tags. The application itself is not deployed to AWS yet (see "What exists today").

**Identity / CLI:**
- IAM user `lulia-dev`. Its access keys live in the repo `.env` as `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`; the API's boto3 clients read them from there.
- CLI profile **`lulia`**, defined in `~/.aws/config` with a `credential_process` that reads those same keys from `.env` (script `C:\Users\zinka\.aws\lulia-credential-process.ps1`; no secrets are copied anywhere). Setup steps: `Worksheets/README.md`, section "The `lulia` AWS CLI profile".
- **Every Lulia `aws` command must pass `--profile lulia`.** The machine's default profile is the Gordi deployer (a different product in the same account); never create, inspect, or delete Lulia resources through it. Sanity check: `aws sts get-caller-identity --profile lulia` must report `user/lulia-dev`.
- Region `us-east-1`. Tag every resource `Project=Lulia` and `Environment=<dev|prod>`.

**What exists today:**
| Resource | Name | Purpose |
|---|---|---|
| S3 bucket | `lulia-worksheets` | Private, versioned. Holds the generated worksheet library (~1 GB of HTML/PDF/DOCX/art) that was moved out of git on 2026-11-06. Mirrored by `Worksheets/sync_worksheets.py` (`status` / `push` / `pull`); served to the in-app library through presigned URLs by `tools/worksheet_library.py` (`WORKSHEET_LIBRARY_BUCKET`, `WORKSHEET_LIBRARY_PRESIGN_TTL`). |

Compute (API + dashboard), PostgreSQL, Redis, the app buckets (`lulia-uploads`, `lulia-generated`, `lulia-scans`, `lulia-templates`, `lulia-activities`), and secrets management are **not yet deployed** to AWS; locally they run under Docker Compose with MinIO standing in for S3. Bedrock Titan v2 embeddings, Polly TTS, and Transcribe already call AWS through boto3 with the keys in `.env` and stay as they are. `docs/PRE_AWS_CHECKLIST.md` is the pre-deployment checklist.

**Azure history (do not act on):** the full stack was deployed to an Azure dev environment on 2026-05-30 (Phase 30: resource group `rg-lulia-dev`, Container Apps `ca-lulia-api-dev` / `ca-lulia-web-dev`, PostgreSQL Flexible Server, Blob Storage, Key Vault, Container Registry, App Insights, with an isolated `az` config dir at `C:\Users\zinka\.azure-lulia`). Brian dropped Azure on 2026-11-06. Those resources and that config dir may still exist; agents must not deploy to, modify, or delete them, and any Azure-named scripts, env vars, or secrets still in the repo are leftovers, not the target. The reason for the isolated config dir (Gordi and Lulia agents run concurrently on the same machine) carries over to AWS as the `--profile lulia` rule above.

## Key Architectural Decisions (Do Not Change)
1. Three LLM providers: Claude (reasoning), Gemini 3.5 Flash-Lite (Google Slides/Forms, with Claude Haiku fallback), Bedrock (embedding). Zero overlap.
2. Three-tier standards: Custom > State (all 50 + DC, ~1.21M standards loaded from Common Standards Project API via `scripts/import_standards.py --all-states`) > National (Common Core loaded, NGSS + C3 pending). All loaded standards are embedded in pgvector via Bedrock Titan v2 for dense retrieval. Active framework joins in standards_alignment use `is_active=true` so chunks get codes from every state simultaneously.
3. Per-procedure standard citations on every lesson plan phase.
4. Generation History prevents content from ever repeating (SHA-256 fingerprinting).
5. Format Agent renders via template library (22 templates + 5 puzzles), not LLM-generated HTML.
6. IEP/504/ELL/Gifted accommodation versions use the SAME template design (dignity principle).
7. Docker Desktop for local dev; **AWS** for the cloud env (target; see "Cloud Deployment (AWS)"). An Azure dev deployment ran 2026-05-30 → 2026-11-06 and was dropped. Same code, different config via env vars + secrets.
8. MinIO stands in for S3 locally. Same boto3 calls, different endpoint.
9. API versioned at /api/v1/ from day one.
10. Student PII never sent to LLMs.
11. TTS routing: Polly (default, cheap) → ElevenLabs (premium tier only).
12. Credits are atomic — `SELECT FOR UPDATE` prevents race conditions.
13. Interactive activities are self-contained HTML files (React via CDN, no build step).
14. Live games use Redis for state + WebSocket for real-time sync.
15. OER content ingestion uses a shared framework (`content_ingestion_core.py`). Source adapters (OpenStax, LibreTexts, LoC, future) implement extraction only — chunking, embedding, tagging, storage handled by core.
16. Design Studio was SCRAPPED. Assignment generation is the primary content creation flow. PDF export uses Carbone.io for rendering.
17. Class Tabs: each teaching assignment (grade + subject) has its own scoped context. RAG search filters by `class_id` + `teacher` scope + system OER fallback. Per-class intelligence tracks standards covered, vocabulary, activity ratings, misconceptions, pacing.
18. Standards Alignment: all 62K standards are embedded in pgvector. Chunks get dense-retrieval + Claude Haiku judgment to assign `alignment_scores` (strong/partial), `reading_level`, `grade_bands`. Retrieval by standard code + grade band.
19. Canva + Google OAuth are parked until AWS deployment. Features built with local fallbacks (Carbone PDF, built-in slides). Submit both for review once production URL is live.
20. Pedagogy Director: 16-expert matrix (4 grade bands × 4 subjects) routes every work order to a developmental expert. Merged YAML packs (`grade_bands/` base + `subjects/` overlay) are the source of truth. The director emits a Pedagogy Brief via Sonnet that the Assignment, Planning, and Video crews honor as authoritative constraints. Deep-merge semantics: `_overrides` sections merge into their target (so overlays can extend base video/lesson defaults without losing inherited fields). QA Agent has a deterministic post-check that rejects any bracketed image references in question_text.
21. Structured visuals: LLMs emit a `visual` object on each question instead of bracketed text like `[Image: ten-frame]`. The visual renderer converts 20 canonical types (ten_frame, number_bond, fraction_bar, array, bar_model, area_model, number_line, coordinate_grid, function_table, equation_box, base_ten_blocks, counting_objects, data_table, labeled_diagram, letter_box, word_box, handwriting_lines, picture_choice, hundredths_grid) into inline SVG. `fraction_bar` takes a `bars` list for comparisons, `number_line` a `denominator` for fraction ticks, `fraction_circle` a per-circle `size` for wholes that differ, and `hundredths_grid` a `fill` of rows or columns. Theme-aware via CSS variables. Unknown types fall through to a labeled placeholder so the system never breaks.
22. Reference-grounded generation: every assignment request retrieves real exemplar artifacts (worksheets, slide decks, lesson plans) from the `teacher_archive` / `teacher_reference` / `loc` lanes whose structural shape the Content Agent matches with fresh content. Chunks carry a `reference_metadata` JSONB column populated by Claude Haiku (`reference_analyzer.py`) with artifact_type, visual_density, structural_features, scaffolding_features, question_count_estimate, and a one-sentence content_shape_description. The `reference_retrieval.find_reference_exemplars()` function layers structural filters on top of semantic search with grade-band-aware lane priority (K-2/3-5 exclude openstax; teacher_archive > teacher_reference > oer_textbook > openstax). The Pedagogy Brief's new `reference_exemplar_guidance` section tells the Content Agent which exemplar's shape to match and how. Goal: Lulia does not produce generic AI slop that looks the same K-12 — every output is shape-matched to a real reference the target teacher would recognize.
23. Video strategy is not locked. Preserve the curated library, generated-video pipeline, upload processing, and short-clip/Veo path until the product decision is made. Current low-cost candidate: teachers browse a curated catalog (teacher uploads + YouTube embeds + public-domain + Lulia signature) before falling back to generation. `videos` table has `hosting_type` (`self_hosted` / `youtube_embed` / `external_url`) and `source_lane` (`teacher_upload` / `youtube_embed` / `oer_public_domain` / `lulia_signature` / `generated`). **YouTube content is embedded only, never rehosted** — that's what keeps CC-BY-NC-SA sources like Khan Academy legal under Standard YouTube License. Teacher uploads use presigned S3 PUT (not FastAPI passthrough — 2 GB files). Transcripts dual-index into `knowledge_chunks` with `upload_lane='video_library'` so they participate in the same RAG + standards alignment pipeline as every other content source.
24. Merge-safe writebacks on multi-source columns. `knowledge_chunks.grade_bands`, `knowledge_chunks.standards_tags`, and `videos.grade_level`/`subject`/`domain`/`grade_bands` are written by multiple pipelines (folder-based backfill, LLM classification, teacher overrides, alignment). **Every writeback must merge/union, not overwrite** — folder/location knowledge and manual teacher edits are authoritative and must survive LLM re-classification. See Phase 24 writeback SQL in `scripts/align_standards_offline.py` and Phase 27 `classify_video()` which only fills NULL fields. **`knowledge_chunks.reference_metadata` is never touched by any pipeline except `reference_analyzer.py`** — verified via md5 invariant checks in every migration.

25. Prebuilt interactive activities use Git-backed JSON as the source of truth and seed into the `prebuilt_activities` table for runtime browsing/filtering. Teacher use/copy creates normal `assignments` + `interactive_activities` rows from the canonical record; never mutate the canonical prebuilt record for teacher customization. Keep reusable renderers additive and preserve the existing generated interactive flow.
26. Entry flow + real identity (Phase 30). The frontend identity is the JWT-derived teacher from `GET /api/v1/auth/me`, surfaced via `AuthContext` (`useAuth()`) — NOT a hardcoded teacher id. `ChromeGate` is the single component that decides both page chrome (bare for `/`, `/login`, `/onboarding`, `/join`, `/play/*`; full app shell otherwise) and access gating (unauthenticated → `/login`; authenticated-but-not-onboarded → `/onboarding`; completed users bounced off `/onboarding` → `/dashboard`). Route map: `/` = public landing page, `/dashboard` = authenticated home (moved from `/`), `/onboarding` = 4-step wizard (Welcome → School info → First class [skippable] → Done) driving `/api/v1/onboarding/{step,complete}`. A teacher's `state_code` (captured at signup) sets the default standards framework — the `StateStandardsNote` message ("default standards will be {State} state standards; upload custom or switch to national anytime") is shown at signup and in onboarding. `teachers` columns the flow depends on: `state_code`, `school_name`, `onboarding_complete`, `password_hash` (several were missing from older DBs and added via `init.sql` + targeted migrations — see Phase 30).
27. One content JSON is the source of truth for every artifact (chat-first plan, Phase 31). `assignments.content_json` holds the whole Content Agent output and every renderer is deterministic Python (`WORKSHEET_RENDERER=python` default; Gemini is an explicit choice), so a stored sheet re-renders byte for byte and a refine can patch the JSON and re-render instead of regenerating. `assignments.version` increments on refine; PDFs are cached per `(assignment, version, variant)`. Every Claude call is recorded in `llm_usage` through the shared client; wrap crew work in `usage_context(agent=..., assignment_id=...)` so rows carry their ids.
28. Refine never regenerates (chat-first Phase 1, Phase 32). `POST /assignments/{id}/refine` (`tools/assignment_refiner.py`) sends the stored `content_json` plus the teacher's message to Haiku (Sonnet for big edits and the retry), runs deterministic checks, copies every untouched question through from the original byte for byte, Haiku-checks only the changed answers, re-renders through the Python templates and stores a NEW row (`source_assignment_id` = the original, `version` + 1). The original row is never modified; a refine that cannot pass the checks returns `applied: false` and stores nothing. Phase 2's edit turns and Phase 3a's "turn this into a packet" route through it: add intents and checks to `assignment_refiner.py`, never a new regenerate path.
29. Create is the front door and every reply is a thing (chat-first Phase 2, Phase 33). `/create` replaced Print & Go (`/print-go` redirects); the single-shot form is gone. `POST /create/turns` (`tools/create_orchestrator.py`) owns the conversation: context from the class and the teacher's state, deterministic reads first, one Haiku intent call only for free text, then find (codes + shelf cards + make buttons), make (`enqueue_generation`), refine (Phase 1), use_shelf, clarify or save_class. Shelf before generation is a rule: a topic turn never generates; the shelf's cards come first and "make a fresh …" is a button. Threads persist in `create_threads`; progress is `assignments.stage`, written by the durable steps. `/create` is class-optional (`routeModes.isClassOptionalRoute`): a teacher with no class is asked grade and subject in the chat and offered a class, never bounced to `/environments`. New creation surfaces (packets, slides) are chips and actions on this page, not new pages.
30. Packets and study guides are the same JSON rendered differently (chat-first Phase 3a, Phase 34). `homework_packet` = a cover page plus one page per night from `template_renderer.packet_day_plan` (deterministic deal, extras on the earliest nights, Friday Review last; questions in a two-column grid of work boxes so visuals fit); `study_guide` = one section per `standard_code` built from `scaffolds.worked_examples` and `vocabulary_box` entries that carry a `standard_code`. Section headers read `content.standards_glossary` ({code: plain sentence}), which the model may write, the crew fills from the matched standards (`_attach_standards_glossary`) and a refine completes from the standards table (`standards_match.lookup_standard_descriptions`); renderers never hit the DB. `template_renderer.shape_brief()` is the one description of what a template needs beyond questions and feeds both the Content Agent prompt and the refine prompt, so never describe the packet shape in a prompt by hand. Sheet-family templates (exit ticket, quiz, task cards, packet, study guide) share `_sheet_band` / `_q_block`; `render_worksheet` stays as Phase 0 left it.

## Project Structure
```
src/lms_agents/
├── config/          # Agent YAML, tasks YAML, pricing, course_components.json
│   └── pedagogy_packs/             # Phase 22: 16-expert matrix YAMLs
│       ├── grade_bands/            #   k2.yaml, g35.yaml, g68.yaml, g912.yaml
│       └── subjects/               #   {k2,g35,g68,g912}_{math,ela,science,social}.yaml
├── crews/           # 5 agent crews: assignment, planning, grading, analytics, video
├── routers/         # 30+ FastAPI route handlers
├── tools/           # 25+ shared tools (RAG, embedding, TTS, Stripe, credit manager, etc.)
│   ├── content_ingestion_core.py   # Shared chunk→embed→tag→store pipeline
│   ├── content_sources/            # Source adapters (openstax, libretexts, future sources)
│   ├── pedagogy_director.py        # Phase 22: pack loader, router, brief generator
│   ├── visual_renderer.py          # Phase 22: 19 visual types, inline SVG
│   ├── reference_analyzer.py       # Phase 23: Haiku classifier for artifact shape
│   ├── reference_retrieval.py      # Phase 23: find_reference_exemplars()
│   ├── curriculum_generator.py     # Phase 25: generate scope & sequence from state standards
│   ├── teacher_style_analyzer.py   # Phase 25: aggregate teacher upload patterns into style profile
│   ├── alignment_providers.py      # Phase 24: provider-agnostic chunk alignment dispatch
│   ├── llm_usage.py                # Phase 31: per-call token/cost rows + usage_context()
│   ├── assignment_pdf.py           # Phase 31: Playwright PDF of a stored assignment, cached per version
│   ├── assignment_refiner.py       # Phase 32: patch-and-re-render refine of a stored assignment (new version row)
│   ├── create_orchestrator.py      # Phase 33: Create page turns (find / make / refine / use_shelf / clarify / save_class)
│   └── video_library.py            # Phase 27: index/classify/sync_standards for video library
├── templates/       # 22 output templates + 5 puzzle generators + shared themes
├── websocket/       # WebSocket game server
├── worker/          # Background worker
└── main.py          # FastAPI app entry point

dashboard/
├── src/app/         # 20+ Next.js App Router pages
│   ├── admin/       # Super admin panel (9 pages)
│   ├── assignments/ # Assignment manager + detail + inbox
│   ├── design/      # WYSIWYG Design Studio (157 component renderers)
│   ├── planner/     # Weekly Planner
│   └── ...          # billing, games, interactive, videos, etc.
├── src/components/  # Shared React components
│   └── design/      # /design page partials (Design Studio WYSIWYG scrapped in Phase 20)
└── src/lib/         # API client, admin client

scripts/             # DB init, standards import, seed data, Lulings generation, Stripe listener
├── ingest.py        # Unified CLI: ingest.py openstax | libretexts | loc | status
├── ingest_openstax.py   # OpenStax-specific CLI (backwards compat)
├── ingest_libretexts.py # LibreTexts-specific CLI (backwards compat)
├── align_standards.py   # Standards embedding + chunk alignment CLI
├── migrate_class_tabs.py        # class_id columns migration
├── migrate_class_intelligence.py # class_intelligence table migration
├── migrate_canva.py             # canva OAuth columns migration
├── ingest_local_references.py   # Ingest Teaching/ + K-8 material/ from bind-mounted /refs/
├── embed_standards_parallel.py  # Parallel standards embedder (ThreadPoolExecutor, 24 workers)
├── align_standards_offline.py   # Provider-agnostic chunk alignment (prepare/submit/poll/writeback/run-sync)
├── backfill_standards_domain.py # Phase 27: level-by-level domain inheritance UPDATE (1.12M rows)
├── migrate_video_library.py     # Phase 27: add library columns to videos + video_standards table
├── ingest_youtube_catalog.py    # Phase 27: seed library from curated YouTube channels (embed-only)
├── ingest_public_domain_videos.py # Phase 27: download + host public-domain MP4s (NASA/Smithsonian)
└── migrate_teacher_school_name.py # Phase 30: add teachers.school_name (onboarding about_you step)
docs/                # DEVELOPMENT.md, STRIPE_SETUP.md, PRE_AWS_CHECKLIST.md
tests/               # pytest critical path + tenant-isolation tests (38 tests)
data/content/        # Local OER content storage (gitignored, S3 in prod)
```

## Content Source Locations

All ingested content lives in two places: raw files (where applicable) and the `knowledge_sources` / `knowledge_chunks` tables in Postgres. Every source is identified by its `upload_lane` value. Teacher-scoped lanes are gated by `teacher_id` + `scope='teacher'` so RAG search only surfaces them to the owning teacher.

| Source | `upload_lane` | Raw files | Ingestion command |
|--------|---------------|-----------|-------------------|
| **OpenStax** | `openstax` | Host: `data/content/openstax/` (gitignored, S3 in prod). Cloned as full git repos. Catalog in `openstax_catalog` table. | `docker compose exec api python scripts/ingest.py openstax` |
| **LibreTexts** | `libretexts` | None — Playwright scrapes pages, chunks go straight to DB. | `docker compose exec api python scripts/ingest.py libretexts` |
| **Library of Congress** | `loc` | None — JSON API → chunks go straight to DB. Curated topic list in `src/lms_agents/tools/content_sources/loc.py`. | `docker compose exec api python scripts/ingest.py loc --all-curated` |
| **teacher_archive** (Brian's own teaching materials) | `teacher_archive`, `scope='teacher'` | Host: `C:/Users/zinka/OneDrive/Desktop/Lulia Reference Material/Teaching/`. Bind-mounted read-only into api container at `/refs/Teaching/` via `docker-compose.yml`. | `docker compose exec api python scripts/ingest_local_references.py --folder teaching` |
| **teacher_reference** (free K-8 reference samples) | `teacher_reference`, `scope='teacher'` | Host: `C:/Users/zinka/OneDrive/Desktop/Lulia Reference Material/K-8 material/`. Bind-mounted at `/refs/K-8 material/`. | `docker compose exec api python scripts/ingest_local_references.py --folder k8` |
| **video_library** (Phase 27: YouTube embeds + self-hosted videos) | `video_library` (transcripts in `knowledge_chunks`); videos themselves in `videos` table keyed by `source_lane` (`teacher_upload` / `youtube_embed` / `oer_public_domain` / `lulia_signature` / `generated`) | Self-hosted MP4s: S3 `lulia-generated/library/{uuid}.mp4`. YouTube: stored as `youtube_video_id`, played via iframe under Standard YT License (no rehost). Public-domain MP4s downloaded from NASA/Smithsonian to same S3 bucket. | `scripts/ingest_youtube_catalog.py --channel khan-academy` · `scripts/ingest_public_domain_videos.py --manifest public_domain.json` · teacher uploads via `/videos/upload/presign` + `/videos/upload/complete` → Inngest post-processing |

Quick check of what's in the KB today:
```bash
docker compose exec api python scripts/ingest.py status
```

The ingestion pipeline is idempotent — each source gets a deterministic `name` and re-running any command will skip already-ingested items. To re-ingest a single source, delete its row from `knowledge_sources` (cascade will clear chunks) and re-run.

## Skills (Read Before Coding)
- `crewai-lms` — Agent definitions, crews, multi-model routing, work order pattern
- `fastapi-lms` — API endpoints, events, database, Docker/AWS
- `rag-pipeline` — pgvector, Bedrock embedding, chunking, knowledge ingestion
- `google-classroom-lms` — OAuth, Classroom, Gemini Slides/Forms, Calendar sync
- `standards-system` — Three-tier hierarchy, state loading, crosswalks
- `lesson-plan-system` — Templates, citations, flexible duration, subject-aware selection
- `video-pipeline` — retained generated-video path; current video launch strategy is undecided
- `interactive-system` — React generation, game shells, WebSocket, student access
- `lms-master` — Architecture hub, all decisions, build timeline
- `dashboard-frontend` — Retro Earth design system, DM Serif Display + Nunito fonts, 3D Pillow icons

## What's Built (Phases 1–16)

| Phase | What |
|-------|------|
| 1a-b | Docker env, PostgreSQL+pgvector, FastAPI skeleton, Three-tier standards (62K+ loaded) |
| 2a-d | RAG KB (Bedrock embedding), Curriculum dual pipeline, Assignment Generation Crew (5-agent chain), Dashboard MVP |
| 3a-c | 22 output templates, 5 puzzle generators, 4 design themes, Generation History (no-repeat) |
| 4 | Lesson Plan System + Weekly Planner (Path 1 — plan → approve → generate) |
| 5 | Accommodation System (IEP/504/ELL/Gifted with dignity-preserving design) |
| 6 | Google Classroom + Workspace (OAuth, Slides, Forms, Calendar, Drive) |
| 6.5 | MVP Super Admin Panel (overview, teachers, impersonation, costs, health) |
| 7 | Scan & Grade Crew (Claude vision OCR, 5 grading methods, mastery tracking) |
| 8 | Analytics Crew (class/student insights, standards heatmap, adaptive Planner feedback) |
| 9-9.1 | Video Pipeline (Polly + ElevenLabs TTS, slide renderer, ffmpeg, voice cloning) |
| 10 | Interactive Assessment Mode (15 React templates, S3 hosting, student access codes) |
| 11-11.5 | Live Game Mode (8 shells, WebSocket, Redis, Game PIN) + Lulings avatars (50 Flux-generated) |
| 12 | Design Studio (WYSIWYG canvas, 23 component renderers, AI Fill engine) |
| 13 | Assignment Manager (By Class/By Week views, unified grading inbox) |
| 14-14.5 | Chat sidebar, Onboarding wizard, Sharing/Remix, Feature flags, Support tickets, Announcements |
| 15 | Stripe billing (5 tiers, credit system, webhooks, atomic charging) |
| 16 | Local polish (tests, seed data, docs, tablet responsive) |
| 17 | OER Content Ingestion Framework: shared core pipeline, OpenStax adapter (82 books, CNXML parsing), LibreTexts adapter (Playwright scraping), LoC adapter (primary sources), unified CLI, 40K+ RAG chunks |
| 18 | Standards Alignment Agent: 1.21M standards (50 states + DC + Common Core) loaded from Common Standards Project API, all embedded to pgvector via Bedrock Titan v2 (HNSW index on `standards.embedding`). Two-step chunk alignment (dense retrieval + LLM judgment) via `scripts/align_standards_offline.py` — provider-agnostic (OpenAI/Anthropic/Groq/Ollama), merge-safe writeback (grade_bands + standards_tags UNIONed, never overwritten; reference_metadata untouched). 33K+ chunks aligned with reading_level + grade_bands + alignment_scores. retrieve_for_standard() API. |
| 19 | Class Tabs + Per-Class Intelligence: class_id FK on knowledge_sources/videos/templates, CRUD router, RAG scoping, per-class standards/vocab/ratings tracking, auto-extraction from assignments, AI context prompts |
| 20 | Design Studio SCRAPPED. Replaced with generation-first assignment flow. Carbone.io integrated for PDF rendering. Google Slides + Forms pages added. Canva OAuth built but parked (needs AWS). |
| 21 | Google Slides/Forms pages, Canva Connect API OAuth flow (OC-AZ1rX8nIER1H), video pipeline fix (hardcoded grade/subject bug), Content Library hides system OER, Sidebar updated |
| 22 | Pedagogy Director + 16-expert matrix (K-2/3-5/6-8/9-12 × math/ELA/science/social), 20 YAML pedagogy packs (~5,800 lines), brief generator wired into Assignment/Planning/Video crews. Structured visuals: 19 inline-SVG visual types (ten_frame, number_bond, fraction_bar, array, bar_model, area_model, number_line, coordinate_grid, function_table, equation_box, base_ten_blocks, counting_objects, data_table, labeled_diagram, letter_box, word_box, handwriting_lines, picture_choice). Deterministic QA bracket-detector. Fixed hardcoded grade_level='4' bug in planning_crew.approve_plan. All 4 grade bands live-verified against Anthropic API. |
| 24 | Nationwide standards + full-KB alignment: imported all 50 states + DC (1.21M state standards) from Common Standards Project API. Built `scripts/embed_standards_parallel.py` (24-worker ThreadPoolExecutor, 10x speedup). Built `scripts/align_standards_offline.py` with provider-agnostic dispatch, merge-safe writeback (grade_bands + standards_tags UNIONed via SQL, reference_metadata provably untouched). Ingested 1,134 local reference files (Teaching/ + K-8 material/) into teacher-scoped knowledge base via `scripts/ingest_local_references.py`. Created HNSW index on `standards.embedding`. Fixed 2 FK violation bugs in `import_standards.py`, subject mismatch filter, and Haiku JSON trailing-prose parser. |
| 23 | Reference-grounded generation: `reference_metadata` JSONB column on `knowledge_chunks` (migration, GIN + partial indexes). `reference_analyzer.py` classifies sources via Haiku into artifact_type + structural/scaffolding features + content_shape_description. `reference_retrieval.py` finds real worksheets/slide decks/lesson plans by structural shape from `teacher_archive` / `teacher_reference` lanes with grade-band-aware lane priority (K-2/3-5 exclude openstax). Pedagogy Brief extended with `reference_exemplar_guidance` section. Assignment Crew pre-fetches exemplars and passes them to the director. Content Agent system prompt updated to treat exemplar shape as authoritative template. A/B test (`test_reference_grounded_generation.py`) validated QA score delta +27 vs un-grounded baseline on 6-8 Earth Science rock cycle fixture. |
| 25 | Retro Earth dashboard redesign + Curriculum feature + Upload intelligence. **Frontend**: renamed to "Lulia Lesson Lab", new Retro Earth design system (coral/sage/teal/mustard palette, Nunito body font, warm-bg backgrounds, 3D Pillow-generated nav icons), redesigned sidebar (9 flat items, user profile footer), rich dashboard home (hero banner, animated stat counters, Today's Schedule, Quick Actions, Weekly Activity chart, Class Mastery progress, Recent Activity feed), scroll-reveal + counter animations, custom hooks (`useScrollReveal`, `useCounterAnimation`). **Curriculum feature**: living interactive curriculum page (`/curriculum`), 3 entry paths (upload pacing guide / generate from state standards via Sonnet / silent tracking without curriculum), flexible position tracking (`standard_activity_log` always-on, `auto_advance_position`, teacher `override_position` jump-to-unit), `curriculum_generator.py` builds scope & sequence from 1.21M state standards, gaps view with per-unit completion. **Upload intelligence**: two-layer validation (`upload_validate.py` — deterministic format check + Haiku content classification), standards upload now accepts PDF/DOCX with Haiku auto-extraction (not JSON-only), auto-classify on upload via `reference_analyzer`, teacher style profiling (`teacher_style_analyzer.py` aggregates patterns from uploads), textbook grounding (reference_text artifacts routed as authoritative content source to Content Agent). 21/21 diagnostic checks pass. |
| 26 | Planner Refinement + Print & Go + Calendar tab + nav consolidation. **Planner**: mandatory per-day Refinement step between Suggest and Generate. Each work order now carries `variant`, `config`, `accommodations`, and `confirmed` fields; `RefineDayModal.jsx` routes to 7 per-type refiners (`Worksheet`, `Slides`, `Forms`, `Interactive`, `Game`, `Video`, `Quiz`). Shared `AccommodationPicker` (IEP-Reduced, 504-Extended, ELL-Beginner, Gifted-Enriched, all off by default). Science variants added (Lab Procedure, Observation Journal, Data Table, CER Writing Frame). Planner page shows a row of day-tiles with ⚠/✓ badges; Accept & Generate is gated until every work order is confirmed. `planning_crew.approve_plan()` now reads `variant`/`config`/`accommodations` and threads them to dispatcher; for Forms, each ticked accommodation generates a **parallel Form** via `apply_modifications` from `accommodation_engine.py`. `video_crew.generate_video()` accepts `topic_override` so teacher Topic edits narrow the script. **Print & Go**: new `/print-go` top-level tab (`printer.png` 3D icon with CSS bounce + paper-feed animation), single-shot assignment generator. Live debounced standards auto-match via new `GET /standards/match` endpoint (keyword scoring stage 1, Haiku fallback stage 2 on ~$0.0001 when score < 0.15). Auto-pulls subject/grade/state from active class. **Calendar tab**: renamed Assignments → Calendar, `/assignments` → `/calendar`. Monthly 6×7 grid replaces weekly strip. School calendar overlay (hatched non-school cells, colored labels); `GET /manager/classes/{id}/calendar` returns per-day assignments + school overlay in one shot. Click-any-day → `DayDetailModal.jsx` shows assignments + school-status radio (7 types) + sticky-note textarea (Caveat font on mustard paper when non-empty). `PUT /manager/school-calendar/{date}` upserts day type + note. `postit.png` 3D icon marks cells with notes. **Upload review flow**: split `/upload/school-calendar` into `/parse` (extract only, no save) + `/confirm` (save teacher-approved entries). New `SchoolCalendarPreviewModal.jsx` lets teacher uncheck/edit/add rows before committing — catches Haiku's date-range expansion misses and year-inference errors. Prompt strengthened (16k char input cap, explicit enumeration rules, explicit skip list for "Schools Reopen"/"Midterm Week"/"End of Quarter"). **Grades consolidation**: `/grading` → `/grades` (Retro Earth restyle with Needs Review / Pending / Graded / All tabs + count badges); `/assignments/inbox` → redirect to `/grades?filter=review`. **Nav/icons**: Calendar (calendar.png), Planner (planner.png spiral notebook), Print & Go (printer.png animated), Dashboard (globe_v3.png), Grades (check_v2.png), Post-it (postit.png) — all 3D Pillow. Active-state white-silhouette filter removed so icons keep full color when tab is active. |
| 27 | **Domain backfill** (`scripts/backfill_standards_domain.py`): fixed the 93%-NULL `standards.domain` bug introduced during Phase 24 import. `load_standard_set()` only set domain on depth-0 roots and never inherited down the tree. Level-by-level UPDATE walks `parent_id` and propagates domain; converged in 6 iterations, updated 1,115,144 rows → **99.1% coverage** (10,301 orphan subtrees remain for optional Haiku cleanup). Merge-safe. Also fixed `load_standard_set()` so future imports populate domain correctly via `domain_by_csp_id` inheritance dict during the depth-sorted insert loop. **Video Library** (Phase 27b): flipped video from on-demand compute cost to curated-library model. Extended `videos` table with 14 library columns (`class_id`, `grade_level`, `subject`, `domain`, `grade_bands`, `hosting_type`, `youtube_video_id`, `source_lane`, `scope`, `attribution`, `license`, `source_url`, `external_url`, `reading_level`) + `video_standards` join table for many-to-many alignment. Three hosting modes: `self_hosted` (teacher uploads + Lulia signature on S3), `youtube_embed` (Standard YouTube License — Khan Academy, Crash Course Kids, SciShow Kids, TED-Ed, NASA STEM, Smithsonian, NatGeo Kids legally embeddable), `external_url`. Teacher upload via presigned S3 PUT (no FastAPI hop for 2GB files). `src/lms_agents/tools/video_library.py` provides `index_video_transcript()` (dual-indexes into `knowledge_sources` with `upload_lane='video_library'`), `classify_video()` (merge-safe Haiku inference), `sync_video_standards()` (top-N alignments → join table). Inngest `video-upload-processing` workflow: ffprobe → thumbnail → AWS Transcribe (polled via `step.sleep`) → index → classify → align → sync → finalize (each step checkpointed). New `/videos/library` browse endpoint with class-scoped visibility. `VideoUploadModal` + `VideoPickerModal` + `/videos/library` page with filters by grade_band, subject, domain, source_lane, standard_code. Curated seed via `ingest_youtube_catalog.py` (YouTube Data API + youtube-transcript-api, 8 curated channels, all legally embeddable under Standard YT License). Public-domain seed via `ingest_public_domain_videos.py` (NASA/Smithsonian manifests). `video_crew.generate_video()` unchanged — remains the fallback when no library match exists. `reference_metadata` md5 byte-identical before and after all phases. |

| 28 | Tenant/auth hardening and launch-memory cleanup: protected teacher routes now resolve the authenticated teacher through `Depends(require_teacher)` and check row ownership before read/write. Dev bypass still supports legacy `teacher_id` query/form/json only when no bearer token is present. Tests updated for 12 retained game shells and Stripe credit transaction cleanup. Games backend remains preserved while Arcade UI stays shelved; video remains undecided with library, generated-video, upload, and short-clip paths all retained. |
| 29 | Prebuilt interactive activity library MVP slice: added canonical `prebuilt_activities` table, Git-backed JSON source under `data/prebuilt_activities/`, Pydantic validation, idempotent seed script with `--dry-run`/`--course`/`--status`, and discovery note at `docs/PREBUILT_ACTIVITIES_DISCOVERY.md`. Added `/api/v1/prebuilt-activities` browse/get/course-map/preview/use endpoints; use/copy deploys standalone HTML into the existing `assignments` + `interactive_activities` flow. Added `visual_study` renderer plus document/model starter renderers, five seed activities across Science, Algebra I, English 9, and U.S. History, `/prebuilt` teacher browser/preview/use UI, Docker data mount/image include for prebuilt JSON, and prebuilt smoke tests. |
| 30 | **Azure deployment + entry flow + real auth identity** (2026-05-30; the Azure env was dropped 2026-11-06 — see "Cloud Deployment (AWS)"). **Cloud move**: deployed the full stack to Azure dev (`rg-lulia-dev`): Container Apps `ca-lulia-api-dev` + `ca-lulia-web-dev`, PostgreSQL Flexible Server (pgvector enabled), Blob Storage, Key Vault (all secrets), Container Registry, App Insights. Dashboard Dockerfile rewritten for `output: 'standalone'` + build-arg `NEXT_PUBLIC_API_URL`. Lulia `az` CLI isolated to `C:\Users\zinka\.azure-lulia` so concurrent Gordi (other-tenant) agents can't clobber the active subscription. **Entry flow**: new public landing page at `/`; authenticated dashboard home moved to `/dashboard`; new `/onboarding` 4-step wizard (Welcome → School info → First class [skippable] → Done). **Real identity**: `AuthContext`/`useAuth()` hydrates the teacher from `/me` (replaces hardcoded dev `TEACHER_ID` in `ClassContext`); `ChromeGate` decides chrome + gates access (auth + onboarding redirects). **State capture**: signup now collects `state_code` (→ default standards framework) with the shared `StateStandardsNote` message reused in onboarding; `/me` returns `state_code` + `onboarding_complete`. **Schema fixes surfaced by the fresh Azure DB** (all pre-existing, added to `init.sql` + idempotent migrations + applied to live Azure): `teacher_images` table was missing entirely; `teachers` was missing billing columns (`credit_balance`, `tier`, `stripe_*`, etc.), `onboarding_complete`, and `school_name`; `_PooledConnection` lacked `__setattr__` so `conn.autocommit=False` raised; `interactive_activities` was defined twice with conflicting schemas (merged into one superset so the assessment subsystem works); `migrate_reference_metadata.py` div-by-zero on empty DB. `init.sql` now runs clean under `psql ON_ERROR_STOP=1`. |
| 31 | **Chat-first Phase 0** (2026-11-07; plan in `docs/CHAT_FIRST_PLAN.md`). `assignments` now stores `content_json` (whole Content Agent output), `work_order`, `pack_id`, `renderer`, `version` (alembic `0009`), so a stored artifact can be re-rendered or refined without regenerating. `WorkOrder` gained `topic` / `original_prompt` (Print & Go's `topic_hint` had been silently dropped by Pydantic, so every generated sheet ignored the typed topic). `WORKSHEET_RENDERER` defaults to `python`; `retro_earth` is the default theme and the worksheet template carries the shelf's look. New `GET /assignments/{id}/pdf` (Playwright, cached per version, presigned URL via `storage.presigned_get`) and `GET /assignments/{id}/preview` (stored HTML). Detail page previews, prints and downloads. `llm_usage` rows per Claude call from the shared client (`tools/llm_usage.py`, `usage_context()`), list prices in `config/pricing.LLM_PRICES_PER_MTOK`; prompt caching on the Content Agent's static rules block and the Pedagogy Director's pack prompt. Chat: tenant-scoped `find_assignment`, ownership check in `get_class_analytics`, `chat_sessions` DDL. |
| 32 | **Chat-first Phase 1: refine by message** (2026-11-07). `POST /assignments/{id}/refine` patches the stored `content_json` instead of regenerating: `tools/assignment_refiner.py` parses the intent deterministically (named questions, count, template switch, accommodation profile, scope), picks Haiku or Sonnet, prompts with the cached Content Agent schema block plus the pack's banned terms / sentence ceiling / image rule, then runs deterministic post-checks (numbering, count, visual types, difficulty labels, bracketed image text, implied visuals on changed items, untouched questions copied through byte for byte), Haiku-checks only the changed answers, rebuilds the answer key, re-renders both views through `render_python_view` and stores a NEW row via `_store_assignment(version=n+1, source_assignment_id=...)`. One retry with the failed checks in the prompt, then `applied: false`. Template switch between worksheet / exit ticket (max 5) / quiz / task cards / homework packet (min 20) / study guide. `accommodation_engine.modification_instructions()` shared with the legacy `apply_modifications`. Detail page gets a Refine panel and a "Refined from" link. Tests: `tests/test_chat_first_phase1.py` (20). |
| 33 | **Chat-first Phase 2: the Create page** (2026-11-08). `/create` replaces Print & Go as the front door (`Sidebar.jsx` entry, dashboard Quick Action, `/print-go` redirects): thread left, artifact right, last-20-threads rail. `POST /api/v1/create/turns` (`routers/create.py`, logic in `tools/create_orchestrator.py`) decides find / make / refine / use_shelf / clarify / save_class from buttons, deterministic patterns, or one Haiku intent call; a topic turn returns up to 4 codes (`match_topic` with class grade/subject/state/teacher frameworks) and up to 3 Worksheet Library cards (best code first) plus "Make a fresh …" actions; make goes through `routers/assignments.enqueue_generation` (shared with `/assignments/generate`); edits go through the Phase 1 refine; "Use" copies a shelf sheet. Inngest steps write `assignments.stage` (`set_stage`: brief / writing / checking / rendering, NULL when done) and the page polls it every 2 s. `create_threads` (alembic 0010). `/create` is a class-optional route (`isClassOptionalRoute`: sidebar without a class, no bounce); the first reply asks grade and subject and offers to save them as a class. Fixed in passing: `standards_match.standards_subject()` maps "Mathematics" / "English Language Arts" to the table's Math / ELA, so classes with long subject names get codes again. Tests: `tests/test_chat_first_phase2.py` (20). |
| 34 | **Chat-first Phase 3a: packets and study guides from the same JSON** (2026-11-08). `homework_packet` renders a cover page (week at a glance, standards in plain words, parent note, word bank, scaffolds) then one page per night (`packet_day_plan`: 20 → 4 a night; Friday Review last; parent signature on the last night), the key grouped by night with totals; a 20-question packet is a 6-page PDF. `study_guide` renders one section per standard (glossary sentence, vocabulary, worked examples from `scaffolds.worked_examples`, "Try it" practice, self-check). `standards_glossary` on the content JSON (model → crew fill from matched standards → refine fill from the standards table via `lookup_standard_descriptions`). `shape_brief()` feeds both the Content Agent and the refine prompt; packet / study-guide switches run on Sonnet and a study guide without vocabulary or worked examples retries. Exit ticket (two per page only when `ticket_fits_twice`), quiz (score box, points agree with the key) and task cards (recording sheet) restyled to the Retro Earth sheet. Create chips hide the current format and add "Study guide version". Tests: `tests/test_chat_first_phase3a.py` (15). |

## Local Development

```bash
docker compose up -d                                    # Start all services
docker compose exec api python scripts/seed_demo_data.py  # Seed demo data
docker compose exec api python scripts/seed_prebuilt_activities.py --dry-run
docker compose exec api python scripts/seed_prebuilt_activities.py --status published
docker compose exec api pytest tests/ -v                  # Run tests (40/40 passing)
```

Dashboard: http://localhost:3001
API Docs: http://localhost:8000/docs
Admin: http://localhost:3001/admin (admin@lulia.com / admin)

## Code Conventions
- Python 3.12+, FastAPI for all API endpoints
- Pydantic v2 for request/response schemas
- Type hints everywhere
- Environment variables via python-dotenv, never hardcoded
- Retro Earth design system for all frontend (coral #D86C52 / sage #6BA08A / teal #4E8C96 / mustard #DAB04E palette, DM Serif Display headings, Nunito body, warm-bg #F5EDE0 background, 3D Pillow-generated nav icons)
- All generation pages use 3 creation modes: Prompt / Quick Form / From Existing
