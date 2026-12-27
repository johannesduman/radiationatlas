# Root-Image für RadiationAtlas: baut das Frontend und packt es in Caddy.
# Multi-Stage, damit im End-Image kein Node enthalten ist.

# --- Stage 1: Frontend bauen (Vite + React + TypeScript) ---
FROM node:22-alpine AS frontend-build

WORKDIR /fe

# package*.json zuerst → npm ci läuft nur bei Abhängigkeitsänderung neu.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# Angaben zum Betreiber (Impressum, Datenschutz), siehe .env.example.
ARG VITE_OPERATOR_NAME VITE_OPERATOR_ADDRESS VITE_OPERATOR_EMAIL VITE_OPERATOR_CONTACT_FORM_URL VITE_HOSTING_PROVIDER VITE_SUPERVISORY_AUTHORITY VITE_GITHUB_URL
# build = tsc --noEmit && vite build  (siehe frontend/package.json)
RUN npm run build

# --- Stage 2: Caddy mit statischem Frontend ---
FROM caddy:2-alpine

# Gebauten Frontend-dist übernehmen. Caddyfile wird als Volume gemountet
# (siehe docker-compose.yml), damit Config-Änderungen ohne Rebuild möglich sind.
COPY --from=frontend-build /fe/dist /srv/frontend
