#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
: "${LOT_ENV_FILE:?Set LOT_ENV_FILE to the private environment file}"
set -a
source "$LOT_ENV_FILE"
set +a
export TZ=UTC
python_bin=${LOT_PYTHON:-"$root/.venv/bin/python"}
case "${1:-}" in
    audit) shift; exec "$python_bin" "$root/reconcile_lot_inventory.py" "$@" ;;
    snapshot) shift; exec "$python_bin" "$root/request_lot_snapshot.py" "$@" ;;
    *) printf 'Usage: %s {audit|snapshot}\n' "$0" >&2; exit 2 ;;
esac
