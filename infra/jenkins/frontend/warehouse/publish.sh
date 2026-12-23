#!/usr/bin/env bash
set -Eeuo pipefail
ip=$1
release=$2
digest=$3
[[ "$release" =~ ^[a-f0-9]{40}-[0-9]+$ && "$digest" =~ ^[a-f0-9]{64}$ ]]
[[ "$ip" == 192.168.0.125 || "$ip" == 192.168.0.126 ]]
hostname -I | tr ' ' '\n' | grep -Fx -- "$ip"

# 가상 물류센터는 관리자 호스트의 /warehouse/ 하위 폴더다. 관리자 루트는 표시된 줄에서만 읽는다.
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
    candidate="$base/omni-warehouse-$release"
    if [[ -s "$candidate/manifest.sha256" ]]; then
        [[ -z "$stage" ]]
        stage=$candidate
    fi
done
[[ -n "$stage" && "$(realpath "$stage")" == "$stage" ]]
[[ -z "$(find "$stage" ! -type d ! -type f -print -quit)" ]]
cd "$stage"
echo "$digest  manifest.sha256" | sha256sum -c -
sha256sum --quiet -c manifest.sha256
# 목록에 없는 파일이 섞이면 중단한다.
[[ "$(find . -type f ! -name manifest.sha256 | wc -l)" == "$(wc -l < manifest.sha256)" ]]
grep -Fq "<!-- omni-warehouse $release -->" index.html

# 새 폴더를 완성한 뒤 이름만 바꿔 교체하고, 검증에 실패하면 이전 폴더로 되돌린다.
target="$root/warehouse"
next="$root/.warehouse-next-$release"
previous="$root/.warehouse-previous-$release"
[[ ! -e "$next" && ! -e "$previous" ]]
swapped=no
restore() {
    trap - ERR
    if [[ "$swapped" == yes ]]; then rm -rf -- "$target"; fi
    if [[ -d "$previous" ]]; then mv -T -- "$previous" "$target"; fi
    rm -rf -- "$next"
    echo "Warehouse rollback on $ip" >&2
    exit 1
}
trap restore ERR
mkdir "$next"
cp -R . "$next/"
rm -f -- "$next/manifest.sha256"
# 이미 열려 있는 화면이 요청할 수 있는 이전 해시 파일은 남겨 둔다.
if [[ -d "$target/assets" ]]; then
    while IFS= read -r -d '' file; do
        if [[ ! -e "$next/assets/$file" ]]; then cp -p -- "$target/assets/$file" "$next/assets/$file"; fi
    done < <(find "$target/assets" -maxdepth 1 -type f -printf '%f\0')
fi
chmod -R u=rwX,go=rX "$next"
if [[ -d "$target" ]]; then mv -T -- "$target" "$previous"; fi
mv -T -- "$next" "$target"
swapped=yes

# 없는 경로에도 관리자 HTML이 200으로 오므로 내용까지 비교한다.
verify() {
    curl --noproxy '*' -fsS --max-time 10 -H 'Host: admin.omni.o-r.kr' "http://127.0.0.1/warehouse/$1" | cmp - "$2"
}
verify '' index.html
while IFS= read -r -d '' file; do
    verify "$file" "$file"
done < <(find . -type f ! -name manifest.sha256 -printf '%P\0')
trap - ERR
cd /
rm -rf -- "$stage" "$previous"
