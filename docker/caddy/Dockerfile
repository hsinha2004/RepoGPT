# Stage 1: Build Frontend SPA
# On the build machine's own processor: the result is the same files for every platform.
FROM --platform=$BUILDPLATFORM node:22-alpine AS frontend-builder
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Caddy Web Server
FROM caddy:2.11.9-alpine
COPY --from=frontend-builder /app/dist /usr/share/caddy
COPY docker/caddy/Caddyfile /etc/caddy/Caddyfile
EXPOSE 80 443
