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
    if [[ "${fail:-}" == yes && "$path" == *.glb ]]; then return 22; fi
    if [[ "$path" == */ ]]; then path+=index.html; fi
    if [[ -f "$test_site/$path" ]]; then cat "$test_site/$path"; else cat "$test_site/index.html"; fi
}
export -f hostname nginx systemctl curl
publish() {
    local release="0000000000000000000000000000000000000000-$1"
    local stage="$work/omni-warehouse-$release"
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
echo 'Warehouse publish and rollback passed'
