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
| `shop` | 상품, 리뷰, 문의, 주문, 회원, 고객 행동(검색·조회·장바구니) |
| `logistics` | 재고, LOT, 창고, 출고, 배송 |
| `admin` | 관리자 계정, 권한, 감사 기록 (아직 토픽 없음) |

영역은 변경이 일어난 화면이 아니라 데이터가 속한 업무로 정한다. 상품은 관리자 화면에서 등록해도 `shop`이고, 재고는 쇼핑몰 주문으로 바뀌어도 `logistics`다. 새 영역이 필요하면 이 표에 추가하는 PR을 먼저 올린다.

## 2. CDC와 event 구분

| | `cdc_*` | `event_*` |
|---|---|---|
| 쓰는 경우 | 테이블을 다른 저장소에 복제할 때 | 업무에서 일어난 일을 알릴 때 |
| 단위 | 테이블 1개 = 토픽 1개 | 대상 1개 = 토픽 1개 |
| 발행 | Debezium | 백엔드 또는 Outbox |
| 메시지 키 | 테이블 기본키 전체 | 순서를 지켜야 하는 단위의 ID (`shipment_id` 등) |
| 본문 | Debezium 형식 그대로 | 아래 event 본문 형식 |

### event 본문 형식

```json
{
  "schema_version": 1,
  "event_id": "7f0c1c1e-3f0e-4a57-9d6b-2b8f5f1f9a10",
  "event_type": "PRODUCT_CREATED",
  "event_time": "2026-12-30T05:30:00.123456+00:00",
  "product_id": 1
}
```

| 필드 | 규칙 |
|---|---|
| `schema_version` | 본문 형식의 버전. 1부터 시작하는 정수 |
| `event_id` | 이벤트마다 고유한 값. 같은 이벤트를 다시 발행할 때는 처음 값을 그대로 쓴다 |
| `event_type` | `대상_동작` 형식의 대문자, 동작은 과거형 |
| `event_time` | 일이 일어난 시각, UTC |
| 그 외 | 대상 ID와 업무 데이터 |

등록·수정 같은 동작은 토픽 이름이 아니라 `event_type`에 적는다. `event_shop_product_created`처럼 토픽을 나누면 같은 상품의 이벤트가 여러 토픽에 흩어져 순서를 보장할 수 없다.

- **중복:** 같은 메시지가 두 번 올 수 있다. 소비자는 `event_id`로 걸러내거나, 다시 처리해도 결과가 같게 만든다.
- **형식 변경:** 필드 추가는 버전을 유지하고, 소비자는 모르는 필드를 무시한다. 필드를 삭제하거나 이름·타입·의미를 바꾸면 `schema_version`을 올리고, 소비자를 먼저 배포한다.
- **키:** 순서를 지켜야 하는 단위의 ID를 UTF-8 문자열로 보내고, 토픽 목록에 적는다. 순서는 키가 같은 메시지끼리만 보장된다. 같은 토픽의 생산자는 모두 같은 키를 쓴다.
- **발행 성공:** 브로커의 확인 응답을 받은 때를 성공으로 본다. 이는 Kafka에 저장됐다는 뜻이며, 소비자가 처리했다는 뜻은 아니다.

### CDC를 읽을 때

- 스냅샷(`op=r`), 등록(`c`), 수정(`u`), 삭제(`d`)와 값이 비어 있는 삭제 표시 메시지(tombstone)를 모두 처리한다.
- CDC에는 `event_id`가 없다. 기본키를 기준으로 덮어써 중복을 처리한다.
- `warehouse_stock`의 수량은 현재 값이고 `stock_movements`는 증감 이력이다. 두 값을 더해 집계하지 않는다.

### 소비자 그룹

- 이름은 `<시스템>_<용도>` 형식의 snake_case로 쓴다. 예: `spark_logistics_bronze`. MongoDB Sink는 Kafka Connect가 `connect-<Sink 이름>`으로 만든다.
- 모든 메시지를 따로 받아야 하는 용도는 그룹을 나누고, 같은 일을 나눠 하는 인스턴스는 같은 그룹을 쓴다.
- 확인·시험용 소비자는 운영 그룹을 쓰지 않는다. 운영 그룹의 읽은 위치가 바뀔 수 있다.
- 저장에 성공한 뒤 오프셋을 커밋하고, 처리할 수 없는 메시지는 따로 보관한 뒤 계속 처리한다.

### 개인정보

