#!/usr/bin/env bash
# Run only in a temporary tree. Stub the host, Nginx and the local HTTP responses.
set -euo pipefail
script=$(dirname "$0")/publish.sh
work=$(mktemp -d "$PWD/.warehouse-test.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
export HOME=$work TMPDIR=$work
export test_site="$work/site"
mkdir "$test_site"
echo 'admin entry' > "$test_site/index.html"
printf 'root %s; # omni-admin\n' "$test_site" > "$work/default"
sed -e "s|/etc/nginx/sites-enabled/default|$work/default|g" \
    -e "s|/var/www/html|$work/www|g" "$script" > "$work/run.sh"
hostname() { echo 192.168.0.125; }
nginx() { return 0; }
systemctl() { return 0; }
# Nginx의 try_files처럼 없는 경로에는 관리자 index.html을 돌려준다.
curl() {
    local path=${!#}
    path=${path#http://127.0.0.1/}
    if [[ "$path" == *.glb ]]; then interrupt verify; fi
    if [[ "${fail:-}" == yes && "$path" == *.glb ]]; then return 22; fi
    if [[ "$path" == */ ]]; then path+=index.html; fi
    if [[ -f "$test_site/$path" ]]; then cat "$test_site/$path"; else cat "$test_site/index.html"; fi
}
# die=<신호>@<지점>이면 그 지점에서 게시 스크립트를 중단한다.
interrupt() { if [[ "${die:-}" == *"@$1" ]]; then kill -"${die%@*}" $$; fi; }
mv() {
    command mv "$@" || return
    case "${!#}" in
        */.warehouse-previous-*) interrupt backup ;;
        */warehouse) interrupt swap ;;
        */.warehouse-discard-*) interrupt commit ;;
    esac
}
mkdir() {
    command mkdir "$@" || return
    case "${!#}" in
        */.warehouse-next-*) interrupt next ;;
        */.warehouse-previous-*) interrupt backup ;;
    esac
}
# Git Bash에는 flock이 없다. 잠금 실패는 busy=yes로 흉내 낸다.
flock() { [[ "${busy:-}" != yes ]]; }
export -f hostname nginx systemctl curl interrupt mv mkdir flock
publish() {
    local release="0000000000000000000000000000000000000000-$1"
    local stage="$work/omni-stage-warehouse-$release"
    mkdir -p "$stage/assets" "$stage/kit/building"
    echo "<!-- omni-warehouse $release -->" > "$stage/index.html"
    echo "$1" > "$stage/assets/test-$1.js"
    echo "$1" > "$stage/kit/building/floor.glb"
    (cd "$stage" && find . -type f ! -name manifest.sha256 -print0 | sort -z | xargs -0 sha256sum > "$work/manifest" && mv "$work/manifest" manifest.sha256)
    if [[ "${2:-}" == corrupt ]]; then echo broken > "$stage/kit/building/floor.glb"; fi
    if [[ "${2:-}" == unlisted ]]; then echo extra > "$stage/extra.txt"; fi
    bash "$work/run.sh" 192.168.0.125 "$release" "$(sha256sum "$stage/manifest.sha256" | cut -d ' ' -f1)"
}
live() {
    grep -q -- "-$1 -->" "$test_site/warehouse/index.html"
    [[ "$(cat "$test_site/warehouse/kit/building/floor.glb")" == "$1" ]]
    # 임시·백업 폴더가 웹 루트에 남지 않고 관리자 화면도 그대로여야 한다.
    [[ "$(ls -A "$test_site")" == $'index.html\nwarehouse' ]]
    grep -qx 'admin entry' "$test_site/index.html"
}
must_fail() { if publish "$@"; then echo "Accepted bad release: $*" >&2; exit 1; fi; }

# 첫 배포가 실패하면 warehouse 폴더를 남기지 않는다.
export fail=yes
must_fail 1
[[ "$(ls -A "$test_site")" == index.html ]]
export fail=no
publish 2
live 2
publish 3
live 3
# 열려 있는 화면이 이전 해시 파일을 계속 받을 수 있어야 한다.
test -f "$test_site/warehouse/assets/test-2.js"
test ! -e "$test_site/warehouse/manifest.sha256"
export fail=yes
must_fail 4
live 3
test ! -e "$test_site/warehouse/assets/test-4.js"
export fail=no
must_fail 5 corrupt
live 3
must_fail 6 unlisted
live 3

# 신호를 받으면 어느 단계에서든 스스로 이전 버전으로 되돌린다.
release=10
for signal in TERM INT HUP; do
    for point in next backup swap verify; do
        export die="$signal@$point"
        must_fail $((release++))
        export die=
        live 3
    done
done
# 강제 종료되면 다음 배포가 시작될 때 복구한다. 그 배포가 실패해도 이전 버전이 남아야 한다.
for point in next backup swap verify; do
    export die="KILL@$point"
    must_fail $((release++))
    export die=
    must_fail $((release++)) corrupt
    live 3
done
# 다른 게시가 아직 실행 중이면 그 상태를 건드리지 않는다.
export die=KILL@backup
must_fail 40
export die= busy=yes
before=$(ls -A "$test_site")
must_fail 41
[[ "$(ls -A "$test_site")" == "$before" ]]
export busy=
publish 42
live 42
# 검증이 끝난 뒤 정리하다 강제 종료되면 새 버전을 유지한다.
export die=KILL@commit
must_fail 43
export die=
must_fail 44 corrupt
live 43
# 첫 배포가 중단되면 검증하지 못한 폴더를 남기지 않는다.
rm -rf -- "$test_site/warehouse"
for signal in TERM KILL; do
    for point in next backup swap verify; do
        export die="$signal@$point"
        must_fail $((release++))
        export die=
        if [[ "$signal" == KILL ]]; then must_fail $((release++)) corrupt; fi
        [[ "$(ls -A "$test_site")" == index.html ]]
    done
done
publish 90
live 90
echo 'Warehouse publish and rollback passed'
