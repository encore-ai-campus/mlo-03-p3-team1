#!/usr/bin/env bash
# Run as root on Kafka-01. The dedicated worker does not interrupt the MariaDB source worker.
set -euo pipefail

version=3.7.1.Final
archive="/tmp/debezium-connector-mongodb-${version}-plugin.tar.gz"
base="https://repo1.maven.org/maven2/io/debezium/debezium-connector-mongodb/${version}"
plugin_dir=/opt/kafka/plugins/debezium-connector-mongodb
source_config=/etc/kafka/config/connect-distributed.properties
sink_config=/etc/kafka/config/connect-mongodb-sink.properties
unit=/etc/systemd/system/omni_mongodb_sink_connect.service

[[ $EUID -eq 0 ]] || { echo 'Run as root' >&2; exit 1; }
[[ -f $source_config ]] || { echo "Missing $source_config" >&2; exit 1; }
[[ ! -e $plugin_dir && ! -e $sink_config && ! -e $unit ]] || {
  echo 'Sink worker files already exist; inspect them before re-running' >&2
  exit 1
}
available_kb=$(df -Pk /opt/kafka | awk 'NR==2 {print $4}')
(( available_kb >= 500000 )) || { echo 'Less than 500 MB free on /opt/kafka' >&2; exit 1; }

curl -fsSL --retry 2 --max-time 120 "${base}/$(basename "$archive")" -o "$archive"
curl -fsSL --retry 2 --max-time 30 "${base}/$(basename "$archive").sha1" -o "$archive.sha1"
expected=$(awk '{print $1}' "$archive.sha1")
actual=$(sha1sum "$archive" | awk '{print $1}')
[[ $expected == "$actual" ]] || { echo 'Plugin checksum mismatch' >&2; exit 1; }

tar -xzf "$archive" -C /opt/kafka/plugins
cp "$source_config" "$sink_config"
sed -i \
  -e 's/^group.id=.*/group.id=connect-mongodb-sink/' \
  -e 's/^offset.storage.topic=.*/offset.storage.topic=connect-mongodb-sink-offsets/' \
  -e 's/^config.storage.topic=.*/config.storage.topic=connect-mongodb-sink-configs/' \
  -e 's/^status.storage.topic=.*/status.storage.topic=connect-mongodb-sink-status/' \
  "$sink_config"
cat >>"$sink_config" <<'EOF'
listeners=http://127.0.0.1:8084
consumer.auto.offset.reset=earliest
EOF
chmod 644 "$sink_config"

cat >"$unit" <<'EOF'
[Unit]
Description=OMNI MongoDB sink Kafka Connect worker
After=network-online.target kafka.service
Wants=network-online.target

[Service]
Type=simple
User=test
Group=test
Environment=KAFKA_HEAP_OPTS=-Xms256m -Xmx512m
ExecStart=/etc/kafka/bin/connect-distributed.sh /etc/kafka/config/connect-mongodb-sink.properties
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now omni_mongodb_sink_connect.service
rm -f "$archive" "$archive.sha1"
echo 'MongoDB sink worker started at http://127.0.0.1:8084'
