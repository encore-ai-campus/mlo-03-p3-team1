# 주문(8004)·재고(8005) 서비스 분리 실행 설계

2026-12-24 작성, **초안 (팀 검토 전)**. 담당: 정상효

이 문서는 [백엔드 서비스별 폴더 분리 설계](2026-12-24-backend-service-split-design.md) 13장의 다음 작업 중 주문과 재고를 다룬다. 서버, HAProxy, Jenkins는 아직 바꾸지 않았다.

## 1. 목적

주문과 재고를 통합 앱(8000)에서 떼어 각자의 포트에서 실행한다. 한 서비스를 배포하거나 재시작할 때 다른 서비스가 멈추지 않게 하고, 담당자가 자기 서비스만 배포하고 되돌릴 수 있게 한다.

**완료 기준**

- 주문·재고 API가 8004·8005에서 처리되고, 브라우저가 부르는 주소와 응답은 그대로다.
- 주문과 재고를 각각 배포하고 되돌릴 수 있으며, 그동안 나머지 API는 계속 응답한다.
- 결제와 취소에서 주문과 재고가 지금처럼 함께 저장되거나 함께 취소된다.

## 2. 범위

| 하는 것 | 하지 않는 것 |
| --- | --- |
| 주문 8004, 재고 8005 실행과 배포 | DB 분리, 테이블 구조 변경 |
| HAProxy 경로 규칙과 전환 | API 주소·요청·응답 변경, 화면 수정 |
| 서비스별 배포와 롤백 | 서비스 간 HTTP 호출, Kafka 이벤트 전환 |
| 8000 통합 앱을 예비 경로로 유지 | 통합 앱에서 주문·재고 코드 제거 |

## 3. 정해진 것

| 포트 | 서비스 | 담당 |
| --- | --- | --- |
| 8001 | 검색 | 김한울 |
| 8002 | 사용자 | 고은빈 |
| 8003 | 상품 | 박완규 |
| **8004** | **주문** | **정상효** |
| **8005** | **재고** | **정상효** |

분석 API의 포트는 정해지지 않아 8000에 둔다.

8001은 이미 운영 중이다. 2026-12-24에 서버에서 확인한 내용은 다음과 같다.

| 항목 | 내용 |
| --- | --- |
| 실행 | 두 서버의 systemd 서비스 `omni_search`, 폴더 `/home/test/omni_search` (`releases`·`current`·`shared`로 통합 앱과 같은 구조) |
| 앱 | `app.api.user.search.main:app`. 폴더 분리 직전 `main`(a0c7e57)에 검색용 폴더만 추가한 코드이며, 추가한 폴더는 저장소에 없다 |
| 트래픽 | HAProxy가 `/api/v1/user/search/` 전체를 `search-server`로 보낸다. 128이 처리하고 127은 예비(`backup`)다 |
| 배포 | Jenkins 작업이 저장소에 없다. 커밋 번호를 남기는 `REVISION` 파일도 없다 |

## 4. 현재 구조에서 확인한 사실

- `services/order/main.py`와 `services/inventory/main.py`로 각 서비스만 실행할 수 있다.
- 두 서비스는 서로 import하지 않는다. 주문은 `common/stock/ledger.py`로 재고를 직접 차감하고 복원하며, 결제 저장과 같은 DB 트랜잭션을 쓴다.
- `deploy_backend.sh`와 `setup_backend_server.sh`는 `DEPLOY_ROOT`, `SERVICE_NAME`, `APP_PORT`를 환경변수로 받는다. 실행할 앱(`app.main`)과 HAProxy 백엔드 이름은 고정돼 있다.
- 관리자 화면과 쇼핑몰은 도메인이 달라도 같은 `/api/` 규칙으로 HAProxy를 거친다.
- `GET /health`는 DB를 확인하지 않고 어느 서비스인지도 알려 주지 않는다.

## 5. 검토한 방식

### 5-1. 실행과 배포

| 방식 | 장점 | 단점 |
| --- | --- | --- |
| **A. 서비스마다 릴리스 폴더와 systemd 서비스를 둔다 (추천)** | 따로 배포하고 되돌릴 수 있다. 기존 스크립트의 환경변수를 그대로 쓴다 | 서비스마다 `common/` 버전이 다를 수 있다 |
| B. 릴리스 하나를 여러 systemd 서비스가 함께 쓴다 | 버전이 항상 같고 Jenkins 변경이 작다 | 배포와 롤백이 함께 움직여 분리한 효과가 작다 |
| C. 서비스마다 컨테이너로 실행한다 | 실행 환경까지 분리된다 | 서버와 배포 방식을 새로 만들어야 한다 |

