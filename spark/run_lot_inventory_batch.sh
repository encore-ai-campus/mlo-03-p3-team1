#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
: "${LOT_ENV_FILE:?Set LOT_ENV_FILE to the private environment file}"
set -a
source "$LOT_ENV_FILE"
set +a
: "${SPARK_HOME:?}" "${LOT_SPARK_MASTER:?}" "${LOT_SPARK_DRIVER_HOST:?}"

if [[ -z "${LOT_SPARK_PACKAGES:-}" ]]; then
    hadoop_client=("$SPARK_HOME"/jars/hadoop-client-api-*.jar)
    if [[ ${#hadoop_client[@]} != 1 || ! -f "${hadoop_client[0]}" ]]; then
        printf '%s\n' "Set LOT_SPARK_PACKAGES for this Spark distribution" >&2
        exit 1
    fi
    hadoop_version=${hadoop_client[0]##*/hadoop-client-api-}
    LOT_SPARK_PACKAGES="org.apache.hadoop:hadoop-aws:${hadoop_version%.jar},org.mariadb.jdbc:mariadb-java-client:3.5.3"
fi

export TZ=UTC
lock="${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}/omni_lot_inventory_batch_$(id -u).lock"
exec flock -n "$lock" "$SPARK_HOME/bin/spark-submit" \
    --master "$LOT_SPARK_MASTER" --deploy-mode client --packages "$LOT_SPARK_PACKAGES" \
    --conf "spark.driver.host=$LOT_SPARK_DRIVER_HOST" \
    --conf "spark.cores.max=${LOT_SPARK_CORES:-2}" --executor-cores 1 \
    --executor-memory 1g --driver-memory 1g --conf spark.sql.shuffle.partitions=8 \
    "$root/lot_inventory_batch.py" "$@"
