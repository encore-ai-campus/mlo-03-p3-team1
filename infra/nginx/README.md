# OMNI 도메인별 Nginx 운영 절차

## 확인한 구성

| 항목 | 현재 환경과 분리 후 동작 |
| --- | --- |
| HTTPS 진입점 | 192.168.0.124의 HAProxy 2.8, `/etc/haproxy/haproxy.cfg`의 `frontend webserver` |
| 사용자 | `www.omni.o-r.kr` → `nginx-server` → `/var/www/html` |
| 관리자 | `admin.omni.o-r.kr` → 같은 `nginx-server` → 두 서버에서 동일하게 정한 별도 문서 루트 |
| API | 두 도메인의 `/api/` → 기존 `fastapi-server`. `/stats` 규칙도 유지 |
| Blue / Green | Nginx-01 192.168.0.125:80 / Nginx-02 192.168.0.126:80 |
| Nginx | Blue에서 확인한 Ubuntu Nginx 1.24, `/etc/nginx/nginx.conf` → `/etc/nginx/sites-enabled/default` → `/etc/nginx/sites-available/default` |
| 인증서 | HAProxy `bind 192.168.0.124:443 ssl crt /etc/haproxy/certs/app.pem`. 점검 시 SAN에 www만 포함 |

HAProxy가 HTTP를 HTTPS로 리다이렉트하고 TLS를 종료한다. HTTP로 전달된 Host를 Nginx가 구분한다. 두 Nginx에서 TLS를 다시 설정하거나 HTTPS 강제 이동을 추가하면 안 된다. 기존 IP 기반 상태 점검은 사용자 기본 서버로 연결한다. Nginx에 직접 도달하는 API 경로는 SPA 대신 404를 반환한다. API 검증은 HAProxy로 수행한다.

## 1. 분리 빌드와 로컬 검증

저장소 루트에서 실행한다. 운영 설정을 바꾸지 않는다.

```sh
(cd frontend/shop && npm ci && npm test)
(cd frontend/admin && npm ci && npm test)
python3 infra/jenkins/frontend/test_labels.py
bash infra/jenkins/frontend/admin/test_publish.sh
python3 infra/nginx/test_virtual_hosts.py -v
```

마지막 테스트는 로컬 Nginx 바이너리가 필요하다. PATH에 없다면 `NGINX_BIN`으로 실행 파일을 지정한다. 임시 디렉터리와 OS가 배정하는 루프백 포트로 실제 두 Host 헤더를 검사한다. 운영 설정과 서비스는 건드리지 않는다.

- `frontend/shop/dist/`에는 사용자 쇼핑몰, `frontend/admin/dist/`에는 관리자 앱만 포함된다. 두 앱 모두 최상위 `/assets/`를 각자 사용한다.
- 관리자 도메인의 `/`와 `/admin`은 Vue가 `/admin/network`로 연결한다. `/admin/analytics`와 거점 쿼리도 유지한다.
- 2026-12-22 #110부터 쇼핑몰과 관리자는 독립 앱이라 통합 빌드가 없다. www에는 쇼핑몰만 배포되므로 www의 `/admin` 경로는 아래 `--legacy redirect`나 `block`으로 처리한다.

## 2. 인증서 발급 전 Nginx 준비

운영 변경 승인을 받은 뒤 대기 서버부터 진행한다. `python3 infra/jenkins/frontend/inactive_color.py`로 대기 색상을 매번 확인한다. Green의 활성 설정과 배포 루트도 아래 명령으로 대조한다. 다른 사이트나 설정이 있으면 덮어쓰지 말고 해당 차이를 먼저 반영한다.

```sh
sudo nginx -t
sudo nginx -T 2>&1 | grep -E 'configuration file|listen |server_name |root |try_files|proxy_pass'
readlink -f /etc/nginx/sites-enabled/default
ls -ld /var/www/html
```

두 서버의 동일한 위치에 확정된 **관리자 전용** 디렉터리를 사용한다. `/var/www/html`의 내부나 상위 경로, 다른 앱의 디렉터리, 심볼릭 링크는 사용하지 않는다. 저장소에서 `infra/nginx/render.py`와 `omni.conf.template`을 함께 각 서버의 작업 디렉터리에 복사한 뒤 그 디렉터리에서 아래 명령을 실행한다. 템플릿 원본을 Nginx에 직접 넣지 않는다.

