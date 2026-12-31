# 주문 이벤트 발행 설계 (1단계)

- 상태: 구현과 로컬 시험 완료, 운영 반영 대기
- 브랜치: `feature/order-events`

## 1. 목적

쇼핑몰 주문이 들어오면 그 사실을 Kafka로 알리고, 물류창고가 그 이벤트를 받아 배송 작업을 시작하게 하는 것이 최종 목표다. 이 문서는 첫 단계인 **주문 이벤트 발행**만 다룬다.

| 단계 | 내용 |
|---|---|
| **1단계 (이 문서)** | 주문을 저장할 때 이벤트도 저장하고, Debezium이 `event_shop_order`로 발행한다 |
| 2단계 (별도 설계) | 물류 소비자가 이벤트를 받아 출고 작업을 만들고, 주문 로직의 직접 생성을 끈다 |

### 완료 기준

- 성공한 주문마다 이벤트가 한 건 저장되고, 실패한 주문의 이벤트는 남지 않는다.
- Kafka나 Connect가 멈춰도 주문은 정상 처리되고, 복구되면 밀린 이벤트가 발행된다.
- 기존 주문 API의 요청·응답과 출고 흐름은 바뀌지 않는다.

### 하지 않는 것

- 물류 소비자, MongoDB·S3 Sink
- 취소·반품·교환 이벤트
- 과거 주문의 이벤트 발행
- 재고 차감 시점 변경. 재고가 없는 상품이 결제되지 않도록 2단계에서도 주문할 때 차감한다.

## 2. 방식 비교

| 방식 | 장점 | 단점 | 결정 |
|---|---|---|---|
| A. 주문 서버가 Kafka로 직접 발행 | 코드만 추가하면 된다 | 저장 후 발행 전에 실패하면 이벤트가 빠진다. 2단계에서는 결제됐는데 출고되지 않는 주문이 된다 | 제외 |
| **B. Outbox + Debezium** | 주문과 이벤트가 함께 저장되거나 함께 취소된다. 출고 이벤트에서 이미 쓰는 방식이다 | 테이블, 토픽, 커넥터가 하나씩 늘어난다 | **선택** |
| C. `orders` 테이블을 CDC로 연결 | 주문 코드를 바꾸지 않는다 | 이름·주소가 들어 있어 칼럼을 제외해야 하고, 상품은 `order_items`에 따로 있어 소비자가 두 토픽을 합쳐야 한다 | 제외 |

## 3. 전체 흐름

```text
주문 요청 (장바구니 주문, 바로구매)
  └─ 한 트랜잭션
       orders · order_items 저장 → 물류센터 배정 · 재고 차감 → 출고 작업 생성(지금처럼 유지)
       → order_payments 저장 → shop_outbox 저장 (추가)
              │ 커밋된 행만 binlog로 읽음
              ▼
       event_shop_order_source (Debezium) → event_shop_order
```

`event_logistics_shipment`의 `ORDER_CREATED`는 출고 작업이 만들어졌다는 물류 이벤트이므로 그대로 둔다. 새 이벤트는 고객의 주문이 접수됐다는 뜻이며, 이름을 `ORDER_PLACED`로 해서 구분한다.

## 4. 이벤트

| 항목 | 값 |
|---|---|
| 토픽 | `event_shop_order` (파티션 3, 복제 1, 보관 30일. 2026-12-31 사용자 결정) |
| 키 | `order_id` (UTF-8 문자열) |
| 유형 | `ORDER_PLACED` |

```json
{
  "schema_version": 1,
  "event_id": "7f0c1c1e-3f0e-4a57-9d6b-2b8f5f1f9a10",
  "event_type": "ORDER_PLACED",
  "event_time": "2026-12-31T05:30:00.123456+00:00",
  "order_id": 123,
  "user_id": 45,
  "warehouse_id": "DC-01",
  "amount": 33000,
  "payment_method": "카드",
  "items": [{"product_id": 97, "quantity": 2, "unit_price": 15000}]
}
```

