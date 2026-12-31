#!/usr/bin/env bash
# Jenkins(Publish Over SSH)가 전송한 백엔드 릴리스를 설치하고 서비스를 재시작한다.
# 배포 서버의 test 계정으로 실행되며, 헬스 체크에 실패하면 직전 릴리스로 되돌린다.
#
# 사용법: DEPLOY_ROOT=... SERVICE_NAME=... APP_PORT=... APP_MODULE=... bash deploy_backend.sh <RELEASE_ID>
#   네 값은 기본값이 없다. 하나라도 빠지거나 아래 표의 조합과 다르면 아무것도 바꾸지 않고 중단한다.
# 사전 준비: setup_backend_server.sh 를 서버에서 한 번 실행해야 한다.
set -Eeuo pipefail

RELEASE_ID="${1:?릴리스 ID를 인자로 전달해야 합니다.}"

log() {
    echo "[deploy $(hostname) $(date '+%F %T')] $*"
}

fail() {
    log "실패: $*" >&2
    exit 1
}

# 0. 배포 대상 검증: 다른 서비스의 폴더나 포트에 배포하지 않도록 허용한 조합인지 먼저 확인한다.
for name in DEPLOY_ROOT SERVICE_NAME APP_PORT APP_MODULE; do
    [[ -n "${!name:-}" ]] || fail "$name 값이 없습니다. 배포 대상을 모두 지정해야 합니다."
done
target="$SERVICE_NAME $DEPLOY_ROOT $APP_PORT $APP_MODULE"
# 허용 조합. Jenkinsfile, setup_backend_server.sh 의 값과 같아야 한다. (tests/test_deploy_targets.py 에서 확인)
# REQUIRED_PATHS: 배포 후 API 정의에 있어야 하는 주소. 이 서비스의 API가 빠진 채 배포되는 것을 막는다.
# SMOKE_PATH: 배포 후 200으로 응답해야 하는 조회 주소(선택). /health 로 드러나지 않는 실패를 전환 전에 찾는다.
SMOKE_PATH=""
case "$target" in
    "omni_backend /home/test/omni_backend 8000 app.main:app")
        REQUIRED_PATHS=(/api/v1/user/auth/login /api/v1/user/auth/checkout /api/v1/admin/inventory/receipts
                        /api/v1/admin/auth/login /api/v1/admin/auth/session /api/v1/admin/auth/logout) ;;
    "omni_search /home/test/omni_search 8001 services.search.main:app")
        REQUIRED_PATHS=(/api/v1/user/search/storefront/products /api/v1/user/search/products
                        /api/v1/user/search/stores /api/v1/user/search/faq)
        # 검색 색인이 코드와 맞지 않으면 /health 는 정상이어도 이 요청은 503이다. (q=크림)
        SMOKE_PATH="/api/v1/user/search/storefront/products?q=%ED%81%AC%EB%A6%BC&sort=source_reviews&page_size=1" ;;
    "omni_user /home/test/omni_user 8002 services.user.main:app")
        REQUIRED_PATHS=(/api/v1/user/auth/login /api/v1/user/auth/session
                        /api/v1/admin/auth/login /api/v1/admin/auth/session /api/v1/admin/auth/logout) ;;
    "omni_product /home/test/omni_product 8003 services.product.main:app")
        REQUIRED_PATHS=(/api/v1/user/products /api/v1/admin/products) ;;
    "omni_order /home/test/omni_order 8004 services.order.main:app")
        REQUIRED_PATHS=(/api/v1/user/auth/checkout /api/v1/admin/orders) ;;
    "omni_inventory /home/test/omni_inventory 8005 services.inventory.main:app")
        REQUIRED_PATHS=(/api/v1/admin/inventory/receipts /api/v1/user/products/stock) ;;
    *) fail "허용하지 않은 배포 대상 조합입니다: $target" ;;
esac
# systemd 에 등록된 실행 폴더, 앱, 포트도 같은 값인지 확인한다.
unit_command="$(systemctl show -p ExecStart --value "$SERVICE_NAME" 2>/dev/null || true)"
[[ "$unit_command" == *"argv[]=$DEPLOY_ROOT/current/venv/bin/python -m uvicorn $APP_MODULE --host 0.0.0.0 --port $APP_PORT ;"* ]] \
    || fail "systemd 서비스 $SERVICE_NAME 의 실행 명령이 배포 대상과 다릅니다: ${unit_command:-등록되지 않음}"

