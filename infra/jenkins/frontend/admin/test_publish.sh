#!/usr/bin/env bash
# Run only in a temporary tree. Stub the host, Nginx and the local HTTP responses.
set -euo pipefail
script=$(dirname "$0")/publish.sh
work=$(mktemp -d "$PWD/.admin-test.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
export HOME=$work TMPDIR=$work
export test_site="$work/site"
mkdir "$test_site"
printf 'root %s; # omni-admin\n' "$test_site" > "$work/default"
sed -e "s|/etc/nginx/sites-enabled/default|$work/default|g" \
    -e "s|/var/www/html|$work/www|g" "$script" > "$work/run.sh"
hostname() { echo 192.168.0.125; }
nginx() { return 0; }
systemctl() { return 0; }
curl() {
    local path=${!#}
    path=${path#http://127.0.0.1/}
    case "$path" in
        admin/analytics) if [[ "${fail:-}" == yes ]]; then return 22; fi ;;
        assets/*) cat "$test_site/$path"; return ;;
    esac
    cat "$test_site/index.html"
}
export -f hostname nginx systemctl curl
publish() {
    local release="0000000000000000000000000000000000000000-$1"
    local stage="$work/omni-admin-$release"
    mkdir -p "$stage/assets"
    echo "<!-- omni-admin $release -->" > "$stage/index.html"
    echo "$1" > "$stage/assets/test-$1.js"
    (cd "$stage" && sha256sum index.html assets/* > manifest.sha256)
    bash "$work/run.sh" 192.168.0.125 "$release" "$(sha256sum "$stage/manifest.sha256" | cut -d ' ' -f1)"
}
publish 1
grep -q '1 125' "$test_site/server_number.txt"
grep -q -- '-1 -->' "$test_site/index.html"
export fail=yes
if publish 2; then exit 1; fi
grep -q -- '-1 -->' "$test_site/index.html"
echo 'Admin publish and rollback passed'
