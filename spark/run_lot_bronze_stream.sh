#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
config="${LOT_ENV_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/omni/lot_inventory_batch.env}"
if [[ ! -r "$config" ]]; then
    printf 'Cannot read the LOT inventory environment file: %s\n' "$config" >&2
    exit 2
fi
set -a
source "$config"
: "${LOT_BRONZE_STREAM_PATH:=s3a://omni-lake/bronze/logistics/lot_inventory_stream}"
: "${LOT_BRONZE_STREAM_CHECKPOINT:=s3a://omni-lake/checkpoints/spark_lot_inventory_bronze}"
set +a
: "${SPARK_HOME:?}" "${LOT_SPARK_MASTER:?}" "${LOT_SPARK_DRIVER_HOST:?}" "${LOT_KAFKA_BOOTSTRAP_SERVERS:?}"

if [[ -z "${LOT_STREAM_PACKAGES:-}" ]]; then
    hadoop_client=("$SPARK_HOME"/jars/hadoop-client-api-*.jar)
    spark_sql=("$SPARK_HOME"/jars/spark-sql_*.jar)
    if [[ ${#hadoop_client[@]} != 1 || ! -f "${hadoop_client[0]}" || ${#spark_sql[@]} != 1 || ! -f "${spark_sql[0]}" ]]; then
        printf '%s\n' "Set LOT_STREAM_PACKAGES for this Spark distribution" >&2
        exit 1
    fi
    hadoop_version=${hadoop_client[0]##*/hadoop-client-api-}
    spark_version=${spark_sql[0]##*/spark-sql_}   # <scala>-<spark>.jar
    spark_version=${spark_version%.jar}
    LOT_STREAM_PACKAGES="org.apache.hadoop:hadoop-aws:${hadoop_version%.jar},org.apache.spark:spark-sql-kafka-0-10_${spark_version%%-*}:${spark_version#*-}"
fi

export TZ=UTC
# One executor keeps the large AWS SDK to a single copy on the workers.
cores="${LOT_BRONZE_STREAM_CORES:-2}"
submit=("$SPARK_HOME/bin/spark-submit"
    --master "$LOT_SPARK_MASTER" --deploy-mode client --packages "$LOT_STREAM_PACKAGES"
    --conf "spark.driver.host=$LOT_SPARK_DRIVER_HOST"
    --conf "spark.cores.max=$cores" --executor-cores "$cores"
    --executor-memory "${LOT_BRONZE_STREAM_EXECUTOR_MEMORY:-2g}" --driver-memory 1g
    --conf spark.sql.shuffle.partitions=8
    --conf spark.hadoop.fs.s3a.fast.upload.buffer=bytebuffer
    "$root/lot_bronze_stream.py" "$@")

if [[ "${1:-}" == --check ]]; then
    exec "${submit[@]}"
fi
# Two writers on one checkpoint would corrupt it, so the lock path must not depend on the login session.
exec flock -n -E 75 "/tmp/omni_lot_bronze_stream_$(id -u).lock" "${submit[@]}"
