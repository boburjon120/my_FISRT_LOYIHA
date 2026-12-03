#!/usr/bin/env bash
# Dump the PostgreSQL database of the docker-compose stack into ./backups/
# (gzip-compressed custom-format dump) and keep the newest $KEEP files.
#
#   scripts/backup_db.sh            # uses POSTGRES_USER / POSTGRES_DB from .env
#   KEEP=30 scripts/backup_db.sh
#
# Schedule it with cron, e.g.:  15 3 * * *  cd /srv/qorbobo && scripts/backup_db.sh
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi
DB="${POSTGRES_DB:-qorbobo}"
USER_NAME="${POSTGRES_USER:-qorbobo}"
KEEP="${KEEP:-14}"
DIR="${BACKUP_DIR:-backups}"

mkdir -p "$DIR"
FILE="$DIR/qorbobo_$(date -u +%Y%m%dT%H%M%SZ).dump"

docker compose exec -T postgres pg_dump -U "$USER_NAME" -d "$DB" --format=custom --no-owner > "$FILE"
echo "Backup written: $FILE ($(du -h "$FILE" | cut -f1))"

# Retention: delete everything except the newest $KEEP dumps.
ls -1t "$DIR"/qorbobo_*.dump 2>/dev/null | tail -n +"$((KEEP + 1))" | while read -r old; do
  rm -f -- "$old"
  echo "Removed old backup: $old"
done