```bash
set -eu
read -r -p '확정한 관리자 문서 루트 절대 경로: ' ADMIN_ROOT
export ADMIN_ROOT
site=/etc/nginx/sites-available/default
test "$(readlink -f /etc/nginx/sites-enabled/default)" = "$site"
test "$(realpath -m "$ADMIN_ROOT")" = "$ADMIN_ROOT"
candidate=$(mktemp)
read -r -p '이 서버의 배포 색상 (blue / green): ' COLOR
python3 render.py --admin-root "$ADMIN_ROOT" --legacy keep --color "$COLOR" > "$candidate"
sudo diff -u "$site" "$candidate" || test "$?" = 1
```

차이를 검토한 뒤 같은 셸에서 적용한다. 기존 문서 루트가 없을 때만 생성한다. 사용 중인 설정을 백업해 두며 `sites-enabled` 안에는 백업을 만들지 않는다.

```bash
test -d "$ADMIN_ROOT" || sudo install -d -m 0755 "$ADMIN_ROOT"
backup=$(sudo mktemp /etc/nginx/omni-backup.XXXXXXXX)
sudo cp -p "$site" "$backup"
echo "복구 파일 $backup"
sudo install -m 0644 "$candidate" "$site"
if ! sudo nginx -t || ! sudo systemctl reload nginx; then
    sudo cp -p "$backup" "$site"
    sudo nginx -t && sudo systemctl reload nginx
    exit 1
fi
sudo systemctl is-active nginx
```

두 번째 서버에서도 동일하게 진행한다. 관리자 파일을 배포하기 전에는 해당 Host에서 관리자 화면이 열리지 않는다. 기존 `www/admin`은 통합 빌드와 `keep`으로 유지된다.

### 상품 상세 이미지

쇼핑몰은 HTTPS로 `/product-detail-images/<파일명>`을 요청한다. Nginx는 Blue에서 `192.168.0.125:9000`, Green에서 `192.168.0.126:9000`의 같은 이름의 MinIO 버킷으로 요청을 전달한다. 서버별 렌더링에 `--color blue` 또는 `--color green`을 넣는다.

두 버킷에 ZIP의 PNG 101개를 원래 파일명으로 적재한다. 상품 1번은 `product_001_detail_1.png`, `product_001_detail_2.png`를 순서대로 사용하고, 상품 2~100번은 `product_NNN_detail.png`를 사용한다. 버킷 정책은 상품 PNG의 익명 `s3:GetObject`만 허용한다.

