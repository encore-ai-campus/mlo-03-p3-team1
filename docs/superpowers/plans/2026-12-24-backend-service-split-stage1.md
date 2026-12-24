# 백엔드 서비스 폴더 분리 1단계(공통 준비) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 공통 코드와 여러 담당이 섞인 파일을 나눠, 2단계에서 팀원들이 서로 충돌 없이 자기 서비스 파일을 옮길 수 있게 한다.

**Architecture:** 공통 코드는 `backend/common/`, 담당별 코드는 `backend/services/<이름>/`에 둔다. 서비스마다 `router.py`가 자기 API를 전체 경로로 등록하고, `app/main.py`는 여섯 라우터를 모아 지금처럼 앱 하나로 실행한다. 아직 옮기지 않은 API는 `router.py`가 `app/`에서 임시로 불러온다.

**Tech Stack:** Python, FastAPI, SQLAlchemy, pytest. 새 라이브러리 없음.

**Spec:** `docs/superpowers/specs/2026-12-24-backend-service-split-design.md`

## Global Constraints

- API 58개의 메서드·경로·요청·응답을 바꾸지 않는다. `app.openapi()` 결과가 분리 전과 완전히 같아야 한다.
- API 함수명과 Pydantic 클래스명을 바꾸지 않는다(OpenAPI에 나타난다).
- SQL, 오류 문구, 응답 형식을 고치지 않는다. 한국어 주석도 코드와 함께 옮긴다.
- `services/A`는 `services/B`를 import하지 않는다. `common/`은 `services/`·`app/`을 import하지 않는다. `services/`에서 `app/`을 import할 수 있는 파일은 `router.py`뿐이다.
- `common`은 절대 import(`from common.core.config import ...`), 같은 서비스 안은 상대 import를 쓴다.
- `__init__.py`는 주석 한 줄만 둔다. import를 넣지 않는다.
- `uvicorn app.main:app`과 `python -m app.consumers.kafka_to_mongo`가 계속 동작해야 한다.
- DB 구조, Jenkins·HAProxy·systemd 설정, `requirements*.txt`, 프론트엔드를 바꾸지 않는다. 운영 DB에 쓰지 않는다.
- 자리표시 파일은 이번 단계에서 옮기거나 삭제하지 않는다.
- 파일 전체를 옮길 때는 `git mv`를 쓴다. 커밋 메시지는 `[refactor] ...` 형식이다.

## Review Focus

1. 만료된 세션으로 저장·주문 요청 → 빈 성공 응답이 아니라 401, DB 변경 없음 (Task 1)
2. 관리자 라우터를 옮기며 토큰 검증 누락 → 토큰 없이 접근하면 계속 거부 (Task 1)
3. 다른 창에서 먼저 저장한 뒤의 요청 → 409, 이후 SQL 실행 없음 (Task 1)
4. 탈퇴 시 비밀번호 오류 → 401, 회원과 쿠키가 그대로 남음 (Task 1)
5. 주문 취소 연속 클릭 → 두 번째는 500이 아니라 409, 재고 복원 없음 (Task 1)

## 실행 준비

- `main`에 커밋되지 않은 파일이 있으므로 별도 worktree에서 작업한다. 브랜치는 `refactor/backend-service-split`이다.
- 명령은 Git Bash로 `backend/`에서 실행한다. `python`은 아래 가상환경의 Python이다.
- 이 PC는 pytest 기본 임시 폴더에 권한 오류가 있어 `--basetemp`를 지정한다.
- 아래에서 **전체 테스트**는 다음 명령이다. 실패 0개여야 한다.

```bash
python -m pytest -q --basetemp=.venv/pytest_tmp
```

- **OpenAPI 비교**는 다음 명령이다. 오류 없이 `same`이 출력되어야 한다.

```bash
python -c "import json,sys; from app.main import app; assert json.load(open(sys.argv[1],encoding='utf-8'))==json.loads(json.dumps(app.openapi())); print('same')" /tmp/omni_openapi_before.json
```

## 1단계가 끝났을 때의 파일

