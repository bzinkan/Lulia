# Lulia Lesson Lab

Lulia serves individual teachers. Read the relevant [architectural decisions in CLAUDE.md](CLAUDE.md#key-architectural-decisions-do-not-change) before changing a feature. That file is the maintained project guide. Use the [changelog](CHANGELOG.md) for delivered work and the [roadmap](docs/NEXT_STEPS_PLAN.md) for planned work. For the dashboard’s Classroom objects artwork, buttons and Create workspace, see the [approved adjustments](docs/DASHBOARD_ADJUSTMENTS_PLAN.md).

## Working in this repository

- Read the relevant project skill before coding. The [repository skills](.claude/skills/) are tracked and available in a fresh checkout. Codex on this workstation also discovers copies under `.agents/skills/`. Use the tracked version if the copies differ. Start with the [architecture hub](.claude/skills/lms-master/SKILL.md), [dashboard skill](.claude/skills/dashboard-frontend/SKILL.md) or [FastAPI skill](.claude/skills/fastapi-lms/SKILL.md) as appropriate.
- Take teacher identity from the authenticated session. Scope data access by teacher and, where applicable, class. Keep student identifying information out of model calls and use the shared model clients.
- Keep the same student-facing template across accommodation versions. Keep teacher review before grades are finalized. Preserve the launch-mode feature gates, including the shelved Arcade UI and retained video paths.
- Develop locally with Docker Compose. The dashboard uses Next.js App Router and the Retro Earth design system. The backend uses FastAPI, PostgreSQL with pgvector, and Alembic migrations. Run the relevant tests and verify changes through the affected entry point. See the [development guide](docs/DEVELOPMENT.md).

## CI and production releases

Production runs on AWS in `us-east-1`, on ECS Fargate in `lulia-prod`. The former Azure development environment was retired. For local AWS CLI commands, explicitly pass `--profile lulia`. Verify the IAM identity with `aws sts get-caller-identity --profile lulia`. Use the [Terraform wrapper](infra/scripts/tf.ps1) for infrastructure work. See the [AWS runbook](docs/AWS_DEPLOYMENT_PLAN.md).

1. Run [CI](.github/workflows/ci.yml) on the pull request. It checks the API against a clean database, builds the dashboard, validates Terraform and the public-file access rules, and scans for secrets.
2. After merging, wait for the **push CI on the exact main commit** to pass. When a production release is authorized, dispatch [Deploy](.github/workflows/deploy.yml) from `main`. A merge alone does not deploy.
3. Follow the production workflow through its database snapshot, migration, service rollout and smoke tests. Verify the result and released commit before reporting completion. Keep credentials in their configured stores and out of source, logs and review comments.

## Workstation storage

For separate game or engine work, consult the user-level Codex `AGENTS.md` for the workstation’s designated development drive, health checks, guarded launchers and storage limits. Those settings are managed outside this web application.
