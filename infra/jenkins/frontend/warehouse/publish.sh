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

# 중단된 빌드의 게시가 서버에서 아직 돌고 있을 수 있으므로 한 번에 하나만 실행한다.
exec 9<"$root"
flock -w 120 9

# 교체 상태는 폴더로만 판단하므로 어느 시점에 중단돼도 같은 방법으로 복구할 수 있다.
#   next:     준비 중인 새 버전
#   previous: 검증이 끝나지 않은 교체의 이전 버전 (첫 배포였다면 빈 폴더)
#   discard:  더 이상 필요 없는 폴더
target="$root/warehouse"
next="$root/.warehouse-next-$release"
previous="$root/.warehouse-previous-$release"
discard="$root/.warehouse-discard-$release"
recover() {
    local saved
    rm -rf -- "$root"/.warehouse-discard-*
    for saved in "$root"/.warehouse-previous-*; do
        [[ -d "$saved" ]] || continue
        if [[ -d "$target" ]]; then mv -T -- "$target" "$discard"; fi
        if [[ -n "$(ls -A "$saved")" ]]; then mv -T -- "$saved" "$target"; else rmdir -- "$saved"; fi
        echo "Warehouse restored from $saved" >&2
    done
    rm -rf -- "$root"/.warehouse-discard-* "$root"/.warehouse-next-*
}
# 지난 게시가 강제 종료됐다면 새 파일을 확인하기 전에 이전 버전부터 되돌린다.
recover
nginx -t
systemctl is-active --quiet nginx

stage=''
# 업로드 위치가 www 웹 루트여도 Nginx가 /omni-stage-로 시작하는 경로를 404로 막는다.
for base in "$HOME" /var/www/html; do
    candidate="$base/omni-stage-warehouse-$release"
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

# 새 폴더를 완성한 뒤 이름만 바꿔 교체하고, 검증에 실패하거나 중단 신호를 받으면 이전 버전으로 되돌린다.
restore() {
    trap - ERR
    trap '' TERM INT HUP PIPE
    recover
    echo "Warehouse rollback on $ip" >&2
    exit 1
}
trap restore ERR TERM INT HUP PIPE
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
if [[ -d "$target" ]]; then mv -T -- "$target" "$previous"; else mkdir "$previous"; fi
mv -T -- "$next" "$target"

# 없는 경로에도 관리자 HTML이 200으로 오므로 내용까지 비교한다.
verify() {
    curl --noproxy '*' -fsS --max-time 10 -H 'Host: admin.omni.o-r.kr' "http://127.0.0.1/warehouse/$1" | cmp - "$2"
}
verify '' index.html
while IFS= read -r -d '' file; do
    verify "$file" "$file"
done < <(find . -type f ! -name manifest.sha256 -printf '%P\0')
# 이름을 바꾸는 순간 새 버전이 확정된다. 이후 정리가 중단돼도 되돌리지 않는다.
mv -T -- "$previous" "$discard"
trap - ERR TERM INT HUP PIPE
cd /
rm -rf -- "$stage" "$discard"