```text
backend/
├── conftest.py
├── app/main.py                         # create_app(여섯 라우터)
├── common/
│   ├── app_factory.py                  # create_app
│   ├── health.py, enums.py, pagination.py, response.py, search.py
│   ├── core/{config,exceptions,permissions}.py
│   ├── database/{connection,dependencies}.py
│   ├── member/{http,repository,schemas,service}.py
│   ├── stock/{ledger,queries}.py
│   ├── product_queries.py
│   └── order_progress.py
└── services/
    ├── user/       router main api/user schemas/{auth,member} services/{auth,member}_service repositories/{user,member}_repository
    ├── product/    router main api/user schemas/user services/{catalog,review}_service repositories/{catalog,review,mongo_product}_repository
    ├── search/     router main repositories/catalog_search_repository
    ├── order/      router main api/user schemas/user services/member_order_service repositories/{order,checkout}_repository
    ├── inventory/  router main api/user services/product_stock_service
    └── analytics/  router main
```

---

### Task 1: 기준 저장과 현재 동작 고정

**Files:**
- Create: `backend/tests/test_member_contract.py`

**Interfaces:**
- Produces: `/tmp/omni_openapi_before.json`, 이후 모든 Task에서 import 경로 외에는 수정하지 않는 HTTP 수준 테스트

- [ ] **Step 1: worktree와 가상환경 준비**

최신 `origin/main`에서 worktree를 만들고, 설계 문서와 이 계획을 복사해 `[docs] 백엔드 서비스 분리 설계와 1단계 계획 추가`로 커밋한다. `backend/.venv`를 만들고 `requirements-dev.txt`를 설치한다(`.venv`는 `.gitignore`에 있음).

- [ ] **Step 2: 기준 측정**

전체 테스트를 실행한다. 2026-12-24 `a0c7e57` 기준 **296 passed**다. 최신 `main`의 수가 다르면 그 수를 새 기준으로 적어 둔다. 이어서 OpenAPI를 저장한다.

```bash
python -c "import json,sys; from app.main import app; json.dump(app.openapi(), open(sys.argv[1],'w',encoding='utf-8'))" /tmp/omni_openapi_before.json
```

- [ ] **Step 3: 테스트 작성**

내부 함수를 monkeypatch하지 않고 SQL을 기록하는 가짜 DB만 사용해, 리팩터링 뒤에도 그대로 쓸 수 있게 한다.

```python
class Result:   # Result(scalar=None, row=None, rowcount=1): scalar(), first(), rowcount. scalars()/mappings()/all()/반복은 빈 결과
class Connection:   # Connection(**overrides): execute(statement, params) → 공백을 정리한 SQL을 calls에 기록
```

`execute`의 결과 결정 순서:
1. `overrides`의 키가 SQL에 포함되면 그 값을 반환하고, 값이 예외면 발생시킨다.
2. `SELECT user_id FROM user_sessions` → `Result(scalar=5)`
3. `password_hash FROM users` → `user_id=5`와 `"current password 1234"`의 argon2 해시를 가진 행
4. 그 외 → `Result()`

`post(path, body, **overrides) -> (response, connection)`은 `get_db_engine`을 교체하고 `TestClient(app, base_url="https://testserver")`로 `/api/v1/user/auth/<path>`에 요청한다. 쿠키 `omni_session=t`와 헤더 `X-Omni-Request: 1`을 보낸다. 끝나면 `dependency_overrides`를 비운다.

| 테스트 | 요청 | 확인 |
| --- | --- | --- |
| `test_preferences_returns_only_next_revision` | `preferences`, revision 3 | 200, `data == {"revision": 4}` |
| `test_expired_session_cannot_change_anything` | `preferences`, 세션 조회 결과 `Result()` | 401, `UNAUTHORIZED`, `len(calls) == 1` |
| `test_stale_revision_stops_before_saving` | `preferences`, `UPDATE users SET revision`의 rowcount 0 | 409, 마지막 SQL이 revision UPDATE |
| `test_withdraw_does_not_need_revision` | `withdraw`, 맞는 비밀번호 | 200, `data is None`, `DELETE FROM users` 있음, revision UPDATE 없음, `set-cookie`에 `Max-Age=0` |
| `test_wrong_password_keeps_account_and_cookie` | `withdraw`, 틀린 비밀번호 | 401, `DELETE` 없음, `set-cookie` 없음 |
| `test_password_change_ends_all_sessions` | `password`, 새 비밀번호 15자 이상 | 200, `data is None`, `message == "다시 로그인해 주세요."`, `DELETE FROM user_sessions WHERE user_id` 있음 |
| `test_logout_only_deletes_current_session` | `logout` | 200, SQL은 `DELETE FROM user_sessions WHERE token_hash` 1개 |
| `test_duplicate_cancel_is_conflict` | `claim` "주문 취소", `SELECT stage` 결과 0, `INSERT INTO order_claims`가 `IntegrityError` | 409, `UPDATE order_payments` 없음 |

