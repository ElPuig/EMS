#!/bin/bash
# Checks scripts/odoo_conf.sh the way production runs it: the 'odoo' user editing an odoo.conf it
# owns inside a folder owned by root (see test_oca_repos.sh). Run as root; exits non-zero on the
# first failed check. Used by the CI's scripts job.
set -euo pipefail

SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
chmod 755 "$work"
mkdir -p "$work/etc" "$work/scripts"
cp "$SCRIPTS_DIR/odoo_conf.sh" "$SCRIPTS_DIR/oca_repos.sh" "$work/scripts/"
chmod -R a+rX "$work/scripts"
chown root:root "$work/etc" && chmod 755 "$work/etc"

fail() { echo "FAIL: $*" >&2; exit 1; }
fresh_conf() {
    printf '%b' "$1" > "$work/etc/odoo.conf"
    chown odoo:odoo "$work/etc/odoo.conf" && chmod 640 "$work/etc/odoo.conf"
}
harden() { sudo -u odoo bash -ec "source '$work/scripts/odoo_conf.sh'; odoo_conf_harden '$work/etc/odoo.conf'"; }

# Not there at all: added under [options], the rest kept.
fresh_conf '[options]\ndb_host = False\nadmin_passwd = $pbkdf2-sha512$x\n'
harden || fail "harden failed as odoo with a root-owned folder"
[ "$(grep -c '^list_db = False$' "$work/etc/odoo.conf")" = 1 ] || fail "list_db not added exactly once"
grep -q '^db_host = False$' "$work/etc/odoo.conf" || fail "the rest of odoo.conf was not kept"
grep -qF 'admin_passwd = $pbkdf2-sha512$x' "$work/etc/odoo.conf" || fail "the hashed master password was altered"
[ "$(stat -c '%U:%G %a' "$work/etc/odoo.conf")" = "odoo:odoo 640" ] || fail "owner or mode changed"
[ "$(ls -A "$work/etc")" = "odoo.conf" ] || fail "files left in the conf folder: $(ls -A "$work/etc")"

# Already False: untouched.
before=$(md5sum < "$work/etc/odoo.conf")
harden || fail "second run failed"
[ "$(md5sum < "$work/etc/odoo.conf")" = "$before" ] || fail "second run changed odoo.conf"

# Set to True (and spelled with spaces around the sign): replaced, never duplicated.
fresh_conf '[options]\nlist_db   =   True\ndb_host = False\n'
harden || fail "harden failed on list_db = True"
[ "$(grep -c 'list_db' "$work/etc/odoo.conf")" = 1 ] && grep -q '^list_db = False$' "$work/etc/odoo.conf" || fail "list_db = True was not replaced"

echo "odoo_conf_harden: OK"
