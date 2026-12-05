# Lulia Lesson Lab

**Personal curriculum engine for individual K-12 teachers.** Upload your curriculum, standards, and past materials; Lulia learns your classroom and builds next week's ready-to-teach lesson pack.

> Lulia runs on AWS at [lulialessonlab.com](https://lulialessonlab.com). Docker Compose runs the local development stack.

---

## What it does

| Launch page | What it does |
|---|---|
| **Dashboard** | See the current class and jump to common tasks. |
| **Classes** | Open a class to see its students, materials, and grades. |
| **Curriculum** | Set up pacing, standards, and teaching materials by class. |
| **Next Week** | Build lesson plans and materials from the class's curriculum and calendar. |
| **Calendar** | See lessons, materials, and days off in the class schedule. |
| **Create** | Make and revise worksheets, lesson plans, slides, and other teaching materials. |
| **Games** | Run a class quiz board or print games from the class's questions. |
| **Grades** | Scan worksheets, review marks, and manage the class gradebook. |
| **Library** | Find work created in Lulia and upload reference materials. |

Teachers can install the Lulia bookmark from Settings for supported school sites. The separate Chrome extension pilot is paused. Accommodated versions keep the same student-facing template.

## Tech stack

| Component | Technology |
|---|---|
| AI providers | Anthropic Claude or OpenAI for supported text calls, Gemini for Google formats, AWS Bedrock for embeddings |
| Backend | FastAPI with Python 3.12 and a shared psycopg2 connection pool |
| Auth | Google and email/password sign-in, with JWT-authenticated API requests |
| Database | PostgreSQL 16 with pgvector and Alembic migrations |
| Dashboard | Next.js App Router with the Retro Earth design system |
| Storage | MinIO for local development and Amazon S3 in production |
| Jobs | Inngest in local development and the production ECS job runner |
| Production | AWS ECS Fargate, RDS PostgreSQL, ElastiCache Redis, S3, CloudFront, and SSM Parameter Store |

See the [AWS deployment runbook](docs/AWS_DEPLOYMENT_PLAN.md) for production setup and releases.

## Quick start (development)

```bash
# 1. Clone + env
git clone https://github.com/bzinkan/Lulia.git
cd Lulia
cp .env.example .env.development           # then edit with your API keys

# 2. Required env vars to fill in:
#    ANTHROPIC_API_KEY      — Claude (content + grading + vision)
#    GOOGLE_GEMINI_API_KEY  — Gemini (interactive + image captioning)
#    JWT_SECRET             — 48+ char random string for auth tokens
#    AWS_*                  — only if you want Bedrock embedding / Polly / Transcribe locally
#    STRIPE_*               — only if testing billing
# Everything else has a sensible local default.

# 3. Start the stack
docker compose up -d

# 4. Seed demo data + run the test suite
docker compose exec api python scripts/seed_demo_data.py
docker compose exec api pytest tests/ -v
```

URLs after `docker compose up`:

| Service | URL |
|---|---|
| Dashboard | http://localhost:3001 |
| API | http://localhost:8000 |
| API docs (OpenAPI) | http://localhost:8000/docs |
| MinIO console | http://localhost:9001 (`minioadmin` / `minioadmin`) |
| Inngest dev | http://localhost:8288 |
| Postgres | localhost:5433 (lulia/lulia/devpassword) |

## Product mode

The default product mode is the focused launch workflow:

```bash
LULIA_PRODUCT_MODE=launch
LULIA_MATERIAL_SOURCE=library
LULIA_BILLING_ENABLED=0
```

The Worksheets page also depends on the worksheet library flag. The account menu has Accommodations, Billing, and Settings. Set `LULIA_PRODUCT_MODE=full` to reveal additional pages such as Interactive, Prebuilt, Community, and Video Library. The live Arcade remains shelved.

## Project structure

```
src/lms_agents/
├── config/             Agent YAML, pricing, course components, 20 pedagogy packs
├── crews/              5 agent crews (assignment, planning, grading, analytics, video)
├── inngest/            Durable workflow definitions
├── routers/            30+ FastAPI route handlers
├── tools/              25+ shared tools — RAG, embedding, TTS, Stripe, auth, image library, structured templates
├── templates/          22 worksheet templates + 5 puzzle generators + shared themes
├── websocket/          Game server (kept; UI shelved)
└── main.py             FastAPI app entry point

dashboard/
├── src/app/            20+ Next.js App Router pages (login, dashboard home, planner, calendar, interactive, videos, grades, …)
├── src/components/     Shared React components (StandardsPickerModal, EditActivityModal, …)
└── src/lib/            API client (Bearer auth attached automatically), domain helpers

scripts/                 DB init, standards import, seed data, alembic baseline, content ingestion CLIs
tests/                   pytest critical-path + tenant-isolation + html-security tests
extension/               Retained Chrome extension code
infra/                   AWS Terraform and release tooling
docs/                    Development and AWS deployment guides
CHANGELOG.md             Release history
data/content/            Local OER content (gitignored; object storage in cloud)
```

## Auth model

- **Registration** → `POST /api/v1/auth/register {email, password, name}` → returns JWT.
- **Login** → `POST /api/v1/auth/login {email, password}` → returns JWT.
- **Current user** → `GET /api/v1/auth/me` with `Authorization: Bearer <token>`.
- **Dashboard** stores the token in `localStorage` (`lulia.auth.token`) and `apiFetch` attaches it on every request. A 401 from any protected route auto-clears the token and routes to `/login`.
- **Tenant isolation** — every CRUD endpoint that returns or mutates a tenant resource uses `Depends(require_teacher)` plus `assert_owner_or_403` on the row's `teacher_id`. Tested in `tests/test_tenant_isolation.py`.
- **Dev bypass** — set `DEV_AUTH_BYPASS=1` (default in `.env.example`) to allow legacy `?teacher_id=<uuid>` queries when no Authorization header is present. **Set `DEV_AUTH_BYPASS=0` in staging/prod.**

## Three-tier standards

1. **Custom** (teacher-specific) — uploaded pacing guides parsed by Haiku
2. **State** — all 50 states + DC, ~1.21M standards loaded from Common Standards Project, embedded via Bedrock Titan v2 in pgvector with HNSW index
3. **National** — Common Core loaded; NGSS + C3 pending

Active framework joins use `is_active=true` so a single chunk gets codes from every state simultaneously. Retrieve by code + grade band via `tools/standards_retrieval`.

## Generation pipelines

- **Worksheet / lesson plan / quiz / video** — full Sonnet crew (Curriculum → Pedagogy Director → Content → Rubric → QA → Format).
- **Interactive activities** — Gemini-only fast path:
  - **Structured templates** (crossword, word_search, flashcards, timeline, number_line, fill_in_blank) — Gemini emits a small JSON of words/cards/events/sentences; the React engine is in `src/lms_agents/tools/structured_*.py`. Word-bank toggle on crossword + fill-in-blank for younger / scaffolded use.
  - **Artifact mode** — Gemini emits a complete self-contained HTML file when no structured template fits. Validated for balanced JSX braces + suspicious patterns (external scripts, document.cookie, eval) + 1-shot retry on failure.
- **Hotspot diagrams** — Gemini generates the diagram and annotates click regions; a curated SVG path is preferred for canonical anatomy where the model knows the structure cold.

## Common operations

```bash
# Run a specific test file
docker compose exec api pytest tests/test_tenant_isolation.py -v

# Apply a migration manually
docker compose exec api python scripts/migrate_teacher_password_hash.py

# Generate a structured crossword end-to-end
docker compose exec api python -c "
from src.lms_agents.tools.structured_crossword import generate_crossword_activity
print(generate_crossword_activity(
    topic='Plant cell organelles', grade='5', subject='Science',
    teacher_id='00000000-0000-0000-0000-000000000001',
    class_id='00000000-0000-0000-0000-000000000010',
    standards=[], question_count=8))"

# Check what's in the knowledge base
docker compose exec api python scripts/ingest.py status
```

## Documentation

- [`CLAUDE.md`](CLAUDE.md) — Project guide and architectural decisions
- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) — local setup, project structure, adding templates/pages
- [`docs/STRIPE_SETUP.md`](docs/STRIPE_SETUP.md) — Stripe products, webhook setup, test cards
- [`docs/AWS_DEPLOYMENT_PLAN.md`](docs/AWS_DEPLOYMENT_PLAN.md) — infrastructure and production releases
- [`CHANGELOG.md`](CHANGELOG.md) — release and phase history

## License

All rights reserved.