관리자 토큰 검증은 다음 테스트로 고정한다.

```python
@pytest.mark.parametrize("path", ["products/options", "orders", "inquiries", "inventory/movements"])
def test_admin_routes_stay_protected(client, monkeypatch, path):
    monkeypatch.setenv("ADMIN_API_TOKEN", "test-token")
    get_settings.cache_clear()   # 테스트 뒤에도 비운다
    assert client.get(f"/api/v1/admin/{path}").status_code == 401
```

- [ ] **Step 4: 현재 코드에서 통과 확인**

Run: `python -m pytest -q --basetemp=.venv/pytest_tmp tests/test_member_contract.py`
Expected: 12 passed. 아직 리팩터링 전이므로 처음부터 통과해야 한다. 실패하면 앱이 아니라 테스트를 고친다.

- [ ] **Step 5: 커밋** — `[test] 서비스 분리 전 회원 API와 관리자 인증 동작 고정`

---

### Task 2: `common/` 기반과 경계 테스트

**Files:**
- Move: `app/core/{config,exceptions,permissions}.py` → `common/core/`, `app/database/{connection,dependencies}.py` → `common/database/`, `app/common/{enums,pagination,response,search}.py` → `common/`, `app/api/health.py` → `common/health.py`
- Create: `common/app_factory.py`, 필요한 `__init__.py`
- Modify: `app/main.py`, `app/api/router.py`, 이동한 모듈을 import하는 `app/`·`tests/`·`scripts/` 파일
- Test: `tests/test_module_boundaries.py`

**Interfaces:**
- Produces: `create_app(*routers: APIRouter) -> FastAPI` — `backend/.env` 로드, 예외 처리기 등록, health 라우터와 전달받은 라우터 등록

`app/core/elasticsearch.py`와 `app/common/product_search.py`는 검색 담당이 2단계에서 옮기므로 그대로 둔다. 두 파일의 import만 고친다.

- [ ] **Step 1: 경계 테스트 작성**

`test_module_boundaries.py`에 다음 함수를 만든다. 경로는 모두 `backend/` 기준 POSIX 문자열이다.

```python
def imported_modules(relative_path: str, source: str) -> list[str]   # 상대 import를 절대 모듈 경로로 바꾼다
def violations(relative_path: str, modules: list[str]) -> list[str]  # Global Constraints의 import 규칙 위반만 반환한다
```

```python
def test_relative_import_is_resolved():
    source = "from ...order.repositories import order_repository"
    assert "services.order.repositories.order_repository" in imported_modules("services/user/services/a.py", source)

@pytest.mark.parametrize("path, module, allowed", [
    ("services/user/services/a.py", "services.order.repositories", False),
    ("services/user/services/a.py", "services.user.repositories", True),
    ("services/user/services/a.py", "common.stock.ledger", True),
    ("services/user/services/a.py", "app.repositories", False),
    ("services/user/router.py", "app.api.admin.orders", True),
    ("common/stock/ledger.py", "services.order", False),
    ("common/stock/ledger.py", "app.main", False),
])
def test_import_rules(path, module, allowed):
    assert (violations(path, [module]) == []) is allowed
```

`test_source_files_follow_import_rules`는 `common/`과 `services/`의 모든 `.py`를 검사한다. `services/*/tests/`는 제외한다. 기존 물류 네트워크·분석 검사는 유지하되, 2단계에서 파일이 옮겨지면 실패하지 않고 건너뛰게 한다.

- [ ] **Step 2: 실패 확인** — Run: `python -m pytest -q --basetemp=.venv/pytest_tmp tests/test_module_boundaries.py`. Expected: 새 함수가 없어 FAIL

- [ ] **Step 3: 두 함수 구현 후 통과 확인**

