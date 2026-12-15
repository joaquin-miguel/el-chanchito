# syntax=docker/dockerfile:1

# --- Stage 1: build production Vite + PWA bundle ---
FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# --- Stage 2: non-root Nginx serving static SPA/PWA + reverse proxy to FastAPI ---
FROM nginx/nginx-unprivileged:1.30-alpine AS runtime

ENV PORT="8080" \
    API_UPSTREAM="http://api:8000" \
    NGINX_ENVSUBST_FILTER="^(PORT|API_UPSTREAM|API_UPSTREAM_HOST|API_UPSTREAM_SNI|NGINX_DNS_RESOLVER)$"

USER root

RUN rm -rf /usr/share/nginx/html/* /etc/nginx/conf.d/default.conf

COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx-security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY nginx-resolver.envsh /docker-entrypoint.d/15-set-dns-resolver.envsh

RUN chmod 0755 /docker-entrypoint.d/15-set-dns-resolver.envsh

USER 101

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD sh -c "wget -q --spider \"http://127.0.0.1:${PORT:-8080}/index.html\" || exit 1"
