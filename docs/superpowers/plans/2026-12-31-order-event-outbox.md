# 주문 이벤트 발행 (1단계) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 주문이 저장될 때 `ORDER_PLACED` 이벤트를 `shop_outbox`에 함께 저장하고, Debezium이 `event_shop_order`로 발행하게 한다.

**Architecture:** `checkout`의 기존 트랜잭션 끝에서 이벤트 한 줄을 저장한다. 전용 Debezium Source가 커밋된 행을 binlog에서 읽어 토픽으로 보낸다. 백엔드는 Kafka에 직접 접속하지 않는다.

**Tech Stack:** FastAPI, SQLAlchemy, MariaDB 10.11, Debezium MariaDB Connector(EventRouter), Kafka Connect, pytest

**Spec:** `docs/superpowers/specs/2026-12-31-order-event-outbox-design.md`

## Global Constraints

- 토픽 `event_shop_order`, 키 `order_id`(문자열), 유형 `ORDER_PLACED`, `schema_version` 1
- `user_id`는 넣는다. 이름, 주소, 우편번호, 이메일, 승인번호는 넣지 않는다.
- API 요청·응답, 기존 출고 흐름, `logistics_outbox`와 그 커넥터는 바꾸지 않는다.
- 새 라이브러리와 환경변수를 추가하지 않는다. 접속 정보는 `<자리표시자>`로만 적는다.
- **Task 1~4는 로컬 작업이다. Task 5의 운영 반영은 단계마다 사용자 승인을 받는다.**
- 커밋 메시지는 `[태그] 작업 내용` 형식으로 쓰고, 커밋 직전에 브랜치가 `feature/order-events`인지 확인한다.

## Review Focus

1. 출고 작업 스위치가 꺼진 주문 → 이벤트는 그대로 저장된다 (Task 2)
2. 이벤트 저장이 실패한 주문 → 주문·결제도 남지 않는다 (Task 2)
3. 이벤트 저장 뒤에 주문이 실패 → 이벤트도 남지 않는다 (Task 2)
4. 배송비가 붙은 주문 → `amount`는 배송비를 포함한 결제 금액이다 (Task 2)
5. 마이크로초가 정확히 0인 시각 → `event_time`은 항상 소수점 6자리와 `+00:00`을 가진다 (Task 1)

## 파일 구조

| 파일 | 역할 |
|---|---|
| `backend/sql/modules/shop_outbox.sql` (신규) | 이벤트 저장 테이블 |
| `backend/services/order/repositories/order_event_repository.py` (신규) | 이벤트 본문 생성과 저장 |
| `backend/services/order/repositories/checkout_repository.py` (수정) | 결제 기록 다음에 이벤트 저장 호출 |
| `backend/services/order/tests/test_order_event.py` (신규) | 본문·트랜잭션 테스트 |
| `infra/kafka_connect/shop_order/` (신규) | 커넥터 예시 설정과 운영 문서 |
| `backend/tests/test_shop_order_connector.py` (신규) | 커넥터 설정 검사 |
| `docs/kafka_topic_convention.md`, `infra/kafka_connect/README.md`, `backend/README.md` (수정) | 토픽 목록, 연결 표, 적용 순서 |

## 테스트 실행 방법

`backend/`에서 Git Bash로 실행한다. 기본 Python에는 `kafka`가 없고 기본 임시 폴더는 권한 오류가 나므로 아래 값을 쓴다. `<scratch>`는 세션 스크래치패드의 `C:/...` 경로다.

```bash
PY=/c/mlo-backend-split/backend/.venv/Scripts/python.exe
$PY -m pytest <대상> -q -p no:cacheprovider --basetemp=<scratch>/pt_<이름>
```

시작 기준(2026-12-31): `services/order tests/test_member_session.py` 79개, `tests/test_shipment_simulator.py tests/test_shipment_workflow.py` 55개 통과. 서로 독립적이므로 `--basetemp`를 다르게 해 동시에 실행한다.

---

### Task 1: 이벤트 테이블과 저장 함수

**Files:**
- Create: `backend/sql/modules/shop_outbox.sql`
- Create: `backend/services/order/repositories/order_event_repository.py`
- Test: `backend/services/order/tests/test_order_event.py`

