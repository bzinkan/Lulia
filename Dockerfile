# syntax=docker/dockerfile:1.7
#
# Lulia API Dockerfile — multi-stage, non-root, pinned base.
#
# Why multi-stage:
#   The runtime image doesn't need pip, build toolchains, or header files
#   (libpq-dev, gcc, etc.). We install Python deps into a virtualenv inside
#   a builder stage, then COPY just that venv into a slim runtime stage.
#   Net effect: smaller image (~250 MB → ~180 MB) and a smaller attack
#   surface.
#
# Why non-root:
#   If a process compromise ever happens inside the container, running as
#   `appuser` instead of root is one more barrier before a malicious actor
#   can chmod or chroot their way out. ECS/Fargate also prefer non-root
#   containers (IAM task-role policies assume least-privilege).
#
# Pull current patch releases on each release build. The Playwright driver
# uses the maintained Node 24 binary from the same Debian release.
FROM node:24-bookworm-slim AS driver

# ---------------------------------------------------------------------------
# Stage 1: builder — install Python deps into an isolated virtualenv
# ---------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS builder

# Headers needed for building any pure-Python-fallback wheels. Most of our
# deps ship wheels, but cryptography / psycopg2-binary still benefit from
# having libpq-dev + build-essential available so pip doesn't have to pick
# a sub-optimal install path.
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade \
    && apt-get install -y --no-install-recommends \
      build-essential \
      libpq-dev \
      && rm -rf /var/lib/apt/lists/*

# Dedicated venv at /opt/venv so the runtime stage can copy one directory
# and be confident it has everything.
ENV VIRTUAL_ENV=/opt/venv
RUN python -m venv "$VIRTUAL_ENV"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

# Install deps first, then source — the usual trick to keep the layer
# cache honest: editing a router file shouldn't re-run pip.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /tmp/requirements.txt
COPY --from=driver /usr/local/bin/node /opt/venv/lib/python3.12/site-packages/playwright/driver/node


# ---------------------------------------------------------------------------
# Stage 2: runtime — slim image, non-root user, copy the venv in
# ---------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS runtime

# Runtime apt deps only:
#   - libpq5    : the psycopg2 shared lib at runtime
#   - ffmpeg    : video pipeline (slide+TTS composition)
#   - fonts-*   : worksheet/slide rendering; fonts-texgyre-math is an
#                 OpenType MATH font, so typeset equations and chemical
#                 formulas are spaced by the font (math_notation.MATH_FONTS)
#   - curl      : used by HEALTHCHECK below. Tiny, worth the 1 MB.
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade \
    && apt-get install -y --no-install-recommends \
      libatomic1 \
      libpq5 \
      ffmpeg \
      fonts-liberation \
      fonts-texgyre-math \
      curl \
      && rm -rf /var/lib/apt/lists/*

# Non-root user. System-account range, no login shell.
ARG APP_UID=10001
ARG APP_GID=10001
RUN groupadd --system --gid "$APP_GID" appuser \
    && useradd --system --uid "$APP_UID" --gid "$APP_GID" \
       --home-dir /app --shell /usr/sbin/nologin appuser

# Pull the venv from the builder. It's self-contained, so no pip needed
# in the runtime image.
ENV VIRTUAL_ENV=/opt/venv
COPY --from=builder /opt/venv /opt/venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
# Help Python play nicely with Docker: unbuffered stdout for CloudWatch,
# no .pyc files in the image.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Playwright Chromium for the catalog slide-deck pipeline (HTML+SVG -> PNG).
# Install the browser + its OS libs into a shared path readable by appuser
# (the default per-user cache wouldn't be reachable by the non-root user).
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
RUN playwright install-deps chromium \
    && playwright install --only-shell chromium \
    && chmod -R a+rX /opt/ms-playwright \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy source. Chown at copy-time so we don't need a separate RUN chown
# layer (that would double the image size of the app code).
#
# Note: most of `data/` is deliberately NOT copied in. Locally it's
# bind-mounted via compose (state_standards is empty, content is 17 GB of
# OER data), and in prod the content lives in S3. The small Git-backed
# prebuilt activity source is copied because the seed script needs it.
COPY --chown=appuser:appuser src/ ./src/
COPY --chown=appuser:appuser scripts/ ./scripts/
COPY --chown=appuser:appuser infra/terraform/report_share.json ./infra/terraform/report_share.json
COPY --chown=appuser:appuser data/prebuilt_activities/ ./data/prebuilt_activities/
COPY --chown=appuser:appuser data/prebuilt_worksheets/ ./data/prebuilt_worksheets/
COPY --chown=appuser:appuser alembic.ini ./alembic.ini
COPY --chown=appuser:appuser alembic/ ./alembic/

# Mermaid (MIT) draws the cycle / flow chart / timeline / concept map visuals
# (tools/mermaid_renderer.py). The 5.5 MB browser build is not committed: it is
# fetched from the npm registry here and checked against the pinned sha512 and
# sha256 before it lands in /opt/mermaid.
RUN python -m src.lms_agents.tools.mermaid_renderer fetch --dest /opt/mermaid \
    && chmod -R a+rX /opt/mermaid

USER appuser

EXPOSE 8000

# ECS/Fargate uses its own target-group probes, but HEALTHCHECK also helps
# `docker ps` and any developer-facing tools (e.g. Portainer) show the
# right state during local runs. Hits the liveness probe; `/ready` is a
# deeper check we keep for the ALB.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl --fail --silent --show-error http://localhost:8000/health || exit 1

CMD ["uvicorn", "src.lms_agents.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
