# Development Guide

## Test teacher isolation

Use a dedicated, disposable Compose project. The commands below create an empty database, run both positive and negative checks, and leave developer data alone. The ordinary CI project still contains the local fallback needed by older tests.

```sh
docker compose -p lulia-strict -f docker-compose.ci.yml -f docker-compose.security.yml up -d --build --wait
docker compose -p lulia-strict -f docker-compose.ci.yml -f docker-compose.security.yml exec -T api python -m scripts.check_security_coverage
docker compose -p lulia-strict -f docker-compose.ci.yml -f docker-compose.security.yml exec -T api python -m scripts.verify_security_suite
docker compose -p lulia-strict -f docker-compose.ci.yml -f docker-compose.security.yml down -v
```

The required suite fails on skipped cases. It includes browser cookies and Redis, independent teacher fixtures, billing, gradebook, paired devices, hosted activities, private file delivery, knowledge search, Google consent and background jobs. Selected cases replace the test application's pool with the restricted database role. Test fixture preparation uses the schema owner. New tables require an explicit access policy and a review of the runtime grants. Add a regression for each new trust boundary in the route inventory.

Run the role rehearsal in its own empty CI project as shown in the isolation job of [CI](../.github/workflows/ci.yml). It changes database roles and must never point at a developer or production database.

## Quick Start

```bash
cd /path/to/lulia
docker compose up -d
```

Services will be available at:
- **Dashboard**: http://localhost:3001
- **API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001 (minioadmin/minioadmin)

## Default Test Account

- Email: demo@lulia.com / test@lulia.com
- Teacher ID: 00000000-0000-0000-0000-000000000001
- Admin: admin@lulia.com / admin

## Auth in Local Dev

- The dashboard signs in through `POST /api/v1/auth/login` and sends `Authorization: Bearer <jwt>` on every request (`dashboard/src/lib/api.js`).
- The legacy `?teacher_id=<uuid>` fallback (query/form/json, then the seed teacher) only works when `DEV_AUTH_BYPASS=1`. Since 2026-11 the code treats an **unset** variable as OFF, so a cloud deploy that forgets it fails closed. `docker-compose.yml` sets `DEV_AUTH_BYPASS=${DEV_AUTH_BYPASS:-1}` on the `api` service so local scripts keep working; set `DEV_AUTH_BYPASS=0` in your shell to exercise the strict path.
- `JWT_SECRET` unset: tokens are signed with a key derived from `DB_PASSWORD` and the API logs `auth_config_warning` at boot. With `ENVIRONMENT=production` or `staging` the API refuses to start without it, or with the bypass on (`validate_auth_config()` in `tools/auth.py`).
- 500 responses include the exception message only when `ENVIRONMENT` (or `ENV`) is `dev`, `development`, `local`, or `test`. Unset means production: no detail.
- Routes that call Claude Haiku require a signed-in teacher: `POST /upload/validate` (also rate-limited 30/min), `GET /standards/match` (120/min), `POST /standards/suggest` (30/min).
- `/api/v1/student/*` answers 501: the student sign-in flow is planned, not built.

## Seed Demo Data

```bash
docker compose exec api python scripts/seed_demo_data.py
```

## Run Tests

```bash
docker compose exec api pytest tests/ -v
```

## Import Standards

```bash
docker compose exec api python scripts/import_standards.py --national
docker compose exec api python scripts/import_standards.py --state OH
```

## Generate Lulings

```bash
# Requires REPLICATE_API_TOKEN in .env.development
docker compose exec api python scripts/generate_lulings.py
```

## Start Stripe Webhook Listener

```bash
./scripts/start_stripe_listener.sh
```

## Project Structure

```
src/lms_agents/
├── config/          # Agent YAML, tasks YAML, pricing
├── crews/           # Agent crews (assignment, planning, grading, analytics, video)
├── models/          # SQLAlchemy models (future)
├── routers/         # FastAPI route handlers (25+ routers)
├── templates/       # 22+ output templates with CSS themes
├── tools/           # Shared tools (RAG, embedding, TTS, Stripe, etc.)
├── websocket/       # WebSocket game server
├── worker/          # Background worker
└── main.py          # FastAPI app entry point

dashboard/
├── src/app/         # Next.js App Router pages
├── src/components/  # Shared React components
├── src/lib/         # API client, admin client
└── package.json

scripts/             # Database init, standards import, seed data, Lulings generation
docs/                # Project documentation
tests/               # Test suite
```

## Adding a New Template

1. Create `src/lms_agents/templates/{template_id}/config.json`
2. Add a render function in `src/lms_agents/tools/template_renderer.py`
3. Register in the `RENDERERS` dict
4. Add credit cost in `src/lms_agents/config/pricing.py`

## Adding a New Dashboard Page

1. Create `dashboard/src/app/{path}/page.jsx`
2. Add to sidebar in `dashboard/src/components/Sidebar.jsx`
3. Rebuild: `docker compose build dashboard`