- [ ] **Step 4: 파일 이동과 import 수정**

| 이전 | 이후 |
| --- | --- |
| `app.core.{config,exceptions,permissions}` | `common.core.*` |
| `app.database.*` | `common.database.*` |
| `app.common.{enums,pagination,response,search}` | `common.*` |

`app/` 안의 상대 import도 `common` 절대 import로 바꾼다. `app/main.py`는 `create_app(router)`를 사용하고, `app/api/router.py`에서는 health 등록을 뺀다.

- [ ] **Step 5: 확인**

Run: `grep -rnE "app\.(core\.(config|exceptions|permissions)|database|common\.(enums|pagination|response|search)\b)" app tests scripts --include=*.py`
Expected: 출력 없음. 이어서 전체 테스트와 OpenAPI 비교 통과.

- [ ] **Step 6: 커밋** — `[refactor] 백엔드 공통 코드를 common으로 이동하고 서비스 경계 테스트 추가`

---

### Task 3: 상품·재고·주문 단계 공통 조회 분리

**Files:**
- Move: `app/repositories/inventory_repository.py` → `common/stock/ledger.py`
- Move: `app/repositories/store_stock_repository.py` → `common/stock/queries.py`
- Move: `app/repositories/order_repository.py` → `services/order/repositories/order_repository.py`
- Move: `app/repositories/catalog_repository.py` → `services/product/repositories/catalog_repository.py`
- Move: `app/repositories/mongo_product_repository.py` → `services/product/repositories/mongo_product_repository.py`
- Move: `app/services/user/catalog_service.py` → `services/product/services/catalog_service.py`
- Create: `common/product_queries.py`, `common/order_progress.py`, `services/search/repositories/catalog_search_repository.py`, `services/inventory/services/product_stock_service.py`
- Modify: 위 모듈을 import하는 `app/`, `tests/`, `scripts/` 파일

**Interfaces:**
- Produces:
  - `common.product_queries`: `PRODUCT_SELECT`, `product_row(row, **extra)`(기존 `_product`), `read_products(connection, ids)`
  - `common.stock.queries`: 기존 매장 조회 함수와 `STORE_TYPE`, `read_stock(connection, ids)`
  - `common.stock.ledger`: 기존 `inventory_repository`의 이름 그대로
  - `common.order_progress`: `FINAL_STAGE`, `CLAIM_EXISTS`(기존 `_CLAIM`), `NO_CLAIM`(기존 `_NO_CLAIM`), `progress_by_elapsed_time(connection, interval_seconds, user_id=None)`
  - `catalog_search_repository`: `search_product_ids(...)`(기존 인자 그대로)
  - `product_stock_service`: `load_stock(engine, ids)`

- [ ] **Step 1: 테스트의 import와 monkeypatch 대상을 새 위치로 변경**

| 테스트 | 변경 |
| --- | --- |
| `admin/test_orders.py` | `progress_by_elapsed_time` 교체 대상을 `common.order_progress` 모듈로 변경. 나머지는 새 `order_repository` |
| `admin/test_stock_ledger.py`, `user/test_member.py` | `common.stock.ledger` |
| `user/test_products.py` | `PRODUCT_SELECT`, `read_products` → `common.product_queries`. `read_stats`, `mask_author`, Mongo → product |

- [ ] **Step 2: 실패 확인** — 전체 테스트가 `ModuleNotFoundError`로 실패

- [ ] **Step 3: 파일 이동과 분리**

- 주문 단계 함수는 호출하는 쪽에서 `order_progress.progress_by_elapsed_time(...)`처럼 모듈을 통해 부른다. 이름만 import하면 테스트의 교체가 적용되지 않는다. `AdminOrderService`도 `order_progress`의 함수와 `FINAL_STAGE`를 사용한다. `order_repository`의 재고 복원도 같은 방식으로 `ledger.restore_order(...)`를 부른다.
- `search_service.py`는 `app/`에 남기고 `search_product_ids`, `read_stock`, `read_stores`, `read_stock_by_product`를 이름으로 import한다. 기존 검색 테스트가 이 이름을 교체하기 때문이다.
- `catalog_service`에서 `load_stock`을 빼고, `app/api/user/router.py`는 새 `product_stock_service`를 사용한다.
- `scripts/backfill_product_events.py`, `scripts/snapshot_product_details.py`의 import를 고친다.

