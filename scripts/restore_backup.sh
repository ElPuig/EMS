#!/bin/bash
# Restores an EMS backup (issue #1050) without the web interface: the tool for a disaster, when
# Odoo may not even start. Run it as root (or as a user that can `sudo -u odoo`) on a machine
# with EMS installed (install.sh), with the PRIVATE key of the backups in the running user's gpg
# keyring (gpg --import private.asc): the server never has it, so only whoever holds it can restore.
#
#   scripts/restore_backup.sh <backup.zip.gpg | backup.dump.gpg | backup.zip | backup.dump> [options]
#
#   --db NAME    database to create (default: ems_restored). With a name other than "ems", and always
#                on a development machine (ems_server_role = dev), it is locked away from the Odoo
#                service (nobody but postgres can connect) before anything is loaded, so the service
#                never runs its jobs or sends its emails.
#   --replace    allow replacing an existing database of that name (asks nothing: you asked for it)
#
# To put a backup in production: stop the service, --db ems --replace, then ./upgrade.sh to bring
# the schema up to date with the code installed, then start the service. The odoo.conf is not part
# of a backup: keep the one of the lost server (or at least its `secret` value, which protects the
# integration passwords stored in the database) somewhere safe.
#
# On a development machine: --db ems --replace, then ./devel.sh, which anonymises it, upgrades it and
# opens it to the service. The attachments of a .zip are not restored there: devel.sh would delete
# them.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/odoo_modules.sh"
CONF="${EMS_ODOO_CONF:-/etc/odoo/odoo.conf}"
FILESTORE_ROOT="${FILESTORE_ROOT:-/var/lib/odoo/.local/share/Odoo/filestore}"
DB="ems_restored"
REPLACE=0
BACKUP=""
while [ $# -gt 0 ]; do
    case "$1" in
        --db) DB="$2"; shift 2 ;;
        --replace) REPLACE=1; shift ;;
        -h|--help) sed -n '2,25p' "$0"; exit 0 ;;
        *) BACKUP="$1"; shift ;;
    esac
done
[ -n "$BACKUP" ] && [ -f "$BACKUP" ] || { echo "Give the backup file to restore (see --help)." >&2; exit 2; }
[[ "$DB" =~ ^[a-zA-Z0-9_]+$ ]] || { echo "Database names: letters, digits and underscore only." >&2; exit 2; }

as_odoo() { if [ "$(id -un)" = "odoo" ]; then "$@"; else sudo -u odoo "$@"; fi; }
as_postgres() { if [ "$(id -un)" = "postgres" ]; then "$@"; else sudo -u postgres "$@"; fi; }

# Everything is worked on in a folder only the odoo user can enter, and removed at the end: it
# holds the whole database unencrypted for a while.
WORK=$(mktemp -d)
chown odoo:odoo "$WORK"; chmod 700 "$WORK"
trap 'rm -rf "$WORK"' EXIT

echo ">> Reading the backup..."
SOURCE="$BACKUP"
if [[ "$BACKUP" == *.gpg ]]; then
    gpg --batch --yes --decrypt --output "$WORK/backup" "$BACKUP"
    SOURCE="$WORK/backup"
    NAME="${BACKUP%.gpg}"
else
    NAME="$BACKUP"
fi
chown odoo:odoo "$SOURCE"

if [[ "$NAME" == *.dump ]]; then
    FORMAT=dump
else
    FORMAT=zip
fi

if as_odoo psql -lqt | cut -d'|' -f1 | grep -qw "$DB"; then
    [ "$REPLACE" = 1 ] || { echo "The database $DB already exists: use another --db name, or --replace." >&2; exit 1; }
    echo ">> Replacing the database $DB"
    as_odoo dropdb "$DB"
fi
as_odoo createdb "$DB"

DEV_MACHINE=0
[ "$(odoo_conf_get "$CONF" ems_server_role)" = "dev" ] && DEV_MACHINE=1
LOCKED=0
if [ "$DEV_MACHINE" = 1 ] || [ "$DB" != "ems" ]; then
    # A restored production copy must not be reachable by the Odoo service: its jobs and crons
    # would run against it and send real email (CLAUDE.md, "Lock a restored production copy").
    # Locked while still empty, so there is no moment with data and the service able to see it.
    LOCKED=1
    as_postgres psql -qc "REVOKE CONNECT ON DATABASE $DB FROM PUBLIC, odoo;"
fi

# Loaded by the postgres superuser, which the lock does not stop, as the odoo role so it owns
# everything. The files are read here by the odoo user: postgres cannot enter the work folder.
echo ">> Loading the database..."
if [ "$FORMAT" = dump ]; then
    as_odoo cat "$SOURCE" | as_postgres pg_restore --no-owner --role=odoo -d "$DB"
else
    if [ "$DEV_MACHINE" = 1 ]; then
        as_odoo unzip -q "$SOURCE" dump.sql -d "$WORK/unzipped"
    else
        as_odoo python3 -m zipfile -e "$SOURCE" "$WORK/unzipped"
    fi
    { echo "SET ROLE odoo;"; as_odoo cat "$WORK/unzipped/dump.sql"; } \
        | as_postgres psql -q -v ON_ERROR_STOP=1 -d "$DB" -o /dev/null
    if [ -d "$WORK/unzipped/filestore" ]; then
        echo ">> Putting the files back..."
        as_odoo rm -rf "$FILESTORE_ROOT/$DB"
        as_odoo mkdir -p "$FILESTORE_ROOT"
        as_odoo cp -r "$WORK/unzipped/filestore" "$FILESTORE_ROOT/$DB"
    fi
fi

if [ "$DEV_MACHINE" = 1 ] && [ "$DB" = "ems" ]; then
    echo ">> Restored as ems, locked away from the Odoo service. Next: ./devel.sh"
elif [ "$LOCKED" = 1 ]; then
    echo ">> $DB is locked away from the Odoo service: query it with 'sudo -u postgres psql -d $DB', drop it when done."
else
    echo ">> Restored as ems. Next: ./upgrade.sh, then start the service."
fi
echo ">> Done."
