#!/usr/bin/env bash
# Restore a dump created by backup_db.sh into the docker-compose PostgreSQL.
# WARNING: existing objects are dropped and replaced (pg_restore --clean).
#
#   scripts/restore_db.sh backups/qorbobo_20261231T031500Z.dump
set -euo pipefail

cd "$(dirname "$0")/.."
FILE="${1:?usage: scripts/restore_db.sh <dump file>}"
[[ -f "$FILE" ]] || { echo "No such file: $FILE" >&2; exit 1; }
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi
DB="${POSTGRES_DB:-qorbobo}"
USER_NAME="${POSTGRES_USER:-qorbobo}"

read -r -p "Restore $FILE into database '$DB'? Existing data will be replaced. [y/N] " answer
[[ "$answer" == "y" || "$answer" == "Y" ]] || { echo "Aborted."; exit 1; }

docker compose stop bot api
docker compose exec -T postgres pg_restore -U "$USER_NAME" -d "$DB" --clean --if-exists --no-owner < "$FILE"
docker compose start api bot
echo "Restore finished."