- [ ] **Step 4: 확인**

Run: `grep -rnE "(inventory|store_stock|catalog|mongo_product|order)_repository" app scripts tests --include=*.py`
Expected: `services.` 경로의 import와 그 사용만 남음. 이어서 전체 테스트와 OpenAPI 비교 통과.

- [ ] **Step 5: 커밋** — `[refactor] 상품·재고·주문 공통 조회와 서비스별 Repository 분리`

---

### Task 4: 회원 코드 분리

**Files:**
- Create: `common/member/{repository,service,schemas}.py`
- Create: `services/user/{schemas/member,services/member_service,repositories/member_repository}.py`
- Create: `services/order/{schemas/user,services/member_order_service,repositories/checkout_repository}.py`
- Create: `services/product/{schemas/user,services/review_service,repositories/review_repository}.py`
- Move: `app/services/user/auth_service.py`, `app/repositories/user_repository.py`, `app/schemas/user/auth.py` → `services/user/`의 같은 계층
- Delete: `app/repositories/member_repository.py`, `app/services/user/member_service.py`, `app/schemas/user/member.py`
- Modify: `app/api/user/auth.py`
- Test: 아래 표

**Interfaces:**
- Consumes: Task 3의 `order_progress`, `ledger`, `read_products`, `STORE_TYPE`, `order_repository.restore_stock`·`refund_payment`
- Produces:

```python
# common/member/repository.py
class Members: run, rows, identify, advance, event, read, attach_payments, saved_items, age_picks
def order_with_claim(row) -> dict

# common/member/service.py
class Unauthorized(AppException)
def digest(token: str) -> str
def member_session(engine, token, body=None, operation=None, *, check_revision=True, result=None)

# services/user/repositories/member_repository.py  (첫 인자는 Members)
find(member, email)  current_credentials(member)  start(member, uid, token, old)  end(member, token)
withdraw(member)  check_stores(member, ids)  preferences(member, data)  profile(member, data)  change_password(member, password_hash)

# services/user/services/member_service.py
login(engine, old, body)  current(engine, token)  logout(engine, token)  withdraw(engine, token, body)
preferences(engine, token, body)  profile(engine, token, body)  change_password(engine, token, body)

# services/order/repositories/checkout_repository.py
checkout(member, data)  claim(member, data)  search_order_ids(member, criteria)
# services/order/services/member_order_service.py
checkout(engine, token, body)  claim(engine, token, body)  search_orders(engine, token, criteria)

# services/product/repositories/review_repository.py
review(member, data)  inquiry(member, data)
# services/product/services/review_service.py
review(engine, token, body)  inquiry(engine, token, body)
```

스키마 배치는 설계 문서 7장의 표를 따른다.

- [ ] **Step 1: 테스트 나누기**

`tests/conftest.py`를 `backend/conftest.py`로 옮기고 `test_products.py`의 `catalog_engine`을 넣는다. 테스트 본문은 호출 방식만 바꾼다. 예: `repo.checkout(body)` → `checkout_repository.checkout(repo, body)`

| 새 파일 | `test_member.py`에서 | `test_products.py`에서 |
| --- | --- | --- |
| `tests/test_member_session.py` | `session_lookup`, `wrong_user_and_stale_revision`, `order_claim_label`, `member_request_applies_elapsed`, `guest_session` | |
| `services/user/tests/test_member.py` | `validation_does_not_echo_password`, `store_ids_must_be`, `profile_rejects_unknown_store`, `preferences_check_only` | |
| `services/product/tests/test_reviews.py` | 리뷰 수정 3개, `inquiry_public_choice` | |
| `services/product/tests/test_catalog.py` | | `stock_is_cast`, `include_rating`, 리뷰·문의 목록, `mask_author`, snapshot, Mongo, 고시, `capped_review_count` |
| `services/order/tests/test_checkout.py` | `price_mismatch`, 결제 3개, `cancel_restores_stock` | |
| `services/order/tests/test_order_search.py` | | `order_search` 3개와 기록용 클래스 |
| `services/search/tests/test_search.py` | | `product_search` 4개, `store_search`와 `product_ids` |
| `services/inventory/tests/test_product_stock.py` | | `product_stock` 2개 |

