#!/bin/bash
# Brings a production backup onto this development machine WITHOUT any real personal data:
#
#   ./scripts/dev/import_production.sh <backup> [<google_account> [<domain>]] [--no-swap] [--allow-leaks]
#
# <backup> is what a backup of EMS gives: the .zip or .dump of Settings > Backups or of the Odoo
# manager, the .zip of deploy.sh, a plain .sql, or any of them encrypted with GnuPG (.gpg: it is
# decrypted with the private key in the keyring of whoever runs this script). The attachments
# (filestore) are never restored: they are the scans and documents of the families and the staff.
#
# What it does, in order:
#   1. refuses to run unless this machine is a development one (ems_server_role = dev in odoo.conf)
#      and the current 'ems' database is not a production one;
#   2. checks the backup is complete (a truncated one can still list every table);
#   3. restores it into a NEW database, locked away from the Odoo service the moment it exists
#      (CLAUDE.md "Lock a restored production copy"), never over 'ems';
#   4. anonymises it (scripts/dev/anonymize.sql) and then searches the whole copy for every original
#      name, document, IBAN, email and phone (scripts/dev/leak_scan.py): if one is left, it stops;
#   5. replaces 'ems' with the anonymised copy and runs devel.sh, which redirects every email address
#      to your own inbox and neutralises the integrations.
# With --no-swap it stops after step 4 and keeps the anonymised copy (locked) under its own name, to
# look at it or to test this script without touching 'ems'; drop it with
# `sudo -u postgres dropdb <name>`. Every user can log in with the password in EMS_DEV_PASSWORD
# (default: ems-dev).
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EMS_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
source "$EMS_DIR/scripts/odoo_modules.sh"
CONF=/etc/odoo/odoo.conf
DEV_PASSWORD="${EMS_DEV_PASSWORD:-ems-dev}"

backup="" ; google_account="" ; domain="" ; swap=1 ; allow_leaks=0
positional=()
for argument in "$@"; do
    case "$argument" in
        --no-swap) swap=0 ;;
        --allow-leaks) allow_leaks=1 ;;
        --*) echo "Unknown option $argument" >&2; exit 2 ;;
        *) positional+=("$argument") ;;
    esac
done
backup="${positional[0]:-}" ; google_account="${positional[1]:-}" ; domain="${positional[2]:-}"
[ -n "$backup" ] && [ -f "$backup" ] || { echo "Usage: $0 <backup> [<google_account> [<domain>]] [--no-swap] [--allow-leaks]" >&2; exit 2; }
backup="$(readlink -f "$backup")"

fail() { echo "!! $*" >&2; exit 1; }
as_pg() { sudo -u postgres "$@"; }

# 1. Only on a development machine, and only over a development database.
[ "$(odoo_conf_get "$CONF" ems_server_role)" = "dev" ] \
    || fail "This machine is not declared as a development one (ems_server_role = dev in $CONF): run devel.sh first."
current_type=$(as_pg psql -d ems -At -c "SELECT value FROM ir_config_parameter WHERE key = 'ems.environment_type';" 2>/dev/null)
[ "$current_type" != "production" ] || fail "The current 'ems' database says it is a production one: refusing to replace it."

WORK="$(mktemp -d /tmp/ems_import_XXXXXX)"
chmod 755 "$WORK"
# The postgres user cannot enter /root (the checkout is readable by the odoo group only): the two helper
# files it runs are copied where it can read them.
cp "$SCRIPT_DIR/anonymize.sql" "$SCRIPT_DIR/leak_scan.py" "$WORK/" && chmod 644 "$WORK/anonymize.sql" "$WORK/leak_scan.py"
mkdir -p "$WORK/private" && chmod 700 "$WORK/private" && chown postgres:postgres "$WORK/private"
TARGET="ems_import_$(date +%Y%m%d_%H%M%S)"
created=0
cleanup() {
    rm -rf "$WORK"
    # A copy that did not make it to the end holds real data: never left behind.
    [ "$created" = 1 ] && [ "${keep:-0}" != 1 ] && as_pg dropdb --if-exists "$TARGET" 2>/dev/null
}
trap cleanup EXIT

# 2. The file to restore: decrypted if needed, then checked whole.
source_file="$backup"
if [[ "$backup" == *.gpg ]]; then
    echo ">> Decrypting the backup (gpg asks for your key's passphrase if it has one)..."
    source_file="$WORK/private/$(basename "${backup%.gpg}")"
    gpg --batch --yes --decrypt --output "$source_file" "$backup" || fail "Could not decrypt the backup."
    chown postgres:postgres "$source_file"
