# 백엔드 서비스별 폴더 분리 설계

2026-12-24 작성, 같은 날 사용자 승인 (A안: `services/` + `common/`, 폴더 분리까지만)

> 진행 상황: 2026-12-24에 분류 담당자가 1~3단계를 `refactor/backend-service-split` 브랜치에서 한 번에 진행했다. 2단계는 서비스별 커밋으로 나눴고, 관리자 API가 하나인 order·analytics는 `api/admin.py`, 둘 이상인 product·inventory는 원래 파일명을 쓴다.

## 1. 목적

2026-12-24 회의에서 백엔드를 사용자·상품·검색·주문·재고로 나누기로 했다.
이번 작업은 담당자별로 코드 위치를 나눠 서로의 파일을 건드리지 않고 개발하게 하고, 이후 서비스별 실행·배포로 넘어갈 수 있게 준비한다.

**완료 기준**: 기존 API 58개의 메서드·경로·응답이 그대로이고, 서비스끼리 서로 import하지 않으며, 기존 테스트가 모두 통과한다.

## 2. 범위

| 하는 것 | 하지 않는 것 |
| --- | --- |
| 서비스별 폴더로 코드·테스트 이동 | 서비스별 포트 실행, 서버 배포, 트래픽 전환 |
| 여러 담당이 섞인 파일 분리 | DB 분리, 테이블 구조 변경 |
| 공통 코드를 `common/`으로 이동 | API 경로·요청·응답 변경, 프론트엔드 수정 |
| 서비스 간 import 금지 테스트 추가 | Jenkins·HAProxy·systemd 설정 변경, 라이브러리 추가 |

이번 단계에서 운영 서버는 지금처럼 `app.main:app` 하나를 8000번에서 실행한다. 즉 결과물은 아직 독립 배포되는 마이크로서비스가 아니라, 그 직전 단계다.

## 3. 검토한 방식

| 방식 | 장점 | 단점 |
| --- | --- | --- |
| **A. `services/` + `common/` (선택)** | 담당 영역이 분명하고, 나중에 따로 실행 가능 | `common/` 변경이 모든 서비스에 영향 |
| B. 독립 프로젝트 5개 | 배포까지 완전 독립 | 공통 코드 중복, 결제 트랜잭션 재설계 필요 |
| C. 앱 하나에서 폴더만 분리 | 변경이 가장 적음 | 따로 실행하려면 다시 나눠야 함 |

A안을 고른 이유: 결제의 단일 트랜잭션과 현재 배포 방식을 유지하면서 담당 영역을 나눌 수 있다.

## 4. 폴더 구조

```text
backend/
├── app/
│   ├── main.py                     # 유지: 모든 서비스 라우터를 모아 8000번에서 실행
│   └── consumers/kafka_to_mongo.py # 유지: 새 위치의 main()을 호출하는 연결 파일
├── common/
│   ├── core/                       # config, exceptions, permissions
│   ├── database/                   # connection, dependencies
│   ├── member/                     # 로그인 세션 확인, 회원 상태 조회
│   ├── stock/                      # ledger(재고 증감), queries(재고 조회)
│   ├── product_queries.py          # 상품 정보 조회
│   ├── order_progress.py           # 주문 단계 자동 진행
│   ├── app_factory.py              # 앱 생성, .env 로드, 예외 처리기·/health 등록
│   ├── health.py
│   └── enums.py, pagination.py, response.py, search.py
├── services/
│   ├── user/
│   ├── product/                    # consumers/ 포함
│   ├── search/
│   ├── order/
│   ├── inventory/
│   └── analytics/
├── conftest.py                     # 공통 테스트 픽스처
├── tests/                          # 특정 서비스에 속하지 않는 테스트
├── scripts/                        # 위치 유지, import만 수정
└── sql/                            # 변경 없음
```

각 서비스의 내부 구조는 같다. 필요 없는 폴더나 파일은 만들지 않는다.

```text
services/order/
├── main.py          # 서비스 단독 실행용 앱(로컬 확인용, 이번에는 배포하지 않음)
├── router.py        # 이 서비스의 모든 API를 전체 경로로 등록
├── api/             # user.py, admin.py
├── schemas/
├── services/
├── repositories/
└── tests/
```

