#!/bin/bash
# Shared helpers for every script that upgrades the EMS module: upgrade.sh, deploy.sh and
# .github/workflows/deploy-check.yml. Meant to be sourced, not executed.

# Prints option $2 from the odoo.conf file $1. Odoo writes "False" for unset options; normalised to
# empty so callers can test with [ -n ... ].
odoo_conf_get() {
    local value
    value=$(grep "^\s*$2\s*=" "$1" 2>/dev/null | head -1 | sed 's/^[^=]*=//' | tr -d ' ')
    [ "$value" = "False" ] && value=""
    echo "$value"
}

# Sets DB_PASS and PSQL_ARGS to reach database $2 as configured in odoo.conf $1. Locally and in
# production db_host is absent and psql falls back to the unix socket; in CI PostgreSQL is a remote
# service.
odoo_psql_setup() {
    local conf="$1" db="$2" host port user
    host=$(odoo_conf_get "$conf" db_host)
    port=$(odoo_conf_get "$conf" db_port)
    user=$(odoo_conf_get "$conf" db_user)
    DB_PASS=$(odoo_conf_get "$conf" db_password)
    PSQL_ARGS="-d $db"
    if [ -n "$host" ]; then
        PSQL_ARGS="-h $host -p ${port:-5432} -U ${user:-odoo} $PSQL_ARGS"
    fi
}

# Prints the module list to pass to 'odoo -u': every installed module, native ones included.
#
# 'odoo -u ems' only upgrades ems and the modules depending on it, never ems' own dependencies, while
# upgrade.sh (apt) and update.sh (git) refresh their code. Their database side (schema, data, access
# rights, views, translations, migrations) then never follows: on 2026-09-26 production's queue_job
# runner paused itself ("schema is outdated") and no notice email left the queue for four days, and
# native access rights, rules and views stayed as installed (issue #902).
#
# What a native reload puts back and EMS needs differently is set again by EMS itself on every
# upgrade (res.company._ems_reassert_native_data).
#
# A function, not a constant, and with the same arguments as before: deploy-check.yml runs from main
# and sources this file from the PR's checkout.
ems_modules_to_upgrade() {
    echo "all"
}
