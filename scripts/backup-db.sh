#!/usr/bin/env bash
# RadiationAtlas — Datenbank-Backup mit Aufbewahrung.
#
# Läuft auf dem Server als Cron (Default: täglich 03:00 Uhr).
# Erzeugt einen gzip-komprimierten pg_dump der PostGIS-DB und räumt nach
# Aufbewahrungsregel auf:
#   - 7 tägliche Backups (die letzten 7 Tage)
#   - 4 wöchentliche Backups (jeder Sonntag, die letzten 4 Wochen)
#
# Aufruf:
#   scripts/backup-db.sh                 # liest .env im Repo-Root
#   scripts/backup-db.sh /pfad/zum/repo  # Repo-Root als Argument
#
# Voraussetzung: das Verzeichnis liegt in einem laufenden docker-compose-Stack
# (db-Service erreichbar). Kein sudo nötig; läuft als der User, der den Stack
# besitzt (z. B. root).
#
# Rohdaten-Archiv (./raw-archive) ist SEPARAT zu sichern — es ist append-only
# und enthält die Original-Quellantworten. Dieses Skript sichert nur die DB.
# Für eine Voll-Sicherung zusätzlich: tar czf raw-archive_$(date +%F).tgz raw-archive/

set -euo pipefail

REPO_DIR="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$REPO_DIR"

# Nur die benötigten Werte lesen. .env nicht als Shell-Code ausführen: Andere
# Werte darin dürfen Leerzeichen und | enthalten.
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
DOW="$(date +%u)"   # 1=Mo … 7=So
DAILY_FILE="$BACKUP_DIR/radiationatlas_${STAMP}.sql.gz"

echo "[$(date -Iseconds)] Backup: $PGDB → $DAILY_FILE"

# pg_dump im db-Container (Ausgabe über stdout → gzip auf dem Host).
docker compose exec -T db pg_dump -U "$PGUSER" -d "$PGDB" \
  | gzip -c > "$DAILY_FILE"

if [ ! -s "$DAILY_FILE" ]; then
  echo "FEHLER: Backup-Datei ist leer — Abbruch." >&2
  exit 1
fi

SIZE="$(du -h "$DAILY_FILE" | cut -f1)"
echo "  ok ($SIZE)"

# ── Aufbewahrung ───────────────────────────────────────────────────────────

# Tägliche Backups: behalte die letzten 7 (nach Datum im Dateinamen).
echo "  Aufbewahrung: 7 tägliche + 4 wöchentliche (Sonntage)."
find "$BACKUP_DIR" -maxdepth 1 -name "radiationatlas_*.sql.gz" \
  -not -name "*weekly*" \
  | sort -r | tail -n +8 \
  | while read -r old; do
      echo "    entferne alt (daily): $(basename "$old")"
      rm -f "$old"
    done

# Wöchentliches Backup: sonntags die tägliche Datei als weekly markieren
# (Kopie mit Suffix), davon 4 behalten.
if [ "$DOW" = "7" ]; then
  WEEKLY_FILE="$BACKUP_DIR/radiationatlas_${STAMP}_weekly.sql.gz"
  cp "$DAILY_FILE" "$WEEKLY_FILE"
  echo "  weekly-Snapshot: $(basename "$WEEKLY_FILE")"
  # Behalte die letzten 4 weekly-Dateien.
  find "$BACKUP_DIR" -maxdepth 1 -name "radiationatlas_*_weekly.sql.gz" \
    | sort -r | tail -n +5 \
    | while read -r old; do
        echo "    entferne alt (weekly): $(basename "$old")"
        rm -f "$old"
      done
fi

echo "[$(date -Iseconds)] Backup fertig."
