# syntax=docker/dockerfile:1
#
# Multi-stage build.
#
# Stage 1 needs Node and the full dependency tree to run the Vite build.
# Stage 2 needs neither: a built SPA is static files. Shipping only the
# dist directory to nginx keeps node_modules -- a few hundred megabytes --
# out of the published image entirely.

# ---------------------------------------------------------------------------
# Stage 1 — build the bundle
# ---------------------------------------------------------------------------
FROM node:22-alpine AS builder

WORKDIR /app

# Copied separately so a source-only change does not invalidate the
# dependency layer.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# ---------------------------------------------------------------------------
# Stage 2 — serve it
# ---------------------------------------------------------------------------
FROM nginx:alpine AS runtime

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=4s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1/ >/dev/null 2>&1 || exit 1

CMD ["nginx", "-g", "daemon off;"]
