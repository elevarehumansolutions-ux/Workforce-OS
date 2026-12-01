#!/bin/sh
# Prove a backup can be restored: load it into a throwaway database, count rows, delete that database.
# The live database is only read. Use: sh check_restore.sh /path/to/elevare_....dump
# Explained in docs/14_PRODUCTION_TROUBLESHOOTING.md section 15.
set -eu

file="${1:?Give the path of a backup file}"
file="$(realpath "$file")"
cd "$(dirname "$0")/../../.."

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
SCRATCH="elevare_restore_check"

in_db() {
    docker compose -f "$COMPOSE_FILE" exec -T db "$@"
}

remove_scratch() {
    in_db dropdb -U elevare --if-exists "$SCRATCH"
}

remove_scratch
# Remove the throwaway database however this script ends, including on an error.
trap remove_scratch EXIT

in_db createdb -U elevare "$SCRATCH"
in_db pg_restore -U elevare -d "$SCRATCH" --exit-on-error < "$file"

count="SELECT (SELECT count(*) FROM organizations) AS companies, (SELECT count(*) FROM users) AS users, (SELECT count(*) FROM employees) AS employees, (SELECT count(*) FROM tasks) AS tasks"
echo "In the backup:"
in_db psql -U elevare -d "$SCRATCH" -c "$count"
echo "Live now (may be a little higher):"
in_db psql -U elevare -d elevare_db -c "$count"
echo "RESTORE OK: $file"