- `app/main.py`는 각 서비스의 `router.py`와 `common/health.py`만 등록한다.
- 서비스의 `main.py`도 같은 `router.py`를 등록하므로 API 정의는 한 곳에만 있다.
- 관리자 토큰 검증(`require_admin_token`)은 현재와 같은 API에 그대로 적용한다. `warehouses`, `logistics-network`, `analytics`의 현재 인증 방식도 바꾸지 않는다.

## 5. 담당과 API

아래 경로에서 `/admin/*` 앞에는 `/api/v1`, 나머지 앞에는 `/api/v1/user`가 붙는다.

| 서비스 | 담당 | API |
| --- | --- | --- |
| user | 고은빈 | `/auth/signup`, `login`, `session`, `logout`, `withdraw`, `preferences`, `profile`, `password` |
| product | 박완규 | `/products`, `/products/{pid}/stats`·`reviews`·`questions`, `/auth/review`, `/auth/inquiry`, `/admin/products/*`, `/admin/inquiries/*` |
| search | 김한울 | `/search/products`, `/search/storefront/products`, `/search/stores`, `/search/faq` |
| order | 정상효 | `/auth/checkout`, `/auth/direct-checkout`, `/auth/claim`, `/auth/orders/search`, `/admin/orders/*` |
| inventory | 정상효 | `/store-stock/*`, `/products/stock`, `/admin/inventory/*`, `/admin/warehouses/*`, `/admin/logistics-network/*` |
| analytics | 기존 분석 담당자 | `/admin/analytics/*` |

- 장바구니·찜은 `/auth/preferences` 한 API에서 배송지·관심 매장과 함께 저장하므로 user에 둔다.
- 주문·리뷰·문의 API도 `/auth` 아래 주소를 유지한다. 로그인 쿠키의 `path`가 `/api/v1/user/auth`라서 주소를 바꾸면 쿠키가 전송되지 않는다.
- analytics는 회의의 5개 분류에 없지만 다른 서비스에 넣을 곳이 없어 별도 폴더로 둔다. (제안)

## 6. 지켜야 할 규칙

1. `services/A`는 `services/B`를 import하지 않는다. 함께 쓰는 코드는 `common/`에 둔다.
2. `common/`은 `services/`나 `app/`을 import하지 않는다.
3. `common/`에는 두 서비스 이상이 실제로 쓰는 코드만 둔다.
4. `common/` 변경은 아래 관리 담당과 사용하는 서비스 담당의 리뷰를 받는다.
5. 패키지의 `__init__.py`에는 import를 넣지 않는다. Kafka 컨슈머 환경에는 FastAPI·SQLAlchemy가 설치되지 않아, import가 있으면 컨슈머가 시작되지 않는다.
6. 이동하면서 SQL, 오류 문구, 응답 형식을 고치지 않는다. 개선은 별도 PR로 한다.

| 공통 코드 | 관리 담당 |
| --- | --- |
| `common/core`, `common/database`, 기타 도구 | 분류 담당자 |
| `common/member` | 고은빈 |
| `common/product_queries.py` | 박완규 |
| `common/stock`, `common/order_progress.py` | 정상효 |

1·2번은 `tests/test_module_boundaries.py`를 확장해 자동으로 검사한다. 상대 import도 실제 모듈 경로로 바꿔 검사한다.

## 7. 섞인 파일 나누기

여러 담당이 함께 쓰는 파일은 **1단계에서 한 사람이 모두 나눈다.** 각자 나누면 같은 파일에서 충돌하기 때문이다.

### `repositories/member_repository.py`

| 이동할 곳 | 내용 |
| --- | --- |
| `common/member/repository.py` | `Members`의 `run`, `rows`, `identify`, `advance`, `event`, `read`, `attach_payments`, `saved_items`, `age_picks`와 `order_with_claim` |
| `services/user/repositories/member_repository.py` | `find`, `current_credentials`, `start`, `end`, `withdraw`, `check_stores`, `preferences`, `profile`, `change_password` |
| `services/order/repositories/checkout_repository.py` | `checkout`, `claim`, `search_order_ids` |
| `services/product/repositories/review_repository.py` | `review`, `inquiry` |