`tests/user/test_auth.py`는 `services/user/tests/`로 옮긴다. monkeypatch 대상은 다음과 같다.
- 주문 단계: `common.order_progress`
- 출고·복원: `common.stock.ledger`
- 주문 검색의 `Members`: `member_order_service`
- 매장 확인: `services.user.repositories.member_repository.check_stores`

`tests/user/`에 남는 것은 `test_elasticsearch_search.py`와 주석뿐인 테스트 파일이다.

- [ ] **Step 2: 실패 확인** — 전체 테스트가 `ModuleNotFoundError`로 실패

- [ ] **Step 3: `member_session` 구현**

한 트랜잭션에서 아래 순서를 지킨다. 전체를 기존 `IntegrityError` → `ConflictException` 처리로 감싼다.

1. `identify`가 실패하면 `body is None`일 때 `None`을 반환하고, 아니면 `Unauthorized("다시 로그인해 주세요.")`
2. `order_progress.progress_by_elapsed_time(connection, interval, repo.uid)`
3. `operation`이 있으면 `check_revision`일 때 `repo.advance(body)`를 실행한 뒤 `operation(repo, body)`
4. `result`가 있으면 `result(repo)`, 없으면 `repo.read()`를 반환

- [ ] **Step 4: 서비스별 함수 구현**

| 함수 | `member_session` 호출 |
| --- | --- |
| `withdraw` | 비밀번호 확인 후 삭제, `check_revision=False`, `None` 반환 |
| `change_password` | 비밀번호 확인·검증 후 변경, `None` 반환 |
| `preferences` | `{"revision": body.revision + 1}` 반환 |
| `profile`, `checkout`, `claim`, `review`, `inquiry` | 기본값(최신 회원 상태 반환) |

- `logout`은 `member_session`을 쓰지 않고 `engine.begin()` 안에서 `end`만 실행한다.
- `login`과 `search_orders`도 기존 트랜잭션 구조를 유지하며, 주문 단계를 진행하지 않는다.
- `checkout`은 `ledger.ship_order(member.db, ...)`를 모듈을 통해 부른다.
- `app/api/user/auth.py`는 새 함수를 호출하게만 바꾼다. 파일 분리는 Task 5에서 한다.

- [ ] **Step 5: 확인**

전체 테스트와 OpenAPI 비교 통과. 테스트 수가 Task 3보다 줄지 않아야 한다. `test_member_contract.py`는 수정하지 않은 상태여야 한다.

- [ ] **Step 6: 커밋** — `[refactor] 회원 코드를 사용자·주문·상품 서비스로 분리`

---

### Task 5: 서비스별 라우터와 앱

**Files:**
- Create: `common/member/http.py`, `services/{user,product,order,inventory}/api/user.py`, `app/api/user/search.py`
- Create: `services/{user,product,search,order,inventory,analytics}/{router,main}.py`
- Delete: `app/api/router.py`, `app/api/admin/router.py`, `app/api/user/router.py`, `app/api/user/auth.py`
- Modify: `app/main.py`
- Test: `tests/test_service_apps.py`

**Interfaces:**
- Consumes: `create_app`, Task 3·4의 서비스 함수
- Produces: `common.member.http`의 `MemberRoute`, `COOKIE`, `token(request, response)`, 각 `services/<이름>/router.py`의 `router`, 각 `main.py`의 `app`

- [ ] **Step 1: 테스트 작성**

`operations(app) -> set[tuple[str, str]]`는 `app.openapi()`에서 `(메서드, 경로)`를 모으고 `/health`는 뺀다.

```python
COUNTS = {"user": 8, "product": 12, "search": 4, "order": 7, "inventory": 19, "analytics": 7}

@pytest.mark.parametrize("name, count", COUNTS.items())
def test_service_app_has_only_its_apis(name, count):
    service = import_module(f"services.{name}.main").app
    assert len(operations(service)) == count
    assert TestClient(service).get("/health").json() == {"status": "ok"}

def test_combined_app_is_the_sum_of_services():
    parts = [operations(import_module(f"services.{name}.main").app) for name in COUNTS]
    assert sum(map(len, parts)) == len(set().union(*parts)) == 57
    assert set().union(*parts) == operations(app)
```