PYTHON_BIN="${PYTHON_BIN:-/usr/bin/python3.14}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:${APP_PORT}/health}"
HEALTH_RETRIES="${HEALTH_RETRIES:-30}"
KEEP_RELEASES="${KEEP_RELEASES:-5}"

INCOMING_DIR="$DEPLOY_ROOT/incoming/$RELEASE_ID"
RELEASES_DIR="$DEPLOY_ROOT/releases"
RELEASE_DIR="$RELEASES_DIR/$RELEASE_ID"
SHARED_DIR="$DEPLOY_ROOT/shared"
VENVS_DIR="$SHARED_DIR/venvs"
CURRENT_LINK="$DEPLOY_ROOT/current"
ARCHIVE="$INCOMING_DIR/backend_release.tar.gz"

# 공백을 뺀 커밋 번호. 파일이 없으면 빈 값이다.
read_revision() {
    if [[ -f "$1" ]]; then tr -d '[:space:]' <"$1"; fi
}

switch_current() {
    ln -sfn "$1" "$DEPLOY_ROOT/current.tmp"
    mv -Tf "$DEPLOY_ROOT/current.tmp" "$CURRENT_LINK"
}

restart_service() {
    sudo -n /usr/bin/systemctl restart "$SERVICE_NAME" 9>&-
}

# 헬스 체크 응답이 정상이고, 포트를 연 프로세스가 systemd 서비스인지 확인한다.
# 수동으로 띄운 다른 uvicorn이 응답해서 성공으로 오인하는 것을 막는다.
check_health() {
    local i main_pid
    for ((i = 1; i <= HEALTH_RETRIES; i++)); do
        sleep 1
        systemctl is-active --quiet "$SERVICE_NAME" || continue
        curl -fsS -m 2 "$HEALTH_URL" >/dev/null 2>&1 || continue
        main_pid="$(systemctl show -p MainPID --value "$SERVICE_NAME")"
        if ss -ltnpH "sport = :$APP_PORT" | grep -q "pid=${main_pid},"; then
            log "헬스 체크 성공 (${i}초, PID ${main_pid})"
            return 0
        fi
    done
    return 1
}

