# 프론트엔드 Jenkins 자동 배포

배포 전에 [Nginx 전환 절차](../../nginx/README.md)에 따라 두 서버의 관리자 전용 루트와 관리자 HTTPS를 준비합니다. 쇼핑몰, 관리자, 가상 물류센터는 PR의 앱 라벨(`🛍️ Shop`, `🛠️ Admin`, `🏭 Warehouse`)로 따로 배포합니다. 쇼핑몰은 색상 라벨의 서버에 Blue-Green으로, 관리자와 가상 물류센터는 전환 없이 두 서버에 함께 배포합니다.

쇼핑몰(`frontend/shop`), 관리자(`frontend/admin`), 가상 물류센터(`frontend/warehouse`)는 독립 앱입니다. www에는 `frontend/shop/dist`, 관리자 호스트에는 `frontend/admin/dist`와 `frontend/warehouse/dist`(`/warehouse/`)를 배포합니다(#110 이후 통합 빌드와 `OMNI_SPLIT_FRONTEND`는 쓰지 않습니다). 관리자만 복구할 때는 `infra/jenkins/frontend/admin/Jenkinsfile`로 수동 실행합니다. 자동 작업과 수동 작업은 동시에 실행하지 않습니다.

GitHub PR이 `main`에 머지되면 Jenkins 작업 `mlo-01/frontend`(`192.168.0.251:8080`)가 머지된 PR의 라벨을 확인합니다.
라벨에 맞는 Nginx 서버에 Vue 빌드 결과를 배포하고, 필요하면 HAProxy(`192.168.0.124`) 트래픽을 전환합니다.

| PR 라벨 | 빌드·배포 |
| --- | --- |
| `🖥️ Frontend` + `🛍️ Shop` + 색상 | 쇼핑몰만. 색상 서버에 배포 (관리자 빌드·배포·확인 없음) |
| `🖥️ Frontend` + `🛠️ Admin` | 관리자만. 두 서버에 배포, 쇼핑몰 배포·트래픽 전환 없음. 색상 라벨은 보지 않음 |
| `🖥️ Frontend` + `🛍️ Shop` + `🛠️ Admin` + 색상 | 관리자 배포 → 쇼핑몰 색상 서버 배포 |
| `🖥️ Frontend` + `🏭 Warehouse` | 가상 물류센터만. 두 서버의 관리자 호스트 `/warehouse/`에 배포. 색상 라벨은 보지 않음. 다른 앱 라벨과 함께 쓰면 마지막에 배포 |
| `🖥️ Frontend` + 색상 (앱 라벨 없음) | 예전 방식 그대로 관리자 + 쇼핑몰 모두 배포 |
| 그 외 (`🖥️ Frontend` 없음, `🛍️ Shop`인데 색상 없음 등) | 해당 앱은 빌드·배포하지 않음. 배포할 앱이 없으면 빌드 설명에 `Frontend 배포 라벨 없음 · 배포 생략` 표시 |

| 색상 라벨 | 쇼핑몰 배포 대상 (Publish Over SSH 이름) |
| --- | --- |
| `🔵 Blue` | `mlo-01-nginx-blue` (Nginx-01, `192.168.0.125`) |
| `🟢 Green` | `mlo-01-nginx-green` (Nginx-02, `192.168.0.126`) |
| `🔵 Blue` + `🟢 Green` | 대기 서버 배포 → 트래픽 전환 → 기존 활성 서버 배포 |

검사 범위에 PR이 여러 개면 PR마다 판단한 결과를 합칩니다. 예를 들어 `Frontend + Shop + Blue` PR과 `Frontend + Admin` PR이 함께 들어오면 관리자와 쇼핑몰 Blue를 모두 배포합니다.

| 배포 대상 | 순서와 HAProxy 트래픽 |
| --- | --- |
| 대기 서버 한 대 | 배포 → 검증 → 그 서버로 전환 |
| 활성 서버 한 대 | 트래픽을 받는 상태에서 배포 → 도메인 응답까지 검증. 전환하지 않음 |
| blue와 green 모두 | ① 대기 서버 배포·검증 → ② 대기 서버로 전환 → ③ 기존 활성 서버 배포·검증 |
| 배포 실패 | 이후 단계를 중단합니다. 각 서버의 배포 스크립트에서 검증 실패 시 해당 서버의 진입 파일을 복구합니다. |

라벨 이름은 이모지까지 정확히 일치해야 합니다. backend 작업처럼 영문 단어만 보지 않습니다.
PR마다 따로 판단하므로 다른 PR의 라벨이 섞이지 않습니다. 예를 들어 Backend+Blue PR은 프론트엔드 배포 대상이 아닙니다.

### 라벨을 빠뜨리고 머지했을 때

머지한 뒤 라벨만 붙이면 빌드가 시작되지 않습니다.

- 그 PR이 `main`의 최신 머지라면 빠진 라벨을 붙이고 Jenkins에서 **지금 빌드**를 실행합니다. 최신 커밋의 PR 라벨을 다시 읽어 배포합니다.
- 그 뒤에 다른 PR이 머지됐다면 배포 대상에서 빠질 수 있으므로, 필요한 라벨을 붙인 새 PR을 머지합니다.

## Jenkins 작업 설정

2026-12-18부터 backend 작업과 같이 **Pipeline script from SCM**으로 이 폴더의 `Jenkinsfile`을 읽습니다.

| 항목 | 값 |
| --- | --- |
| Definition | Pipeline script from SCM |
| SCM / Repository URL | Git / `https://github.com/encore-ai-campus/mlo-03-p3-team1` |
| Credentials | 없음 (공개 저장소) |
| Branch Specifier | `*/main` |
| Script Path | `infra/jenkins/frontend/Jenkinsfile` |
| Lightweight checkout | 사용 |

- 배포 스크립트를 바꾸려면 `Jenkinsfile`을 수정해 PR로 머지합니다. Jenkins 화면에서 직접 고치지 않습니다.
- 빌드 콘솔 첫 부분에 `Obtained infra/jenkins/frontend/Jenkinsfile from git …`이 보이면 저장소 파일로 실행된 것입니다.
- 사용 플러그인: GitHub, Git, Publish Over SSH, Pipeline, Credentials Binding
- PR 라벨은 Credential `github-api-token`이 있으면 로그인한 요청으로 조회하고, 없으면 인증 없이 조회합니다(공인 IP당 시간당 60회 제한). 등록 방법은 [백엔드 README](../backend/README.md#2-jenkins)를 참고하세요.
- 빌드가 실패·불안정·중단(30분 타임아웃 포함)으로 끝나면 `post { unsuccessful }`에서 (자동 작업과 `admin/Jenkinsfile` 수동 작업 모두) Discord로 알립니다.
  webhook URL은 `mlo-01` 폴더 Credential `discord-webhook-url`(Secret text)에서 읽고 저장소에는 두지 않습니다.
  Credential이 없거나 전송에 실패하면 콘솔에 `Discord 알림 전송 실패`만 남기고 빌드 결과는 바꾸지 않습니다.
- Publish Over SSH 서버: `mlo-01-nginx-blue`, `mlo-01-nginx-green`, `mlo-01-haproxy`(root, backend 작업과 같이 사용)

## 파일

| 파일 | 역할 |
| --- | --- |
| `Jenkinsfile` | PR 라벨 조회, Vue 빌드, Nginx 배포·검증, HAProxy 트래픽 전환 |
| `test_labels.py` | `Jenkinsfile`의 라벨 판단 코드를 꺼내 실행하는 테스트 (`python infra/jenkins/frontend/test_labels.py`) |
| `admin/deploy.groovy` | 자동·수동 작업 공용 관리자 파일 해시 생성 및 대기 → 활성 서버 게시 |
| `warehouse/deploy.groovy`, `warehouse/publish.sh` | 가상 물류센터 해시 목록 생성 및 대기 → 활성 서버 게시 |
| `warehouse/test_publish.sh` | `bash infra/jenkins/frontend/warehouse/test_publish.sh`로 실행하는 게시·복구 테스트 |
| `test_pipeline.groovy` | 저장소 루트에서 `groovy infra/jenkins/frontend/test_pipeline.groovy`로 실행하는 Jenkins 단계 모의 테스트. 관련 파일을 바꾼 PR에서는 GitHub Actions(`Deploy script tests`)가 자동 실행. `notifyDiscord`와 `withGithubToken`은 백엔드 `Jenkinsfile`도 함께 확인 |
| `test_check_admin.sh` | `bash infra/jenkins/frontend/test_check_admin.sh`로 실행하는 관리자 구버전 차단 테스트 |

## 배포 흐름

1. **빌드 시작**: `main`에 새 커밋이 생기면 GitHub 웹훅(`githubPush`)이나 5분마다 저장소 확인(`pollSCM`)으로 빌드가 시작됩니다. 빌드는 동시에 하나만 실행됩니다.
2. **Checkout main**: `main`을 체크아웃하고 릴리스 이름 `<커밋>-<빌드번호>`를 정합니다.
3. **Select frontend PR labels**: 직전 성공 빌드 이후 `main`에 들어온 커밋(first-parent, 최대 20개)마다 GitHub API `GET /repos/{저장소}/commits/{커밋}/pulls`를 인증 없이 호출해, 머지된 PR의 라벨로 배포 대상을 정합니다.
4. **Vue build**
   - Node.js 20.19+, 22.12+, 24+ 중 하나를 찾습니다. 없으면 Node 22.24.0을 내려받아 SHA-256을 확인한 뒤 사용합니다.
   - 쇼핑몰을 배포할 때: `frontend/shop`에서 `npm ci` 후 쇼핑몰 홈의 초기화와 렌더링을 테스트하고 `npm run build`를 실행합니다.
   - 관리자를 배포할 때: `frontend/admin`에서 `npm ci`·`npm run build`를 실행합니다.
   - 가상 물류센터를 배포할 때: `frontend/warehouse`에서 `npm ci`·`npm test`·`npm run build -- --base=/warehouse/`를 실행합니다. Vitest가 Node 20을 지원하지 않아 이 빌드는 Node 22.12 이상만 씁니다.
   - `frontend/shop/dist/index.html` 끝에 `<!-- omni <릴리스> -->`를 붙이고, 이 파일의 SHA-256을 `HTML_HASH`로 기록합니다.
   - 업로드할 때는 `index.html`을 `omni-<릴리스>.html`이라는 이름으로 보냅니다.
5. **Deploy admin** (관리자 배포 시) 단계에서 대기 서버와 활성 서버에 차례로 `frontend/admin/dist`를 배포합니다. 두 서버와 `https://admin.omni.o-r.kr/`의 HTML을 이번 빌드의 릴리스 표시가 들어간 HTML과 비교합니다. 실패 시 쇼핑몰 배포와 트래픽 전환을 중단합니다. 이미 성공한 관리자 배포는 유지되므로 실패 원인을 해결한 뒤 다시 실행해 버전을 맞춥니다.
6. **Deploy labelled servers** (쇼핑몰 배포 시) 단계에서 HAProxy stats(`http://192.168.0.124:9000/stats;csv`)의 대기 서버(`MAINT`)를 확인해 쇼핑몰 배포 순서를 정합니다. 같은 빌드에서 관리자도 배포했다면 전환 직전에 관리자 HTML을 다시 확인합니다.

| 단계 | 내용 |
| --- | --- |
| `Check <색>` | HAProxy 상태를 다시 확인하고, 대상 서버의 IP 일치, `/var/www/html` 쓰기 권한, 심볼릭 링크 없음, `nginx -t`, nginx 동작 여부를 확인 |
| `Deploy <색>` | 업로드 파일의 해시 확인 → `server_number.txt` 생성 → 현재 파일 백업 → `cp -R`로 덮어쓰기 → `omni-<릴리스>.html`을 `index.html`로 교체 → 서버 안에서 모든 파일 응답 비교. 실패하면 백업으로 복구 |
| `Verify <색>` | Jenkins에서 대상 서버로 `dist`의 모든 파일을 요청해 빌드 결과와 같은지 비교 |
| `Switch to <색> with rollback` | 대기 서버에 처음 배포했을 때만 실행. 아래 [HAProxy 트래픽 전환](#haproxy-트래픽-전환) 참고 |

7. **빌드 설명 기록**: 두 서버를 모두 배포하면 빌드 설명에 배포 서버와 배포 후 응답 서버를 남깁니다. HAProxy 상태를 읽지 못하면 `확인 불가 (서버)`로 남깁니다.
   - 예: `PR #38 -> mlo-01-vue-blue, mlo-01-vue-green (배포) | mlo-01-vue-blue (서버)`
8. **Deploy warehouse** (가상 물류센터 배포 시): 아래 [가상 물류센터 배포](#가상-물류센터-배포) 참고

쇼핑몰과 관리자 배포는 기존 파일을 지우지 않고 덮어쓰기만 합니다. 저장소에서 삭제한 파일은 서버에 그대로 남습니다.

### 가상 물류센터 배포

관리자 루트 아래 `warehouse/` 폴더에 게시하며 주소는 `https://admin.omni.o-r.kr/warehouse/`입니다. 기존 관리자 호스트를 쓰므로 DNS·인증서·Nginx·HAProxy 설정은 바꾸지 않습니다. 관리자 배포는 이 폴더를 건드리지 않습니다.

1. 대기 서버, 활성 서버 순서로 올린 파일의 해시와 개수를 확인합니다. 업로드 폴더(`omni-stage-warehouse-<릴리스>`)는 Nginx가 외부 요청을 404로 막는 `/omni-stage-` 접두사를 씁니다.
2. 새 폴더를 완성한 뒤 이름을 바꿔 기존 폴더와 교체합니다. 열려 있는 화면을 위해 이전 `assets/` 파일은 남깁니다.
3. 서버 안에서 모든 파일의 응답을 비교하고, 실패하거나 중단 신호(`TERM`, `INT`, `HUP`)를 받으면 그 서버를 이전 폴더로 되돌립니다. 첫 배포였다면 폴더를 지웁니다.
4. 두 서버가 끝나면 HTTPS 주소의 HTML을 이번 빌드와 비교합니다.

- 신호를 처리할 수 없는 강제 종료나 서버 중단이면 관리자 루트에 `.warehouse-previous-*` 폴더가 남고, 다음 가상 물류센터 배포가 시작될 때 가장 먼저 이전 버전을 복원합니다. 그때까지는 `/warehouse/`에 관리자 화면이나 검증이 끝나지 않은 새 버전이 보일 수 있으므로 바로 다시 실행합니다.
- 활성 서버에서 실패하면 대기 서버에는 새 버전이 남습니다. 원인을 해결하고 다시 실행해 버전을 맞춥니다.
- 이 단계는 마지막에 실행하므로 실패해도 끝난 쇼핑몰·관리자 배포는 유지됩니다. 다만 빌드가 실패로 기록되어 다음 빌드에서 같은 PR의 앱을 모두 다시 배포합니다.
- 이전 버전으로 되돌리려면 되돌리는 PR에 `🖥️ Frontend` + `🏭 Warehouse`를 붙여 머지합니다.
- 센터 운영 모드를 쓰려면 두 FastAPI 서버의 `.env`에 같은 `WAREHOUSE_ADMIN_KEY`, `ADMIN_API_TOKEN`이 있어야 합니다. 자유 플레이는 주소를 아는 누구나 열 수 있습니다.

### 서버 번호 파일 (`server_number.txt`)

`Deploy` 단계에서 서버 IP를 보고 `/var/www/html/server_number.txt`를 `서버번호 IP뒷자리` 형식으로 만듭니다.

| 서버 | 내용 |
| --- | --- |
| Nginx-01 (`192.168.0.125`) | `1 125` |
| Nginx-02 (`192.168.0.126`) | `2 126` |

프론트엔드의 `/server` 화면이 이 파일을 읽어 서버 번호(`1`)를 표시합니다. 자세한 내용은 [`frontend/README.md`](../../../frontend/README.md#배포-서버-구분-server_numbertxt)를 참고하세요.
배포할 때마다 다시 만들므로 서버에서 직접 고치지 않습니다.

## HAProxy 트래픽 전환

Publish Over SSH `mlo-01-haproxy`(root)에서 Python 스크립트를 heredoc으로 실행합니다. 스크립트 파일은 서버에 올리지 않습니다.

- `/etc/haproxy/haproxy.cfg`의 `backend nginx-server`에 `Nginx-01`, `Nginx-02` 두 서버가 있고, 그중 한 대에만 `disabled`가 붙어 있어야 합니다. 형식이 다르면 실패합니다.
- 배포를 시작할 때 현재 상태를 `/run/omni-frontend-<릴리스>.json`에 기록합니다. 단계마다 이 기록과 비교해서, 그사이 상태가 바뀌었으면 `Stale plan`으로 중단합니다.
- 전환 순서
  1. 기존 활성 서버, 도메인, 대상 서버의 HTML을 비교해 대상 서버만 새 버전인지 확인
  2. `haproxy.cfg.omni-<ns>.bak` 백업 생성 후 `disabled` 위치를 바꾼 설정을 `haproxy -c`로 검사
  3. 설정 교체, `systemctl reload haproxy`
  4. 도메인 응답이 새 HTML 해시와 같은지, HTML에 `Cache-Control: no-store`가 붙는지 확인 (최대 10번)
  5. 실패하면 백업 설정으로 되돌리고 기존 서버 응답까지 확인한 뒤 빌드를 실패 처리
- `nginx-server` 백엔드에 캐시 규칙이 없으면 전환할 때 함께 넣습니다. HTML은 `no-store`, 그 외 파일은 `no-cache`이고, `/assets/` 밖의 조건부 요청 헤더는 지웁니다.
- backend 작업도 같은 HAProxy 설정을 바꾸므로 `/run/omni-frontend.lock`과 상태 파일로 동시에 수정하지 않게 합니다. backend 쪽 동작은 [`../backend/README.md`](../backend/README.md#haproxy-트래픽-전환)를 참고하세요.

## 배포 확인

```sh
curl http://192.168.0.125/server_number.txt                       # 1 125
curl http://192.168.0.126/server_number.txt                       # 2 126
curl -s http://192.168.0.125/ | grep -o '<!-- omni [^ ]* -->'     # 배포된 커밋-빌드 번호
```

- 도메인(`https://www.omni.o-r.kr/`)으로 접속하면 현재 활성 서버가, IP로 접속하면 그 서버가 응답합니다.
- 검사 범위에 배포 라벨 조합이 있는 PR이 없으면 `Vue build`, `Deploy admin`, `Deploy labelled servers`, `Deploy warehouse`를 모두 건너뜁니다. 배포하지 않는 앱의 단계만 건너뛰기도 합니다.

## 변경 이력

| 날짜 | PR | 내용 |
| --- | --- | --- |
| 2026-12-18 | #32 | PR 라벨로 Nginx 배포 대상 선택 및 검증 (`Jenkinsfile`, `test_labels.py` 추가) |
| 2026-12-18 | #35 | 배포 때 서버별 `server_number.txt`(`1`/`2`) 생성 |
| 2026-12-18 | #36 | `server_number.txt` 내용을 `1 125` / `2 126`으로 변경 (탭 제목에 IP 뒷자리 표시) |
| 2026-12-18 | #37 | Jenkins 화면에만 있던 변경(`readInactiveColor()` 분리, 배포 후 빌드 설명 기록)을 저장소에 반영 |
| 2026-12-18 | – | Jenkins 작업을 Pipeline script에서 Pipeline script from SCM으로 전환 (빌드 #31 시험 실행, #32 배포 확인) |
| 2026-12-21 | – | 빌드 실패·불안정·중단 시 Discord 알림, 30분 타임아웃 추가 (`test_pipeline.groovy`에 알림 검증 추가) |
| 2026-12-22 | #116 | #110 프론트 독립 앱 분리에 맞춰 `frontend/shop`·`frontend/admin`에서 각자 빌드·배포 (통합 빌드와 `OMNI_SPLIT_FRONTEND` 제거) |
| 2026-12-22 | – | `🛍️ Shop`·`🛠️ Admin` 라벨로 쇼핑몰·관리자 배포 분리. 앱 라벨이 없으면 예전처럼 둘 다 배포 |
| 2026-12-23 | #129 | `🏭 Warehouse` 라벨로 가상 물류센터를 관리자 호스트 `/warehouse/`에 배포 |

### Jenkins 작업 설정 되돌리기

SCM 방식에 문제가 생기면 Jenkins 작업 설정에서 Definition을 **Pipeline script**로 바꾸고, `main`의 `Jenkinsfile` 내용을 붙여 넣습니다.
이렇게 붙여 넣은 뒤에는 저장소 변경이 반영되지 않습니다. 문제를 해결하면 다시 SCM 방식으로 돌려 둡니다.