- [ ] **Step 2: 실패 확인** — `ModuleNotFoundError: services.user.main`

- [ ] **Step 3: API 파일과 `router.py` 작성**

| 서비스 | `services/<이름>/api/user.py`의 API | `app/`에서 임시로 불러오는 라우터 |
| --- | --- | --- |
| user | `signup`, `login`, `session`, `logout`, `withdraw`, `preferences`, `profile`, `password` | 없음 |
| product | 상품 목록·통계·리뷰·문의 목록, `/auth/review`, `/auth/inquiry` | `products`, `inquiries` |
| search | 없음 | `app/api/user/search.py` (`/search/*` 4개) |
| order | `checkout`, `direct-checkout`, `claim`, `orders/search` | `orders` |
| inventory | `/products/stock` | `store_stock`, `inventory`, `warehouses`, `logistics_network` |
| analytics | 없음 | `analytics` |

- `/auth` 아래 API는 `APIRouter(route_class=MemberRoute, tags=["회원"])`에 등록한다. product의 `api/user.py`는 일반 API용 `router`와 회원용 `member_router`를 따로 둔다.
- 관리자 라우터의 prefix, tags, `require_admin_token`은 `app/api/admin/router.py`에서 그대로 옮긴다. `products`, `orders`, `inquiries`, `inventory`에만 토큰 검증이 붙는다.
- 검색 API 4개는 `app/api/user/router.py`에서 새 파일 `app/api/user/search.py`로 옮긴다. 이 파일과 `search_service.py`, Elasticsearch 관련 파일은 검색 담당이 2단계에서 옮긴다.

- [ ] **Step 4: `main.py` 작성**

각 서비스는 `app = create_app(router)`, `app/main.py`는 여섯 라우터를 모두 `create_app`에 전달한다. 이전 라우터 파일 4개를 삭제한다.

- [ ] **Step 5: 확인** — 전체 테스트와 OpenAPI 비교 통과

- [ ] **Step 6: 커밋** — `[refactor] 서비스별 라우터와 실행 앱 추가`

---

### Task 6: 배포 호환성 확인과 PR

**Files:**
- Modify: `README.md` 2-3 저장소 구성, `backend/README.md` 디렉터리 구성 (`common/`, `services/` 추가와 이전이 진행 중이라는 안내만)

- [ ] **Step 1: 배포 파일과 같은 구성에서 import 확인**

Jenkins와 같은 제외 옵션으로 `backend/`를 묶어 임시 폴더에 풀고, 그 폴더에서 실행한다. `.venv`도 제외한다.

```bash
python -c "import app.main"
for s in user product search order inventory analytics; do python -c "import services.$s.main" || echo "FAIL $s"; done
```

Expected: 출력 없음

- [ ] **Step 2: 컨슈머 확인** — `requirements-consumer.txt`만 설치한 새 가상환경에서 `python -c "import app.consumers.kafka_to_mongo"`. Expected: 출력 없음

- [ ] **Step 3: 스크립트 import 확인** — 커밋된 `scripts/*.py`를 모두 `import_module`로 불러온다. `main()`은 실행하지 않는다. Expected: 오류 없음

- [ ] **Step 4: 실제 DB 흐름 확인**

운영 DB가 아닌 **테스트용 MariaDB**에서 가입 → 로그인 → 장바구니 저장 → 결제 → 주문 취소를 실행하고, 취소 후 재고가 원래 수량인지 확인한다. 테스트용 DB가 없으면 실행하지 않고 PR의 테스트 항목에 "미실행"으로 적는다.

- [ ] **Step 5: 문서 수정과 커밋** — `[docs] 백엔드 서비스 분리 구조 안내 추가`

- [ ] **Step 6: 사용자 승인 후 push와 PR 생성**

AGENTS.md의 PR 템플릿, 리뷰어, 담당자, `backend` 라벨을 지정한다. **배포 라벨(`🔵 Blue`, `🟢 Green`)은 붙이지 않는다.** 본문에 다음을 적는다.
- API 변경이 없어 화면·API 명세를 수정하지 않음
- 머지 후 2단계를 시작할 수 있음
- 커밋되지 않은 `scripts/load_synthetic_catalog.py`는 `app.database.connection`을 `common.database.connection`으로 고쳐야 함
