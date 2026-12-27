# Root image for RadiationAtlas: builds the frontend and packs it into Caddy.
# Multi-stage, so that the final image contains no Node.

# --- Stage 1: build the frontend (Vite + React + TypeScript) ---
FROM node:26-alpine AS frontend-build

WORKDIR /fe

# package*.json first → npm ci only runs again when dependencies change.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# Operator details (legal notice, privacy), see .env.example.
ARG VITE_OPERATOR_NAME VITE_OPERATOR_ADDRESS VITE_OPERATOR_EMAIL VITE_OPERATOR_CONTACT_FORM_URL VITE_HOSTING_PROVIDER VITE_SUPERVISORY_AUTHORITY VITE_GITHUB_URL
# build = tsc --noEmit && vite build  (see frontend/package.json)
RUN npm run build

# --- Stage 2: Caddy with static frontend ---
FROM caddy:2-alpine

# Copy the built frontend dist. The Caddyfile is mounted as a volume
# (see docker-compose.yml) so that config changes are possible without a rebuild.
COPY --from=frontend-build /fe/dist /srv/frontend