### 5-2. 주문과 재고의 연결

| 방식 | 장점 | 단점 |
| --- | --- | --- |
| **A. 지금처럼 공통 코드로 같은 DB에 저장한다 (추천)** | 결제와 재고 차감이 한 트랜잭션이다. 코드 변경이 없다 | 재고 규칙을 바꾸면 주문도 배포해야 한다 |
| B. 주문이 재고 서비스를 HTTP로 호출한다 | 재고 규칙이 한곳에 모인다 | 재고만 줄고 주문이 실패하는 경우의 복구 처리가 필요하고, 재고가 멈추면 결제도 멈춘다 |

A를 쓰면 8005가 멈춰도 결제와 취소는 계속된다. 반대로 `common/stock`을 바꿀 때는 7장의 순서를 지켜야 한다.

### 5-3. 두 서버의 역할

| 방식 | 장점 | 단점 |
| --- | --- | --- |
| **A. Blue/Green: 한 대만 처리하고 배포 때 전환한다 (추천)** | 8000과 같은 절차와 전환 스크립트를 쓴다. 새 버전을 확인한 뒤 전환한다 | 활성 서버가 멈추면 직접 전환해야 한다 |
| B. 주·예비(`backup`): 주 서버가 멈추면 자동으로 넘어간다 | 자동으로 이어받는다. 지금의 8001과 같다 | 배포 중 확인하지 않은 버전이나 이전 버전이 요청을 받을 수 있다 |

프로젝트 배포 방식이 Blue/Green이고, 주문은 데이터를 바꾸므로 A를 추천한다. 8001과 방식이 달라지므로 팀에서 하나로 맞출지 정한다.

## 6. 목표 구조

```text
브라우저 → HAProxy (192.168.0.124)
            ├─ 주문 주소      → order-server      127:8004 / 128:8004
            ├─ 재고 주소      → inventory-server  127:8005 / 128:8005
            ├─ 검색 주소      → search-server     8001 (운영 중)
            ├─ 그 외 /api/    → fastapi-server    8000 통합 앱
            └─ 화면           → nginx-server
                    모든 서비스 → 같은 MariaDB
```

### 6-1. 경로 규칙

`/api/v1`을 생략해 적는다. **아래 규칙은 기존 `/api/` 규칙보다 위에 둔다.**

| 대상 | 정확히 일치 | 앞부분 일치 |
| --- | --- | --- |
| 주문 8004 | `/user/auth/checkout`, `/user/auth/direct-checkout`, `/user/auth/claim`, `/user/auth/orders/search`, `/admin/orders` | `/admin/orders/` |
| 재고 8005 | `/user/products/stock` | `/user/store-stock/`, `/admin/inventory/`, `/admin/warehouses/`, `/admin/logistics-network/` |

- `/user/auth/` 전체를 한 서비스로 보내지 않는다. 사용자·주문·상품이 나눠 쓴다. 로그인 쿠키의 `path`가 `/api/v1/user/auth`라 주소도 바꾸지 않는다.
- 나중에 상품(8003)이 `/user/products/`를 가져갈 때 `/user/products/stock` 규칙이 먼저 와야 한다.

### 6-2. HAProxy 예시

검토용이며 운영 설정 원본을 보고 작성한 것이 아니다. 적용 전에 실제 `haproxy.cfg`와 맞춘다.

```haproxy
    acl is_order path /api/v1/user/auth/checkout /api/v1/user/auth/direct-checkout /api/v1/user/auth/claim /api/v1/user/auth/orders/search /api/v1/admin/orders
    acl is_order path_beg /api/v1/admin/orders/
    acl is_inventory path /api/v1/user/products/stock
    acl is_inventory path_beg /api/v1/user/store-stock/ /api/v1/admin/inventory/ /api/v1/admin/warehouses/ /api/v1/admin/logistics-network/
    use_backend order-server if is_order
    use_backend inventory-server if is_inventory
    # 기존 규칙: use_backend fastapi-server if is_api

backend order-server
    option httpchk GET /health
    server Order-01 192.168.0.127:8004 check
    server Order-02 192.168.0.128:8004 check disabled

backend inventory-server
    option httpchk GET /health
    server Inventory-01 192.168.0.127:8005 check
    server Inventory-02 192.168.0.128:8005 check disabled
```

