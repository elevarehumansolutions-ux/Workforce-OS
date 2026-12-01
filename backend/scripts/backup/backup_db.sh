#!/bin/sh
# Take one backup of the database and delete backups older than KEEP_DAYS.
# Explained line by line in docs/14_PRODUCTION_TROUBLESHOOTING.md section 15.
set -eu

# Run from the repository root, wherever this was called from (cron starts elsewhere).
cd "$(dirname "$0")/../../.."

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"

# A backup holds every customer's data: only this user may read it.
umask 077
mkdir -p "$BACKUP_DIR"

file="$BACKUP_DIR/elevare_$(date +%Y-%m-%d_%H%M%S).dump"

# Write under a temporary name, so a half-written file is never mistaken for a backup.
docker compose -f "$COMPOSE_FILE" exec -T db pg_dump -U elevare -d elevare_db --format=custom > "$file.part"

# Reading the file's table of contents fails if it is damaged or empty.
docker compose -f "$COMPOSE_FILE" exec -T db pg_restore --list < "$file.part" > /dev/null

mv "$file.part" "$file"
echo "$(date '+%F %T') backup written: $file ($(du -h "$file" | cut -f1))"

# Old ones are removed only after a new one has succeeded.
find "$BACKUP_DIR" -name 'elevare_*.dump' -mtime +"$KEEP_DAYS" -delete
