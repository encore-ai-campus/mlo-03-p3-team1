#!/usr/bin/env bash
set -Eeuo pipefail
umask 027

if [[ $# -ne 2 || ! "$2" =~ ^[0-9a-f]{40}$ ]]; then
    echo "Usage: setup_shipment_lots.sh <backend archive> <git SHA>" >&2
    exit 2
fi
[[ "$(id -u)" -eq 0 ]]
archive="$(realpath "$1")"
revision="$2"
root=/opt/omni/shipment_lots
account=omni-shipment
migration_env=/etc/omni/shipment_lots_migration.env
runtime_env=/etc/omni/shipment_lots.env
projection_env=/etc/omni/inventory_projection.env
unit=/etc/systemd/system

for config in "$migration_env" "$runtime_env" "$projection_env"; do
    [[ -f "$config" && "$(stat -c '%u:%a' "$config")" == 0:600 ]] || {
        echo "Configure root-owned mode 600 file: $config" >&2
        exit 1
    }
done

python3 - <<'PY'
import json
from urllib.request import urlopen

for port, connector in ((8083, "product-connector"), (8084, "lot_bronze_s3_sink_connector01")):
    with urlopen(f"http://127.0.0.1:{port}/connectors/{connector}/status", timeout=5) as response:
        status = json.load(response)
    tasks = status["tasks"]
    if status["connector"]["state"] != "RUNNING" or not tasks or any(
        task["state"] != "RUNNING" for task in tasks
    ):
        raise SystemExit(f"Required LOT CDC connector is not running: {connector}")
    print(f"Required LOT CDC connector is running: {connector}")
PY

id "$account" >/dev/null 2>&1 || useradd --system --home-dir "$root" --shell /usr/sbin/nologin "$account"
install -d -m 755 "$root" "$root/releases"
exec 9>"$root/deploy.lock"
flock -n 9

release="$root/releases/$revision"
if [[ ! -f "$release/.ready" ]]; then
    [[ ! -e "$release" ]] || { echo "Incomplete release: $release" >&2; exit 1; }
    staging="$(mktemp -d "$root/releases/.stage.XXXXXX")"
    trap 'rm -rf -- "$staging"' EXIT
    chmod 755 "$staging"
    tar -xzf "$archive" --no-same-owner -C "$staging"
    python3 -m venv "$staging/.venv"
    "$staging/.venv/bin/python" -m pip install --disable-pip-version-check -r "$staging/requirements.txt"
    (cd "$staging" && runuser -u "$account" -- .venv/bin/python -c \
        'import services.inventory.shipment_lot_consumer; import services.inventory.inventory_projection_worker')
    touch "$staging/.ready"
    mv -T "$staging" "$release"
    trap - EXIT
fi

(cd "$release" && .venv/bin/python -m scripts.migrate_shipment_lots --env-file "$migration_env" --apply)
previous="$(readlink "$root/current" || true)"
for name in omni_shipment_lot_consumer omni_admin_inventory_projection; do
    install -m 644 "$(dirname "$0")/$name.service" "$unit/$name.service"
done
ln -sfn "$release" "$root/.next"
mv -Tf "$root/.next" "$root/current"
systemctl daemon-reload
if ! systemctl restart omni_shipment_lot_consumer omni_admin_inventory_projection; then
    if [[ -n "$previous" ]]; then
        ln -sfn "$previous" "$root/.next"
        mv -Tf "$root/.next" "$root/current"
        systemctl restart omni_shipment_lot_consumer omni_admin_inventory_projection || true
    else
        systemctl stop omni_shipment_lot_consumer omni_admin_inventory_projection || true
    fi
    exit 1
fi
systemctl is-active --quiet omni_shipment_lot_consumer
systemctl is-active --quiet omni_admin_inventory_projection
systemctl enable omni_shipment_lot_consumer omni_admin_inventory_projection
(cd "$release" && .venv/bin/python -m scripts.migrate_shipment_lots \
    --env-file "$migration_env" --activate "$projection_env")
printf 'Connector workers and shipment LOT flow active for %s\n' "$revision"
