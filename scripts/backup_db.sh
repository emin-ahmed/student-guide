#!/usr/bin/env bash
# Back up the student-guide database to backups/<db>-<timestamp>.dump (pg_dump custom format).
#
# Approvals made in /admin live only in the database: back up before any reset, re-import
# with --reset-approved, schema change or `docker compose down -v`.
#
# Usage: scripts/backup_db.sh            # database "guide" (dev)
#        DB_NAME=guide_test scripts/backup_db.sh
# Only ever talks to the container student-guide-db. Run from anywhere.
set -euo pipefail

CONTAINER=student-guide-db
DB_NAME="${DB_NAME:-guide}"
DB_USER="${DB_USER:-guide}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="$ROOT/backups"

if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null)" != "true" ]; then
  echo "container $CONTAINER is not running (docker compose up -d db)" >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
OUT="$OUT_DIR/${DB_NAME}-$(date +%Y%m%d-%H%M%S).dump"
TMP="$OUT.partial"
trap 'rm -f "$TMP"' EXIT

docker exec "$CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" --format=custom >"$TMP"
mv "$TMP" "$OUT"
trap - EXIT
echo "backup written: $OUT ($(du -h "$OUT" | cut -f1))"