| 필드 | 뜻 |
|---|---|
| `event_time` | 이벤트를 저장한 시각(UTC) |
| `user_id` | 주문한 회원의 식별자. 탈퇴 후에도 남는다([10장](#10-결정-사항-user_id-포함)) |
| `warehouse_id` | 재고를 차감한 물류센터. 2단계 소비자가 센터를 다시 고르지 않게 한다 |
| `amount` | 배송비를 포함한 결제 금액(원) |
| `unit_price` | 주문 당시 상품 1개의 판매가(원) |

- 이름, 주소, 우편번호, 이메일, 승인번호는 넣지 않는다.
- LOT는 넣지 않는다. 필요하면 2단계 설계에서 정하고, 필드 추가이므로 `schema_version`은 그대로 둔다.
- Debezium은 재시작할 때 같은 이벤트를 다시 보낼 수 있다. 소비자는 `event_id`로 중복을 거른다.

## 5. 변경 내용

### DB: `backend/sql/modules/shop_outbox.sql`

`logistics_outbox`와 같은 구조로 만든다. 칼럼 이름은 Debezium Outbox 변환의 기본값이다.

```sql
CREATE TABLE IF NOT EXISTS shop_outbox (
    id CHAR(36) CHARACTER SET ascii PRIMARY KEY,   -- event_id
    aggregatetype VARCHAR(32) NOT NULL,            -- 'order' → event_shop_order
    aggregateid VARCHAR(32) NOT NULL,              -- order_id, 메시지 키
    type VARCHAR(32) NOT NULL,                     -- ORDER_PLACED
    payload JSON NOT NULL,
    created_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_shop_outbox_event (aggregatetype, aggregateid, type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

- **기존 `logistics_outbox`를 쓰지 않는 이유:** 그 커넥터는 모든 행을 `event_logistics_*`로 보낸다. 팀 규칙에서 주문은 `shop` 영역이고, 운영 중인 출고 커넥터를 건드리지 않아도 된다.
- 주문이 지워져도 이벤트 원본을 남기도록 외래 키는 두지 않는다.

### 백엔드

| 파일 | 변경 |
|---|---|
| `services/order/repositories/order_event_repository.py` | 신규. 본문을 만들어 `shop_outbox`에 저장하는 `record_placed` |
| `services/order/repositories/checkout_repository.py` | `checkout`에서 결제 기록 다음에 `record_placed`를 호출 |

장바구니 주문과 바로구매가 같은 `checkout`을 쓰므로 호출은 한 곳이면 된다. 새 라이브러리와 환경변수는 없다. 이벤트 저장에 실패하면 주문도 취소된다.

### Kafka Connect: `infra/kafka_connect/shop_order/`

`event_logistics_shipment_source`를 본떠 `event_shop_order_source`를 만들고 다음 값만 바꾼다.

| 설정 | 값 |
|---|---|
| `table.include.list` | `umni.shop_outbox` |
| `topic.prefix` | `order_event` |
| `database.server.id` | MariaDB와 다른 Source가 쓰지 않는 번호 |
| `schema.history.internal.kafka.topic` | `schema-history.order_event` |
| `transforms.outbox.route.topic.replacement` | `event_shop_${routedByValue}` |
| `predicates.isOutbox.pattern` | `order_event\.umni\.shop_outbox` |

### 문서

- `docs/kafka_topic_convention.md`: 토픽 목록에 `event_shop_order` 추가
- `infra/kafka_connect/shop_order/README.md`: 등록 순서, 확인 방법, 되돌리기
- `backend/README.md`: 테이블 적용 순서
- 루트 `README.md`의 화면·API 명세: API와 화면이 그대로라 수정하지 않는다

## 6. 장애 때 동작

| 상황 | 결과 |
|---|---|
| Kafka·Connect 중단 | 주문은 정상 처리. 이벤트는 테이블에 쌓이고 복구 후 이어서 발행된다 |
| 커넥터가 binlog 보관 기간(현재 10일)보다 오래 중단 | 이어서 읽지 못한다. 저장된 위치를 초기화해 다시 보내야 하며 중복이 생길 수 있다. 2단계에서 [11장](#11-2단계-설계에-반영할-내용)의 방법으로 바꾼다 |
| 이벤트 저장 실패 | 주문 전체가 취소되고 고객은 다시 시도한다 |
| `shop_outbox`가 없는 상태에서 새 코드 배포 | **모든 주문이 실패한다.** 테이블을 반드시 먼저 만든다 |

## 7. 테스트

- **단위 테스트:** 이벤트 본문과 키, 개인정보 미포함, 장바구니·바로구매 각각 한 건 저장, 가격 불일치·재고 부족 때 저장하지 않음
- **트랜잭션 테스트:** 이벤트 저장이 실패하면 주문도 남지 않고, 뒤에서 롤백되면 이벤트도 남지 않음
- **커넥터 설정 테스트:** 토픽 이름, 대상 테이블, 접속 정보 미포함 (`tests/test_shipment_simulator.py`의 방식)
- **로컬 연결 시험:** MariaDB → Debezium → Kafka에서 키와 본문이 Outbox와 같은지, Connect를 멈췄다 켜도 빠지지 않는지 확인
- 기존 주문·출고 테스트 전체

## 8. 운영 반영 순서

각 단계는 실행 전에 따로 승인을 받는다.

1. 운영 DB에 `shop_outbox`를 만든다.
2. 토픽 `event_shop_order`(파티션 3, 보관 30일)와 내부 토픽 `__debezium-heartbeat.order_event`(파티션 1)를 만든다.
3. `event_shop_order_source`를 등록하고 `RUNNING`인지 확인한다.
4. PR을 머지해 주문(8004)과 통합 앱(8000)을 배포한다. 라벨은 `⚙️ Backend`, `🧾 Order`, `🔵 Blue`, `🟢 Green`이며, 커밋 후 `affected_services.py`로 대상을 다시 확인한다.
5. 시험 주문으로 DB와 Kafka의 이벤트를 비교하고, 배포 이후 주문 중 이벤트가 없는 주문이 0건인지 확인한다.

**되돌리기:** 백엔드를 이전 버전으로 배포한다. 커넥터만 멈춰도 주문에는 영향이 없다. 테이블과 토픽은 비워 두어도 되므로 바로 삭제하지 않는다.

## 9. 알려진 한계

- 1단계에는 이벤트를 저장하는 소비자가 없어 Kafka에서는 30일 뒤 사라진다. 원본은 `shop_outbox`에 남는다.
- `shop_outbox`는 주문마다 한 줄씩 늘어난다. 보관 기간과 정리는 이번 범위에 넣지 않는다.

## 10. 결정 사항: `user_id` 포함

이벤트에 `user_id`를 넣는다(2026-12-31 사용자 결정). 회원이 탈퇴해 `orders`가 지워진 뒤에도 주문 기록을 확인하기 위해서다.

- **할 수 있는 것:** 같은 회원의 주문끼리 묶어 보기, 탈퇴 전 주문의 상품·수량·금액 확인
- **할 수 없는 것:** `users`도 함께 지워지므로 `user_id`만으로 누구였는지는 알 수 없다. 배송지, 취소·환불 내역도 이벤트에 없어 주문을 완전히 복구할 수 없다.
- **보관 위치:** 토픽에는 30일만 남고, 오래 남는 기록은 `shop_outbox`다. 나중에 이 테이블을 정리할 때는 기록 보관 용도를 먼저 확인한다.
- 탈퇴 회원의 기록을 얼마나 보관할지는 회원 탈퇴 정책(#182)에서 함께 정한다.

## 11. 2단계 설계에 반영할 내용

### 정한 것 (2026-12-31 사용자 결정)

**1. 이벤트를 받지 못한 주문을 찾는 점검 작업을 둔다.** 이벤트가 늦거나 빠져도 출고가 누락되지 않게 하는 안전장치다.

- 1분마다, 접수 후 5분이 지났는데 `shipments`에 없는 주문을 찾아 출고 작업을 만든다.
- 2단계 전환 시각 이후에 접수됐고, 주문 단계가 0이며, 취소·반품·교환 신청이 없는 주문만 대상으로 한다. 주문 행을 잠근 뒤 조건을 다시 확인해 취소와 겹치지 않게 한다.
- 물류센터는 다시 고르지 않고 재고 이력(`stock_movements`의 `주문 출고`)에 남은 곳을 쓴다.
- `shipments.order_id`가 고유하므로 늦게 온 이벤트와 겹쳐도 한 건만 만들어진다. 이미 있으면 처리된 것으로 본다.

**2. 커넥터가 binlog 보관 기간(10일)보다 오래 멈춘 경우**

- `event_shop_order_source`의 `snapshot.mode`를 `initial`에서 `when_needed`로 바꾼다. 저장된 위치가 DB에 없으면 재시작할 때 `shop_outbox` 전체를 다시 보낸다.
- 소비자는 다시 온 이벤트를 걸러야 한다. 이미 출고 작업이 있거나 전환 시각 이전인 주문은 건너뛴다.
- 10일까지 가지 않도록 커넥터 중단과 발행 지연 알림을 둔다.
- 위치가 사라진 것을 알아내려면 `BINLOG MONITOR` 권한이 필요하다. `omni` 계정에는 있다(2026-12-31 확인). 커넥터가 실제로 쓰는 계정은 등록할 때 확인한다.
- 적용 전에 로컬에서 binlog를 지운 상황을 재현해 확인한다.

**3. 백엔드를 이전 버전으로 되돌린 동안 접수된 주문**

- 출고 작업은 1번의 점검 작업이 만든다.
- 빠진 `ORDER_PLACED`는 `orders`, `order_items`, `order_payments`, `stock_movements`에서 본문을 만들어 `shop_outbox`에 채운다. `event_time`은 주문 접수 시각으로 한다. 고유 키가 있어 중복 저장되지 않는다.

### 전환 전에 반드시 해결할 것: 시간 기반 주문 진행과의 충돌

`common/order_progress.py`는 출고 작업이 없는 주문의 단계를 시간에 따라 올린다. 지금은 출고 작업이 주문과 같은 트랜잭션에서 생겨 문제가 없다. 소비자가 만들게 되면 출고 작업이 늦는 동안 회원·관리자 조회만으로 단계가 1로 올라가고, 단계 0만 찾는 점검 작업에서 빠진다.

- 소비자가 출고 작업을 만들 주문임을 주문에 명시하고, 그 주문은 시간 기반 진행에서 뺀다. DB 구조가 바뀌면 승인을 받는다.
- 점검 작업은 단계만 보지 않고 이 표시와 출고 작업 유무로 대상을 고른다.
- 소비자, 점검 작업, 취소는 모두 주문 → 출고 작업 → 재고 순서로 잠그고, 주문을 잠근 뒤 취소 여부와 출고 작업 유무를 다시 확인한다.
- 주문마다 직접 생성과 소비자 생성 중 하나만 쓰도록, 주문을 저장할 때 방식을 정해 함께 남긴다.

### 리뷰에서 나온 후속 항목 (#285)

| 항목 | 기준 | 연결 |
| --- | --- | --- |
| 탈퇴 회원의 이벤트 | `shop_outbox`와 `event_shop_order`의 보관 목적·기간·접근 권한·정리 기준을 정한다. 분석 저장소로 복사할 때도 같은 기준을 쓴다. 접수 이벤트에는 취소·환불 결과가 없다 | #182 |
| 중복 집계 | 주문 건수·금액은 `ORDER_PLACED`, 행동 경로는 고객 행동의 `ORDER_COMPLETED`를 쓰는 안을 분석 담당자와 합의한다. 주문번호는 각각 숫자와 문자열이라 형을 맞춘다. 순매출에는 취소·환불을 따로 반영한다 | 분석 담당자와 합의 필요 |
| Outbox 누적과 장애 감지 | 용량, 주문 실패율, 저장 실패 건수를 본다. 고유 키 충돌은 회원에게 일반적인 409로 보이므로 서버 로그에서 구분할 수 있게 한다. 정리용 인덱스는 보관 기간을 정한 뒤 검토한다 | #263 |

### 아직 정할 것

- 출고 작업이 만들어지기 전에 고객이 취소한 주문의 이벤트를 소비자가 처리하는 방법
- 주문 로직의 직접 생성에서 소비자로 전환하는 스위치와, 전환 중 누락·중복 방지
- 점검 작업과 소비자를 실행할 위치(기존 출고 자동 작업자에 넣을지, 따로 둘지)와 알림 방법
