#!/usr/bin/env bash
# FastAPI 서버(192.168.0.127, 192.168.0.128)에서 Jenkins 자동 배포를 받기 위한 최초 1회 설정.
#
# 사용법: sudo bash setup_backend_server.sh <backend|search|user|product|order|inventory>
#
# 수행 내용
#   1. 배포 디렉터리 생성 (예: /home/test/omni_order)
#   2. shared/.env 준비 (없을 때만). backend 는 빈 양식을 만들고 값은 직접 입력한다.
#      나머지 서비스는 통합 앱의 .env 를 링크로 함께 쓴다. 주문 단계 간격과 관리자 토큰이 서비스마다 달라지지 않게 한다.
#   3. systemd 서비스 등록 (부팅 시 자동 시작)
#   4. test 계정이 이 서비스만 비밀번호 없이 재시작하도록 sudoers 등록
#   5. backend 만: 수동으로 실행 중인 uvicorn(main:app) 종료 (STOP_LEGACY=0 이면 건너뜀)
#
# 서비스는 첫 Jenkins 배포 때 시작된다. backend 는 5번 이후 첫 배포 전까지 응답하지 않는다.
set -Eeuo pipefail

DEPLOY_USER="${DEPLOY_USER:-test}"
BACKEND_ENV="/home/${DEPLOY_USER}/omni_backend/shared/.env"

# deploy_backend.sh 의 허용 조합과 같아야 한다. (tests/test_deploy_targets.py 에서 확인)
case "${1:-}" in
    backend)   SERVICE_NAME=omni_backend;   APP_PORT=8000; APP_MODULE=app.main:app ;;
    search)    SERVICE_NAME=omni_search;    APP_PORT=8001; APP_MODULE=services.search.main:app ;;
    user)      SERVICE_NAME=omni_user;      APP_PORT=8002; APP_MODULE=services.user.main:app ;;
    product)   SERVICE_NAME=omni_product;   APP_PORT=8003; APP_MODULE=services.product.main:app ;;
    order)     SERVICE_NAME=omni_order;     APP_PORT=8004; APP_MODULE=services.order.main:app ;;
    inventory) SERVICE_NAME=omni_inventory; APP_PORT=8005; APP_MODULE=services.inventory.main:app ;;
    *) echo "사용법: sudo bash $0 <backend|search|user|product|order|inventory>" >&2; exit 1 ;;
esac
DEPLOY_ROOT="/home/${DEPLOY_USER}/${SERVICE_NAME}"
STOP_LEGACY="${STOP_LEGACY:-1}"
[[ "$1" == backend ]] || STOP_LEGACY=0

UNIT_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
SUDOERS_FILE="/etc/sudoers.d/${SERVICE_NAME}"

log() {
    echo "[setup $(hostname)] $*"
}

[[ "$(id -u)" -eq 0 ]] || { echo "sudo 로 실행해야 합니다." >&2; exit 1; }
id "$DEPLOY_USER" >/dev/null 2>&1 || { echo "$DEPLOY_USER 계정이 없습니다." >&2; exit 1; }

[[ "$1" == backend || -f "$BACKEND_ENV" ]] || { echo "통합 앱의 환경변수 파일이 없습니다: $BACKEND_ENV" >&2; exit 1; }

# 1. 배포 디렉터리
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 755 \
    "$DEPLOY_ROOT" "$DEPLOY_ROOT/releases" "$DEPLOY_ROOT/incoming" \
    "$DEPLOY_ROOT/shared" "$DEPLOY_ROOT/shared/venvs"
log "배포 디렉터리: $DEPLOY_ROOT"

# 2. 환경변수 파일 (기존 파일은 덮어쓰지 않는다)
ENV_FILE="$DEPLOY_ROOT/shared/.env"
if [[ -f "$ENV_FILE" ]]; then
    log "$ENV_FILE 이미 존재하여 유지"
elif [[ "$1" != backend ]]; then
    ln -s "$BACKEND_ENV" "$ENV_FILE"
    log "$ENV_FILE -> $BACKEND_ENV 연결"
else
    cat > "$ENV_FILE" <<'EOF'
# MariaDB 연결 설정 (backend/.env.example 참고)
DB_HOST=192.168.0.129
DB_PORT=3306
DB_NAME=
DB_USER=
DB_PASSWORD=
EOF
    log "$ENV_FILE 생성. DB 접속 정보를 직접 입력하세요."
fi
# 링크이면 원본(통합 앱의 .env)의 소유자와 권한을 같은 값으로 맞춘다.
chown "$DEPLOY_USER:$DEPLOY_USER" "$ENV_FILE"
chmod 600 "$ENV_FILE"

# 3. systemd 서비스
cat > "$UNIT_FILE" <<EOF
[Unit]
Description=OMNI FastAPI ${1}
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${DEPLOY_USER}
Group=${DEPLOY_USER}
WorkingDirectory=${DEPLOY_ROOT}/current
ExecStart=${DEPLOY_ROOT}/current/venv/bin/python -m uvicorn ${APP_MODULE} --host 0.0.0.0 --port ${APP_PORT}
Restart=always
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable "$SERVICE_NAME" >/dev/null 2>&1
log "systemd 서비스 등록: $UNIT_FILE"

# 4. 재시작 권한 (이 서비스 재시작만 허용)
SUDOERS_TMP="$(mktemp)"
cat > "$SUDOERS_TMP" <<EOF
${DEPLOY_USER} ALL=(root) NOPASSWD: /usr/bin/systemctl restart ${SERVICE_NAME}
EOF
visudo -cf "$SUDOERS_TMP" >/dev/null
install -o root -g root -m 440 "$SUDOERS_TMP" "$SUDOERS_FILE"
rm -f "$SUDOERS_TMP"
log "sudoers 등록: $SUDOERS_FILE"

# 5. 수동 실행 uvicorn 종료
if [[ "$STOP_LEGACY" == "1" ]]; then
    if pkill -f 'uvicorn main:app'; then
        log "수동 실행 uvicorn(main:app) 종료"
    else
        log "수동 실행 uvicorn 없음"
    fi
else
    log "수동 실행 uvicorn 은 종료하지 않음 (포트 ${APP_PORT} 충돌 시 배포 실패)"
fi

log "완료. Jenkins 배포 후 'systemctl status ${SERVICE_NAME}' 으로 확인하세요."
