# Browser assets are architecture-independent; build once on the native host
# and copy the same output into both Caddy runtime architectures.
FROM --platform=$BUILDPLATFORM node:22-bookworm-slim AS builder

ENV PNPM_HOME=/pnpm
ENV PATH=$PNPM_HOME:$PATH
ENV CI=true
ENV HUSKY=0

WORKDIR /workspace
RUN corepack enable

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY patches ./patches
COPY apps/web/package.json ./apps/web/package.json
COPY packages/components/package.json ./packages/components/package.json
COPY packages/composables/package.json ./packages/composables/package.json
COPY packages/shared/package.json ./packages/shared/package.json
COPY packages/masterbrain-client/package.json ./packages/masterbrain-client/package.json
COPY packages/masterbrain-vue/package.json ./packages/masterbrain-vue/package.json
RUN --mount=type=cache,id=airalogy-pnpm-store,target=/pnpm/store \
    corepack pnpm install --frozen-lockfile --store-dir=/pnpm/store

COPY tsconfig.base.json uno.config.ts ./
COPY apps/api/app/aira_skills.json ./apps/api/app/aira_skills.json
COPY packages/shared ./packages/shared
COPY packages/composables ./packages/composables
COPY packages/components ./packages/components
COPY packages/masterbrain-client ./packages/masterbrain-client
COPY packages/masterbrain-vue ./packages/masterbrain-vue

ARG VITE_APP_TITLE="Airalogy Lab"
ARG VITE_APP_DESC="Private laboratory protocols, records, and research workflows."
ARG VITE_SITE_ORIGIN="http://localhost:8080"
ARG VITE_DOCS_URL="/docs/"
ARG NODE_COMPONENT_BUILD_MEMORY_MB=3072
ARG NODE_BUILD_MEMORY_MB=6144
ARG PLATFORM_VERSION=development
ARG GIT_COMMIT=unknown
ARG GIT_TAG=
ARG BUILD_TIME=
ARG BUILD_DIRTY=false

ENV VITE_APP_TITLE=$VITE_APP_TITLE
ENV VITE_APP_DESC=$VITE_APP_DESC
ENV VITE_SITE_ORIGIN=$VITE_SITE_ORIGIN
ENV VITE_DOCS_URL=$VITE_DOCS_URL
ARG VITE_DEPLOYMENT_MODE=single_lab
ENV VITE_DEPLOYMENT_MODE=$VITE_DEPLOYMENT_MODE
ENV VITE_SERVICE_ENV=prod
ENV VITE_HTTP_PROXY=N
ENV VITE_API_BASE_URL=/api
ENV VITE_MINIO_BASE_URL=/minio
ENV VITE_BASE_URL=/
ENV VITE_ROUTER_HISTORY_MODE=history
ENV VITE_ROUTE_HOME=home
ENV VITE_ICON_PREFIX=icon
ENV VITE_ICON_LOCAL_PREFIX=icon-local
ENV VITE_ICON_SHARED_PREFIX=icon-shared
ENV VITE_MENU_ICON=mdi:menu
ENV VITE_OSS_BASE=/minio
ENV VITE_SOURCE_MAP=N
ENV VITE_APP_ARMS_ENABLE=N
ENV VITE_CHINA_COMPLIANCE_FOOTER=N
ENV VITE_RECORD_DELETE_GRACE_DAYS=7
ENV VITE_MKCERT=N
ENV VITE_WATCH_WORKSPACE=N
ENV VITE_DEVTOOLS=N
ENV VITE_GA_ID=
RUN NODE_OPTIONS="--max-old-space-size=${NODE_COMPONENT_BUILD_MEMORY_MB}" \
    corepack pnpm run build:prepare
COPY apps/web ./apps/web
RUN VITE_AUTH_ROUTE_MODE=static \
    NODE_OPTIONS="--max-old-space-size=${NODE_BUILD_MEMORY_MB}" \
    corepack pnpm --filter @airalogy/web build:no-check
COPY docs ./docs
RUN DOCS_BASE=/docs/ corepack pnpm docs:build

FROM caddy:2.10.2-alpine

ARG PLATFORM_VERSION=development
ARG GIT_COMMIT=unknown
ARG GIT_TAG=
ARG BUILD_TIME=
ARG BUILD_DIRTY=false

LABEL org.opencontainers.image.title="Airalogy Platform Web" \
      org.opencontainers.image.source="https://github.com/airalogy/platform" \
      org.opencontainers.image.version="$PLATFORM_VERSION" \
      org.opencontainers.image.revision="$GIT_COMMIT"

COPY deploy/single-lab/Caddyfile /etc/caddy/Caddyfile
COPY --from=builder /workspace/apps/web/dist /srv
COPY --from=builder /workspace/docs/.vitepress/dist /srv/docs

EXPOSE 80 443 443/udp
