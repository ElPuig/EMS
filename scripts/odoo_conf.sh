#!/bin/bash
# Helpers to keep security-relevant options in odoo.conf the same on every installation. Meant to be
# sourced by install.sh and update.sh (so every deploy), not executed.

source "$(dirname "${BASH_SOURCE[0]}")/oca_repos.sh"

# Sets "$2 = $3" in the odoo.conf $1: replaces the option when it is there, adds it under [options]
# when not, and touches nothing when it already has that value. Written the way
# oca_sync_addons_path does it (content built under /tmp, written over the file with tee): `sed -i`
# needs write permission on /etc/odoo, which is root's even when odoo.conf is the odoo user's
# (issue #766), and this keeps the file's owner and mode.
odoo_conf_set() {
    local conf="$1" key="$2" value="$3" tmp status=0
    [ -f "$conf" ] || return 0
    grep -qE "^[[:space:]]*${key}[[:space:]]*=[[:space:]]*${value}[[:space:]]*$" "$conf" && return 0
    echo "# odoo.conf: setting ${key} = ${value}"
    tmp=$(mktemp) || return 1
    if grep -qE "^[[:space:]]*${key}[[:space:]]*=" "$conf"; then
        sed -E "0,/^[[:space:]]*${key}[[:space:]]*=.*/s##${key} = ${value}#" "$conf" > "$tmp"
    else
        sed "0,/^\[options\]/s##&\n${key} = ${value}#" "$conf" > "$tmp"
    fi
    _oca_run_writable "$conf" tee "$conf" < "$tmp" > /dev/null || status=$?
    rm -f "$tmp"
    return $status
}

# The database manager (/web/database/*: create, duplicate, drop, restore and download a backup of
# any database) is switched off for everybody: administrators take backups from Settings > Backups,
# which checks who is asking, instead of from a page that only a password protects.
odoo_conf_harden() {
    odoo_conf_set "$1" list_db False
}