서비스로 옮기는 메서드는 `Members` 객체를 첫 인자로 받는 함수로 바꾼다. 예: `checkout(member, data)`

### `services/user/member_service.py`

- `Unauthorized`, `digest`, 공통 세션 처리는 `common/member/service.py`로 옮긴다.
- `login`, `verify`와 로그아웃·탈퇴·비밀번호 변경 처리는 user, `search_orders`는 order로 옮긴다.
- 공통 세션 처리는 아래 순서를 **한 트랜잭션 안에서** 유지한다.
  1. 세션 확인. 없으면 조회는 `None`, 변경은 401
  2. 시간 경과에 따른 주문 단계 진행
  3. `revision` 확인과 증가
  4. 서비스가 넘긴 함수 실행
  5. 최신 회원 상태 반환
- 로그아웃은 1번 앞에서 끝나고, 탈퇴는 3번을 거치지 않으며, 비밀번호 변경은 회원 상태를 반환하지 않는다. 이 차이를 유지한다.
- `preferences`만 `{"revision": ...}`을 반환한다. 공통 코드가 user의 `Preferences`를 알 필요가 없도록, 타입 검사 대신 인자로 구분한다.
- `IntegrityError`를 409로 바꾸는 처리도 공통 세션 처리에 남긴다.

### 그 밖의 섞인 파일

| 현재 파일 | 이동할 곳 |
| --- | --- |
| `api/user/auth.py` | `MemberRoute`, `token`, `COOKIE` → `common/member/http.py`. API는 5장의 담당별로 분리 |
| `api/user/router.py` | 상품 API → product, 검색 API → `api/user/search.py`로 분리해 2단계에서 search로 이동, `/products/stock` → inventory |
| `api/router.py`, `api/admin/router.py` | 등록 내용과 관리자 토큰 검증을 서비스별 `router.py`로 옮긴 뒤 삭제 |
| `schemas/user/member.py` | `Name`, `Store`, `Revision`, `Address` → `common/member/schemas.py`<br>`Withdrawal`, `Alert`, `Preferences`, `Profile`, `PasswordChange` → user<br>`DirectItem`, `Checkout`, `OrderSearch`, `Claim` → order<br>`Review`, `Inquiry` → product |
| `repositories/catalog_repository.py` | `PRODUCT_SELECT`, `_product`(→ `product_row`), `read_products` → `common/product_queries.py`<br>`read_stock` → `common/stock/queries.py`<br>`_keyword_condition`, `search_product_ids` → search<br>나머지 → product |
| `services/user/catalog_service.py` | `load_stock` → inventory, 나머지 → product. 함께 쓰는 `mongo_product_repository.py`도 product로 이동 |
| `services/user/auth_service.py`, `repositories/user_repository.py`, `schemas/user/auth.py` | 전체 → user (로그인·비밀번호 확인이 사용) |
| `repositories/order_repository.py` | `progress_by_elapsed_time`, `FINAL_STAGE`, `_CLAIM`, `_NO_CLAIM` → `common/order_progress.py` (다른 파일에서도 쓰므로 `CLAIM_EXISTS`, `NO_CLAIM`으로 변경), 나머지 → order |
| `repositories/inventory_repository.py` | 전체 → `common/stock/ledger.py` (주문 출고·취소 복구, 상품 등록, 재고 관리에서 사용) |
| `repositories/store_stock_repository.py` | 전체 → `common/stock/queries.py` (검색·재고·회원에서 사용) |

결제는 주문 생성 → 재고 차감 → 모의 결제 기록 → 장바구니 비우기를 한 DB 연결로 처리한다. order가 `common/stock/ledger.py`를 직접 호출해 지금처럼 실패 시 전체가 롤백되게 한다.

## 8. 담당별 이동 목록

