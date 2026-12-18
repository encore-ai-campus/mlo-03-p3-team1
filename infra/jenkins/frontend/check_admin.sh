#!/usr/bin/env bash
# Both names use the same HAProxy backend. Do not switch www onto a stale admin.
set -euo pipefail
host=admin.omni.o-r.kr
temp=$(mktemp -d)
trap 'rm -f -- "$temp/125" "$temp/126" "$temp/public"; rmdir "$temp"' EXIT
for suffix in 125 126; do
    curl --noproxy '*' -fsS --max-time 10 -H "Host: $host" "http://192.168.0.$suffix/" -o "$temp/$suffix"
    grep -Eq '<!-- omni-admin [a-f0-9]{40}-[0-9]+ -->' "$temp/$suffix"
done
cmp "$temp/125" "$temp/126"
# A matching pair can still be stale. Jenkins supplies this build's marked HTML.
if (( $# )); then
    cmp "$1" "$temp/125"
fi
curl --noproxy '*' -fsS --max-time 10 "https://$host/" -o "$temp/public"
cmp "$temp/125" "$temp/public"