이름, 주소, 전화번호, 이메일은 토픽에 넣지 않는다. CDC는 테이블의 모든 칼럼을 보내므로, `orders`나 `users`처럼 개인정보가 있는 테이블은 연결하기 전에 칼럼을 검토하고 필요 없는 칼럼을 제외하거나 가린다. 오류 로그에도 메시지 본문을 남기지 않는다.

### 시뮬레이션 데이터

`_sim` 토픽은 실제 재고를 바꾸거나 운영 집계에 쓰지 않는다.

- 운영 소비자는 구독할 토픽 이름을 하나씩 적는다. `event_logistics_.*` 같은 패턴은 `_sim`까지 읽으므로 쓰지 않는다.
- 소비자 그룹, 저장소의 컬렉션·인덱스를 실제 데이터와 나누고, 실행할 때마다 구분할 수 있는 실행 ID를 본문에 넣는다.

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
  --topic cdc_logistics_inventory_lot --partitions 3 --replication-factor 1

# 확인
kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --describe \
  --topic event_shop_product
```

| 설정 | 기본값 | 이유 |
|---|---|---|
| 파티션 | 3 | 기존 CDC 토픽과 같다. 나중에 늘리면 같은 키가 다른 파티션으로 갈 수 있어 처음에 정한다 |
| 복제 | 1 | 브로커가 한 대다. 복제본이 없어 브로커 디스크가 손상되면 토픽의 메시지를 잃는다 |
| 보관 기간 | `event_*` 7일, `cdc_*` 브로커 기본값(현재 7일) | 다른 값이 필요하면 PR에 이유를 적는다 |

### CDC를 추가할 때

`product-connector`의 기존 설정에 테이블과 변환기를 추가한다. `PUT .../config`는 전체 설정을 교체하므로 먼저 백업하고 기존 항목을 모두 유지한다. 절차는 [Kafka Connect 운영 문서](../infra/kafka_connect/README.md)를 따른다.

```json
{
  "transforms.routeInventoryLot.type": "org.apache.kafka.connect.transforms.RegexRouter",
  "transforms.routeInventoryLot.regex": "^shop\\.umni\\.inventory_lots$",
  "transforms.routeInventoryLot.replacement": "cdc_logistics_inventory_lot"
}
```

토픽 이름과 MongoDB 컬렉션 이름은 따로 지정할 수 있다. 보관 기간이 지난 CDC 메시지는 토픽에서 사라지므로, 소비자를 새로 붙이거나 보관 기간보다 오래 멈췄다면 증분 스냅샷으로 다시 채운다. 방법은 [고시 CDC 문서](../infra/kafka_connect/disclosure_cdc/README.md#등록-순서)를 참고한다.

여기서 `regex` 앞의 `shop`은 Debezium의 토픽 접두사다. 영역 이름과 관계없으므로 `logistics` 토픽도 `shop`으로 시작하는 원본 이름을 쓴다.

새 MongoDB Sink 이름은 `<토픽명>_mongodb_sink`로 한다. 예: `cdc_logistics_inventory_lot_mongodb_sink`

## 4. 토픽 목록

운영 상태는 2026-12-30에 Kafka와 Connect를 조회해 확인했다.

### 새로 만들 토픽

| 토픽 | 원본·생산자 | 키 | 소비자 | 보관 | 상태 |
|---|---|---|---|---|---|
| `event_logistics_shipment` | 출고 작업 Outbox(`logistics_outbox`) | `shipment_id` (UTF-8 문자열) | MongoDB Sink, S3 Sink | 7일 | 운영 연결 완료, 출고 작업 스위치가 꺼져 있어 메시지 없음 |
| `cdc_logistics_shipment` | `shipments` (`claimed_by`, `claimed_until` 제외) | `shipment_id` | MongoDB Sink, S3 Sink, 출고 LOT 차감 Worker | 7일 | 기존 Sink 운영 연결, LOT 차감 Worker는 전환 후 기동 |
| `event_logistics_shipment_sim` | 출고 작업 시뮬레이터 | `shipment_id` (UTF-8 문자열) | 시뮬레이션용 MongoDB Sink, S3 Sink | 7일 | 운영 중, 정답 대조 완료 |
| `cdc_logistics_shipment_sim` | 출고 작업 시뮬레이터 | `shipment_id` | 시뮬레이션용 MongoDB Sink, S3 Sink | 7일 | 운영 중, 정답 대조 완료 |
| `event_shop_order` | 주문 Outbox(`shop_outbox`), 쇼핑몰 주문 접수 | `order_id` (UTF-8 문자열) | 없음. 물류 소비자는 2단계에서 추가 | 30일 | 커넥터 연결 완료, 백엔드 배포 전이라 메시지 없음 |
| `event_shop_customer_behavior` | 사용자 FastAPI(8002), shop 고객 행동 | `session_id` (UTF-8 문자열) | 분석 consumer 후속, 독립 확인 그룹 `shop_behavior_verify` | 7일 | 생성·설정 확인 완료, producer 배포 진행, 고은빈 |
| `event_shop_customer_behavior_sim` | 같은 수집 API의 명시적 simulation 이벤트 | `session_id` (UTF-8 문자열) | 확인 그룹 `shop_behavior_verify_sim_<실행 식별자>` | 7일 | 생성 완료, 로컬 FastAPI→운영 broker→consumer 10건 대조 완료, 고은빈 |
| `cdc_logistics_inventory_lot` | `inventory_lots` | `lot_id` | MongoDB Kafka Sink, S3 Sink | 7일 | Debezium 연결, Sink 등록 예정 |
| `cdc_logistics_warehouse_lot_stock` | `warehouse_lot_stock` | `warehouse_id`, `product_id`, `lot_id` | MongoDB Kafka Sink, S3 Sink, Spark Bronze 스트림, 상품 재고 조회 모델 Worker | 7일 | Debezium 및 MongoDB Sink 연결, Bronze 파일 확인, 조회 모델 Worker 적용 예정 |
| `cdc_logistics_stock_lot_movement` | `stock_lot_movements` | `movement_id`, `lot_id` | MongoDB Kafka Sink, S3 Sink, Spark Bronze 스트림 | 7일 | Debezium 및 MongoDB Sink 연결, Bronze 파일 확인 |

LOT 테이블에는 이미 데이터가 있다. CDC를 연결하면 이후 변경만 오므로 기존 행은 증분 스냅샷으로 따로 보낸다.

세 LOT 토픽은 MongoDB Kafka Sink에서 행 단위 복제에, S3 Sink에서 MinIO Bronze 적재에 사용한다. 초기 적재와 실행 서버는 [LOT Kafka Connect 운영 문서](../infra/kafka_connect/admin_lot_cdc/README.md), 상품별 조회 문서 구성은 [MongoDB 재고 조회 문서](inventory_mongo_read_model.md)를 참고한다.

### 이름을 바꿀 토픽

규칙 이전에 만든 CDC 토픽이다. 이슈 #254에 맞춰 상품·리뷰의 저장소 설정과 검색 consumer를 목표 이름으로 바꾼다. 운영 Kafka Source·Sink는 아직 기존 이름으로 동작하므로 실제 전환과 데이터 대조를 별도로 끝내야 한다. 새 이름이 운영 중이라고 표시하기 전에는 기존 토픽을 유지한다.

| 현재 이름 | 목표 이름 | 원본 테이블 | 소비자 | 상태 |
|---|---|---|---|---|
| `product_cdc` | `cdc_shop_product` | `products` | MongoDB Sink, Python/Logstash 상품 검색 동기화 | 기존 토픽 운영 중, 코드·예시 설정 목표 이름 반영, Connect 전환 필요 |
| `reviews_cdc` | `cdc_shop_review` | `reviews` | MongoDB Sink | 기존 토픽 운영 중, 예시 설정 목표 이름 반영, Connect 전환 필요 |
| `product_questions_cdc` | `cdc_shop_product_question` | `product_questions` | MongoDB Sink | 운영 중, 전환 예정 |
| `product_disclosure_cdc` | `cdc_shop_product_disclosure` | `product_disclosures` | MongoDB Sink | 운영 중, 전환 예정 |

네 토픽 모두 파티션 3개, 복제 1개, 보관 7일(브로커 기본값)이다.

### 정리할 토픽

| 토픽 | 현재 상태 | 처리 |
|---|---|---|
| `add_product` | 2026-12-29 회의에서 미사용으로 결정했지만 **폐기는 끝나지 않았다.** 상품 등록·재발행 API가 발행하고, MongoDB 저장 컨슈머와 `pipeline/product_search.conf`에 구독 설정이 남아 있다 | 새로 연결하지 않는다. 발행·구독 코드, 환경변수, API 응답의 `published`를 함께 정리한 뒤 삭제한다 |
| `review_changed` | 메시지가 0건이고 저장소에 사용하는 코드가 없다 | 만든 사람과 용도를 확인한 뒤 삭제 여부를 정한다 |

`connect-*`, `schema-history.shop`, `shop-signal`처럼 Kafka Connect와 Debezium이 내부에서 쓰는 토픽에는 이 규칙을 적용하지 않는다.

## 5. 기존 CDC 토픽 이름 전환

Kafka는 토픽 이름을 바꿀 수 없다. 새 토픽을 만들고 생산자와 소비자를 옮긴다. 소비자의 읽은 위치도 새 토픽으로 이어지지 않는다.

**바꾸는 것:** Source의 `RegexRouter`, MongoDB Sink의 구독 토픽, 상품 검색 소비자의 구독 토픽, 관련 문서. 저장소의 검색 consumer와 예시 설정은 `cdc_shop_product`·`cdc_shop_review`로 이미 수정했으며, 운영 Connect 설정은 별도 cutover에서 같은 이름으로 바꾼다.

**바꾸지 않는 것:** MongoDB 컬렉션과 Elasticsearch 인덱스, 조회 API, Sink 이름과 소비자 그룹

상품 검색 consumer는 Logstash나 Python 워커(`backend/scripts/sync_product_search.py`) 중 실제로 실행 중인 것을 확인해 새 토픽을 읽게 한다. 2026-12-30에는 `product_cdc`를 끝까지 읽은 검색 그룹이 `omni-product-search-es-cdc-v2`였고, Python 워커의 그룹은 없었다. 새 토픽은 기존 consumer offset을 승계하지 않으므로 새 consumer group offset이 `earliest`부터 시작하는지 확인한다. 구독이 새 이름과 맞지 않으면 오류 없이 검색 결과만 갱신되지 않는다.

### 순서

토픽을 하나씩 전환한다. 소비자가 하나뿐인 토픽부터 하고, 검색까지 연결된 `product_cdc`를 마지막에 한다.

1. Source·Sink 전체 설정을 백업하고, Source의 binlog 위치와 소비자 그룹별 오프셋·지연을 기록한다.
2. 새 토픽을 같은 파티션 수로 만든다.
3. Source를 멈추고 기존 토픽의 모든 소비자 지연이 0이 될 때까지 기다린다. 이 지점이 기존 토픽의 끝이다. Source는 하나를 함께 쓰므로 멈춘 동안 다른 CDC도 지연된다.
4. 소비자의 구독을 새 토픽으로 바꾼다. 새 토픽을 처음부터 읽도록 `auto.offset.reset`이 `earliest`인지 확인한다.
5. Source의 라우팅을 새 이름으로 바꾸고 다시 시작한다. 멈춘 binlog 위치부터 이어지므로, 누락이 없으면 전체 재적재는 필요 없다.
6. 시험 데이터로 등록·수정·삭제를 확인하고, MariaDB와 MongoDB의 건수·내용, 상품은 Elasticsearch와 조회 API 결과까지 대조한다. 누락된 상품이 있으면 그 상품만 다시 처리한다.
7. 기존 토픽은 대조가 끝나고 승인을 받은 뒤 삭제한다.

### 되돌리기

1. Source를 멈춘다. 새 토픽의 소비자가 정상이면 지연이 0이 될 때까지 기다린다. 같은 컬렉션에 저장하므로 새 토픽의 변경분도 이미 반영된다.
2. 소비자와 Source 설정을 백업으로 되돌리고 다시 시작한다.
3. 새 토픽에만 있고 반영되지 않은 변경이 있으면 해당 테이블의 증분 스냅샷을 요청해 기존 토픽으로 다시 보낸다. 스냅샷에는 삭제가 없으므로 원본에 없는 문서는 대조해서 정리한다.
4. 상품 검색의 누락을 상품별로 복구할 수 없으면 `python -m scripts.sync_product_search --rebuild --apply`로 새 인덱스를 만들고, 검증한 뒤 조회 대상을 전환한다. `--all`은 없는 문서만 추가하므로 오래된 값이나 삭제 누락은 고치지 못한다.

## 6. 후속 작업

이 문서에서 정한 내용 중 별도 이슈로 진행할 작업이다. 이슈를 만들면 링크를 적는다.

| 작업 | 이슈 |
|---|---|
| 기존 CDC 토픽 4개의 이름 전환 | 등록 예정 |
| `add_product` 발행·구독 코드와 토픽 정리 | 등록 예정 |
| 소비 지연 경보와 보관 기간 초과 시 복구 절차 | 등록 예정 |
| 개인정보가 있는 테이블의 CDC 칼럼·접근 권한 기준 | 등록 예정 |
| 고객 행동 이벤트의 토픽·키·필수 필드·발생 기준과 수집 API | 등록 예정 |
| 재고 이력(`stock_movements`)의 CDC 수집 여부와 집계 기준 | 등록 예정 |
