#!/usr/bin/env bash
set -Eeuo pipefail
ip=$1
release=$2
digest=$3
[[ "$release" =~ ^[a-f0-9]{40}-[0-9]+$ && "$digest" =~ ^[a-f0-9]{64}$ ]]
hostname -I | tr ' ' '\n' | grep -Fx -- "$ip"
case "$ip" in
    192.168.0.125) number='1 125' ;;
    192.168.0.126) number='2 126' ;;
    *) exit 1 ;;
esac

# Read only the explicitly marked admin root from the installed site.
mapfile -t roots < <(awk '$1 == "root" && $3 == "#" && $4 == "omni-admin" {sub(/;$/, "", $2); print $2}' /etc/nginx/sites-enabled/default)
[[ ${#roots[@]} == 1 ]]
root=${roots[0]}
[[ "$root" == /* && "$root" != / && -d "$root" && "$(realpath "$root")" == "$root" ]]
[[ "$root/" != /var/www/html/* && /var/www/html/ != "$root/"* ]]
[[ -z "$(find "$root" ! -type d ! -type f -print -quit)" ]]
nginx -t
systemctl is-active --quiet nginx

stage=''
for base in "$HOME" /var/www/html; do
    candidate="$base/omni-admin-$release"
    if [[ -s "$candidate/manifest.sha256" ]]; then
        [[ -z "$stage" ]]
        stage=$candidate
    fi
done
[[ -n "$stage" && "$(realpath "$stage")" == "$stage" ]]
[[ -z "$(find "$stage" ! -type d ! -type f -print -quit)" ]]
cd "$stage"
echo "$digest  manifest.sha256" | sha256sum -c -
sha256sum -c manifest.sha256
test -s index.html
grep -Fq "<!-- omni-admin $release -->" index.html

# The hashed assets stay available while the HTML entry point is replaced.
backup=$(mktemp -d)
for file in index.html server_number.txt; do
    if [[ -f "$root/$file" ]]; then cp -p "$root/$file" "$backup/"; fi
done
restore() {
    trap - ERR
    for file in index.html server_number.txt; do
        if [[ -f "$backup/$file" ]]; then
            cp -p "$backup/$file" "$root/$file"
        else
            rm -f -- "$root/$file"
        fi
    done
    echo "Admin rollback on $ip" >&2
    exit 1
}
trap restore ERR
mkdir -p "$root/assets"
cp -R assets/. "$root/assets/"
printf '%s\n' "$number" > "$root/server_number.txt"
install -m 0644 index.html "$root/.entry-$release"
mv -fT -- "$root/.entry-$release" "$root/index.html"
verify() {
    curl --noproxy '*' -fsS --max-time 10 -H 'Host: admin.omni.o-r.kr' "http://127.0.0.1/$1" | cmp - "$2"
}
for path in '' admin/network admin/analytics; do verify "$path" index.html; done
for file in assets/*; do verify "$file" "$file"; done
trap - ERR
cd /
rm -rf -- "$stage" "$backup"
