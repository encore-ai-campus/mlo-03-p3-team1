# Kafka 토픽 규칙

토픽 이름만 보고 내용을 알 수 있도록 정한 팀 공통 규칙이다. 새 토픽은 모두 이 규칙을 따른다.

## 1. 이름 규칙

```text
<종류>_<영역>_<항목>
```

예: `cdc_shop_product`, `event_shop_product`

| 자리 | 규칙 | 예 |
|---|---|---|
| 종류 | DB 행 변경은 `cdc`, 업무에서 일어난 일은 `event` | `cdc`, `event` |
| 영역 | 데이터를 소유한 업무 영역. 아래 목록에서만 고른다 | `shop`, `logistics` |
| 항목 | 대상의 단수형. CDC는 테이블명의 단수형 | `product`, `product_question` |

- 영문 소문자와 언더스코어(`_`)만 쓴다.
- 서버 번호, 담당자, 날짜, 소비자 이름은 넣지 않는다.
- 시뮬레이터 등 시험용 데이터는 끝에 `_sim`을 붙여 실제 데이터와 나눈다. 예: `event_logistics_shipment_sim`

### 영역 목록

| 영역 | 대상 |
|---|---|
| `shop` | 상품, 리뷰, 문의, 주문, 회원 |
| `logistics` | 재고, 창고, 출고, 배송 |

영역은 변경이 일어난 화면이 아니라 데이터가 속한 업무로 정한다. 상품은 관리자 화면에서 등록해도 `shop`이다. 새 영역이 필요하면 이 표에 추가하는 PR을 먼저 올린다.

## 2. CDC와 event 구분

| | `cdc_*` | `event_*` |
|---|---|---|
| 쓰는 경우 | 테이블을 다른 저장소에 복제할 때 | 업무에서 일어난 일을 알릴 때 |
| 단위 | 테이블 1개 = 토픽 1개 | 대상 1개 = 토픽 1개 |
| 발행 | Debezium | 백엔드 또는 Outbox |
| 메시지 키 | 테이블 기본키 | 대상 ID (`product_id` 등) |
| 본문 | Debezium 형식 그대로 | 아래 event 본문 형식 |

### event 본문 형식

```json
{
  "event_id": "7f0c1c1e-3f0e-4a57-9d6b-2b8f5f1f9a10",
  "event_type": "PRODUCT_CREATED",
  "event_time": "2026-12-30T05:30:00.123456+00:00",
  "product_id": 1
}
```

| 필드 | 규칙 |
|---|---|
| `event_id` | 이벤트마다 고유한 값. 소비자가 중복을 걸러낼 때 쓴다 |
| `event_type` | `대상_동작` 형식의 대문자, 동작은 과거형 |
| `event_time` | 일이 일어난 시각, UTC |
| 그 외 | 대상 ID와 업무 데이터 |

등록·수정 같은 동작은 토픽 이름이 아니라 `event_type`에 적는다. `event_shop_product_created`처럼 토픽을 나누면 같은 상품의 이벤트가 여러 토픽에 흩어져 순서를 보장할 수 없다.

## 3. 토픽 만드는 방법

1. [토픽 목록](#4-토픽-목록)에 이름과 용도를 추가하고 PR로 리뷰를 받는다.
2. 운영 반영 승인을 받은 뒤 자동 생성에 맡기지 않고 직접 만든다.
3. 만든 뒤 `--describe`로 파티션과 복제 수를 확인하고, 토픽 목록의 상태를 고친다.

```bash
# 생성: event
kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --create \
  --topic event_shop_product --partitions 3 --replication-factor 1 \
  --config retention.ms=604800000

# 생성: cdc (보관 기간은 브로커 기본값)
kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --create \
  --topic cdc_shop_order --partitions 3 --replication-factor 1

# 확인
kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --describe \
  --topic event_shop_product
```

| 설정 | 기본값 | 이유 |
|---|---|---|
| 파티션 | 3 | 기존 CDC 토픽과 같다. 나중에 늘리면 같은 키가 다른 파티션으로 갈 수 있어 처음에 정한다 |
| 복제 | 1 | 브로커가 한 대다 |
| 보관 기간 | `event_*` 7일, `cdc_*` 브로커 기본값 | 다른 값이 필요하면 PR에 이유를 적는다 |

### CDC를 추가할 때

`product-connector`의 기존 설정에 테이블과 변환기를 추가한다. `PUT .../config`는 전체 설정을 교체하므로 먼저 백업하고 기존 항목을 모두 유지한다. 절차는 [Kafka Connect 운영 문서](../infra/kafka_connect/README.md)를 따른다.

```json
{
  "transforms.routeOrder.type": "org.apache.kafka.connect.transforms.RegexRouter",
  "transforms.routeOrder.regex": "^shop\\.umni\\.orders$",
  "transforms.routeOrder.replacement": "cdc_shop_order"
}
```

여기서 `regex` 앞의 `shop`은 Debezium의 토픽 접두사다. 영역 이름과 관계없으므로 `logistics` 토픽도 `shop`으로 시작하는 원본 이름을 쓴다.

MongoDB Sink 이름은 `<토픽명>_mongodb_sink`로 한다. 예: `cdc_shop_order_mongodb_sink`

## 4. 토픽 목록

### 새 규칙을 쓰는 토픽

| 토픽 | 용도 | 상태 |
|---|---|---|
| `event_logistics_shipment` | 출고 작업 이벤트 | 예정 |
| `event_logistics_shipment_sim` | 출고 작업 시뮬레이션 이벤트 | 예정 |

### 규칙 이전에 만든 토픽

| 토픽 | 용도 | 처리 |
|---|---|---|
| `product_cdc` | `products` 변경 | 이름 유지 |
| `reviews_cdc` | `reviews` 변경 | 이름 유지 |
| `product_questions_cdc` | `product_questions` 변경 | 이름 유지 |
| `product_disclosure_cdc` | `product_disclosures` 변경 | 이름 유지 |
| `add_product` | 관리자 상품 등록 | 2026-12-29 회의에서 미사용 결정. 새로 연결하지 않는다 |

운영 중인 토픽은 이름을 바꾸려면 Source와 Sink, 이를 읽는 프로그램을 함께 전환해야 해서 그대로 둔다. 새 토픽을 만들 때 이 이름들을 본뜨지 않는다.

`connect-configs`, `connect-offsets`, `connect-status`, `shop-signal`처럼 Kafka Connect와 Debezium이 내부에서 쓰는 토픽에는 이 규칙을 적용하지 않는다.
