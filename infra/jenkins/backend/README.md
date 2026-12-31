# 백엔드 Jenkins 자동 배포

GitHub PR이 `main`에 머지되면 Jenkins(`192.168.0.251:8080`) 작업이 머지된 PR의 라벨을 확인하고
라벨에 맞는 FastAPI 서버로 배포합니다.
배포 후 HAProxy(`192.168.0.124`) 트래픽을 새로 배포한 서버로 전환합니다.

## 배포 서비스

여섯 Jenkins 작업이 이 폴더의 `Jenkinsfile` 하나를 함께 쓰고, **작업 이름으로 배포할 서비스를 정합니다.**

| Jenkins 작업 | 라벨 | 폴더·systemd 서비스 | 포트 | 실행 앱 | HAProxy 백엔드 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| `mlo-01/backend` | `⚙️ Backend` | `omni_backend` | 8000 | `app.main:app` | `fastapi-server` | 운영 중 |
| `mlo-01/search` | `🔎 Search` | `omni_search` | 8001 | `services.search.main:app` | `search-server` | **전환 전.** 지금은 예전에 수동 설치한 버전이 운영 중 ([전환 절차](#검색8001을-jenkins-배포로-전환)) |
| `mlo-01/user` | `👤 User` | `omni_user` | 8002 | `services.user.main:app` | `user-server` | 운영 중. 가입, 로그인, 세션, 프로필, 찜·장바구니 저장 등 처리 ([연결 상태](#사용자8002-haproxy-연결-상태)) |
| `mlo-01/product` | `🏷️ Product` | `omni_product` | 8003 | `services.product.main:app` | `product-server` | 운영 중. 상품 조회, 리뷰·문의 작성, 관리자 상품·문의 처리 ([연결 상태](#상품8003-haproxy-연결-상태)) |
| `mlo-01/order` | `🧾 Order` | `omni_order` | 8004 | `services.order.main:app` | `order-server` | 운영 중. 결제·취소의 재고 차감과 복원도 처리 ([연결 상태](#주문8004-haproxy-연결-상태)) |
| `mlo-01/inventory` | `🗃️ Inventory` | `omni_inventory` | 8005 | `services.inventory.main:app` | `inventory-server` | 재고 조회·변경 운영 중. 결제·취소의 재고 차감은 주문(8004)이 처리 ([연결 상태](#재고8005-haproxy-연결-상태)) |

- 폴더는 모두 `/home/test/` 아래에 있습니다. 검색(8001)은 [전환](#검색8001을-jenkins-배포로-전환)이 끝날 때까지 `🔎 Search` 라벨로 배포하지 않습니다.
- 작업 이름이 표와 다르면 아무것도 하지 않고 실패합니다. 작업을 복사하거나 이름을 바꿀 때 주의합니다.
- Jenkins가 표의 값을 서버 스크립트에 모두 넘기고, `deploy_backend.sh`와 `switch_backend_traffic.py`가 허용한 조합인지 다시 확인합니다.
  값이 빠지거나 섞이면 릴리스 교체, 재시작, HAProxy 변경 전에 중단합니다. systemd에 등록된 실행 명령도 비교합니다.
- 값은 `Jenkinsfile`, `deploy_backend.sh`, `setup_backend_server.sh`, `switch_backend_traffic.py`에 따로 적혀 있습니다. 하나만 바꾸면 `tests/test_deploy_targets.py`가 실패합니다.
- `Backend` 라벨과 서비스 라벨은 따로 판단합니다. `Backend`+`Order`+`Blue`이면 8000과 8004를 모두 배포합니다. 8000은 문제가 생겼을 때 되돌릴 경로이므로 함께 배포하는 것이 기본입니다.

### 영향받는 서비스 확인

공통 코드(`backend/common`)를 바꾸면 그 코드를 직접, 또는 다른 공통 코드를 거쳐 쓰는 서비스를 모두 배포해야 합니다.

```sh
python3 infra/jenkins/backend/affected_services.py --base origin/main                    # 이 브랜치에서 바꾼 파일
python3 infra/jenkins/backend/affected_services.py backend/common/stock/ledger.py        # 파일 지정
```

배포하는 빌드의 로그에도 결과가 나옵니다. 참고용이며 라벨에 없는 서비스를 자동으로 배포하지는 않습니다.
이전 버전과 함께 실행되면 안 되는 변경은 [설계 문서 7-2장](../../../docs/superpowers/specs/2026-12-24-order-inventory-service-design.md)의 절차를 따릅니다.

## 라벨과 배포 순서

아래 `Backend` 자리에 `User`, `Product`, `Order`, `Inventory`를 쓰면 그 서비스를 같은 방식으로 배포합니다.

| PR 라벨 | 배포 대상 (Publish Over SSH 이름) |
| --- | --- |
| `⚙️ Backend` + `🔵 Blue` | `mlo-01-fastapi-blue` |
| `⚙️ Backend` + `🟢 Green` | `mlo-01-fastapi-green` |
| `⚙️ Backend` + `🔵 Blue` + `🟢 Green` | 대기 서버 배포 → 트래픽 전환 → 기존 활성 서버 배포 |
| 그 외 | 배포하지 않고 성공으로 끝남 (빌드 설명에 이유 표시. [배포되지 않고 성공으로 끝났을 때](#배포되지-않고-성공으로-끝났을-때) 참고) |

| 배포 대상 | 순서와 HAProxy 트래픽 |
| --- | --- |
| 대기 서버 한 대 | 배포 후 그 서버로 전환 |
| 활성 서버 한 대 | **배포하지 않고 실패.** 재시작하는 동안 요청을 받을 서버가 없기 때문. 아래 [활성 서버 점검](#활성-서버-점검) 참고 |
| blue와 green 모두 | ① 대기 서버 배포 → ② 대기 서버로 전환 → ③ 기존 활성 서버 배포 |
| 배포 실패·중단 | 그 뒤 배포와 전환은 진행하지 않음. 예비 서버를 뺀 상태였으면 [자동 장애 전환 복구](#배포-실패-시-자동-장애-전환-복구)를 시도 |
| HAProxy에 백엔드가 아직 없음 (새 서비스 처음 설치) | 배포와 확인만 하고 전환하지 않음 |
| 예비 서버가 `backup` | 배포 전에 `disabled`로 바꿈 |
| 사용자·상품·주문·재고를 두 서버에 모두 배포 | 마지막에 예비 서버를 `backup`으로 바꿔 장애 때 자동으로 이어받게 함 |

사용자(8002), 상품(8003), 주문(8004), 재고(8005)는 HAProxy에 연결되어 있으므로 라벨 조합에 따라 다음과 같이 처리합니다. **일반 배포에는 서비스 라벨 + `Blue` + `Green`을 붙입니다.** 아래는 재고 예시이며, `Inventory` 자리에 사용자는 `User`, 상품은 `Product`, 주문은 `Order`를 씁니다.

| 머지된 PR의 라벨 | 결과 |
| --- | --- |
| `Inventory`만 | 이 PR로는 배포를 시작하지 않음. 바뀐 코드는 다음 재고 배포에 함께 들어감 |
| `Inventory` + 활성 서버 색상 | 아무것도 바꾸지 않고 빌드 실패 |
| `Inventory` + 예비 서버 색상 | 예비 서버에 배포하고 트래픽을 전환. 자동 장애 전환은 꺼진 채로 남음 |
| `Inventory` + `Blue` + `Green` (권장) | 예비 서버 배포 → 트래픽 전환 → 기존 활성 서버 배포 → 예비 서버를 `backup`으로 바꿔 자동 장애 전환을 켬 |

통합 앱(8000)의 예비 서버는 지금처럼 `disabled`로 둡니다. 팀에서 자동 전환을 정하면 `Jenkinsfile`의 `autoStandby`를 `true`로 바꿉니다.
한 서버에만 배포하면 두 서버의 버전이 다르므로 예비 서버는 `disabled`로 남습니다. 두 서버를 함께 배포해야 자동 전환이 켜집니다.

blue와 green을 함께 배포할 때 예시 (현재 blue 활성):

1. green(128)에 배포하고 헬스 체크. 실패하면 green을 롤백하고 중단합니다. 트래픽은 계속 blue입니다.
2. 트래픽을 green으로 전환. 실패하면 HAProxy 설정을 복구하고 중단합니다. blue는 배포하지 않습니다.
3. 이제 대기 서버가 된 blue(127)에 배포. 실패하면 blue를 롤백하고 빌드를 실패 처리합니다.
   트래픽은 이미 새 버전인 green에 있으므로 서비스에는 영향이 없습니다.

### 활성 서버 점검

활성 서버 색상만 붙인 PR을 머지하면 빌드가 아무것도 바꾸지 않고 실패합니다. 머지된 PR에 다른 색상 라벨을 추가해 두 색상을 모두 붙이고 다시 빌드합니다.

배포 없이 활성 서버만 재시작해야 할 때는 Jenkins를 쓰지 않고 다음 순서로 합니다. 서버 변경과 트래픽 전환은 먼저 승인을 받습니다.

1. 두 서버의 `/health`에서 `status`가 `ok`이고 `revision`이 같은지 확인합니다. 다르면 두 색상을 모두 붙여 같은 버전으로 배포합니다.
2. `--action switch`로 예비 서버를 활성으로 바꿉니다. ([HAProxy 트래픽 전환](#haproxy-트래픽-전환))
3. 이제 요청을 받지 않는 서버를 재시작하고 `/health`를 확인합니다. (예: `sudo systemctl restart omni_order`)
4. 상품·주문·재고는 `--action standby-on`으로 자동 장애 전환을 다시 켭니다.

예비 서버를 쓸 수 없어 활성 서버를 바로 재시작해야 하면 그동안 서비스가 중단되므로, 시간을 정해 미리 알리고 진행합니다.

### 배포 실패 시 자동 장애 전환 복구

backend/user 등 여러 작업은 HAProxy 전환 공통 잠금으로 설정 변경을 직렬화합니다. 잠금을 가진 작업이 프런트 배포를 최대 180초 기다릴 수 있으므로 잠금 획득 대기는 300초입니다. Jenkins의 HAProxy SSH 명령 제한은 두 대기와 헬스 체크·설정 검사·전환 확인을 포함해 720초입니다. 기존 120초 잠금 대기로는 정상 대기 중인 다른 작업 때문에 사용자 배포 #44가 실제 배포 시작 전에 실패했습니다. 잠금을 강제로 해제하거나 검증을 생략하지 않습니다.

예비 서버를 `disabled`로 바꾼 뒤 배포가 실패하거나 중단되면 다음과 같이 처리합니다.

1. 예비 서버를 빼기 직전에 활성 서버와 두 서버의 버전(`/health`의 `revision`)을 HAProxy 서버에 기록해 둡니다.
   서버마다 3번까지 조회하고, 한 대라도 버전을 확인하지 못하면 HAProxy 설정을 바꾸지 않고 배포를 중단합니다. 예비 서버는 `backup`으로 남습니다.
2. 배포를 시작한 서버가 있으면 그 서버의 배포 스크립트가 끝날 때까지 기다립니다. 연결이 끊겨도 서버에서는 계속 실행될 수 있기 때문입니다.
   배포에 실패한 서버는 `.deploy_result`가 이번 릴리스의 `unchanged`나 `restored`인지 먼저 확인합니다.
   아니거나 읽지 못하면 다른 앱이 실행 중일 수 있으므로 3번을 하지 않고 `disabled`로 두며, `복구 미확인`으로 알립니다.
3. 활성 서버가 그대로이고, 두 서버가 모두 정상이며 기록과 같은 버전이면 `backup`으로 되돌립니다.
4. 하나라도 다르거나 확인할 수 없으면 `disabled`로 둡니다.
5. 서비스 이름, 자동 장애 전환이 켜졌는지, 수동 복구가 필요한지를 Discord 알림에 넣습니다.

수동 복구는 두 서버를 같은 버전으로 배포하는 것이 기본입니다. 두 서버의 버전이 이미 같으면 `--action standby-on`을 실행합니다.
`복구 미확인`이었다면 먼저 [확인 및 수동 롤백](#확인-및-수동-롤백)대로 그 서버의 앱을 확인합니다. `standby-on`은 버전만 비교하고 어떤 앱인지는 확인하지 않습니다.

### 버전을 확인할 수 없을 때의 배포

예비 서버가 `backup`인데 고장 나서 응답하지 않거나 `/health`에 `revision`이 없는 구버전이면, 위 1번에서 배포가 중단됩니다.
일시적인 문제였다면 다시 빌드합니다. 고친 버전을 배포해야 풀리는 문제라면 승인을 받고 다음 순서로 합니다.

1. 활성 서버가 정상인지 확인합니다. 활성 서버가 `UP`이 아니면 다음 명령도 중단합니다.
2. HAProxy 서버에서 예비 서버를 직접 뺍니다. 이때부터 자동 장애 전환이 꺼지고, 배포가 실패해도 자동으로 켜지지 않습니다.

   ```sh
   sudo python3 switch_backend_traffic.py --service order --backend order-server --port 8004 --action standby-off --allow-unknown-revision
   ```

3. 두 색상을 모두 붙여 배포합니다. 예비 서버가 이미 빠져 있으므로 버전을 확인하지 않고 진행하고, 두 서버 배포가 끝나면 `backup`으로 켭니다.

처음 설치할 때는 HAProxy에 연결하기 전이라 이 절차가 필요 없습니다.

라벨은 이모지를 빼고 영문 단어(`backend`, `blue`, `green`)로 판단합니다.
PR마다 따로 판단하므로, 다른 PR의 라벨이 섞여 배포 대상이 되지 않습니다.
(예: Frontend+Blue PR과 Backend+Green PR이 함께 들어오면 green에만 배포)

### 배포되지 않고 성공으로 끝났을 때

빌드할 때 PR에 서비스 라벨이나 색상 라벨이 없으면 `배포를 건너뜁니다`라는 로그를 남기고 **성공**으로 끝납니다. 머지한 뒤 라벨을 뺀 경우도 같습니다.
성공 표시만 보지 말고, Jenkins 빌드 목록의 설명으로 실제로 배포했는지 확인합니다. 배포를 생략해도 Discord 알림은 보내지 않습니다.

| 빌드 설명 | 의미 |
| --- | --- |
| `배포 완료: mlo-01-fastapi-blue, mlo-01-fastapi-green (커밋 1234567, 배포 트리거 #2)` | 표시된 서버에 그 커밋의 `backend/` 전체를 배포함. 배포 트리거는 라벨로 배포를 시작하게 한 PR |
| `배포 생략 — 색상 라벨 없음 (#2)` | 서비스 라벨은 있지만 `Blue`·`Green` 라벨이 없음. 배포하려던 PR이면 아래 순서로 다시 배포 |
| `배포 대상 아님 — inventory 라벨 없음` | 이 작업의 서비스 라벨이 붙은 PR이 없음 |
| `배포 대상 아님 — 머지된 PR 없음` | 조회한 커밋에서 머지된 PR을 찾지 못함 |

배포할 때 같은 서비스의 색상 라벨 없는 PR도 함께 조회됐으면, 빌드 로그에 `색상 라벨이 없지만 이번 커밋에 포함된 inventory PR: #1`처럼 남깁니다.

새 PR을 만들기 전에, 배포하지 못한 PR의 머지 커밋을 다음 빌드가 조회하는지 확인합니다. 직전 성공 커밋은 마지막 빌드 로그의 `커밋: ... (직전 성공 커밋: ...)`에서 봅니다. 그 빌드가 성공했으면 앞의 `커밋`이, 실패했으면 뒤의 `직전 성공 커밋`이 다음 빌드의 기준입니다.

| 직전 성공 커밋 | 다음 빌드가 조회하는 커밋 |
| --- | --- |
| `main`의 최신 커밋과 다름 | 직전 성공 커밋 뒤에 `main`에 들어온 커밋 (최신부터 최대 20개) |
| `main`의 최신 커밋과 같거나 없음 | `main`의 최신 커밋 하나 |

- **조회 범위에 있으면:** 머지된 PR에 서비스 라벨과 색상 라벨을 다시 붙이고 빌드합니다. 새 PR은 필요 없습니다. (예: 생략된 PR의 머지 커밋이 아직 `main`의 최신 커밋)
- **조회 범위에 없으면:** 서비스 라벨과 색상 라벨을 붙인 새 PR을 머지합니다. (예: 생략된 뒤 다른 PR이 머지되고 빌드도 성공)

어느 쪽이든 배포할 때는 그 시점의 `main` 전체를 올립니다. 실패로 끝난 빌드를 다시 실행할 때도 PR의 라벨이 그대로인지 먼저 확인합니다.

서버가 꺼져 있는 등 배포를 미뤄야 하면 색상 라벨을 빼지 말고 PR 머지를 미룹니다. 이미 머지한 PR의 라벨을 뺐다면 배포 담당자에게 알립니다.

## 파일

| 파일 | 실행 위치 | 역할 |
| --- | --- | --- |
| `Jenkinsfile` | Jenkins | PR 라벨 조회, 배포 대상 판단, 소스 패키징, Publish Over SSH 전송 |
| `deploy_backend.sh` | FastAPI 서버 (`test`) | 릴리스 설치, 가상환경 준비, 재시작, 헬스 체크, 실패 시 롤백 |
| `setup_backend_server.sh` | FastAPI 서버 (`sudo`, 최초 1회) | 배포 디렉터리, `.env`, systemd 서비스, sudoers 설정 |
| `switch_backend_traffic.py` | HAProxy 서버 (`root`) | 서비스별 활성 서버 전환, 예비 서버 켜기·끄기, 확인, 실패 시 설정 복구 |
| `affected_services.py` | 아무 곳 | 바꾼 파일이 영향을 주는 서비스 계산 |
| `tests/` | Linux 아무 곳 | 배포 대상 검증, 배포·롤백, 전환, 의존성 계산, 배포 순서 테스트 (운영 서버 사용 안 함) |

## 배포 흐름

1. `main`에 새 커밋이 생기면 빌드가 시작됩니다.
   - GitHub 웹훅(`/github-webhook/`, push 이벤트)을 받거나, 2분마다 저장소를 확인(`pollSCM`)합니다.
2. 직전 성공 빌드 이후 `main`에 들어온 커밋(최대 20개)을 GitHub API
   `GET /repos/{저장소}/commits/{커밋}/pulls`로 조회해 머지된 PR과 라벨을 찾습니다.
   Credential `github-api-token`이 있으면 로그인한 요청으로 보냅니다. 없으면 인증 없이 호출하는데,
   같은 공인 IP를 쓰는 PC를 모두 합쳐 시간당 60회로 제한되어 `403 rate limit exceeded`로 실패할 수 있습니다.
3. 라벨로 배포 대상을 정하고, 대상이 있으면 `python3 -m compileall`로 `app`, `common`, `services`의 문법을 검사하고
   배포 스크립트 테스트(`tests/`)를 실행합니다. 테스트가 실패하면 배포하지 않습니다.
4. `backend/`를 테스트(모든 `tests` 폴더와 `conftest.py`), `.env` 를 제외하고 `backend_release.tar.gz`로 묶습니다.
5. 배포 전에 HAProxy stats(`http://192.168.0.124:9000/stats;csv`)에서 서비스의 활성 서버(`MAINT`와 `backup`이 아닌 서버)를 확인해
   배포 순서를 정합니다. 활성 서버가 한 대가 아니면 배포하지 않고 실패합니다.
6. 배포 전에 대상 서버의 SSH 포트(22) 연결을 확인합니다. 실패하면 10초 간격으로 최대 6번 시도하고,
   끝내 연결되지 않으면 배포하지 않고 실패 처리합니다. 배포 자체는 재시도하지 않습니다.
   (확인 주소는 `Jenkinsfile`의 `SSH_HOSTS`, 횟수와 간격은 `SSH_CHECK_RETRIES`, `SSH_CHECK_DELAY`)
7. Publish Over SSH로 접속 계정 홈의 `omni_backend/incoming/<빌드번호-커밋>/`에 전송한 뒤 `deploy_backend.sh`를 실행합니다.
   - 현재 SSH 설정은 `root`로 접속합니다. 이때는 파일을 `/home/test/omni_backend/incoming/`으로 옮기고
     소유자를 `test`로 바꾼 뒤 `runuser -u test`로 실행합니다. `test`로 접속하면 그대로 실행합니다.
8. 서버에서 다음 순서로 처리합니다. (아래는 통합 앱 기준이며 주문·재고는 폴더, 서비스 이름, 포트, 앱만 다릅니다)
   - 배포 대상 값과 systemd 실행 명령이 허용한 조합인지 확인. 다르면 바로 종료
   - 커밋 정보(`REVISION`)가 없거나 비어 있으면 현재 서비스를 그대로 두고 종료
   - `releases/<릴리스>`에 압축 해제, `shared/.env` 연결
   - `requirements.txt`가 같으면 기존 가상환경 재사용, 다르면 새로 생성
   - `import app.main` 검사 실패 시 현재 서비스를 그대로 두고 종료
   - `.env`의 숫자 설정이 잘못되었으면 설정 이름을 출력하고 현재 서비스를 그대로 두고 종료 (`python -m scripts.check_settings`)
   - `current` 링크 전환 후 `systemctl restart omni_backend`
   - `GET /health` 응답과 8000번 포트를 연 프로세스가 서비스인지 확인 (최대 30초)
   - `/health`가 HTTP 200이고 `status`가 `ok`, `revision`이 배포한 커밋인지 확인
   - `/openapi.json`의 HTTP 메서드와 주소가 배포한 앱과 모두 같은지 확인. 통합 앱에는 다른 서비스의 API도 있어, 필요한 주소가 있는지만 보면 어느 앱인지 구분할 수 없기 때문입니다. 꼭 있어야 하는 주소(`REQUIRED_PATHS`)는 새 릴리스에서만 따로 확인합니다
   - 재시작이나 확인에 실패하면 직전 릴리스로 되돌리고 Jenkins 빌드를 실패 처리. 되돌린 앱도 같은 방법으로 확인하고, 통과할 때만 `롤백 완료`로 남깁니다
   - 결과를 `.deploy_result`에 남깁니다. 배포에 실패하면 Jenkins가 이 파일을 읽어 Discord 알림에 `복구 미확인`인지 넣습니다
   - 성공하면 최근 릴리스 5개만 남기고 정리
9. 트래픽 전환 대상 서버 배포가 끝나면 Publish Over SSH `mlo-01-haproxy`(root)로 `switch_backend_traffic.py`를 실행합니다.
   스크립트 파일은 올리지 않고 heredoc으로 넘깁니다. 자세한 동작은 아래 [HAProxy 트래픽 전환](#haproxy-트래픽-전환)을 참고하세요.

서버 디렉터리 구성은 다음과 같습니다.

```text
/home/test/omni_backend/
├── current -> releases/<릴리스>
├── releases/<빌드번호-커밋>/   # app/, common/, services/, requirements.txt, venv -> shared/venvs/<해시>, .env -> shared/.env
├── incoming/                  # Jenkins 전송 파일 (성공 시 삭제)
├── .deploy_result             # 마지막 배포 결과 (unchanged, restored, unverified, deployed)
└── shared/
    ├── .env                   # DB 접속 정보 (권한 600, Git에 올리지 않음)
    └── venvs/<requirements 해시>/
```

## 최초 설정

### 1. FastAPI 서버 (127, 128 각각)

현재 수동으로 실행 중인 `uvicorn main:app`(root)을 종료하고 systemd 서비스로 바꿉니다.
한 서버씩 진행하고, 설정 직후 해당 서버 배포를 실행해야 다운타임이 짧습니다.

```sh
scp infra/jenkins/backend/setup_backend_server.sh test@192.168.0.127:/tmp/
ssh test@192.168.0.127
sudo bash /tmp/setup_backend_server.sh backend
vi /home/test/omni_backend/shared/.env   # DB 접속 정보 입력
```

수동 uvicorn을 유지하려면 `sudo STOP_LEGACY=0 bash /tmp/setup_backend_server.sh backend`로 실행합니다.
이 경우 8000번 포트가 겹쳐 배포가 실패하므로 첫 배포 전에 직접 종료해야 합니다.

나머지 서비스는 통합 앱을 먼저 설정한 서버에서 `backend` 대신 `search`, `user`, `product`, `order`, `inventory`로 실행합니다. 검색은 먼저 [전환 절차](#검색8001을-jenkins-배포로-전환)를 확인합니다.
이때 `.env`는 새로 만들지 않고 통합 앱의 파일을 링크로 함께 쓰며, 실행 중인 uvicorn은 종료하지 않습니다.
함께 쓰는 `.env`를 바꾸면 그 값을 쓰는 서비스를 모두 재시작해야 합니다. 검색(8001)은 전환하기 전까지 릴리스 폴더의 `.env`를 따로 씁니다.

### 2. Jenkins

작업 `mlo-01/backend`는 **Pipeline script from SCM**으로 저장소의 `Jenkinsfile`을 읽습니다 (2026-12-24 설정 확인).

| 항목 | 값 |
| --- | --- |
| Definition | Pipeline script from SCM |
| Script Path | `infra/jenkins/backend/Jenkinsfile` |

- 다른 서비스의 작업도 같은 폴더에 `search`, `user`, `product`, `order`, `inventory`라는 이름으로 만들고 같은 Script Path를 씁니다.
  `backend` 작업을 복사해 만들고, 설정 화면에서 Script Path를 확인한 뒤 저장합니다.
  배포 PR을 머지하기 전에 한 번 빌드해 `배포 대상 아님`으로 성공하는지 확인합니다. 이 빌드가 있어야 `pollSCM`이 등록되어 이후 머지를 감지합니다.
- `ACTIVATE_SHIPMENT_LOTS`는 재고 작업에서만 쓰는 수동 실행 옵션입니다. 운영 DB 구조를 바꾸므로 평소에는 끄고, [LOT 전환 절차](../../shipment_worker/README.md#lot-예약과-출고-완료-차감-전환)에 따라 승인받은 뒤에만 켭니다.
- `Jenkinsfile`을 바꾸려면 수정한 뒤 PR로 `main`에 머지합니다. Jenkins 화면에 따로 붙여 넣지 않습니다.
- 사용 플러그인: GitHub, Git, Publish Over SSH, Pipeline, Timestamper, Credentials Binding (모두 설치되어 있음)
- 사용 Credential: `github-api-token` (PR 라벨 조회용), `discord-webhook-url` (실패 알림용). 공개 저장소라 체크아웃에는 Credential을 쓰지 않습니다.
- `github-api-token` 등록: GitHub에서 fine-grained personal access token을 Repository access **Public repositories (read-only)**로 만들고 추가 권한은 주지 않습니다.
  Jenkins `mlo-01` 폴더의 Credentials에 종류 Secret text, ID `github-api-token`으로 저장합니다. frontend 작업도 같은 토큰을 씁니다.
  토큰이 만료되면 라벨 조회가 401로 실패하므로 새 토큰으로 바꾸거나, 급하면 Credential을 삭제하고 다시 빌드합니다.
- 배포 단계는 30분, 빌드 전체는 50분으로 제한합니다. 배포가 시간을 넘겨도 자동 장애 전환을 복구할 시간을 남기기 위해서입니다.
- `sshPublisher`는 실패해도 예외를 내지 않고, 결과가 `FAILURE`면 그 뒤의 `sshPublisher`를 건너뜁니다. 직접 부르지 말고 `publishSsh`를 씁니다.
- 빌드가 실패·불안정·중단(타임아웃 포함)으로 끝나면 `post { unsuccessful }`에서 Discord로 알립니다.
  webhook URL은 `mlo-01` 폴더 Credential `discord-webhook-url`(Secret text)에서 읽고 저장소에는 두지 않습니다.
  Credential이 없거나 전송에 실패하면 콘솔에 `Discord 알림 전송 실패`만 남기고 빌드 결과는 바꾸지 않습니다.
- 트래픽 전환은 frontend 작업이 쓰는 Publish Over SSH 서버 `mlo-01-haproxy`(root)를 함께 사용합니다.
- Publish Over SSH 서버 `mlo-01-fastapi-blue`, `mlo-01-fastapi-green`은 `root`로 접속하고
  Remote Directory가 비어 있습니다(업로드 위치 `/root/omni_backend/incoming/`).
  Remote Directory를 지정하면 업로드 경로가 달라지므로 지정하지 않습니다.
- 배포 스크립트와 서비스는 `DEPLOY_USER`(`test`) 계정으로 실행합니다.
- Jenkins 에이전트에는 `python3`만 있고 `python3-venv`가 없어서, Jenkins에서는 가상환경 없이
  문법 검사만 합니다. 패키지 설치와 import 검사는 배포 서버에서 합니다.
- `deploy_backend.sh`는 체크아웃한 `main`에서 가져오므로, 이 폴더가 `main`에 머지되어야 배포됩니다.

### 3. GitHub 웹훅 (선택)

웹훅이 없어도 2분 간격 확인으로 동작합니다. 바로 배포하려면 저장소 Settings → Webhooks에서 추가합니다.

- Payload URL: `http://<GitHub에서 접근 가능한 Jenkins 주소>/github-webhook/`
- Content type: `application/json`
- Events: `Just the push event`

`192.168.0.251`은 사설 IP라 GitHub에서 직접 접근할 수 없습니다.
외부에서 접근할 수 있는 주소(포트포워딩, 리버스 프록시, 터널)가 있을 때만 설정합니다.

## HAProxy 트래픽 전환

`/etc/haproxy/haproxy.cfg`의 `backend fastapi-server`는 두 서버 중 한 대만 `disabled` 없이 둡니다.
전환은 `server` 줄 두 개의 `disabled` 표시만 서로 바꾸고 `systemctl reload haproxy`로 적용합니다.
(frontend 작업도 같은 방식으로 `nginx-server`를 전환하므로, Runtime API만으로 바꾸면 frontend 작업의 reload 때 되돌아갑니다)

```text
backend fastapi-server
    server Fastapi-01 192.168.0.127:8000 check            # 활성
    server Fastapi-02 192.168.0.128:8000 check disabled   # 대기
```

`switch_backend_traffic.py --action switch`의 처리 순서입니다.

1. frontend 작업이 HAProxy 점검 후 전환 전 단계에 있으면 끝날 때까지 기다립니다 (최대 3분).
   - frontend 상태 파일(`/run/omni-frontend-*.json`)이 마지막 frontend 백업(`haproxy.cfg.omni-<ns>.bak`)보다 새로우면 진행 중으로 봅니다.
   - frontend 백업은 `cp -a`로 만들어 수정 시각이 원본과 같으므로, 생성 시각은 파일 이름의 ns 값으로 판단합니다.
2. 설정 파일에서 활성 서버를 확인하고, 대상이 이미 활성이면 `UP` 상태만 확인하고 끝냅니다.
3. Runtime API(`/run/haproxy/admin.sock`)에서 대기 서버가 설정과 같은 상태(`disabled`는 `MAINT`, `backup`은 `UP`)인지, 대상 서버의 `GET /health`가 정상인지 확인합니다.
4. 바꾼 설정을 임시 파일로 만들어 `haproxy -c`로 검사합니다.
5. 설정이 그사이 바뀌지 않았는지 확인하고 `haproxy.cfg.omni-backend-<시각>.bak`로 백업한 뒤 설정을 바꿔 reload 합니다. (백업은 최근 10개 유지)
6. 30초 안에 대상 서버 `UP`, 이전 서버 `MAINT`가 되지 않으면 백업으로 되돌리고 빌드를 실패 처리합니다.

설정 형식이 예상과 다르면(서버 이름·주소 불일치, 두 대 모두 활성, `disabled`와 `backup`을 함께 사용 등) 아무것도 바꾸지 않고 실패합니다.
같은 서버의 다른 포트를 쓰는 백엔드(예: `search-server`의 8001)는 전환 대상이 아니므로 그대로 둡니다. 전환하는 서비스의 서버와 포트를 다른 백엔드에서도 쓰면 실패합니다.
같은 시각에 frontend 작업이 HAProxy를 점검하고 있었다면 frontend 작업이 `Stale plan`으로 실패할 수 있으니 그때는 frontend 작업을 다시 실행합니다.

예비 서버 상태는 다음 동작으로 바꿉니다. 활성 서버가 `UP`이 아니면 중단하므로, 예비 서버가 요청을 이어받고 있을 때 빠지지 않습니다.

| `--action` | 동작 |
| --- | --- |
| `standby-off` | 활성 서버와 두 서버의 버전을 기록하고 예비 서버를 `disabled`로 바꿈. 버전을 확인하지 못하면 바꾸지 않고 실패. 배포 전에 사용 |
| `standby-on` | 두 서버가 정상이고 `/health`의 `revision`이 같을 때만 예비 서버를 `backup`으로 바꿈 |
| `standby-restore` | `standby-on`과 같지만, 활성 서버와 버전이 `standby-off` 때의 기록과도 같아야 함. 배포 실패 후 Jenkins가 사용 |

HAProxy 서버에서 직접 실행하거나 바뀔 내용만 확인할 수 있습니다. 서비스, 백엔드, 포트는 [배포 서비스](#배포-서비스) 표의 한 줄과 같아야 합니다.

```sh
# 검사만, 설정 변경 없음
sudo python3 switch_backend_traffic.py --service backend --backend fastapi-server --port 8000 --action switch --target 192.168.0.128 --dry-run
# 전환
sudo python3 switch_backend_traffic.py --service backend --backend fastapi-server --port 8000 --action switch --target 192.168.0.128
echo "show stat" | sudo nc -U /run/haproxy/admin.sock | grep fastapi-server | cut -d, -f1,2,18
```

### 배포 스크립트 테스트

표준 라이브러리 `unittest`만 사용합니다. 전환 스크립트와 배포 전 과정 테스트는 Linux에서만 실행됩니다. (Windows에서는 건너뜀)
설정 파일은 임시 디렉터리를 쓰고, `haproxy`, `systemctl`, `sudo`, 헬스 체크는 가짜로 대신합니다.

```sh
python3 -m unittest discover -s infra/jenkins/backend/tests -v
groovy infra/jenkins/backend/tests/test_pipeline.groovy   # Groovy가 있을 때, 저장소 루트에서
```

`unittest`는 관련 파일을 바꾼 PR의 GitHub Actions(`Deploy script tests`)와 Jenkins의 `배포 스크립트 테스트` 단계(배포 대상이 있을 때)에서 자동 실행합니다.
`test_pipeline.groovy`는 같은 GitHub Actions의 `pipeline` 작업에서 Jenkins와 같은 Groovy 2.4.21로 자동 실행합니다. Jenkins 배포 빌드에서는 실행하지 않습니다.
Jenkins를 올려 Groovy 버전이 바뀌면 `.github/workflows/deploy_script_tests.yml`의 버전과 SHA-256도 함께 바꿉니다.

- `test_deploy_targets.py`: 값이 빠지거나 섞이면 중단하는지, 네 파일의 값이 같은지, 커밋 정보가 없으면 중단하는지, 배포 후 다른 앱이 실행되면 롤백하고 되돌린 앱도 확인하는지
- `test_switch_backend_traffic.py`: 전환 설정 생성, 예비 서버 켜기·끄기·복구, frontend 작업과 겹칠 때 대기, 실패 시 복구
- `test_active_server.py`: `Jenkinsfile`의 활성 서버 확인
- `test_affected_services.py`: 영향받는 서비스 계산
- `test_pipeline.groovy`: 서비스별 배포·전환 순서와 전달하는 값, 라벨 판단, 배포 완료·생략 표시, 활성 서버 단독 배포 차단, 실패 시 중단·복구·알림 문구

## 배포 후 점검

배포한 서버, 이전 활성 서버, 운영 주소(`https://www.omni.o-r.kr`)에 같은 읽기 요청을 보내 상태 코드와 응답이 같은지 비교합니다.
두 서버의 코드가 의도적으로 다르게 응답하는 배포라면 바뀐 API만 따로 확인합니다.

| 확인 | 요청 | 정상 |
| --- | --- | --- |
| 앱 구동 | `GET /health` (서버에 직접) | 200, `revision`이 배포한 커밋 |
| Elasticsearch | `GET /api/v1/user/search/storefront/products?q=크림` | 200 |
| MariaDB | `GET /api/v1/user/search/products?q=크림`, `GET /api/v1/user/products/stock?ids=2` | 200 |
| MongoDB | `GET /api/v1/user/products/2/stats` | 200, 상세 스냅샷 모드에서 `data.store_stock` 있음 |
| 상품 리뷰 CDC | `GET /api/v1/user/products/2/reviews?limit=10&offset=0` | 200, `data.total`, `data.average`, `data.items` 확인. 해당 상품의 CDC 문서와 대조 |
| 인증 | `GET /api/v1/user/auth/orders/search`, `GET /api/v1/admin/orders` (로그인·토큰 없이) | 401 |

메인 검색은 Elasticsearch가 아니라 MariaDB로 처리해도 200을 반환하므로 상태 코드만으로는 구분할 수 없습니다.

- MariaDB에는 있고 색인에는 없는 상품 이름으로 두 검색 API를 함께 호출합니다. 메인 검색에만 결과가 없으면 Elasticsearch가 처리한 것입니다. (2026-12-24 기준 `온빛담`: 메인 0건, MariaDB 4건)
- 운영 주소의 검색 API(`/api/v1/user/search/` 전체)는 HAProxy가 `search-server`(8001)로 보냅니다. 이 작업으로 배포한 앱의 검색은 서버의 8000 포트에 직접 요청해 확인합니다.
- 배포 전에 검색어와 정렬을 바꿔 가며 상품 ID, 순서, 총건수, 재고를 저장해 두고 배포 후 같은지 비교합니다.

로그인이 필요한 기능을 바꾼 배포는 승인된 테스트 계정으로 확인합니다. 바꾼 데이터는 원래대로 되돌립니다.

- 주문 단계: 단계가 바뀔 만큼 시간이 지난 주문이 있는 계정으로, 세션을 먼저 조회하지 않고 로그인합니다. 로그인 응답, 직후 세션 조회, 상태별 주문 검색의 단계가 모두 같아야 합니다.
- 기본 매장: 기본 매장을 뺀 관심 매장 목록을 저장하고 세션을 다시 조회합니다. 기본 매장이 그대로이고 관심 매장 목록에도 있어야 합니다.

이상이 있으면 이전 서버에 직전 버전이 남아 있으므로, 먼저 [HAProxy 트래픽 전환](#haproxy-트래픽-전환)으로 트래픽을 되돌린 다음 원인을 확인합니다.
두 서버에 이미 같은 버전을 배포했다면 트래픽을 되돌려도 버전이 바뀌지 않으므로, 아래 수동 롤백으로 직전 릴리스를 실행합니다.

### 주문(8004) 최초 설치 점검

주문은 2026-12-28에 #171로 설치하고 HAProxy에 연결했습니다. **지금은 운영 중이므로 아래의 끄는 명령을 `omni_order`와 `omni_inventory`에 쓰지 않습니다.** 당시 점검 기록이며, 다른 서비스를 새로 설치할 때 이름과 포트를 바꿔 참고합니다.

**배포 PR을 머지하기 전:** HAProxy에 연결되어 있지 않은지 확인합니다. `order-server`가 이미 등록되어 있으면 Jenkins가 최초 설치가 아닌 일반 배포로 처리해 활성 서버를 바꿀 수 있으므로 머지하지 않습니다.

```sh
# 둘 다 아무것도 출력되지 않아야 한다
curl -fsS 'http://192.168.0.124:9000/stats;csv' | grep '^order-server,'   # 실행 중인 설정
grep -nE 'order-server|:8004' /etc/haproxy/haproxy.cfg                      # HAProxy 서버에서 실행. 아직 적용하지 않은 설정까지 확인
```

**배포한 뒤:** 요청을 받지 않는 상태이므로 두 서버의 8004 포트에 직접 요청해 확인합니다.

| 확인 | 정상 |
| --- | --- |
| `GET /health` | 두 서버의 `revision`이 배포한 커밋과 같음 |
| `GET /api/v1/admin/orders` (로그인·토큰 없이) | 401 |
| `GET /api/v1/user/auth/orders/search` (로그인 없이) | 401 |
| 8000, 8001, 8005의 `GET /health` | 설치 전과 같이 200 |
| Jenkins 로그 | `HAProxy에 order-server 가 없어 트래픽 전환 없이 배포만 합니다.`가 있고 `트래픽 전환` 단계가 없음 |
| HAProxy 통계 | `order-server`가 여전히 없고, `fastapi-server`와 `inventory-server`의 활성 서버가 배포 전과 같음 |

운영 DB를 함께 쓰므로 주문, 취소, 단계 변경처럼 데이터를 바꾸는 요청은 보내지 않습니다.
**관리자 토큰을 넣은 주문 조회(`GET /admin/orders`)와 로그인한 주문 검색은 조회여도 시간이 지난 주문의 단계를 DB에 저장합니다.** DB 연결까지 확인하려고 쓸 때는 먼저 승인을 받고, 8004와 8000의 `ORDER_STAGE_INTERVAL_SECONDS`가 같은지 확인합니다.
처음 설치는 되돌릴 이전 릴리스가 없습니다. HAProxy에 연결하기 전이라면 `sudo systemctl disable --now omni_order`로 끕니다. 요청은 계속 8000이 처리합니다.

`disable`은 서버를 재부팅할 때의 자동 시작도 해제합니다. 배포 스크립트는 `restart`만 하므로 다시 배포해도 자동 시작은 켜지지 않습니다.
다시 배포해 정상인 것을 확인한 뒤, 서비스를 껐던 서버마다 자동 시작을 켭니다.

```sh
sudo systemctl enable omni_order
systemctl is-enabled omni_order   # enabled
systemctl is-active omni_order    # active
```

**재고(8005) 설치 이력:** #165로 처음 설치하고 #167로 다시 배포한 뒤, 2026-12-28에 HAProxy에 연결했습니다. 지금은 운영 중이므로 `omni_inventory`를 끄지 않습니다. 문제가 있으면 아래 [재고를 8000으로 되돌리기](#재고를-8000으로-되돌리기)를 따릅니다.

### 상품(8003) 최초 설치 점검

상품은 2026-12-28에 #176으로 설치하고 HAProxy에 연결했습니다. **지금은 운영 중이므로 아래의 끄는 명령을 쓰지 않습니다.** 당시 점검 기록입니다.

위 [주문 설치 점검](#주문8004-최초-설치-점검)과 같은 순서로 하고, 이름과 포트만 `product-server`, `omni_product`, 8003으로 바꿉니다. HAProxy에 `product-server`가 이미 있으면 배포 PR을 머지하지 않습니다.

배포한 뒤 두 서버의 8003 포트에 직접 요청해 확인합니다.

| 확인 | 정상 |
| --- | --- |
| `GET /health` | 두 서버의 `revision`이 배포한 커밋과 같음 |
| `GET /api/v1/user/products`, `/user/products/{id}/stats`, `/reviews`, `/questions` | 200이고 응답이 8000과 같음 |
| `GET /api/v1/admin/products/options`, `/admin/inquiries` (토큰 없이) | 401 |
| 8000, 8001, 8004, 8005의 `GET /health` | 설치 전과 같이 200 |
| Jenkins 로그 | `HAProxy에 product-server 가 없어 트래픽 전환 없이 배포만 합니다.`가 있고 `트래픽 전환` 단계가 없음 |
| HAProxy 통계 | `product-server`가 여전히 없고, 다른 서비스의 활성 서버가 배포 전과 같음 |

운영 DB와 Kafka를 함께 쓰므로 상품 등록·재발행, 리뷰·문의 작성, 문의 답변은 이 단계에서 보내지 않습니다. 상품 조회는 데이터를 바꾸지 않습니다.
HAProxy에 연결하기 전에 문제가 있으면 `sudo systemctl disable --now omni_product`로 끕니다. 요청은 계속 8000이 처리합니다.

### 사용자(8002) 최초 설치 점검

사용자는 2026-12-28에 #180으로 설치하고 HAProxy에 연결했습니다. **지금은 운영 중이므로 아래의 끄는 명령을 쓰지 않습니다.** 당시 점검 기록입니다.

위 [주문 설치 점검](#주문8004-최초-설치-점검)과 같은 순서로 하고, 이름과 포트만 `user-server`, `omni_user`, 8002로 바꿉니다. HAProxy에 `user-server`가 이미 있으면 배포 PR을 머지하지 않습니다.

배포한 뒤 두 서버의 8002 포트에 직접 요청해 확인합니다.

| 확인 | 정상 |
| --- | --- |
| `GET /health` | 두 서버의 `revision`이 배포한 커밋과 같음 |
| `GET /api/v1/user/auth/session` (쿠키 없이) | 응답이 8000과 같음 |
| 인증 실패, 입력 오류, 비밀번호 규칙 | 아래 표와 같음 |
| 8000, 8001, 8003, 8004, 8005의 `GET /health` | 설치 전과 같이 200 |
| Jenkins 로그 | `HAProxy에 user-server 가 없어 트래픽 전환 없이 배포만 합니다.`가 있고 `트래픽 전환` 단계가 없음 |
| HAProxy 통계 | `user-server`가 여전히 없고, 다른 서비스의 활성 서버가 배포 전과 같음 |

**거절되는 요청.** 모두 쿠키 없이 보내며 저장되는 것이 없습니다. 경로는 `/api/v1/user/auth/`를 생략했습니다. `X-Omni-Request: 1` 헤더나 본문이 빠지면 로그인 여부를 확인하기 전에 다른 오류가 나오므로, 상태 코드와 오류 코드를 함께 봅니다.

| 확인하는 것 | 요청 | `X-Omni-Request: 1` | 본문 | 정상 |
| --- | --- | --- | --- | --- |
| 인증 실패 | `POST password` | 있음 | `{"user_id": 1, "revision": 0, "current": "x", "new_password": "a!345678"}` | 401 `UNAUTHORIZED` |
| 인증 실패 | `POST withdraw` | 있음 | `{"password": "x"}` | 401 `UNAUTHORIZED` |
| 인증 실패 | `POST profile` | 있음 | `{"user_id": 1, "revision": 0, "name": "x"}` | 401 `UNAUTHORIZED` |
| 입력 오류 | `POST password` | 있음 | `{}` | 422 `INVALID_INPUT` |
| 헤더 누락 | `POST withdraw` | 없음 | `{"password": "x"}` | 400 `INVALID_REQUEST` |
| 비밀번호 7자 | `POST signup` | 필요 없음 | `{"email": "check@example.com", "password": "a!34567"}` | 400 `INVALID_REQUEST`, `8자 이상` 안내 |
| 비밀번호 129자 | `POST signup` | 필요 없음 | 위와 같고 비밀번호만 `a!` + 숫자 127개 | 400 `INVALID_REQUEST`, `128자 이하` 안내 |
| 특수문자 누락 | `POST signup` | 필요 없음 | 위와 같고 비밀번호만 `abcdefgh` | 400 `INVALID_REQUEST`, `모두 포함` 안내 |

8000은 다시 배포할 때까지 비밀번호 문구가 모두 `8~128자`이고, 129자로 가입하면 422 `INVALID_SIGNUP`을 돌려줍니다. 이 차이는 정상이며, 나머지는 8000과 같아야 합니다.
가입 요청에는 **규칙에 맞는 비밀번호를 보내지 않습니다.** 회원이 실제로 만들어집니다.

운영 DB를 함께 쓰므로 실제 가입, 로그인, 비밀번호 변경, 탈퇴는 이 단계에서 보내지 않습니다.
HAProxy에 연결하기 전에 문제가 있으면 `sudo systemctl disable --now omni_user`로 끕니다. 요청은 계속 8000이 처리합니다.

### 검색(8001)을 Jenkins 배포로 전환

검색은 다른 서비스보다 먼저 수동으로 설치해 구성이 다릅니다. 2026-12-31에 두 서버를 조회한 결과입니다.

| 항목 | 지금 | 전환 후 |
| --- | --- | --- |
| 실행 앱 | `app.api.user.search.main:app` (지금 `main`에 없는 경로) | `services.search.main:app` |
| 수신 주소 | 서버 IP | `0.0.0.0` |
| 릴리스 | `releases/search-cdc.*`, 커밋 정보 없음 | `releases/<빌드번호-커밋>`, `REVISION` 있음 |
| `.env` | `current/.env` | `shared/.env` → 통합 앱의 `.env` 링크 |
| 재시작 권한 | 없음 | sudoers 등록 |

- 실제로 쓰는 `current/.env`는 통합 앱의 `.env`와 값이 모두 같습니다. **`shared/.env`는 예전 색인 이름이 남은 쓰지 않는 파일**이라 그대로 두면 안 됩니다.
- HAProxy는 127(`Search-Primary`)이 활성, 128(`Search-Backup`)이 `backup`입니다.

**먼저 끝나야 할 것: 검색 색인.** #286부터 검색 코드는 `source_review_count`가 있는 색인이 필요합니다. 없는 색인에서는 기본 정렬까지 모두 503입니다. 통합 앱(8000)이 같은 색인과 새 코드를 쓰므로 아래 요청으로 확인합니다. **두 서버 모두 200이 아니면 전환하지 않습니다.**

```sh
for ip in 192.168.0.127 192.168.0.128; do
  curl -s -o /dev/null -w "$ip %{http_code}\n" "http://$ip:8000/api/v1/user/search/storefront/products?q=%ED%81%AC%EB%A6%BC&sort=source_reviews&page_size=1"
done
```

**순서** (단계마다 승인을 받습니다)

1. Jenkins에 `mlo-01/search` 작업을 만들고 한 번 빌드해 `배포 대상 아님`으로 끝나는지 확인합니다.
2. HAProxy 서버에서 예비 서버(128)를 뺍니다. 지금 버전에는 `revision`이 없어 `--allow-unknown-revision`이 필요합니다. 이때부터 자동 장애 전환이 꺼집니다.

   ```sh
   sudo python3 switch_backend_traffic.py --service search --backend search-server --port 8001 --action standby-off --allow-unknown-revision
   ```

3. 128에서 설정을 백업하고 표준 구성으로 바꿉니다. 실행 중인 앱은 재시작하기 전까지 그대로 동작합니다.

   ```sh
   sudo cp -p /etc/systemd/system/omni_search.service /home/test/omni_search/omni_search.service.manual
   readlink -f /home/test/omni_search/current | tee /home/test/omni_search/manual_release.txt
   mv /home/test/omni_search/shared/.env /home/test/omni_search/shared/.env.manual
   sudo bash /tmp/setup_backend_server.sh search
   ```

4. 127에서도 3번을 실행하고 **바로 배포합니다.** 3번부터 배포가 끝날 때까지 127의 앱이 멈추거나 서버가 재부팅되면 새 실행 명령으로 옛 코드를 찾아 시작하지 못합니다.
5. `🔎 Search` + `🔵 Blue` + `🟢 Green` 라벨의 PR을 머지합니다. Jenkins가 128 배포 → 트래픽 전환 → 127 배포 → 자동 장애 전환 켜기 순서로 진행합니다. 배포할 때 실제 검색 요청이 실패하면 트래픽을 바꾸기 전에 멈춥니다.
6. 두 서버의 8001 `/health` `revision`, 운영 주소의 검색 결과와 자동완성을 확인합니다. 이 절차와 `AGENTS.md`, `docs/git_convention.md`의 "전환 전" 표시를 지웁니다.

**되돌리기.** 첫 배포가 실패하면 자동 롤백은 성공하지 못합니다. 옛 릴리스에는 새 실행 명령의 앱이 없기 때문입니다. 그 서버에서 옛 구성을 직접 복원합니다.

```sh
sudo cp -p /home/test/omni_search/omni_search.service.manual /etc/systemd/system/omni_search.service
ln -sfn "$(cat /home/test/omni_search/manual_release.txt)" /home/test/omni_search/current
sudo systemctl daemon-reload && sudo systemctl restart omni_search
curl -fsS "http://$(hostname -I | awk '{print $1}'):8001/health"
```

첫 배포가 끝나고 문제가 없는 것을 확인할 때까지 옛 릴리스(`search-*`, `search-cdc.*`)를 지우지 않습니다. `search-cdc.*`의 `venv`는 `search-*` 폴더를 가리킵니다. 배포 스크립트는 최근 릴리스 5개만 남기므로 다섯 번째 배포부터는 옛 폴더가 정리될 수 있습니다.

### 사용자(8002) HAProxy 연결 상태

2026-12-28에 세션 조회를 먼저, 로그인·가입 등 나머지를 이어서 8002로 연결했습니다. 처음 연결할 때 127을 활성, 128을 예비(`backup`)로 두었고, 이후 활성 서버는 배포할 때마다 바뀔 수 있습니다. 2026-12-29에 관리자 로그인 주소 세 개를 추가했습니다.

| 주소 (`/api/v1/user/auth/` 생략) | 처리 |
| --- | --- |
| `signup`, `login`, `session`, `logout`, `withdraw`, `preferences`, `profile`, `password` | `user-server` (8002) |
| `behavior` (회원·비회원 고객 행동 수집) | `user-server` (8002). 사용자 두 서버 배포·API 확인 후 Jenkins가 정확한 경로만 추가 |
| `/api/v1/admin/auth/`의 `login`, `session`, `logout` | `user-server` (8002) |
| `review`, `inquiry` | `product-server` (8003) |
| `checkout`, `direct-checkout`, `claim`, `orders/search` | `order-server` (8004) |

아래 규칙은 `use_backend fastapi-server if is_api`보다 위에 있어야 합니다. `/user/auth/`는 상품·주문도 나눠 쓰므로 앞부분 일치로 보내지 않습니다. **회원 API나 관리자 로그인 API를 새로 만들면 이 규칙에도 주소를 추가해야 합니다.** 추가하지 않으면 8000으로 갑니다.

```haproxy
    acl is_user path /api/v1/user/auth/signup /api/v1/user/auth/login /api/v1/user/auth/session /api/v1/user/auth/logout /api/v1/user/auth/withdraw /api/v1/user/auth/preferences /api/v1/user/auth/profile /api/v1/user/auth/password
    acl is_user path /api/v1/admin/auth/login /api/v1/admin/auth/session /api/v1/admin/auth/logout
    acl is_user path /api/v1/user/auth/behavior /api/v1/user/auth/delivery-addresses
    use_backend user-server if is_user

backend user-server
    mode http
    option httpchk GET /health
    http-check expect status 200
    server User-01 192.168.0.127:8002 check
    server User-02 192.168.0.128:8002 check backup
```

- **사용자나 공통 코드를 바꿀 때:** 8000도 함께 배포해야 되돌릴 경로가 유지됩니다.
- **로그인 세션:** DB에 저장하므로 8000과 8002가 서로의 로그인을 인식합니다. 전환하거나 되돌려도 로그아웃되지 않습니다.
- **시험하지 않은 것:** 사용자 서버의 장애 전환.

#### 사용자를 8000으로 되돌리기

트래픽 전환이므로 먼저 승인을 받습니다. 배포 직후의 문제라면 이전 버전이 남은 사용자 서버로 전환하는 것(`--service user --action switch`)을 먼저 검토합니다.

1. 지금 요청을 처리하는 사용자 서버와 8000 서버를 HAProxy 통계에서 찾고, 그 서버의 버전을 확인합니다.
2. **8000이 `e9ff7d7`(#178) 이후 버전인지 확인합니다.** 그 전 버전은 15자 미만 비밀번호로 로그인할 수 없으므로 되돌리지 않습니다.
3. 두 버전의 사용자 코드와 공통 코드 차이를 봅니다. DB 저장 방식이 다르거나 8000이 현재 DB 구조에서 동작하지 않으면 8000으로 보내지 않습니다.

   ```sh
   git diff <8000 버전> <8002 버전> -- backend/common backend/services/user backend/sql
   ```

4. **주문 단계 갱신 간격이 같은지 확인합니다.** 되돌리면 8000, 8003, 8004가 함께 주문 단계를 저장합니다. 127과 128에서 각각 실행합니다.

   ```sh
   grep '^ORDER_STAGE_INTERVAL_SECONDS=' /home/test/omni_backend/shared/.env
   stat -c '%y' /home/test/omni_backend/shared/.env
   for s in omni_backend omni_user omni_product omni_order; do
     echo "$s $(readlink -f /home/test/$s/current/.env) $(systemctl show "$s" -p ActiveEnterTimestamp --value)"
   done
   ```

   두 서버의 값이 같고, 네 서비스가 모두 이 `.env`를 쓰며, `.env` 수정 시각보다 나중에 시작했어야 합니다. 하나라도 다르면 값을 맞추고 재시작할 때까지 되돌리지 않습니다. 2026-12-28에는 두 서버의 네 서비스 모두 600초였습니다.
5. 8000 서버에 직접 요청해 쿠키 없는 `GET /api/v1/user/auth/session`이 200, [설치 점검표](#사용자8002-최초-설치-점검)의 인증 실패 요청이 401인지 확인합니다.
6. **승인된 시험 계정으로 실제 로그인을 확인합니다.** 5번만으로는 8002의 로그인을 8000이 인식하는지 알 수 없습니다.
   - 8002에서 로그인해 받은 `omni_session` 쿠키로 8000의 `GET /api/v1/user/auth/session`을 요청합니다. `data`가 `null`이 아니고 `user_id`가 8002의 응답과 같아야 합니다.
   - 이전 규칙(15자 이상)으로 가입한 계정과 8~14자 비밀번호를 쓰는 계정이 8000에서 로그인되는지 각각 확인합니다.
   - 로그인과 세션 조회는 조회처럼 보여도 그 회원의 주문 단계를 DB에 저장할 수 있습니다. 고객 계정은 쓰지 않습니다.
   - 쿠키와 비밀번호는 명령 기록, 로그, PR에 남기지 않고, 확인이 끝나면 로그아웃합니다.
   - 하나라도 실패하면 8000으로 보내지 않고 고친 버전을 사용자 서버에 배포합니다.
7. `haproxy.cfg`를 백업하고 위 `acl`과 `use_backend` 2줄만 뺍니다. `sudo haproxy -c -f /etc/haproxy/haproxy.cfg`를 통과하면 `sudo systemctl reload haproxy`를 실행합니다.
8. 5분 동안 5xx가 없는지 확인하고, 화면에서 다음을 확인합니다.
   - 되돌리기 전에 로그인한 브라우저를 새로고침해도 로그인이 유지되고, 로그아웃 후 다시 로그인됨
   - 장바구니 저장, 주문 내역 조회, 배송 완료된 주문의 리뷰 작성이 이어짐
   - 로그인 직후, 새로고침 후, 주문 검색에서 같은 주문의 단계가 모두 같음

### 상품(8003) HAProxy 연결 상태

2026-12-28에 상품 조회를 먼저, 리뷰·문의 작성과 관리자 상품·문의를 이어서 8003으로 연결했습니다. 처음 연결할 때 127을 활성, 128을 예비(`backup`)로 두었고, 이후 활성 서버는 배포할 때마다 바뀔 수 있습니다.

| 주소 (`/api/v1` 생략) | 처리 |
| --- | --- |
| `/user/products`, `/user/products/` 아래 (`stock` 제외) | `product-server` (8003) |
| `/user/auth/review`, `/user/auth/inquiry` | `product-server` (8003) |
| `/admin/products`, `/admin/inquiries`와 그 아래 | `product-server` (8003) |
| `/user/products/stock` | `inventory-server` (8005) |

아래 규칙은 재고 규칙(`use_backend inventory-server if is_inventory`)보다 아래, `use_backend fastapi-server if is_api`보다 위에 있어야 합니다. 재고 규칙보다 위에 두면 `/user/products/stock`이 상품으로 가서 재고 조회가 실패합니다.

```haproxy
    acl is_product path /api/v1/user/products /api/v1/user/auth/review /api/v1/user/auth/inquiry /api/v1/admin/products /api/v1/admin/inquiries
    acl is_product path_beg /api/v1/user/products/ /api/v1/admin/products/ /api/v1/admin/inquiries/
    use_backend product-server if is_product

backend product-server
    mode http
    option httpchk GET /health
    http-check expect status 200
    server Product-01 192.168.0.127:8003 check
    server Product-02 192.168.0.128:8003 check backup
```

- **상품이나 공통 코드를 바꿀 때:** 8000도 함께 배포해야 되돌릴 경로가 유지됩니다.
- **새 리뷰·Q&A가 상품 상세에 바로 보이지 않음:** 상품 상세는 MongoDB에 미리 만든 데이터를 읽고 실시간으로 갱신하지 않습니다. 8000에서도 같습니다. 갱신은 [상세 문서 적재와 검증](../../../backend/README.md#상세-문서-적재와-검증)을 따릅니다.
- **시험하지 않은 것:** 관리자 상품 등록과 Kafka 발행, 상품 서버의 장애 전환.

#### 상품을 8000으로 되돌리기

트래픽 전환이므로 먼저 승인을 받습니다. 배포 직후의 문제라면 이전 버전이 남은 상품 서버로 전환하는 것(`--service product --action switch`)을 먼저 검토합니다.

1. 지금 요청을 처리하는 상품 서버와 8000 서버를 HAProxy 통계에서 찾고, 그 서버의 버전을 확인합니다.
2. 두 버전의 상품 코드와 공통 코드 차이를 봅니다. DB 저장 방식이 다르거나 8000이 현재 DB 구조에서 동작하지 않으면 8000으로 보내지 않습니다.

   ```sh
   git diff <8000 버전> <8003 버전> -- backend/common backend/services/product backend/sql
   ```

3. 8000 서버에 직접 요청해 `GET /api/v1/user/products`가 200, 토큰 없는 `GET /api/v1/admin/inquiries`가 401인지 확인합니다.
4. `haproxy.cfg`를 백업하고 위 `acl`과 `use_backend` 3줄만 뺍니다. `sudo haproxy -c -f /etc/haproxy/haproxy.cfg`를 통과하면 `sudo systemctl reload haproxy`를 실행합니다.
5. 5분 동안 5xx가 없는지 확인합니다. 두 버전이 같은 DB를 쓰므로 작성된 리뷰와 문의는 그대로 남습니다.

### 주문(8004) HAProxy 연결 상태

2026-12-28에 주문 검색을 먼저, 결제·취소·관리자 주문을 이어서 8004로 연결했습니다. 처음 연결할 때 127을 활성, 128을 예비(`backup`)로 두었고, 이후 활성 서버는 배포할 때마다 바뀔 수 있습니다.

| 주소 (`/api/v1` 생략) | 처리 |
| --- | --- |
| `/user/auth/checkout`, `/user/auth/direct-checkout`, `/user/auth/claim`, `/user/auth/orders/search` | `order-server` (8004) |
| `/admin/orders`, `/admin/orders/` 아래 | `order-server` (8004) |
| 로그인·세션 등 회원 기능 | `user-server` (8002, [연결 상태](#사용자8002-haproxy-연결-상태)) |

아래 규칙도 `use_backend fastapi-server if is_api`보다 위에 있어야 합니다. `/user/auth/`는 사용자·상품 API도 나눠 쓰므로 전체를 보내지 않습니다.

```haproxy
    acl is_order path /api/v1/user/auth/checkout /api/v1/user/auth/direct-checkout /api/v1/user/auth/claim /api/v1/user/auth/orders/search /api/v1/admin/orders
    acl is_order path_beg /api/v1/admin/orders/
    use_backend order-server if is_order

backend order-server
    mode http
    option httpchk GET /health
    http-check expect status 200
    server Order-01 192.168.0.127:8004 check
    server Order-02 192.168.0.128:8004 check backup
```

- **주문이나 공통 코드를 바꿀 때:** 8000도 함께 배포해야 되돌릴 경로가 유지됩니다.
- **결제 중복과 결과를 모를 때:** [결제 결과를 모를 때](#결제-결과를-모를-때)를 따릅니다. 취소는 주문마다 한 번만 처리됩니다.
- **주문 단계:** 로그인·세션 등 회원 요청(8002), 리뷰·문의 작성(8003), 주문(8004)이 모두 시간이 지난 주문의 단계를 저장합니다. `ORDER_STAGE_INTERVAL_SECONDS`를 바꾸면 세 서비스와 8000을 모두 재시작합니다.

#### 결제 결과를 모를 때

회원 정보의 `revision`이 일부 중복만 막습니다. 결제 요청마다 붙는 고유 번호는 없습니다.

| 다시 보낸 방법 | 결과 |
| --- | --- |
| 첫 결제가 반영된 뒤 같은 `revision`으로 다시 보냄 (새로고침하지 않은 화면) | 409로 거부. 주문이 더 생기지 않음 |
| 새로고침해 최신 `revision`을 받은 뒤 `바로 주문`으로 다시 결제 | **막지 못함.** 새 주문과 결제가 생기고 재고도 다시 차감됨 |

502·503·504나 시간 초과가 나면 다음과 같이 합니다.

1. 바로 다시 결제하지 않습니다.
2. 주문 내역에서 결제한 시각, 상품, 수량, 금액이 같은 주문과 그 결제 상태를 확인합니다.
3. 주문이 있으면 반영된 것이므로 다시 결제하지 않습니다.
4. 1분 뒤 다시 확인해도 주문이 없고 처리 중이던 요청도 없을 때만 다시 결제합니다.
5. 확실하지 않으면 재결제를 보류하고 주문·재고 담당자에게 확인합니다.

#### 주문을 8000으로 되돌리기

트래픽 전환이므로 먼저 승인을 받습니다. 배포 직후의 문제라면 8000보다 이전 버전이 남은 주문 서버로 전환하는 것(`--service order --action switch`)을 먼저 검토합니다.

1. 지금 요청을 처리하는 주문 서버와 8000 서버를 찾고, **그 서버의** 버전을 확인합니다. 장애 전환 중이면 예비 서버가 처리할 수 있습니다.

   ```sh
   # 주문(8004)과 통합 앱(8000)의 서버 상태
   curl -fsS 'http://192.168.0.124:9000/stats;csv' | awk -F, '($1=="order-server" || $1=="fastapi-server") && $2!="BACKEND" {print $1, $2, $18, ($20==1 ? "활성" : "예비")}'
   ```

   - 주문: `활성`이 `UP`이면 그 서버가, `활성`이 `DOWN`이고 `예비`가 `UP`이면 예비 서버가 처리합니다. `Order-01`은 127, `Order-02`는 128입니다.
   - 통합 앱: `UP`인 서버가 처리합니다. `MAINT`는 요청을 받지 않는 대기 서버입니다.

   ```sh
   curl -fsS http://<현재 요청을 처리하는 주문 서버 IP>:8004/health
   curl -fsS http://<현재 요청을 처리하는 8000 서버 IP>:8000/health
   cat /home/test/omni_backend/current/REVISION   # 8000의 /health에 revision이 없을 때, 그 8000 서버에서 실행
   ```

2. 두 버전의 차이를 봅니다. 주문·재고 규칙이 다르거나 8000이 현재 DB 구조에서 동작하지 않으면 8000으로 보내지 않습니다.

   ```sh
   git diff <8000 버전> <8004 버전> -- backend/common backend/services/order backend/sql
   ```

3. 8000 서버에 직접 요청해 로그인 없는 `GET /api/v1/user/auth/orders/search`와 토큰 없는 `GET /api/v1/admin/orders`가 모두 401인지 확인합니다. 토큰을 넣은 주문 조회는 주문 단계를 DB에 저장하므로, 토큰은 [재고의 이력 조회](#재고를-8000으로-되돌리기)로 확인합니다.
4. `haproxy.cfg`를 백업하고 위 `acl`과 `use_backend` 3줄만 뺍니다. `sudo haproxy -c -f /etc/haproxy/haproxy.cfg`를 통과하면 `sudo systemctl reload haproxy`를 실행합니다.
5. 5분 동안 5xx가 없는지 확인합니다. 되돌리는 순간에 보낸 결제는 [결제 결과를 모를 때](#결제-결과를-모를-때)에 따라, 취소는 주문 내역에서 반영 여부를 확인합니다.

### 재고(8005) HAProxy 연결 상태

2026-12-28에 재고 조회와 재고 변경 주소를 차례로 8005로 연결했습니다. 처음 연결할 때 127을 활성, 128을 예비(`backup`)로 두었고, 이후 활성 서버는 배포할 때마다 바뀔 수 있습니다.

| 주소 (`/api/v1` 생략) | 처리 |
| --- | --- |
| `/user/products/stock`, `/user/store-stock/`, `/admin/warehouses/`, `/admin/logistics-network/`, `/admin/inventory/` | `inventory-server` (8005) |
| 결제·취소·반품의 재고 차감과 복원 | `order-server` (8004). 주문과 같은 DB 트랜잭션 |

`haproxy.cfg`의 `webserver`에서 아래 규칙은 `use_backend fastapi-server if is_api`보다 위에 있어야 합니다.

```haproxy
    acl is_inventory path /api/v1/user/products/stock
    acl is_inventory path_beg /api/v1/user/store-stock/ /api/v1/admin/warehouses/ /api/v1/admin/logistics-network/ /api/v1/admin/inventory/
    use_backend inventory-server if is_inventory

backend inventory-server
    mode http
    option httpchk GET /health
    http-check expect status 200
    server Inventory-01 192.168.0.127:8005 check
    server Inventory-02 192.168.0.128:8005 check backup
```

- **재고나 공통 코드를 바꿀 때:** 8000도 함께 배포해야 되돌릴 경로가 유지됩니다.
- **재고 변경 요청의 중복:** 입고·조정·이동 API에는 중복 방지 기능이 없어 같은 요청을 두 번 보내면 두 번 반영됩니다. 502·503·504나 시간 초과로 결과를 모르면 [재고 변경 결과를 모를 때](#재고-변경-결과를-모를-때)를 따릅니다. 같은 이유로 HAProxy에 `retry-on`을 추가하지 않습니다.
- **활성 서버가 멈췄을 때:** 2026-12-28 시험에서 127의 재고 서비스를 멈추자 약 5초 뒤 128이 이어받았고, 그 사이의 조회 일부가 503으로 실패했습니다.
- **reload 직후의 `UP 1/3`:** 첫 상태 점검이 끝나기 전의 표시입니다. 이때 전환 스크립트를 실행하면 `활성 서버가 UP 상태가 아니라 중단합니다`로 끝나고 설정은 바뀌지 않습니다. 통계에서 `UP`이 된 것을 확인하고 다시 실행합니다.

#### 재고 변경 결과를 모를 때

DB에는 반영됐는데 응답만 받지 못했을 수 있습니다. **반영되지 않은 것이 확실할 때만 다시 보냅니다.**

1. 바로 다시 보내지 않습니다. 보낸 시각, 거점, 상품, 수량, 작업 유형(입고·조정·이동)을 적어 둡니다.
2. `GET /api/v1/admin/inventory/movements?warehouse_id=<거점>&product_id=<상품>`으로 이력을 찾아 위 항목과 대조합니다. 이력 시각은 UTC라 한국 시각보다 9시간 느립니다. 이동은 보낸 거점과 받은 거점을 모두 확인합니다.
3. 결과에 따라 처리합니다.

   | 이력 | 처리 |
   | --- | --- |
   | 이 요청의 이력이 있음 | 이미 반영됨. 다시 보내지 않음 |
   | 1분 뒤 다시 조회해도 맞는 이력이 없고, 처리 중이던 요청도 없음 | 반영되지 않음. 한 번만 다시 보내고 이력을 확인 |
   | 비슷한 이력이 있어 구분되지 않거나 확신할 수 없음 | 다시 보내지 않고 재고 담당자에게 확인 |

이력에는 요청 번호와 작업자가 없어 거점·상품·수량이 같은 다른 작업과 구분하지 못할 수 있습니다. 요청 번호로 중복을 막는 기능은 DB 구조를 바꿔야 하므로 별도로 정합니다.

#### 재고를 8000으로 되돌리기

트래픽 전환이므로 먼저 승인을 받습니다. **[설계 7-3장](../../../docs/superpowers/specs/2026-12-24-order-inventory-service-design.md#7-3-8000으로-되돌리기-전-확인)의 조건을 모두 확인했을 때만 8000으로 보냅니다.** 일부 상품의 재고 값이 같아도 두 버전의 재고 계산 규칙은 다를 수 있습니다.

1. HAProxy 통계에서 지금 요청을 처리하는 서버를 찾고, **그 서버의** 버전을 확인합니다. 배포나 장애 전환으로 처리하는 서버가 바뀔 수 있습니다.

   ```sh
   # 재고(8005)와 통합 앱(8000)의 서버 상태
   curl -fsS 'http://192.168.0.124:9000/stats;csv' | awk -F, '($1=="inventory-server" || $1=="fastapi-server") && $2!="BACKEND" {print $1, $2, $18, ($20==1 ? "활성" : "예비")}'
   ```

   - 재고: `활성`이 `UP`이면 그 서버가, `활성`이 `DOWN`이고 `예비`가 `UP`이면 예비 서버가 처리합니다. `Inventory-01`은 127, `Inventory-02`는 128입니다.
   - 통합 앱: `UP`인 서버가 처리합니다. `MAINT`는 요청을 받지 않는 대기 서버입니다. `Fastapi-01`은 127, `Fastapi-02`는 128입니다.

   ```sh
   curl -fsS http://<현재 요청을 처리하는 재고 서버 IP>:8005/health
   curl -fsS http://<현재 요청을 처리하는 8000 서버 IP>:8000/health
   cat /home/test/omni_backend/current/REVISION   # 8000의 /health에 revision이 없을 때, 그 8000 서버에서 실행
   ```

2. 두 버전의 공통 코드, 재고 코드, DB 구조 차이를 봅니다. 재고 계산이 다르거나 8000이 현재 DB 구조에서 동작하지 않으면 8000으로 보내지 않습니다.

   ```sh
   git diff <8000 버전> <8005 버전> -- backend/common backend/services/inventory backend/sql
   ```

3. 되돌릴 조회 주소를 1번에서 찾은 8000 서버에 직접 요청해 정상 응답과 재고 값을 확인합니다. 재고를 바꾸는 요청은 보내지 않습니다.

   관리자 인증도 확인합니다. 요청을 처리하는 8000과 8005가 모두 인증하면 `200`, 인증하지 않으면 `401`이어야 합니다. 맞는 토큰인데 `401`이면 그 서버의 `ADMIN_API_TOKEN` 설정을 확인합니다. 조회만 하므로 재고는 바뀌지 않습니다.

   ```sh
   # 127에서 터널을 열고 실행 (관리자 로그인 전환의 "다른 서버에 암호화해서 연결하기")
   # 127이면 8000과 8005, 128이면 18000과 18005. 요청을 처리하는 서버의 포트로 바꾼다
   read -rs ADMIN_TOKEN   # 관리자 토큰 입력. 화면과 명령 기록에 남지 않는다
   for port in <8000 또는 18000> <8005 또는 18005>; do
     url="http://127.0.0.1:$port/api/v1/admin/inventory/movements?limit=1"
     printf 'X-Admin-Token: %s\n' "$ADMIN_TOKEN" | curl -s -o /dev/null -w "$port 인증 %{http_code}\n" -H @- "$url"
     curl -s -o /dev/null -w "$port 미인증 %{http_code}\n" "$url"
   done
   unset ADMIN_TOKEN
   ```

4. 결과에 따라 되돌립니다.

   | 확인 결과 | 방법 |
   | --- | --- |
   | 모두 만족 | `haproxy.cfg`를 백업하고 위 `acl`과 `use_backend` 3줄만 뺍니다. `sudo haproxy -c -f /etc/haproxy/haproxy.cfg`를 통과하면 `sudo systemctl reload haproxy`를 실행합니다 |
   | 하나라도 다르거나 확인할 수 없음. 예비 서버에 이전 버전이 있음 | `--service inventory --action switch`로 이전 버전 서버로 전환합니다 ([HAProxy 트래픽 전환](#haproxy-트래픽-전환)) |
   | 위와 같지만 두 서버가 이미 같은 새 버전 | `standby-off`로 예비 서버를 뺀 뒤 그 서버를 직전 릴리스로 되돌리고([수동 롤백](#확인-및-수동-롤백)에서 `omni_backend`는 `omni_inventory`, 8000은 8005로 바꿈), `/health`를 확인한 다음 `switch`로 전환합니다 |

5. 복구한 뒤 운영 주소로 다시 확인합니다. 5분 동안 5xx가 없고 재고 값이 맞아야 합니다. 3번의 관리자 인증 확인도 운영 주소(HTTPS)로 다시 합니다. 되돌리는 순간에 보낸 입고·조정·이동은 [재고 변경 결과를 모를 때](#재고-변경-결과를-모를-때)에 따라 확인합니다.

### 관리자 로그인 전환

[설계 7장](../../../docs/superpowers/specs/2026-12-29-admin-login-design.md#7-적용-순서)의 순서로 진행하며, 배포·HAProxy·`.env` 변경은 각각 승인을 받습니다.

#### 다른 서버에 암호화해서 연결하기

서버 사이의 `http://192.168.0.x` 요청은 암호화되지 않습니다. **비밀번호, 로그인 쿠키, 토큰, 조회 키를 보내는 점검은 자기 서버(`127.0.0.1`)나 SSH 터널로만 합니다.** `curl -k`처럼 인증서 확인을 끄는 방법도 쓰지 않습니다.

127에서 128로 터널을 엽니다. 127의 18000번대 포트가 128의 8000번대 포트로 연결됩니다.

```sh
ssh -fN -M -S ~/.omni_tunnel -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:18000:127.0.0.1:8000 -L 127.0.0.1:18002:127.0.0.1:8002 -L 127.0.0.1:18003:127.0.0.1:8003 \
  -L 127.0.0.1:18004:127.0.0.1:8004 -L 127.0.0.1:18005:127.0.0.1:8005 test@192.168.0.128
for port in 8000 18000; do curl -s "http://127.0.0.1:$port/health"; echo; done   # 두 서버 모두 응답하는지 확인

ssh -S ~/.omni_tunnel -O exit test@192.168.0.128   # 점검이 끝나면 닫기
```

처음 연결할 때 호스트 키 지문이 나오면 128에서 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`로 본 값과 같은지 확인한 뒤 승인합니다. 다르면 연결하지 않습니다.

#### 배포 확인

8002, 8000, 8003, 8004, 8005를 두 서버에 모두 배포한 뒤, 127에서 위 터널을 열고 실행합니다. 비밀번호는 실행한 사람이 직접 입력합니다.

운영자 개인 계정 대신 **점검 전용 계정**을 씁니다. 평소에는 사용 중지해 두고 점검할 때만 켭니다.

```sh
cd /home/test/omni_backend/current
./venv/bin/python -m scripts.manage_admin add <점검용 이메일> --name 점검용   # 처음 한 번
./venv/bin/python -m scripts.manage_admin enable <점검용 이메일>              # 다음 점검부터

./venv/bin/python -m scripts.check_admin_login 0 10000

./venv/bin/python -m scripts.manage_admin disable <점검용 이메일>             # 끝나면 반드시 실행
./venv/bin/python -m scripts.manage_admin list                              # '사용 중지'인지 확인
```

- 두 서버의 8000·8002에서 각각 로그인하고, 그 로그인을 두 서버의 모든 서비스가 인식하는지와 로그아웃하면 모두 거절하는지 확인합니다. 포트가 18000번대이면 128입니다. 업무 데이터는 읽거나 바꾸지 않습니다.
- `모두 정상입니다.`가 나와야 다음 단계로 갑니다.
- **점검이 중간에 끊기거나 로그아웃에 실패해도 `disable`을 실행합니다.** 그 계정의 남은 로그인이 모두 삭제됩니다. 터널도 닫습니다.

HAProxy의 `is_user` 규칙에 `/api/v1/admin/auth/login`, `/api/v1/admin/auth/session`, `/api/v1/admin/auth/logout`을 추가하기 전과 후에, 운영 주소로 온 요청을 실제로 처리한 서비스를 확인합니다. 추가 전에는 `omni_backend`, 추가 후에는 `omni_user`의 활성 서버에만 나와야 합니다. **2026-12-29에 추가했고**, 운영 주소로 보낸 요청을 `omni_user`만 처리한 것을 확인했습니다.

124 안에서 확인할 때는 `127.0.0.1`이 아니라 `192.168.0.124`로 요청합니다. HTTPS를 이 주소에서만 받습니다.

```sh
curl -s -o /dev/null -w '%{http_code}\n' https://admin.omni.o-r.kr/api/v1/admin/auth/session   # 로그인 없이 401
# 두 서버에서 각각 실행
for unit in omni_backend omni_user; do
  echo "$unit $(journalctl -u $unit --since '-1 min' --no-pager -q | grep -c 'GET /api/v1/admin/auth/session')"
done
```

#### 기존 토큰과 조회 키를 비우기 전

**아래 네 가지를 순서대로 모두 확인한 뒤에만 비웁니다.** 사용 0건만으로는 비우지 않습니다. 주간·월간 작업이나 가끔 쓰는 도구는 관찰 기간에 나타나지 않을 수 있기 때문입니다.

**1. 사용처를 모두 전환했는지.** 아래 표에 빠진 것이 없는지 팀원 전체에게 묻고, 담당자가 전환 날짜를 적습니다. 개인 PC의 스크립트, 예약 작업, API 도구에 저장한 요청도 포함합니다.

| 사용처 | 쓰는 값 | 실행 주기 | 담당자 | 전환 날짜 |
| --- | --- | --- | --- | --- |
| 관리자 화면 (주문·문의·상품·물류 네트워크) | 토큰, 조회 키 | 수시 | `nomorehuman90` | |
| 가상 물류센터 센터 운영 | 토큰, 조회 키 | 수시 | `nomorehuman90` | |
| 이 문서의 토큰 점검 명령 | 토큰, 조회 키 | 되돌릴 때만 | `nomorehuman90` | |
| 127·128의 `root` 예약 작업 | 확인 전 | 확인 전 | `nomorehuman90` | |
| 다른 서버의 스크립트·예약 작업 | 확인 전 | 확인 전 | `nomorehuman90` | |
| 개인 PC의 스크립트와 API 도구 | 확인 전 | 확인 전 | `nomorehuman90` | |

2026-12-29에 127·128의 `test` 계정을 확인했을 때 예약 작업은 없었습니다. `확인 전`인 항목은 확인한 뒤 쓰는 값과 전환 날짜를 적고, 쓰지 않으면 `사용 안 함`과 확인 날짜를 적습니다. 새 사용처를 찾으면 행을 추가합니다.

**2. 인증 로그가 실제로 남는지.** 24시간을 세기 전에 확인합니다. `/health` 기록이 있어도 인증 로그는 빠질 수 있기 때문입니다.

1. [되돌리기](#되돌리기) 3번의 명령을 지금 쓰는 토큰과 조회 키로 실행합니다. 모두 `422`여야 합니다.
2. 5분 안에 두 서버에서 각각 실행해, 아래 표의 구분이 모두 나오는지 봅니다.

   ```sh
   for unit in omni_backend omni_product omni_order omni_inventory; do
     echo "== $unit"
     journalctl -u $unit --since '-5 min' --no-pager -q -o cat | grep -oE '관리자 요청 admin_id=(token|stock_key) ' | sort | uniq -c
   done
   ```

   | 서비스 | 나와야 하는 구분 |
   | --- | --- |
   | `omni_backend`(8000), `omni_inventory`(8005) | `token`, `stock_key` |
   | `omni_product`(8003), `omni_order`(8004) | `token` |

3. 하나라도 없으면 로그 설정을 고치고 1번부터 다시 합니다.
4. 모두 나오면 **점검 요청이 섞이지 않게** 잠시 기다린 뒤 시작 시각을 정합니다. 두 서버에서 같은 값을 쓰고 기록해 둡니다. 서버 시간은 UTC입니다.

   ```sh
   sleep 5; date '+%F %T'
   ```

관찰하는 동안에는 토큰이나 조회 키로 점검하지 않습니다. 점검했거나 위 서비스를 다시 배포했으면 1번부터 다시 하고 24시간을 새로 셉니다.

**3. 관찰하는 동안 로그가 끊기지 않았는지.** 시작 시각부터 업무 시간을 포함해 24시간이 지난 뒤 두 서버에서 각각 확인합니다. HAProxy가 계속 보내는 `/health` 기록으로 빈 시간을 찾습니다.

```sh
START='<2번에서 정한 시작 시각>'   # 예: 2026-12-30 09:00:00
for unit in omni_backend omni_product omni_order omni_inventory; do
  echo "== $unit $(systemctl is-active $unit)"
  journalctl -u $unit --since "$START" --no-pager -q -o short-iso | grep 'GET /health' | cut -c1-13 | sort | uniq -c
done
journalctl -u systemd-journald --since "$START" --no-pager -q | grep -iE 'suppressed|missed'   # 아무것도 나오지 않아야 함
```

- 8003, 8004, 8005는 두 서버 모두 24시간의 모든 시간대에 기록이 있어야 합니다. 정상이면 시간당 수백 건 이상입니다.
- 8000은 HAProxy가 `MAINT` 서버를 확인하지 않아 한쪽의 기록이 적은 것이 정상입니다. **두 서버를 합쳐** 빈 시간대가 없어야 합니다.
- 빈 시간대나 유실 기록이 있으면 0건으로 판단하지 않고, 원인을 해결한 뒤 2번부터 다시 합니다.

**4. 같은 기간에 기존 인증 사용이 0건인지.** 같은 `START`로 두 서버에서 각각 실행합니다. 처리 시각, 구분(`token`은 `ADMIN_API_TOKEN`, `stock_key`는 `WAREHOUSE_ADMIN_KEY`), 요청 주소가 나옵니다.

```sh
for unit in omni_backend omni_product omni_order omni_inventory; do
  echo "== $unit"
  journalctl -u $unit --since "$START" --no-pager -q -o short-iso | grep -E '관리자 요청 admin_id=(token|stock_key) '
done
```

남아 있으면 주소로 쓰는 곳을 찾습니다. `/orders`·`/inquiries`·`/products`는 관리자 화면, `/inventory/`는 가상 물류센터, `/warehouses/`는 두 화면 모두 쓸 수 있습니다. 열어 둔 이전 화면이면 새로고침하고, 직접 만든 스크립트면 담당자를 찾아 1번 표에 추가하고 바꾼 뒤 2번부터 다시 합니다.

**비울 때는 같은 값이 남은 파일도 함께 정리합니다.** 2026-12-29 기준으로 두 서버의 `/home/test/omni_backend/shared/.env` 말고도 `/home/test/omni_search/shared/.env`와 `/home/test/omni_backend/shared/.env.es-search-backup-*`에 이 설정이 있습니다. 백업 파일은 내용을 확인하고 담당자 승인을 받은 뒤 정리합니다.

#### 되돌리기

키를 비우기만 한 상태(설계 8번)에서는 새 토큰과 새 조회 키를 두 서버의 `.env`에 같은 값으로 넣고, `python -m scripts.check_settings`를 통과한 뒤 8000, 8003, 8004, 8005를 재시작하면 기존 방식이 다시 동작합니다. 아래 3번부터 6번까지 똑같이 확인합니다. 거점 위치 API를 로그인 없이 부르던 이전 관리자 화면까지 되돌리려면 그 변경도 되돌려 배포해야 합니다.

**기존 인증 코드를 삭제하기 전(설계 9번)에 두 방식을 모두 지원하는 마지막 버전을 기록합니다.** 서버에는 최근 릴리스 5개만 남으므로 폴더 이름이 아니라 커밋을 적습니다.

| 대상 | 마지막 호환 커밋 | 확인 날짜 |
| --- | --- | --- |
| 백엔드 (8000, 8002, 8003, 8004, 8005) | 삭제 PR 직전에 기록 | |
| 관리자 화면 | 삭제 PR 직전에 기록 | |
| 가상 물류센터 | 삭제 PR 직전에 기록 | |

코드를 삭제한 뒤에는 `.env`만 되돌려서는 이전 화면이 동작하지 않습니다. 다음 순서로 되돌립니다. 화면을 먼저 되돌리면 모든 요청이 401이 되므로 **백엔드가 먼저입니다.**

1. 삭제 PR을 되돌리는 PR을 만들어 위 백엔드 서비스를 모두 배포합니다.
2. 토큰과 조회 키를 새로 만들어 두 서버의 `.env`에 같은 값으로 넣고, `python -m scripts.check_settings`를 통과한 뒤 재시작합니다.
3. 두 서버가 같은 인증을 지원하는지 확인합니다. 위 `check_admin_login`이 통과하고, 새 토큰과 조회 키로 보낸 요청이 모두 `422`여야 합니다. 인증을 통과하면 입력 오류가 나는 주소라 업무 데이터를 읽지 않습니다. `401`이면 그 값을 인식하지 못한 것입니다. 127에서 터널을 열고 실행합니다.

   ```sh
   # 화면과 명령 기록에 남지 않는다. 각각 입력하고 Enter
   read -rs ADMIN_TOKEN; read -rs STOCK_KEY
   for offset in 0 10000; do   # 0은 127, 10000은 128
     for target in 8000/orders 8003/inquiries 8004/orders 8005/inventory/movements; do
       url="http://127.0.0.1:$((offset + ${target%%/*}))/api/v1/admin/${target#*/}?limit=0"
       printf 'X-Admin-Token: %s\n' "$ADMIN_TOKEN" | curl -s -o /dev/null -w "토큰 %{http_code} $url\n" -H @- "$url"
     done
     for port in 8000 8005; do
       url="http://127.0.0.1:$((offset + port))/api/v1/admin/warehouses/products/0"
       printf 'Authorization: Bearer %s\n' "$STOCK_KEY" | curl -s -o /dev/null -w "조회 키 %{http_code} $url\n" -H @- "$url"
     done
   done
   unset ADMIN_TOKEN STOCK_KEY
   ```

4. 한 서버라도 다르면 `standby-off`로 예비 서버를 뺀 상태를 유지합니다. 활성 서버가 다르면 통과한 서버로 [트래픽을 전환](#haproxy-트래픽-전환)합니다. **두 서버에서 토큰과 조회 키가 모두 통과한 뒤에만** `standby-on`으로 예비 서버를 다시 넣습니다.
5. 가상 물류센터, 관리자 화면 순서로 되돌리는 PR을 배포합니다.
6. 운영 주소에서 다음을 모두 확인해야 복구가 끝난 것입니다.
   - 관리자 화면: 주문·문의 목록이 나오고, 전국 물류 네트워크에서 조회 키로 거점별 재고가 조회됨
   - 가상 물류센터: 센터 운영 모드에서 조회 키와 토큰으로 상품 재고와 이동 내역이 조회됨
   - 점검용 계정을 사용 중지했고 터널을 닫음

**관리자 화면과 가상 물류센터의 센터 운영 모드는 서버가 `admin_id`와 `expires_in`을 보내야 열립니다.** 두 서버의 8000·8002에서 `check_admin_login`이 통과한 뒤 화면을 배포합니다. 8000이나 8002를 이 항목이 없는 버전으로 되돌리려면, **먼저 두 화면을 토큰·키 입력 방식의 이전 버전으로 되돌립니다.** 순서가 바뀌면 두 화면이 잠기지만 저장된 데이터에는 영향이 없습니다.

**HAProxy 설정은 대부분 되돌리지 않습니다.** 두 방식을 모두 지원하는 버전에는 8002에 로그인 API가 있기 때문입니다. 8002를 관리자 로그인 API가 없는 버전까지 되돌릴 때만, 배포하기 전에 `is_user`에서 관리자 주소 세 개를 뺍니다. 뺀 뒤에는 8000이 처리하므로 8000에 로그인 API가 있는지 먼저 확인합니다. 테이블 `admin_users`, `admin_sessions`는 지우지 않습니다.

## 확인 및 수동 롤백

```sh
systemctl status omni_backend
journalctl -u omni_backend -n 50
readlink /home/test/omni_backend/current
cat /home/test/omni_backend/current/REVISION
```

Discord 알림이나 로그에 `복구 미확인`이 있으면 위 명령으로 실행 중인 릴리스를 확인합니다. 되돌린 릴리스에 `REVISION`이 없는 경우에도 이렇게 표시합니다.
이때는 되돌린 상태를 그대로 두므로, `/health`와 `/openapi.json`을 직접 확인합니다.

직전 릴리스로 직접 되돌릴 때는 다음과 같이 실행합니다.

```sh
ln -sfn /home/test/omni_backend/releases/<이전 릴리스> /home/test/omni_backend/current
sudo systemctl restart omni_backend
curl -i http://127.0.0.1:8000/health
```