### 6-3. 서버 실행 구성

| 항목 | 주문 | 재고 |
| --- | --- | --- |
| systemd 서비스 | `omni_order` | `omni_inventory` |
| 배포 폴더 | `/home/test/omni_order` | `/home/test/omni_inventory` |
| 실행 앱 | `services.order.main:app` | `services.inventory.main:app` |
| 포트 | 8004 | 8005 |

환경변수는 통합 앱의 `.env`를 함께 쓰는 방식을 제안한다. 8001은 파일을 따로 복사해 쓰며 지금은 모든 값이 같지만, 한쪽만 고치면 달라진다. 특히 다음 두 값이 서비스마다 다르면 문제가 생긴다.

- `ORDER_STAGE_INTERVAL_SECONDS`(운영 600초, 코드 기본값 1800초): 주문(8004)과 로그인·세션(8000)이 모두 주문 단계를 진행한다. 값이 다르면 부르는 화면에 따라 단계가 다르게 올라간다.
- `ADMIN_API_TOKEN`: 관리자 화면이 주문과 재고에 같은 토큰을 보낸다.

## 7. 공통 코드와 DB를 바꿀 때

서비스마다 릴리스가 다르므로, 공통 코드를 바꾼 PR은 사용하는 서비스를 모두 배포한다.

| 바꾼 코드 | 배포할 서비스 |
| --- | --- |
| `common/stock/ledger.py` | 주문, 재고, 상품 |
| `common/stock/queries.py` | 재고, 검색, 사용자 |
| `common/order_progress.py`, `common/member` | 주문, 상품, 사용자 |
| `common/core`, `common/database` | 모든 서비스 |

아직 분리하지 않은 서비스는 8000 통합 앱을 배포한다. 8000은 예비 경로이기도 하므로 주문·재고를 바꾼 뒤에도 같은 버전으로 맞춘다.

DB 구조 변경은 이전 버전과 새 버전이 함께 동작하도록 추가 → 전체 배포 → 이전 항목 제거 순서로 나누고, 매번 별도 승인을 받는다.

## 8. 필요한 변경

| 파일 | 변경 |
| --- | --- |
| `setup_backend_server.sh` | 실행 앱을 `APP_MODULE`로 받는다. `.env` 공유 경로를 받는다 |
| `deploy_backend.sh` | `import app.main` 검사를 `APP_MODULE`로 바꾼다. 헬스 체크 뒤 그 서비스의 API가 있는지 `/openapi.json`으로 확인한다 |
| `switch_backend_traffic.py` | 백엔드 이름, 서버 이름, 포트를 인자로 받는다. 기본값은 지금의 8000 설정으로 둔다 |
| `infra/jenkins/order/Jenkinsfile`, `infra/jenkins/inventory/Jenkinsfile` | 서비스별 Jenkins 작업 |
| `AGENTS.md`, `README.md`, 배포 README | 서버 구성, 포트, 라벨, 공통 코드 배포 규칙 |

서버를 설정할 때 `STOP_LEGACY=0`을 지정한다. 기본값은 `uvicorn main:app`으로 실행한 프로세스를 종료한다. 지금 두 서버에는 해당하는 프로세스가 없고 8001도 실행 명령이 달라 영향을 받지 않지만, 새 서비스 설정에는 필요 없는 동작이다.

배포 대상은 새 라벨 `Order`, `Inventory`와 `Blue`·`Green`의 조합으로 정하는 것을 제안한다. 지금은 `Backend`+색상 라벨이면 8000이 배포되므로, 서비스 라벨이 있을 때 8000을 함께 배포할지도 Jenkinsfile에서 구분해야 한다.

## 9. 진행 순서

재고를 먼저 옮긴다. 주문은 결제와 재고 차감이 함께 있어 문제가 생겼을 때 영향이 더 크다.

