#!/usr/bin/env bash
# RadiationAtlas — database backup with retention.
#
# Runs on the server as a cron job (default: daily at 03:00).
# Creates a gzip-compressed pg_dump of the PostGIS DB and cleans up according to
# the retention rule:
#   - 7 daily backups (the last 7 days)
#   - 4 weekly backups (every Sunday, the last 4 weeks)
#
# Usage:
#   scripts/backup-db.sh                 # reads .env in the repo root
#   scripts/backup-db.sh /pfad/zum/repo  # repo root as argument
#
# Requirement: the directory is in a running docker-compose stack
# (db service reachable). No sudo needed; runs as the user who owns the stack
# (e.g. root).
#
# The raw data archive (./raw-archive) must be backed up SEPARATELY — it is
# append-only and contains the original source responses. This script only backs up
# the DB. For a full backup, additionally: tar czf raw-archive_$(date +%F).tgz raw-archive/

set -euo pipefail

REPO_DIR="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$REPO_DIR"

# Read only the required values. Do not execute .env as shell code: other
# values in it may contain spaces and |.
env_wert() {
  [ -f .env ] || return 0
  sed -n "s/^$1=//p" .env | tail -n 1 | sed -e 's/[[:space:]]*$//' -e "s/^[\"']//" -e "s/[\"']$//"
}

PGUSER="${POSTGRES_USER:-$(env_wert POSTGRES_USER)}"
PGUSER="${PGUSER:-ra}"
PGDB="${POSTGRES_DB:-$(env_wert POSTGRES_DB)}"
PGDB="${PGDB:-radiationatlas}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
mkdir -p "$BACKUP_DIR"

STAMP="$(date +%Y%m%d_%H%M%S)"
DOW="$(date +%u)"   # 1=Mon … 7=Sun
DAILY_FILE="$BACKUP_DIR/radiationatlas_${STAMP}.sql.gz"

echo "[$(date -Iseconds)] Backup: $PGDB → $DAILY_FILE"

# pg_dump in the db container (output via stdout → gzip on the host).
docker compose exec -T db pg_dump -U "$PGUSER" -d "$PGDB" \
  | gzip -c > "$DAILY_FILE"

if [ ! -s "$DAILY_FILE" ]; then
  echo "FEHLER: Backup-Datei ist leer — Abbruch." >&2
  exit 1
fi

SIZE="$(du -h "$DAILY_FILE" | cut -f1)"
echo "  ok ($SIZE)"

# ── Retention ──────────────────────────────────────────────────────────────

# Daily backups: keep the last 7 (by date in the file name).
echo "  Aufbewahrung: 7 tägliche + 4 wöchentliche (Sonntage)."
find "$BACKUP_DIR" -maxdepth 1 -name "radiationatlas_*.sql.gz" \
  -not -name "*weekly*" \
  | sort -r | tail -n +8 \
  | while read -r old; do
      echo "    entferne alt (daily): $(basename "$old")"
      rm -f "$old"
    done

# Weekly backup: on Sundays, mark the daily file as weekly
# (copy with suffix), keep 4 of them.
if [ "$DOW" = "7" ]; then
  WEEKLY_FILE="$BACKUP_DIR/radiationatlas_${STAMP}_weekly.sql.gz"
  cp "$DAILY_FILE" "$WEEKLY_FILE"
  echo "  weekly-Snapshot: $(basename "$WEEKLY_FILE")"
  # Keep the last 4 weekly files.
  find "$BACKUP_DIR" -maxdepth 1 -name "radiationatlas_*_weekly.sql.gz" \
    | sort -r | tail -n +5 \
    | while read -r old; do
        echo "    entferne alt (weekly): $(basename "$old")"
        rm -f "$old"
      done
fi

echo "[$(date -Iseconds)] Backup fertig."
