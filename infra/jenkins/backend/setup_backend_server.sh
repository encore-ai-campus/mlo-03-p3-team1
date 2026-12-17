#!/usr/bin/env bash
# FastAPI 서버(192.168.0.127, 192.168.0.128)에서 Jenkins 자동 배포를 받기 위한 최초 1회 설정.
#
# 사용법: sudo bash setup_backend_server.sh
#
# 수행 내용
#   1. /home/test/omni_backend 배포 디렉터리 생성
#   2. shared/.env 생성 (없을 때만, 값은 직접 입력)
#   3. systemd 서비스 omni_backend 등록 (부팅 시 자동 시작)
#   4. test 계정이 omni_backend 서비스만 비밀번호 없이 재시작하도록 sudoers 등록
#   5. 수동으로 실행 중인 uvicorn(main:app) 종료 (STOP_LEGACY=0 이면 건너뜀)
#
# 서비스는 첫 Jenkins 배포 때 시작된다. 5번 이후 첫 배포 전까지 해당 서버는 응답하지 않는다.
set -Eeuo pipefail

DEPLOY_USER="${DEPLOY_USER:-test}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/home/${DEPLOY_USER}/omni_backend}"
SERVICE_NAME="${SERVICE_NAME:-omni_backend}"
APP_PORT="${APP_PORT:-8000}"
STOP_LEGACY="${STOP_LEGACY:-1}"

UNIT_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
SUDOERS_FILE="/etc/sudoers.d/${SERVICE_NAME}"

log() {
    echo "[setup $(hostname)] $*"
}

[[ "$(id -u)" -eq 0 ]] || { echo "sudo 로 실행해야 합니다." >&2; exit 1; }
id "$DEPLOY_USER" >/dev/null 2>&1 || { echo "$DEPLOY_USER 계정이 없습니다." >&2; exit 1; }

# 1. 배포 디렉터리
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 755 \
    "$DEPLOY_ROOT" "$DEPLOY_ROOT/releases" "$DEPLOY_ROOT/incoming" \
    "$DEPLOY_ROOT/shared" "$DEPLOY_ROOT/shared/venvs"
log "배포 디렉터리: $DEPLOY_ROOT"

# 2. 환경변수 파일 (기존 파일은 덮어쓰지 않는다)
ENV_FILE="$DEPLOY_ROOT/shared/.env"
if [[ ! -f "$ENV_FILE" ]]; then
    cat > "$ENV_FILE" <<'EOF'
# MariaDB 연결 설정 (backend/.env.example 참고)
DB_HOST=192.168.0.129
DB_PORT=3306
DB_NAME=
DB_USER=
DB_PASSWORD=
EOF
    log "$ENV_FILE 생성. DB 접속 정보를 직접 입력하세요."
else
    log "$ENV_FILE 이미 존재하여 유지"
fi
chown "$DEPLOY_USER:$DEPLOY_USER" "$ENV_FILE"
chmod 600 "$ENV_FILE"

# 3. systemd 서비스
cat > "$UNIT_FILE" <<EOF
[Unit]
Description=OMNI FastAPI backend
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${DEPLOY_USER}
Group=${DEPLOY_USER}
WorkingDirectory=${DEPLOY_ROOT}/current
ExecStart=${DEPLOY_ROOT}/current/venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port ${APP_PORT}
Restart=always
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable "$SERVICE_NAME" >/dev/null 2>&1
log "systemd 서비스 등록: $UNIT_FILE"

# 4. 재시작 권한 (omni_backend 재시작만 허용)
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
    log "STOP_LEGACY=0: 수동 실행 uvicorn 유지 (포트 ${APP_PORT} 충돌 시 배포 실패)"
fi

log "완료. Jenkins 배포 후 'systemctl status ${SERVICE_NAME}' 으로 확인하세요."
