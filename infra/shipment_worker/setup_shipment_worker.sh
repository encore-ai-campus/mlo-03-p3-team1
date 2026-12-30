#!/usr/bin/env bash
# 출고 자동 작업자를 재고 서비스 서버에 systemd 서비스로 등록한다. 다시 실행해도 된다.
#
# 사용법: sudo bash setup_shipment_worker.sh
# 사전 준비: 자동 작업자 코드가 포함된 재고 서비스(8005)가 이 서버에 배포돼 있어야 한다.
# 재고 서비스의 코드, 가상환경, 환경변수(shared/.env)를 그대로 쓰며 새로 설치하는 것은 없다.
set -Eeuo pipefail

DEPLOY_USER="${DEPLOY_USER:-test}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/home/${DEPLOY_USER}/omni_inventory}"
SERVICE_NAME="${SERVICE_NAME:-omni_shipment_worker}"
UNIT_FILE="${UNIT_FILE:-/etc/systemd/system/${SERVICE_NAME}.service}"
CURRENT="$DEPLOY_ROOT/current"

fail() {
    echo "실패: $*" >&2
    exit 1
}

[[ "$(id -u)" -eq 0 ]] || fail "sudo 로 실행해야 합니다."
[[ -f "$CURRENT/services/inventory/shipment_worker.py" ]] || fail "자동 작업자 코드가 없습니다. 재고 서비스를 먼저 배포하세요."
# 등록하기 전에 코드를 불러올 수 있는지 확인한다. DB에는 접속하지 않는다.
(cd "$CURRENT" && runuser -u "$DEPLOY_USER" -- ./venv/bin/python -c "import services.inventory.shipment_worker") \
    || fail "자동 작업자 코드를 불러오지 못했습니다."

cat > "$UNIT_FILE" <<EOF
[Unit]
Description=OMNI shipment auto worker
After=network-online.target
Wants=network-online.target
# DB가 오래 멈춰도 재시작을 포기하지 않는다.
StartLimitIntervalSec=0

[Service]
Type=simple
User=${DEPLOY_USER}
Group=${DEPLOY_USER}
WorkingDirectory=${CURRENT}
ExecStart=${CURRENT}/venv/bin/python -m services.inventory.shipment_worker
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable "$SERVICE_NAME"
systemctl restart "$SERVICE_NAME"
echo "완료. 'journalctl -u ${SERVICE_NAME} -f' 로 '자동 작업 시작' 또는 대기 로그를 확인하세요."
