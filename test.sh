#!/bin/bash
# Run EMS automated tests.
#
# Usage:
#   ./test.sh                          - run ALL EMS tests, in parallel - the "final gate" form
#   ./test.sh TestLevel                - run only the named test class, in one process against
#                                         the real ems database: the fast loop for dev work
#   ./test.sh '/ems:A,/ems:B'          - run a --test-tags expression; a long list of classes
#                                         runs in parallel, anything else in one process
#   ./test.sh '-/ems:A,-/ems:B'        - same, but as an exclusion list (everything except A/B)
#   ./test.sh --sequential <tags>      - always one process against ems (what CI uses)
#   ./test.sh --calibrate              - measure again how many processes this machine can run
#
# The parallel runs use throwaway clones of the ems database: see
# scripts/testing/run_sharded_tests.py and docs/en/developers/shared/testing.md.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNNER="$SCRIPT_DIR/scripts/testing/run_sharded_tests.py"

SEQUENTIAL=""
CALIBRATE=""
case "$1" in
    --sequential) SEQUENTIAL=1; shift ;;
    --calibrate) CALIBRATE=1; shift ;;
esac

TAG=""
case "$1" in
    "")    ;;
    /*|-*) TAG="$1" ;;      # already a full --test-tags expression - pass through as-is
    *)     TAG="/ems:$1" ;; # bare class name - existing single-class shorthand
esac

# One run at a time: they share the ems database, the clones' names and the ports.
LOCK=/tmp/ems_test.lock
[ -e "$LOCK" ] || touch "$LOCK"
exec 9<"$LOCK"
if ! flock -n 9; then
    echo "Another ./test.sh is running: wait for it to finish." >&2
    exit 1
fi

echo "Running EMS tests..."
sudo service odoo stop || true
trap 'sudo service odoo start || true' EXIT

if [ -n "$CALIBRATE" ]; then
    python3 "$RUNNER" --calibrate
    exit $?
fi

if [ -z "$SEQUENTIAL" ]; then
    python3 "$RUNNER" ${TAG:+"$TAG"}
    EXIT_CODE=$?
    # 75: the runner leaves this expression to a single process.
    [ "$EXIT_CODE" != 75 ] && exit $EXIT_CODE
fi

# as_odoo.sh: the environment Chrome needs to start in tour tests (issue #563).
"$SCRIPT_DIR/scripts/testing/as_odoo.sh" odoo -d ems -u ems --test-enable \
    --test-tags="${TAG:-/ems}" --stop-after-init -c /etc/odoo/odoo.conf 2>&1