**Interfaces:**
- Produces: `record_placed(connection, order_id: int, user_id: int, warehouse_id: str, amount: int, payment_method: str, items: list[tuple[int, int, int]]) -> None`. `items`는 `(product_id, quantity, unit_price)`이다. 커밋하지 않으며 호출하는 쪽의 트랜잭션에서 실행한다.
- Produces: 테스트 fixture `order_db` (SQLite `Engine`)

- [ ] **Step 1: 실패하는 테스트 작성**

`order_db`는 `conftest.py`의 `shipment_db`처럼 `FOR UPDATE`를 지우는 SQLite다. `orders`, `order_items`, `order_payments`, `products`, `cart_items`, `user_privacy_events`, `shop_outbox`를 실제 칼럼 이름으로 만들고 상품 97(15,000원), 98(5,000원)을 넣는다. `shop_outbox`에는 SQL 파일과 같은 고유 키를 둔다.

```python
def test_event_has_agreed_fields_and_no_personal_data(order_db, monkeypatch):
    monkeypatch.setattr(order_event_repository, "utc_now", lambda: datetime(2026, 12, 31, 5, 30))
    with order_db.begin() as c:
        order_event_repository.record_placed(c, 55, 1, "DC-01", 30000, "카드", [(97, 2, 15000)])
    [row] = outbox(order_db)   # shop_outbox 전체를 dict 목록으로 읽는 도우미
    body = json.loads(row["payload"])
    assert (row["aggregatetype"], row["aggregateid"], row["type"]) == ("order", "55", "ORDER_PLACED")
    assert row["id"] == body["event_id"] and str(UUID(row["id"])) == row["id"]
    del body["event_id"]
    assert body == {
        "schema_version": 1, "event_type": "ORDER_PLACED", "event_time": "2026-12-31T05:30:00.000000+00:00",
        "order_id": 55, "user_id": 1, "warehouse_id": "DC-01", "amount": 30000, "payment_method": "카드",
        "items": [{"product_id": 97, "quantity": 2, "unit_price": 15000}],
    }
    assert "카드" in row["payload"]   # \uXXXX로 바뀌지 않는다


def test_same_order_cannot_be_recorded_twice(order_db):
    args = (55, 1, "DC-01", 30000, "카드", [(97, 2, 15000)])
    with order_db.begin() as c:
        order_event_repository.record_placed(c, *args)
    with pytest.raises(IntegrityError), order_db.begin() as c:
        order_event_repository.record_placed(c, *args)
    assert len(outbox(order_db)) == 1
```

- [ ] **Step 2: 실패 확인**: `services/order/tests/test_order_event.py` 실행 → `order_event_repository`를 가져올 수 없어 실패

- [ ] **Step 3: SQL과 `record_placed` 구현**

SQL은 설계 문서 5장의 `CREATE TABLE`을 그대로 쓰고, 파일 첫머리에 "코드보다 먼저 적용한다. 없으면 모든 주문이 실패한다"를 주석으로 적는다. `utc_now()`는 시간대 없는 UTC 시각을 돌려주는 모듈 함수로 두어 `created_at`과 `event_time`에 같은 값을 쓴다. 본문은 `ensure_ascii=False`로 저장한다.

- [ ] **Step 4: 통과 확인**: 같은 명령 → 2 passed

- [ ] **Step 5: 커밋**: `[feat] 주문 이벤트 저장 테이블과 함수 추가`

---

### Task 2: 주문 로직에 연결

**Files:**
- Modify: `backend/services/order/repositories/checkout_repository.py` (`checkout`의 `order_payments` 저장 직후)
- Modify: `backend/README.md` (출고 작업의 SQL 적용 순서 근처)
- Test: `backend/services/order/tests/test_order_event.py`

**Interfaces:**
- Consumes: Task 1의 `record_placed`, `order_db`

- [ ] **Step 1: 실패하는 테스트 작성**

`place(engine, **body)` 도우미가 `engine.begin()` 안에서 `Members`(uid 1)로 실제 `checkout`을 호출한다. `ledger.ship_order`는 `"DC-01"`을 돌려주게, `settings.flow_enabled`는 `False`로 바꾼다. 스위치가 꺼진 경우는 모든 테스트가 함께 확인한다.

