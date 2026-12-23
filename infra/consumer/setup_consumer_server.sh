#!/usr/bin/env bash
# Kafka -> MongoDB 컨슈머를 FastAPI 서버 한 대에 systemd 서비스로 등록한다. 다시 실행해도 된다.
#
# 사용법: sudo bash setup_consumer_server.sh
# 사전 준비: 컨슈머 코드가 포함된 백엔드가 배포돼 있고, shared/.env에 KAFKA_*, MONGO_* 값이 있어야 한다.
set -Eeuo pipefail

DEPLOY_USER="${DEPLOY_USER:-test}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/home/${DEPLOY_USER}/omni_backend}"
# 백엔드 배포가 shared/venvs의 쓰지 않는 가상환경을 지우므로 다른 위치에 둔다.
VENV_DIR="${VENV_DIR:-/home/${DEPLOY_USER}/omni_mongo_consumer/venv}"
SERVICE_NAME="${SERVICE_NAME:-omni_mongo_consumer}"
PYTHON_BIN="${PYTHON_BIN:-/usr/bin/python3.14}"
UNIT_FILE="${UNIT_FILE:-/etc/systemd/system/${SERVICE_NAME}.service}"

CURRENT="$DEPLOY_ROOT/current"
ENV_FILE="$DEPLOY_ROOT/shared/.env"

fail() {
    echo "실패: $*" >&2
    exit 1
}

[[ "$(id -u)" -eq 0 ]] || fail "sudo 로 실행해야 합니다."
[[ -x "$PYTHON_BIN" ]] || fail "Python 실행 파일이 없습니다: $PYTHON_BIN"
[[ -f "$CURRENT/app/consumers/kafka_to_mongo.py" ]] || fail "컨슈머 코드가 없습니다. 백엔드를 먼저 배포하세요."

# 값은 출력하지 않고, 비어 있는 항목 이름만 알려 준다.
missing=()
for name in KAFKA_BOOTSTRAP_SERVERS KAFKA_TOPICS KAFKA_GROUP_ID \
    MONGO_HOST MONGO_USER MONGO_PASSWORD MONGO_DB MONGO_COLLECTION; do
    grep -qE "^[[:space:]]*${name}=[^[:space:]]" "$ENV_FILE" || missing+=("$name")
done
[[ ${#missing[@]} -eq 0 ]] || fail "$ENV_FILE 에 값이 없습니다: ${missing[*]}"

install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 755 "$(dirname "$VENV_DIR")"
[[ -x "$VENV_DIR/bin/python" ]] || runuser -u "$DEPLOY_USER" -- "$PYTHON_BIN" -m venv "$VENV_DIR"
runuser -u "$DEPLOY_USER" -- "$VENV_DIR/bin/python" -m pip install --quiet --disable-pip-version-check \
    -r "$CURRENT/requirements-consumer.txt"

cat > "$UNIT_FILE" <<EOF
[Unit]
Description=OMNI Kafka to MongoDB consumer
After=network-online.target
Wants=network-online.target
# Kafka나 MongoDB가 오래 멈춰도 재시작을 포기하지 않는다.
StartLimitIntervalSec=0

[Service]
Type=simple
User=${DEPLOY_USER}
Group=${DEPLOY_USER}
WorkingDirectory=${CURRENT}
ExecStart=${VENV_DIR}/bin/python -m app.consumers.kafka_to_mongo
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable "$SERVICE_NAME"
systemctl restart "$SERVICE_NAME"
echo "완료. 'journalctl -u ${SERVICE_NAME} -f' 로 저장 로그를 확인하세요."