| 단계 | 내용 | 운영 영향 | 승인 |
| --- | --- | --- | --- |
| 1 | 스크립트와 Jenkinsfile 변경, 테스트 | 없음 | PR 리뷰 |
| 2 | 127·128에 재고 8005 설치, 서버에 직접 요청해 확인 | 요청은 받지 않음 | 서버 변경 |
| 3 | HAProxy에서 재고 **조회** 주소를 8005로 연결 | 재고 조회 | 트래픽 전환 |
| 4 | 재고 변경 주소(`/admin/inventory/`)를 8005로 연결 | 재고 전체 | 트래픽 전환 |
| 5 | 주문 8004 설치, 직접 요청해 확인 | 요청은 받지 않음 | 서버 변경 |
| 6 | 주문 검색을 먼저, 결제·취소와 관리자 주문을 나중에 연결 | 주문 전체 | 트래픽 전환 |

각 연결 후 하루 정도 오류와 응답 시간을 보고 다음 단계로 넘어간다. 기간은 팀에서 정한다.

**되돌리기**

- 경로를 옮긴 직후 문제가 생기면 해당 `use_backend` 줄을 빼고 HAProxy를 다시 불러온다. 8000 통합 앱에 같은 API가 있어 바로 이어받는다.
- 새 버전만 문제라면 이전 버전이 남은 서버로 전환한다. 두 서버가 모두 새 버전이면 직전 릴리스를 직접 실행한다.

## 10. 확인 방법

1. 기존 백엔드 테스트 전체 통과, 통합 앱과 단독 앱의 API 정의가 같은지 비교
2. 전환 스크립트: 8000·8001·8004·8005가 함께 있는 설정에서 요청한 백엔드만 바뀌는지 테스트
3. 전환 전: 8000과 8004·8005에 같은 읽기 요청을 보내 응답 비교
4. 전환 후: HAProxy 통계에서 요청이 새 백엔드로 가는지, 5xx가 없는지 확인
5. 주문 전환 후: 승인된 계정으로 주문과 취소를 한 번 하고 재고가 원래대로 돌아오는지 확인. 단계가 `배송 중`이 되기 전(운영 설정 기준 주문 후 20분 안)에 취소한다.
6. 재고 서비스를 멈춰도 결제가 되는지는 운영이 아닌 환경에서 확인

## 11. 위험

| 위험 | 대응 |
| --- | --- |
| 프로세스가 늘어 DB 연결이 늘어난다. 현재 설정은 프로세스마다 최대 15개라 두 서버에 두 서비스를 더하면 최대 60개가 늘 수 있다 | 2026-12-24 확인: 한도 151, 최대 사용 27, 당시 사용 12. 60개가 늘어도 한도 안이다. 다른 서비스까지 분리하기 전에 다시 확인 |
| 서버 메모리 부족 | 2026-12-24 확인: 두 서버 모두 1.9GB 중 약 1.1GB 여유. 앱 하나가 75~130MB를 써 두 서비스를 더할 수 있다. CPU는 1개라 설치 후 부하 확인 |
| 서비스별 `common/` 버전 차이 | 7장의 표대로 함께 배포 |
| HAProxy 설정을 여러 사람이 동시에 수정 | 적용 전에 열린 편집기(`.haproxy.cfg.swp`)가 있는지 확인하고 시간을 공유. `haproxy.cfg`를 저장소에서 관리하는 방안 검토 |
| `/health`가 정상이어도 DB 연결은 실패할 수 있다 | 배포 뒤 DB를 읽는 요청까지 확인 |

거점별 재고와 물류 네트워크 조회(`/admin/warehouses/`, `/admin/logistics-network/`)에는 지금 관리자 토큰 검사가 없다. 이번 분리로 바뀌지 않지만, 별도 작업으로 검토한다.

## 12. 결정이 필요한 것

| 질문 | 제안 | 결정할 사람 |
| --- | --- | --- |
| 8001 코드를 `services.search.main:app`으로 바꾸고 배포를 Jenkins로 옮길지 | 8004·8005와 같은 방식으로 맞춤 | 김한울 |
| 두 서버를 Blue/Green으로 할지, 8001처럼 주·예비로 할지 | Blue/Green | 팀 |
| 서비스별 Jenkins 작업과 라벨 이름 | 작업 2개, `Order`·`Inventory` 라벨 | 팀 |
| 분석 API의 포트 | 당분간 8000 유지 | 팀 |
| 8000 통합 앱을 언제까지 유지하나? | 5개 서비스가 모두 옮겨지고 안정될 때까지 | 팀 |
| `.env`를 함께 쓸지, 서비스별로 나눌지 | 함께 사용 | 팀 |