# 실행 중인 앱이 릴리스 폴더($1)의 앱과 같은지 확인한다. 배포와 롤백 모두 이 검사를 통과해야 성공이다.
# 통합 앱에는 모든 서비스의 주소가 있으므로, 필요한 주소가 있는지만 보지 않고 (HTTP 메서드, 주소) 목록 전체를 비교한다.
check_api() {
    local release="$1" revision reply spec path
    revision="$(read_revision "$release/REVISION")"
    [[ -n "$revision" ]] || { log "$release 에 커밋 정보(REVISION)가 없어 실행 중인 버전을 확인할 수 없습니다."; return 1; }
    reply="$(curl -sS -m 5 -w '\n%{http_code}' "$HEALTH_URL")" || { log "/health 를 읽지 못했습니다."; return 1; }
    [[ "${reply##*$'\n'}" == 200 ]] || { log "/health 의 HTTP 상태가 200이 아닙니다: ${reply##*$'\n'}"; return 1; }
    spec="$(curl -fsS -m 15 "http://127.0.0.1:${APP_PORT}/openapi.json")" || { log "API 정의(openapi.json)를 읽지 못했습니다."; return 1; }
    # 필요한 주소는 새 릴리스에서만 확인한다. 직전 릴리스는 그 주소가 생기기 전 버전일 수 있어 아래의 목록 비교로 확인한다.
    if [[ "$release" == "$RELEASE_DIR" ]]; then
        for path in "${REQUIRED_PATHS[@]}"; do
            [[ "$spec" == *"\"$path\""* ]] || { log "API 정의에 $path 가 없습니다."; return 1; }
        done
    fi
    (cd "$release" && HEALTH="${reply%$'\n'*}" ./venv/bin/python -c '
import json, os, sys
from importlib import import_module

def parse(name, text):
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    if not isinstance(value, dict):
        sys.exit(f"{name} 응답이 올바른 JSON이 아닙니다.")
    return value

def operations(spec):
    methods = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
    return {f"{method.upper()} {path}" for path, item in spec["paths"].items() for method in item if method in methods}

target, revision = sys.argv[1:]
health = parse("/health", os.environ["HEALTH"])
if health.get("status") != "ok":
    sys.exit("/health 의 status 가 ok 가 아닙니다: {}".format(health.get("status")))
if health.get("revision") != revision:
    sys.exit("실행 중인 앱의 커밋({})이 릴리스의 커밋({})과 다릅니다.".format(health.get("revision"), revision))
served = operations(parse("openapi.json", sys.stdin.read()))
module, name = target.split(":")
expected = operations(getattr(import_module(module), name).openapi())
if expected != served:
    sys.exit(f"릴리스에 없는 API: {sorted(served - expected)[:5]}, 실행 중인 앱에 없는 API: {sorted(expected - served)[:5]}")
' "$APP_MODULE" "$revision" <<<"$spec") || { log "실행 중인 앱이 $release 의 $APP_MODULE 과 다릅니다."; return 1; }
    log "API 확인 성공: 커밋 $revision, $APP_MODULE 의 API와 모두 일치"
}

# 서비스에 SMOKE_PATH 가 있으면 실제 요청까지 확인한다. 직전 릴리스는 이 주소를 지원하지 않을 수 있어 새 릴리스에만 쓴다.
check_smoke() {
    [[ -n "$SMOKE_PATH" ]] || return 0
    curl -fsS -m 15 -o /dev/null "http://127.0.0.1:${APP_PORT}${SMOKE_PATH}" \
        || { log "실제 요청이 실패했습니다: $SMOKE_PATH"; return 1; }
    log "실제 요청 확인 성공: $SMOKE_PATH"
}

# 1. 사전 점검
[[ -f "$ARCHIVE" ]] || fail "배포 파일이 없습니다: $ARCHIVE"
[[ -f "$SHARED_DIR/.env" ]] || fail "$SHARED_DIR/.env 가 없습니다. setup_backend_server.sh 를 먼저 실행하세요."
[[ -x "$PYTHON_BIN" ]] || fail "Python 실행 파일이 없습니다: $PYTHON_BIN"
# sudo -l <명령> 은 비밀번호가 필요한 규칙도 허용으로 답하므로 NOPASSWD 규칙을 직접 확인한다.
sudo -n -l 2>/dev/null | grep -qF "NOPASSWD: /usr/bin/systemctl restart $SERVICE_NAME" \
    || fail "$SERVICE_NAME 재시작 sudo 권한(NOPASSWD)이 없습니다. setup_backend_server.sh 를 먼저 실행하세요."

mkdir -p "$RELEASES_DIR" "$VENVS_DIR"
exec 9>"$DEPLOY_ROOT/.deploy.lock"
flock -n 9 || fail "다른 배포가 진행 중입니다."

# 끝날 때 서버의 상태를 남긴다. 배포가 실패하면 Jenkins가 읽어 Discord 알림에 수동 조치가 필요한지 넣는다.
# unchanged: 기존 서비스를 바꾸지 않음, restored: 되돌린 앱까지 확인함, unverified: 확인하지 못함, deployed: 배포 성공
deploy_result=unchanged
trap 'echo "$RELEASE_ID $deploy_result" >"$DEPLOY_ROOT/.deploy_result" || true' EXIT

log "$SERVICE_NAME(포트 $APP_PORT) 릴리스 $RELEASE_ID 배포 시작"
log "커밋: 현재 $(cat "$CURRENT_LINK/REVISION" 2>/dev/null || echo 없음) -> 배포 $(cat "$INCOMING_DIR/REVISION" 2>/dev/null || echo unknown)"
revision="$(read_revision "$INCOMING_DIR/REVISION")"
[[ -n "$revision" ]] || fail "배포 파일에 커밋 정보(REVISION)가 없습니다. 현재 서비스는 변경하지 않았습니다."

# 2. 릴리스 디렉터리 생성
rm -rf "$RELEASE_DIR"
mkdir -p "$RELEASE_DIR"
tar -xzf "$ARCHIVE" -C "$RELEASE_DIR"
cp "$INCOMING_DIR/REVISION" "$RELEASE_DIR/REVISION" && [[ "$(read_revision "$RELEASE_DIR/REVISION")" == "$revision" ]] \
    || fail "커밋 정보(REVISION)를 복사하지 못했습니다. 현재 서비스는 변경하지 않았습니다."
ln -sfn "$SHARED_DIR/.env" "$RELEASE_DIR/.env"
[[ -f "$RELEASE_DIR/requirements.txt" ]] || fail "requirements.txt 가 배포 파일에 없습니다."

# 3. 가상환경 준비: requirements.txt 와 Python 버전이 같으면 기존 가상환경을 재사용한다.
req_hash="$({ cat "$RELEASE_DIR/requirements.txt"; "$PYTHON_BIN" --version; } | sha256sum | cut -c1-16)"
venv_dir="$VENVS_DIR/$req_hash"
if [[ ! -f "$venv_dir/.complete" ]]; then
    log "가상환경 생성: $venv_dir"
    rm -rf "$venv_dir"
    "$PYTHON_BIN" -m venv "$venv_dir"
    "$venv_dir/bin/python" -m pip install --quiet --disable-pip-version-check \
        -r "$RELEASE_DIR/requirements.txt"
    touch "$venv_dir/.complete"
else
    log "가상환경 재사용: $venv_dir"
fi
ln -sfn "$venv_dir" "$RELEASE_DIR/venv"

# 4. 전환 전 앱 import 검사
(cd "$RELEASE_DIR" && ./venv/bin/python -c "import ${APP_MODULE%%:*}") \
    || fail "$APP_MODULE import 에 실패했습니다. 현재 서비스는 변경하지 않았습니다."
# 숫자가 아닌 값처럼 잘못된 .env 는 /health 로 드러나지 않으므로 재시작하기 전에 찾는다.
(cd "$RELEASE_DIR" && ./venv/bin/python -m scripts.check_settings) \
    || fail ".env 설정이 잘못되었습니다. 현재 서비스는 변경하지 않았습니다."

# 5. 전환 및 재시작
previous_release=""
[[ -L "$CURRENT_LINK" ]] && previous_release="$(readlink -f "$CURRENT_LINK")"
deploy_result=unverified
switch_current "$RELEASE_DIR"
log "current -> $RELEASE_DIR, 서비스 재시작"

# 재시작 명령이 실패해도 set -e 로 끝나지 않고 롤백하도록 조건문 안에서 실행한다.
if ! { restart_service && check_health && check_api "$RELEASE_DIR" && check_smoke; }; then
    log "재시작, 헬스 체크 또는 API 확인 실패. 최근 서비스 로그:"
    journalctl -u "$SERVICE_NAME" -n 30 --no-pager 2>/dev/null || true
    if [[ -n "$previous_release" && -d "$previous_release" && "$previous_release" != "$RELEASE_DIR" ]]; then
        log "직전 릴리스로 롤백: $previous_release"
        switch_current "$previous_release"
        if restart_service && check_health && check_api "$previous_release"; then
            deploy_result=restored
            log "롤백 완료"
        else
            log "복구 미확인: 직전 릴리스가 정상 실행 중인지 확인하지 못했습니다. 서버를 직접 확인하세요."
        fi
    else
        log "복구 미확인: 되돌릴 직전 릴리스가 없습니다. 서버를 직접 확인하세요."
    fi
    fail "릴리스 $RELEASE_ID 배포 실패"
fi

deploy_result=deployed

# 6. 정리: 전송 파일, 오래된 릴리스, 사용하지 않는 가상환경
shopt -s nullglob
rm -rf "$INCOMING_DIR"

current_release="$(readlink -f "$CURRENT_LINK")"
mapfile -t old_releases < <(
    find "$RELEASES_DIR" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' \
        | sort -rn | tail -n +"$((KEEP_RELEASES + 1))" | cut -d' ' -f2-
)
for dir in "${old_releases[@]}"; do
    [[ "$dir" == "$current_release" || "$dir" == "$previous_release" ]] && continue
    rm -rf "$dir"
done

for venv in "$VENVS_DIR"/*/; do
    venv="${venv%/}"
    in_use=false
    for link in "$RELEASES_DIR"/*/venv; do
        [[ "$(readlink -f "$link")" == "$venv" ]] && in_use=true && break
    done
    [[ "$in_use" == true ]] || rm -rf "$venv"
done

log "릴리스 $RELEASE_ID 배포 완료"
