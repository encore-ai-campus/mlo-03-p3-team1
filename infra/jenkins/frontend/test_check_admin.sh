#!/usr/bin/env bash
# Stub curl to test release checks without touching either Nginx server.
set -euo pipefail
check=$(dirname "$0")/check_admin.sh
work=$(mktemp -d)
trap 'rm -f -- "$work/index.html"; rmdir "$work"' EXIT
export expected='<!-- omni-admin aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-42 -->'
export stale='<!-- omni-admin bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb-41 -->'
echo "$expected" > "$work/index.html"
curl() {
    local output=${!#}
    if [[ "$fault" == all || "${output##*/}" == "$fault" ]]; then
        echo "$stale" > "$output"
    else
        echo "$expected" > "$output"
    fi
}
export -f curl
export fault=none
bash "$check" "$work/index.html"
bash "$check"
for fault in all 125 126 public; do
    if bash "$check" "$work/index.html"; then
        echo "Accepted stale response: $fault" >&2
        exit 1
    fi
done
echo 'Admin release checks passed'