2단계에서 각자 옮길 파일이다. 표에 `app/`은 생략했다. 사용자 서비스는 모든 코드가 7장의 섞인 파일과 연결되어 있어 1단계에서 이동이 끝난다. 고은빈은 1단계 PR을 리뷰하고 이후 user와 `common/member`를 관리한다.

| 담당 | 옮길 파일 |
| --- | --- |
| 박완규 (product) | `api/admin/{products,inquiries}.py`, `schemas/admin/{product,inquiry}.py`, `services/admin/{product,inquiry}_service.py`, `repositories/{product,inquiry}_repository.py`, `consumers/kafka_to_mongo.py` |
| 김한울 (search) | `api/user/search.py`(1단계에서 분리), `services/user/search_service.py`, `repositories/{elasticsearch_product,product_search_document}_repository.py`, `common/product_search.py`, `core/elasticsearch.py` |
| 정상효 (order) | `api/admin/orders.py`, `schemas/admin/order.py`, `services/admin/order_service.py` |
| 정상효 (inventory) | `api/user/store_stock.py`, `api/admin/{inventory,warehouses,logistics_network}.py`, `schemas/admin/{inventory,warehouse,logistics_network}.py`, `services/user/store_stock_service.py`, `services/admin/{inventory,warehouse,logistics_network}_service.py`, `repositories/{inventory_history,warehouse,logistics_network}_repository.py` |
| 분석 담당자 (analytics) | `api/admin/analytics.py`, `schemas/admin/analytics.py`, `services/admin/{analytics_service,analytics_calculator}.py`, `repositories/analytics_repository.py` |

### 테스트

| 이동할 곳 | 테스트 |
| --- | --- |
| user | `user/test_auth.py`, `user/test_member.py`의 회원 부분 |
| product | `admin/test_{products,inquiries}.py`, `test_kafka_to_mongo.py`, `user/test_products.py`의 상품 부분, `user/test_member.py`의 리뷰·문의 부분 |
| search | `user/test_elasticsearch_search.py`, `test_product_search_documents.py`, `user/test_products.py`의 상품·매장 검색 부분 |
| order | `admin/test_orders.py`, `user/test_member.py`의 결제·취소·클레임 부분, `user/test_products.py`의 주문 검색 부분 |
| inventory | `admin/test_{inventory,warehouses,logistics_network,stock_ledger}.py`, `user/test_products.py`의 재고 부분 |
| analytics | `admin/test_{analytics,analytics_calculator,analytics_repository,seed_analytics}.py` |
| `tests/`에 유지 | 스크립트 테스트, 경계 테스트, 공통 회원 세션 테스트 |

- 섞인 `test_member.py`, `test_products.py`는 1단계에서 나눈다. 공용 `catalog_engine`과 기존 픽스처는 `backend/conftest.py`로 옮긴다.
- 테스트를 옮기면 `parents[2]`로 `sql/`을 찾는 코드와 monkeypatch 대상 경로도 함께 고친다.
- 서비스마다 테스트 파일명이 같아도 충돌하지 않도록 각 `tests/`에 `__init__.py`를 둔다.

### 옮기지 않는 파일

설명 주석만 있는 자리표시 파일 71개(`carts.py`, `payment_repository.py`, `services/shared/*` 등)는 옮기지 않고 3단계에서 삭제한다. 삭제 직전에 여전히 주석뿐인지, 다른 브랜치에서 작업 중인지 확인한다. 주석뿐인 테스트 파일은 이번에 삭제하지 않는다. `scripts/seed_{admin,inventory,orders,products,users}.py` 5개도 주석뿐이지만 README에 생성 예정으로 적혀 있어 남긴다.

## 9. 작업 순서

| 단계 | 담당 | 내용 | PR |
| --- | --- | --- | --- |
| 1. 공통 준비 | 분류 담당자 | `common/` 생성, 7장의 섞인 파일·테스트 분리, 서비스별 `router.py`·`main.py` 생성, 경계 테스트 추가 | 1개 |
| 2. 서비스 이동 | 각 담당자 | 8장의 파일 이동과 import 수정 | 서비스별 1개, 동시 진행 가능 |
| 3. 정리 | 분류 담당자 | 자리표시 파일과 빈 `app/` 폴더 삭제, 문서 수정 | 1개 |

