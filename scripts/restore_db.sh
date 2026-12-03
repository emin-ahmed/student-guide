#!/usr/bin/env bash
# Restore a backup made by scripts/backup_db.sh into the student-guide database.
#
# It REPLACES the current content of the database (pg_restore --clean, one transaction), so it
# first backs up the current state with scripts/backup_db.sh.
#
# Usage: scripts/restore_db.sh backups/guide-20261203-101500.dump --yes
#        DB_NAME=guide_test scripts/restore_db.sh <file> --yes
# Only ever talks to the container student-guide-db. Run from anywhere.
set -euo pipefail

CONTAINER=student-guide-db
DB_NAME="${DB_NAME:-guide}"
DB_USER="${DB_USER:-guide}"
SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

FILE="${1:-}"
if [ -z "$FILE" ] || [ ! -f "$FILE" ]; then
  echo "usage: $0 <backup.dump> --yes   (restores into database '$DB_NAME')" >&2
  exit 2
fi
if [ "${2:-}" != "--yes" ]; then
  echo "This replaces the content of database '$DB_NAME' with $FILE." >&2
  echo "Re-run with --yes to confirm." >&2
  exit 2
fi
if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null)" != "true" ]; then
  echo "container $CONTAINER is not running (docker compose up -d db)" >&2
  exit 1
fi

echo "safety backup of the current '$DB_NAME' first:"
DB_NAME="$DB_NAME" DB_USER="$DB_USER" "$SCRIPTS/backup_db.sh"

docker exec -i "$CONTAINER" pg_restore -U "$DB_USER" -d "$DB_NAME" \
  --clean --if-exists --no-owner --single-transaction --exit-on-error <"$FILE"
echo "restored $FILE into '$DB_NAME'"