| 테스트 | 확인 |
|---|---|
| `test_direct_order_records_one_event` | 97번 2개, 30,000원 → 이벤트 1건. `order_id`가 저장된 주문과 같고 `warehouse_id`는 `DC-01` |
| `test_cart_order_records_all_items_and_fee` | 장바구니 97번 1개·98번 1개, 23,000원 → `amount == 23000`, 상품 2개와 단가 15000·5000 |
| `test_rejected_order_records_nothing` | 금액 불일치, 그리고 `ship_order`가 `ConflictException` → `orders`와 `shop_outbox` 모두 0건 |
| `test_event_failure_cancels_order` | `shop_outbox`를 지운 뒤 주문 → `OperationalError`, `orders`와 `order_payments` 0건 |
| `test_later_failure_removes_event` | `Members.event`가 `RuntimeError` → `orders`와 `shop_outbox` 0건 |
| `test_event_has_no_address` | 받는 사람 `홍길동`, 우편번호 `12345`, 도로명 `서울` → `payload`에 세 값이 모두 없음 |

- [ ] **Step 2: 실패 확인** → 이벤트가 0건이라 실패
- [ ] **Step 3: `checkout`에서 `record_placed` 호출**: `oid`, `member.uid`, `center`, `data.amount`, `data.method`, `items`를 넘긴다. 출고 작업 스위치의 조건문 밖에 둔다.
- [ ] **Step 4: 통과 확인**: `services/order tests/test_member_session.py` → 기존 79개와 새 테스트 모두 통과. 기존 `test_checkout.py`는 수정하지 않는다.
- [ ] **Step 5: `backend/README.md`에 추가**: 이벤트가 저장되는 시점, `shop_outbox.sql`을 배포 전에 적용해야 한다는 점, 커넥터 문서 링크
- [ ] **Step 6: 커밋**: `[feat] 주문 접수 시 이벤트 저장`

---

### Task 3: 커넥터 설정과 토픽 문서

**Files:**
- Create: `infra/kafka_connect/shop_order/event_shop_order_source.example.json`
- Create: `infra/kafka_connect/shop_order/README.md`
- Modify: `docs/kafka_topic_convention.md`, `infra/kafka_connect/README.md`
- Test: `backend/tests/test_shop_order_connector.py`

**Interfaces:**
- Consumes: Task 1의 테이블 이름과 `aggregatetype` 값 `order`

- [ ] **Step 1: 실패하는 테스트 작성**

```python
CHANGED = {
    "database.server.id": "<unique_server_id_order_event>",
    "topic.prefix": "order_event",
    "table.include.list": "umni.shop_outbox",
    "schema.history.internal.kafka.topic": "schema-history.order_event",
    "transforms.outbox.route.topic.replacement": "event_shop_${routedByValue}",
    "predicates.isOutbox.pattern": r"order_event\.umni\.shop_outbox",
}

def test_source_differs_from_shipment_source_only_where_agreed():
    assert ORDER["name"] == "event_shop_order_source"
    assert ORDER["config"] == {**SHIPMENT["config"], **CHANGED}

def test_topic_is_listed_in_convention():
    assert "`event_shop_order`" in CONVENTION
```

`SHIPMENT`는 `infra/kafka_connect/shipment/event_logistics_shipment_source.example.json`이다. 접속 정보가 자리표시자인 것도 이 비교로 함께 확인된다.

- [ ] **Step 2: 실패 확인** → 파일이 없어 실패
- [ ] **Step 3: 설정 파일 작성** (위 값 그대로)
- [ ] **Step 4: 문서 작성**
  - 토픽 목록: `event_shop_order` / 주문 Outbox(`shop_outbox`) / `order_id` (UTF-8 문자열) / 소비자 없음(물류 소비자 2단계) / 30일 / 생성 완료, 커넥터 등록 예정
  - `infra/kafka_connect/README.md`의 연결 표에 한 줄 추가
  - `shop_order/README.md`: 흐름도, 등록 순서와 확인 방법(Task 5), 장애 때 동작, 되돌리기
- [ ] **Step 5: 통과 확인**: `tests/test_shop_order_connector.py tests/test_shipment_simulator.py`
- [ ] **Step 6: 커밋**: `[infra] 주문 이벤트 Debezium 커넥터 설정 추가`

---

### Task 4: 로컬 연결 시험과 PR

**Files:**
- Modify: `infra/kafka_connect/shop_order/README.md` (시험 결과)

