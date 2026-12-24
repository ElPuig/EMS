#!/bin/bash
# Anonymises the database given, in place, and checks that no original value is left in it
# (issue #1068). Called by devel.sh, with the Odoo service stopped and the database locked away
# from it; it can be run by hand on a throwaway copy too:
#
#   scripts/dev/anonymize.sh <database> [--allow-leaks]
#
# The values to look for are collected before anonymising (scripts/dev/leak_scan.py), then
# scripts/dev/anonymize.sql runs and the whole database is searched for them: if one is left, it
# stops with an error. On success the database is marked ('ems.anonymised'), so devel.sh does not
# anonymise it again: a second pass would take the made up values for the original ones.
# Every user can log in with the password in EMS_DEV_PASSWORD (default: ems-dev).
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DB="" ; allow_leaks=0
for argument in "$@"; do
    case "$argument" in
        --allow-leaks) allow_leaks=1 ;;
        --*) echo "Unknown option $argument" >&2; exit 2 ;;
        *) DB="$argument" ;;
    esac
done
[ -n "$DB" ] || { echo "Usage: $0 <database> [--allow-leaks]" >&2; exit 2; }

fail() { echo "!! $*" >&2; exit 1; }
as_pg() { sudo -u postgres "$@"; }

# The postgres user cannot enter /root: the files it runs are copied where it can read them.
WORK="$(mktemp -d /tmp/ems_anonymize_XXXXXX)"
trap 'rm -rf "$WORK"' EXIT
chmod 755 "$WORK"
cp "$SCRIPT_DIR/anonymize.sql" "$SCRIPT_DIR/leak_scan.py" "$WORK/" && chmod 644 "$WORK/anonymize.sql" "$WORK/leak_scan.py"
mkdir "$WORK/private" && chmod 700 "$WORK/private" && chown postgres:postgres "$WORK/private"
tokens="$WORK/private/tokens.tsv"

dev_hash=$(python3 -c "import sys; from passlib.hash import pbkdf2_sha512; print(pbkdf2_sha512.using(rounds=600000).hash(sys.argv[1]))" "${EMS_DEV_PASSWORD:-ems-dev}") \
    || fail "Could not hash the development password."

echo "   Collecting the sensitive values to look for..."
as_pg python3 "$WORK/leak_scan.py" tokens --db "$DB" --out "$tokens" || fail "Could not collect the values."
echo "   Anonymising..."
as_pg psql -q -d "$DB" -v ON_ERROR_STOP=1 -v "dev_password_hash=$dev_hash" -f "$WORK/anonymize.sql" > /dev/null \
    || fail "Anonymising failed: nothing has been changed."
echo "   Searching the whole database for the original values..."
if ! as_pg python3 "$WORK/leak_scan.py" scan --db "$DB" --tokens "$tokens" && [ "$allow_leaks" -ne 1 ]; then
    fail "The database still holds real data (see above). Fix scripts/dev/anonymize.sql and restore the backup again, or use --allow-leaks if you accept it."
fi
as_pg psql -q -d "$DB" -v ON_ERROR_STOP=1 \
    -c "INSERT INTO ir_config_parameter (key, value) VALUES ('ems.anonymised', '1') ON CONFLICT (key) DO UPDATE SET value = '1';" \
    -c "ANALYZE;" > /dev/null || fail "Could not mark the database as anonymised."
