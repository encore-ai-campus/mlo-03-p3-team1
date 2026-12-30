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
    stream)
        : "${LOT_SPARK_MASTER:?}" "${LOT_SPARK_DRIVER_HOST:?}" "${LOT_KAFKA_PACKAGE:?}" "${LOT_CHECKPOINT:?}"
        event_logs=${LOT_EVENT_LOG_DIR:-"$(dirname "$LOT_CHECKPOINT")/spark-events"}
        mkdir -p -- "$event_logs"
        export PYSPARK_DRIVER_PYTHON="$python_bin"
        exec "${SPARK_HOME:?}/bin/spark-submit" --master "$LOT_SPARK_MASTER" --deploy-mode client \
            --packages "$LOT_KAFKA_PACKAGE" --conf "spark.driver.host=$LOT_SPARK_DRIVER_HOST" \
            --conf "spark.eventLog.dir=file://$event_logs" \
            --conf spark.cores.max=2 --executor-memory 1g --driver-memory 1g \
            "$root/lot_inventory.py" stream
        ;;
    bootstrap|daily) exec "$python_bin" "$root/lot_inventory.py" "$@" ;;
    audit) shift; exec "$python_bin" "$root/reconcile_lot_inventory.py" "$@" ;;
    snapshot) shift; exec "$python_bin" "$root/request_lot_snapshot.py" "$@" ;;
    *) printf 'Usage: %s {audit|bootstrap|stream|daily|snapshot}\n' "$0" >&2; exit 2 ;;
esac