- [ ] **Step 1: 시험 환경 준비**: 운영과 분리된 MariaDB 10.11, Kafka 3.9.1, Debezium 3.7.1을 PC에서 실행한다. 이 PC의 PATH에는 Docker, Java, MariaDB가 없으므로 이전 출고 시험에 쓴 파일이 남아 있는지 먼저 찾는다. 없으면 공식 배포 파일을 스크래치패드에 받는다. **준비할 수 없으면 건너뛴 사실을 사용자에게 알리고 진행 여부를 묻는다.**
- [ ] **Step 2: 시험**

| 시험 | 통과 기준 |
|---|---|
| 연결 전에 저장한 이벤트 1건, 연결 후 100건 | 101건 모두 키는 `order_id`, 본문은 `payload`와 같음 |
| Connect를 멈춘 동안 20건 저장 후 재시작 | 20건이 모두 도착. 중복은 `event_id`로 구분됨 |
| 롤백한 주문 1건 | 토픽에 없음 |
| `shop_outbox` 행 삭제 | 새 메시지 없음 |

- [ ] **Step 3: 전체 백엔드 테스트**: `services/`와 `tests/`를 `--basetemp`를 나눠 동시에 실행 → 새 실패 0건. 실패가 있으면 `origin/main`에서도 나는지 비교한다.
- [ ] **Step 4: 영향 범위 확인**: 커밋 후 `python infra/jenkins/backend/affected_services.py --base origin/main` → 주문(8004), 통합 앱(8000)만 나와야 한다. 다르면 배포 대상과 라벨을 고친다.
- [ ] **Step 5: 시험 결과를 README에 적고 커밋**: `[docs] 주문 이벤트 로컬 연결 시험 결과 추가`
- [ ] **Step 6: 사용자 승인 후 push와 PR 등록**: PR 템플릿을 쓰고 라벨은 `⚙️ Backend`, `🧾 Order`, `🗄️ Database`, `🏗️ Infra`, `🔵 Blue`, `🟢 Green`을 붙인다. **테이블 적용 전 머지 금지**와 `2-6`·`2-7` 명세를 수정하지 않은 이유(API·화면 변경 없음)를 적는다.

---

### Task 5: 운영 반영 (단계마다 사용자 승인)

앞 단계의 확인이 끝나야 다음 단계의 승인을 요청한다.

- [x] **Step 1: 테이블 생성** (2026-12-31 완료): 운영 `umni`에 `shop_outbox.sql` 적용 → `SHOW CREATE TABLE`이 파일과 같고 0건
- [x] **Step 2: 토픽 생성** (2026-12-31 완료): `event_shop_order`(파티션 3, 복제 1, `retention.ms=2592000000`), `__debezium-heartbeat.order_event`(파티션 1, 복제 1) → `--describe`로 확인
- [x] **Step 3: 커넥터 등록** (2026-12-31 완료, `database.server.id` 184056): 기존 커넥터 상태를 백업하고, 사용 중인 `database.server.id`를 모두 조회해 겹치지 않는 번호를 정한다. 설정 검사를 통과하면 등록 → 새 커넥터와 기존 커넥터 모두 `RUNNING`
- [ ] **Step 4: 머지와 배포**: 운영 버전과 배포할 `main`의 차이를 알리고 승인받아 머지 → 127·128의 8004·8000 `/health`의 `revision`이 머지 커밋과 같음
- [ ] **Step 5: 시험 주문 확인**: 시험 계정으로 장바구니 주문과 바로구매를 한 건씩 한 뒤 `shop_outbox`와 토픽의 본문을 비교한다. 배포 완료 시각을 넣은 아래 조회는 0건이어야 한다. 시험 주문은 취소한다.

```sql
SELECT o.order_id FROM orders o
LEFT JOIN shop_outbox e ON e.aggregatetype='order' AND e.aggregateid=CAST(o.order_id AS CHAR) COLLATE utf8mb4_general_ci AND e.type='ORDER_PLACED'
WHERE o.created_at >= :deployed_at AND e.id IS NULL;
```

- [ ] **Step 6: 문서의 상태를 "운영 중"으로 수정** (별도 문서 PR)

**중단·되돌리기:** Step 4 이후 주문 오류가 늘면 8004·8000을 이전 버전으로 배포한다. 커넥터 문제는 주문에 영향이 없으므로 커넥터만 멈추고 원인을 찾는다. 테이블과 토픽은 지우지 않는다.