상품 상세 데이터는 [MongoDB 단독 조회 설정](../../backend/README.md#쇼핑몰-상품-상세-조회)을 사용한다. 각 백엔드의 `MONGO_DETAIL_COLLECTION`에는 상세 문서가 적재된 컬렉션을 지정한다. 적용 후 각 Nginx에서 `Host: www.omni.o-r.kr`로 `/product-detail-images/product_001_detail_1.png`를 요청해 `200`과 `image/png`를 확인한다. 쇼핑몰에서 상품 1번의 이미지 두 장과 상품 100번의 이미지 한 장을 확인한다.

## 3. 관리자 앱만 배포

- Jenkins에 별도 Pipeline script from SCM 작업을 등록한다. 기존 프론트와 같은 저장소의 `*/main`, Script Path는 `infra/jenkins/frontend/admin/Jenkinsfile`이다. 관리자 작업은 수동 실행하며 기존 www 웹훅과 별개다.
- 기존 Publish Over SSH 대상 `mlo-01-nginx-blue`, `mlo-01-nginx-green`과 동일한 권한 및 전송 기준 경로를 사용한다. SSH 접속 정보는 Jenkins에서 관리한다. 해당 작업은 두 서버의 활성 설정에 표시된 `# omni-admin` 루트를 읽고 같은 관리자 빌드를 대기 → 활성 순서로 게시한다. 루트 표시 주석을 지우지 않는다.
- 관리자 작업은 HAProxy를 변경하지 않는다. HTML 교체 전에 정적 파일을 복사하고 교체 후 SPA와 자산을 확인한다. 실패 시 해당 서버의 이전 진입 HTML과 서버 번호를 복구한다. 두 번째 서버에서 실패하면 첫 번째 서버는 새 버전일 수 있으므로 양쪽 검증 전까지 사용자 트래픽을 전환하지 않는다. 관리자 작업을 재실행해 버전을 맞춘다.
- 최초 적용 전 기존 관리자 파일이 있으면 별도 백업한다. Jenkins의 사용자 배포 및 관리자 배포가 겹치지 않게 실행한다. 활성 서버는 두 도메인이 공유한다. 앱 파일과 배포 작업은 독립적이지만 도메인별로 서로 다른 색상을 활성화하지는 않는다.

인증서 발급 전에도 각 Nginx에서 다음 검증이 가능하다.

```bash
set -euo pipefail
for ip in 192.168.0.125 192.168.0.126; do
  for host in www.omni.o-r.kr admin.omni.o-r.kr; do
    curl --noproxy '*' -fsS -H "Host: $host" "http://$ip/server_number.txt"
    curl --noproxy '*' -fsS -H "Host: $host" "http://$ip/" | grep -E 'src="/assets/|<!-- omni'
  done
  for path in / /admin/network /admin/analytics; do
    curl --noproxy '*' -fsS -H 'Host: admin.omni.o-r.kr' "http://$ip$path" | sha256sum
  done
done
```

125는 `1 125`, 126은 `2 126`이 정상이다. 두 관리자 서버의 세 경로 모두 같은 HTML 해시와 `omni-admin` 릴리스를 반환해야 한다. 사용자 HTML은 관리자와 달라야 한다.

## 4. DNS 및 TLS

점검 환경에서 www의 A 레코드는 192.168.0.124이며 admin은 NXDOMAIN이었다. 같은 내부 DNS 영역에서 admin A를 192.168.0.124로 등록하거나 www를 가리키는 CNAME 하나를 사용한다. 외부 공개가 필요하다면 사설 주소 대신 별도로 확인한 외부 진입점이 필요하다. 두 Nginx IP를 직접 등록하면 HAProxy를 우회한다.

### 인증서 발급 전 임시 접속 옵션

기존 통합 빌드가 `https://www.omni.o-r.kr/admin`을 제공하는 동안만 사용할 수 있다. 운영 변경 승인 후 HAProxy의 `frontend webserver`에서 기존 `http-request redirect scheme https code 301 unless { ssl_fc }` **바로 앞**에 다음 두 줄을 추가한다. 이 방법은 주소창이 www로 바뀐다. 관리자 인증이나 API를 평문 HTTP로 제공하지 않는다.

```haproxy
    acl omni_admin_http hdr(host) -i admin.omni.o-r.kr admin.omni.o-r.kr:80
    http-request redirect location https://www.omni.o-r.kr/admin code 302 if omni_admin_http !{ ssl_fc } { method GET HEAD } { path / }
```

기존 HTTPS 리다이렉트와 API 규칙은 유지한다. 변경 전 설정을 백업하고 `sudo haproxy -c -f /etc/haproxy/haproxy.cfg` 통과 후에만 `sudo systemctl reload haproxy`를 실행한다. DNS 변경 전에는 아래와 같이 응답을 비교한다. 각각 302 → www의 /admin, 301 → www의 HTTPS가 정상이다.

```sh
curl --noproxy '*' --resolve admin.omni.o-r.kr:80:192.168.0.124 -I http://admin.omni.o-r.kr/
curl --noproxy '*' -I http://www.omni.o-r.kr/
```

DNS에 등록된 뒤에는 `--resolve` 없이 확인한다. 이미 브라우저에 저장된 301 또는 HTTPS 강제 정책으로 HTTPS가 먼저 열릴 수 있다. 이때는 인증서 경고를 우회하지 말고 기존 www의 HTTPS 관리자 주소를 직접 사용한다. 인증서 발급과 관리자 가상 호스트 검증 후, 5절 전환 전에 임시 두 줄을 제거하고 설정 검사와 reload를 반복한다.

### 정식 HTTPS 적용

현재 인증서는 www 전용이다. 기존 www와 admin을 SAN에 모두 포함하는 인증서를 발급해 기존 PEM을 교체하면 HAProxy의 bind와 API 규칙을 유지할 수 있다. 공인 인증서 발급 시 외부 HTTP 접근이 불가능하면 [DNS-01](https://letsencrypt.org/docs/challenge-types/#dns-01-challenge)을 검토한다. 사설 DNS만 쓴다면 공인 DNS의 TXT 제어 가능 여부 또는 내부 CA 신뢰 체계를 확인한다.

다음은 HAProxy 서버에서 두 도메인용 인증서 체인과 개인키를 포함한 PEM을 준비한 뒤 실행하는 예시다. 인증서와 키는 저장소에 넣지 않는다. 기존 파일이 갱신 도구에서 관리되는 심볼릭 링크라면 해당 도구의 설치·갱신 절차를 사용한다.

```bash
set -eu
read -r -p '두 도메인용 PEM 절대 경로: ' NEW_PEM
pem=/etc/haproxy/certs/app.pem
test ! -L "$pem"
for host in www.omni.o-r.kr admin.omni.o-r.kr; do
  sudo openssl x509 -in "$NEW_PEM" -noout -checkhost "$host" | grep -F 'does match certificate'
done
sudo openssl x509 -in "$NEW_PEM" -noout -checkend 0
old=$(sudo mktemp /etc/haproxy/omni-pem-backup.XXXXXXXX)
sudo cp -p "$pem" "$old"
echo "인증서 복구 파일 $old"
sudo install -m 0600 "$NEW_PEM" "$pem"
if ! sudo haproxy -c -f /etc/haproxy/haproxy.cfg || ! sudo systemctl reload haproxy; then
    sudo cp -p "$old" "$pem"
    sudo haproxy -c -f /etc/haproxy/haproxy.cfg && sudo systemctl reload haproxy
    exit 1
fi
```

기존 `is_api path_beg /api/`와 `use_backend fastapi-server if is_api`, `default_backend nginx-server`를 유지한다. 도메인별 backend를 추가하지 않는다. 기존 Jenkins는 동일 Nginx IP가 다른 backend에도 선언되면 전환을 거부한다. 별도 관리자 인증서를 쓸 경우 [HAProxy SNI 설정](https://www.haproxy.com/documentation/haproxy-configuration-tutorials/security/ssl-tls/ssl-termination/)에 맞춰 준비된 두 PEM을 bind에 함께 지정해야 한다.

## 5. 전환 및 운영 확인

```bash
for host in www.omni.o-r.kr admin.omni.o-r.kr; do
  getent ahostsv4 "$host"
  curl --noproxy '*' --resolve "$host:443:192.168.0.124" -fsSI "https://$host/"
  curl --noproxy '*' -fsS "https://$host/server_number.txt"
  curl --noproxy '*' -i "https://$host/api/__routing_check__"
done
curl --noproxy '*' -fsS https://admin.omni.o-r.kr/admin/network | grep 'omni-admin'
curl --noproxy '*' -fsS https://admin.omni.o-r.kr/admin/analytics | grep 'omni-admin'
```

미등록 API 경로는 FastAPI의 JSON 404 응답을 기대한다. SPA HTML이 오면 HAProxy의 API 분기부터 확인한다. 인증서 검증을 끄지 않는다. 브라우저에서 두 도메인의 루트와 관리자 하위 경로 새로고침, 기존 회원가입 API 연결을 검사한다. 관리자 앱은 현재 공개 시뮬레이션이다. 실데이터에는 서버 측 관리자 권한 검증이 필요하다.

1. 관리자 HTTPS 확인 후 두 Nginx에 2절을 다시 적용한다. 기존 링크를 유지할 때는 `--legacy redirect`를 선택한다. www의 `/admin`과 하위 경로를 쿼리까지 보존해 관리자로 302 이동한다. 기존 경로를 막기로 했다면 `--legacy block`으로 404를 반환한다.
2. 프론트엔드 작업은 항상 분리 빌드(`frontend/shop/dist`)를 www에 배포한다. 예전 `OMNI_SPLIT_FRONTEND` 환경변수는 더 쓰지 않는다. 사용자 배포 전과 대기 서버 전환 직전에 관리자 두 서버와 HTTPS의 HTML 일치 여부를 검사한다.
3. 프론트엔드 작업은 PR의 `🛍️ Shop`·`🛠️ Admin`·`🏭 Warehouse` 라벨로 배포할 앱을 고른다([라벨 기준](../jenkins/frontend/README.md)). 관리자를 배포하면 `frontend/admin/dist`를 두 서버에 먼저 배포하고, 두 서버와 관리자 HTTPS의 HTML이 이번 빌드와 일치해야 사용자 루트 배포로 넘어간다. 쇼핑몰은 선택한 색상의 사용자 루트에 배포한다. 3절의 관리자 전용 수동 작업은 최초 준비나 별도 복구에 사용한다. 기존 통합 빌드의 해시 자산은 롤백 유효 기간을 고려해 별도로 관리한다.

## 복구

통합 빌드는 #110 이후 없다. 쇼핑몰을 되돌릴 때는 배포 스크립트가 남긴 각 서버의 백업이나 이전 커밋의 분리 빌드를 다시 배포한다. Nginx 원복은 각 호스트별 2절의 최초 백업을 사용한다. 인증서 원복은 관리자 리다이렉트와 DNS 상태를 함께 확인한 뒤 4절에서 저장한 백업을 사용한다.

```bash
# 각 Nginx에서 해당 서버의 최초 백업 경로로 실행
sudo cp -p "$backup" /etc/nginx/sites-available/default
sudo nginx -t && sudo systemctl reload nginx

# HAProxy 서버에서 인증서 복구가 필요한 경우에만 실행
sudo cp -p "$old" /etc/haproxy/certs/app.pem
sudo haproxy -c -f /etc/haproxy/haproxy.cfg && sudo systemctl reload haproxy
```