- **1단계 PR이 머지되기 전에는 2단계를 시작하지 않는다.** 1단계 동안 7장의 파일은 다른 브랜치에서 수정하지 않는다.
- 1단계의 `router.py`는 아직 `app/`에 남은 API를 임시로 불러온다. 2단계에서는 자기 서비스의 `router.py`만 고치므로 `app/main.py`에서 충돌하지 않는다.
- 경계 테스트는 1단계에서 서비스 간 import를 막고, 3단계에서 `services/` → `app/` import도 막는다.
- 스크립트의 import는 해당 파일을 옮기는 PR에서 함께 고친다. 아직 커밋되지 않은 `load_synthetic_catalog.py`도 `app.database.connection`을 사용하므로, 그 작업을 커밋할 때 `common.database.connection`으로 고친다.
- 각 PR은 머지 후 바로 동작해야 한다. 문제가 생기면 그 PR만 되돌린다.

## 10. 배포 호환성

이번에는 배포 설정을 바꾸지 않으므로 아래 두 실행 경로가 계속 동작해야 한다.

| 실행 경로 | 유지 방법 |
| --- | --- |
| `uvicorn app.main:app` | `app/main.py` 유지 |
| `python -m app.consumers.kafka_to_mongo` | 새 위치의 `main()`을 호출하는 연결 파일 유지 |

- `.env` 위치는 `backend/.env` 그대로다. 파일 깊이가 달라지는 컨슈머는 `parents[2]`를 `parents[3]`으로 고친다.
- 배포 파일은 `backend/` 전체를 묶으므로 `common/`과 `services/`도 포함된다.
- 제외 규칙은 `./tests`뿐이라 `services/*/tests`와 `conftest.py`도 배포 파일에 들어간다. 실행에는 영향이 없다.
- Jenkins 문법 검사는 `backend/app`만 확인한다. 새 폴더의 import 오류는 배포 스크립트의 `import app.main` 검사가 서비스 재시작 전에 잡는다.

## 11. 검증

각 PR에서 확인한다.

1. `backend/`에서 `python -m pytest` 전체 통과. 분리 전 기준은 **296개 통과**(2026-12-24, 커밋된 테스트 기준: 관리자 179, 사용자 68, 공통 49)이며, 테스트 수가 줄지 않아야 한다.
2. 분리 전후 `app.openapi()`의 메서드·경로 목록과 요청 파라미터·본문이 같은지 비교. 현재 58개다.
3. `python -c "import app.main"`과 각 서비스의 `services.<이름>.main` import 성공.
4. `requirements-consumer.txt`만 설치한 환경에서 `import app.consumers.kafka_to_mongo` 성공.
5. 1단계는 가입, 로그인, 장바구니 저장, 결제, 주문 취소를 테스트용 DB에서 확인. 운영 DB에는 쓰지 않는다.

## 12. 수정할 문서

- `README.md` 2-3 저장소 구성, `backend/README.md` 디렉터리 구성
- `docs/backend_feature_modules.md` 파일 소유권과 경계 규칙
- 이전 경로를 적은 `backend/signup.md`, `backend/warehouse.md`, `docs/elasticsearch_product.md`, `docs/product_search*.md`, `infra/consumer/README.md`
- `README.md` 2-6 화면 명세와 2-7 API 명세는 화면과 API가 바뀌지 않으므로 수정하지 않는다.

## 13. 남는 한계와 다음 작업

- 모든 서비스가 한 프로세스와 DB를 공유하므로 장애와 배포는 아직 분리되지 않는다.
- 다른 서비스의 테이블을 직접 읽는 SQL이 남는다. 예: 회원 상태 조회가 주문·리뷰를 읽고, 리뷰 작성이 주문을 확인한다.
- 다음 작업은 서비스별 포트, Jenkins·systemd 구성, HAProxy 경로 규칙이다. `/products/stock`(재고)과 `/products/*`(상품)처럼 겹치는 경로는 더 구체적인 규칙을 먼저 적용해야 한다. 서버 변경은 별도 승인을 받는다.
