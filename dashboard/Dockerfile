# Lulia dashboard (Next.js 16, App Router, output: 'standalone').
#
# NEXT_PUBLIC_API_URL is a build-time variable — Next.js inlines NEXT_PUBLIC_*
# vars into the client bundle during `next build`. It therefore MUST be passed
# as a build arg, not a runtime env var. Defaults to localhost for local builds.
#
# Multi-stage: build with full deps, then run only the standalone server output
# (much smaller runtime image).

# ---------------------------------------------------------------------------
# Stage 1: builder
# ---------------------------------------------------------------------------
FROM node:24-bookworm-slim AS builder
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade \
    && rm -rf /var/lib/apt/lists/*

ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app

# Install deps first for layer caching
COPY package.json package-lock.json ./
RUN npm ci

# Bake the API URL into the client bundle at build time
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

# Optional public S3/Blob base for media URLs
ARG NEXT_PUBLIC_S3_PUBLIC_URL=""
ENV NEXT_PUBLIC_S3_PUBLIC_URL=$NEXT_PUBLIC_S3_PUBLIC_URL

# The contact address on the privacy and terms pages
ARG NEXT_PUBLIC_SUPPORT_EMAIL=""
ENV NEXT_PUBLIC_SUPPORT_EMAIL=$NEXT_PUBLIC_SUPPORT_EMAIL

# Set to off and rebuild to hide the menu while keeping the guide reachable by URL.
ARG NEXT_PUBLIC_READER_MENU=on
ENV NEXT_PUBLIC_READER_MENU=$NEXT_PUBLIC_READER_MENU

COPY . .
RUN npm run build

# ---------------------------------------------------------------------------
# Stage 2: runtime — standalone server only
# ---------------------------------------------------------------------------
FROM debian:bookworm-slim AS runtime

# The standalone server only needs node and its runtime libraries.
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade \
    && apt-get install -y --no-install-recommends ca-certificates libatomic1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /usr/local/bin/node /usr/local/bin/node

WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000

# Non-root user
RUN groupadd --system --gid 1001 nodejs \
    && useradd --system --uid 1001 --gid nodejs nextjs

# standalone output: server.js + minimal node_modules, plus static assets
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public ./public

USER nextjs
EXPOSE 3000

CMD ["node", "server.js"]