fi
echo ">> Checking the backup is complete..."
dump_sql=""
case "$source_file" in
    *.zip)
        unzip -tq "$source_file" > /dev/null || fail "The zip is damaged or truncated: not restoring a partial copy."
        unzip -oq "$source_file" dump.sql -d "$WORK/private" || fail "No dump.sql inside the zip."
        chown -R postgres:postgres "$WORK/private"
        dump_sql="$WORK/private/dump.sql" ;;
    *.sql)
        tail -c 4096 "$source_file" | grep -q "PostgreSQL database dump complete" \
            || fail "The SQL file has no end marker: it is truncated, not restoring a partial copy."
        dump_sql="$source_file" ;;
    *)
        as_pg pg_restore -f /dev/null < "$source_file" || fail "pg_restore cannot read the whole archive: truncated or damaged."
        ;;
esac

# 3. Restore into a new database, locked at once.
echo ">> Restoring into $TARGET (locked away from the Odoo service)..."
as_pg createdb -O odoo "$TARGET" || fail "Could not create $TARGET."
created=1
as_pg psql -q -c "REVOKE CONNECT ON DATABASE \"$TARGET\" FROM PUBLIC, odoo;" || fail "Could not lock $TARGET."
if [ -n "$dump_sql" ]; then
    { echo "SET ROLE odoo;"; cat "$dump_sql"; } | as_pg psql -q -d "$TARGET" -v ON_ERROR_STOP=1 -o /dev/null \
        || fail "Restoring the SQL dump failed."
else
    as_pg pg_restore --no-owner --role=odoo -d "$TARGET" < "$source_file" || fail "pg_restore failed."
fi

# 4. Anonymise, then look for what is left.
echo ">> Collecting the sensitive values to look for..."
tokens="$WORK/private/tokens.tsv"
as_pg python3 "$WORK/leak_scan.py" tokens --db "$TARGET" --out "$tokens" || fail "Could not collect the values."
echo ">> Anonymising..."
dev_hash=$(python3 -c "import sys; from passlib.hash import pbkdf2_sha512; print(pbkdf2_sha512.using(rounds=600000).hash(sys.argv[1]))" "$DEV_PASSWORD") \
    || fail "Could not hash the development password."
as_pg psql -q -d "$TARGET" -v ON_ERROR_STOP=1 -v "dev_password_hash=$dev_hash" -f "$WORK/anonymize.sql" \
    > /dev/null || fail "Anonymising failed."
echo ">> Searching the whole copy for the original values..."
as_pg python3 "$WORK/leak_scan.py" scan --db "$TARGET" --tokens "$tokens"
scan_status=$?
if [ "$scan_status" -ne 0 ] && [ "$allow_leaks" -ne 1 ]; then
    fail "Stopped: the copy still holds real data (see above). Fix scripts/dev/anonymize.sql, or --allow-leaks if you accept it."
fi
as_pg psql -q -d "$TARGET" -c "ANALYZE;" > /dev/null

if [ "$swap" -ne 1 ]; then
    keep=1
    echo "<< Anonymised copy kept as '$TARGET' (locked). Drop it with: sudo -u postgres dropdb $TARGET"
    exit 0
fi

# 5. Replace 'ems'.
echo ">> Replacing the 'ems' database (the Odoo service is stopped meanwhile)..."
sudo service odoo stop
as_pg psql -q -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'ems';" > /dev/null
as_pg dropdb --if-exists ems || fail "Could not drop the old 'ems'; the anonymised copy stays as $TARGET." 
as_pg psql -q -c "ALTER DATABASE \"$TARGET\" RENAME TO ems;" || fail "Could not rename $TARGET to ems."
created=0
# Filestore of the old development database: it may hold documents of an earlier real restore.
filestore="$(odoo_conf_get "$CONF" data_dir)"
filestore="${filestore:-/var/lib/odoo/.local/share/Odoo}/filestore/ems"
[ -d "$filestore" ] && sudo -u odoo find "$filestore" -mindepth 1 -delete
# Still locked: devel.sh opens it once its own checks (pending jobs, emails) are done.
echo "<< 'ems' replaced by the anonymised copy."
rm -rf "$WORK"
exec "$EMS_DIR/devel.sh" ${google_account:+"$google_account"} ${domain:+"$domain"}
