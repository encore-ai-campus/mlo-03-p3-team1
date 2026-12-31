# Kafka Connect 8083 통합 운영

Connector-01의 `omni_kafka_connect.service`가 `/opt/kafka/config/connect-distributed.properties`로 단일 Worker를 실행한다. REST는 Connector-01 내부의 `127.0.0.1:8083`에서 수신하며, 원격 점검은 SSH 연결을 사용한다. Worker 그룹은 `cdc-connect-cluster`이며 설정·Source 오프셋·상태는 각각 `connect-configs`, `connect-offsets`, `connect-status`에 저장한다.

| MariaDB Source | Kafka 토픽 | 같은 Worker에서 실행되는 Sink | MongoDB |
| --- | --- | --- | --- |
| `product-connector` · `umni.products` | `cdc_shop_product` | `cdc_shop_product_mongodb_sink` | `umni.cdc_shop_product` |
| `product-connector` · `umni.reviews` | `cdc_shop_review` | `cdc_shop_review_mongodb_sink` | `umni.cdc_shop_review` |
| `product-connector` · `umni.product_disclosures` | `cdc_shop_product_disclosure` | `cdc_shop_product_disclosure_mongodb_sink` | `umni.cdc_shop_product_disclosure` |
| `product-connector` · `umni.product_questions` | `cdc_shop_product_question` | `cdc_shop_product_question_mongodb_sink` | `umni.cdc_shop_product_question` |
| `product-connector` · `umni.shipments` | `cdc_logistics_shipment` | `cdc_logistics_shipment_mongodb_sink` | `umni.cdc_logistics_shipment` |
| `event_logistics_shipment_source` · `umni.logistics_outbox` | `event_logistics_shipment` | `event_logistics_shipment_mongodb_sink` | `umni.event_logistics_shipment` |
| `event_shop_order_source` · `umni.shop_outbox` (등록 예정) | `event_shop_order` | 없음 | 없음 |

상품 상세 API는 위 컬렉션 중 `cdc_shop_*`를 읽는다. Logstash는 상품 토픽을 소비하며 Elasticsearch 별칭 `shop_products_v1`을 사용한다. 자세한 내용은 [백엔드 README](../../backend/README.md#쇼핑몰-상품-상세-조회)를 참고한다.

상품 Source와 Sink의 키·값 변환기는 Connector별로 `JsonConverter`, `schemas.enable=true`를 지정한다. Worker 공통값은 그대로 둔다. 상품 Sink의 소비자 그룹은 `connect-cdc_shop_product_mongodb_sink`다. 이 그룹의 파티션별 커밋 위치는 Source의 MariaDB binlog 위치와 별도로 관리한다.

## SSH 점검과 자격 증명

```bash
# Connector-01 내부
curl -fsS 'http://127.0.0.1:8083/connectors?expand=status'
systemctl is-active omni_kafka_connect.service

# 작업 PC에서 SSH 포워딩 후 다른 터미널에서 조회
ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:18083:127.0.0.1:8083 test@192.168.0.138
curl -fsS 'http://127.0.0.1:18083/connectors?expand=status'
```

각 Connector와 Task가 `RUNNING`인지 확인한다. Connector-01의 `127.0.0.1:8084`는 MinIO Bronze용 별도 Worker다. 두 Worker는 서로 다른 Connect 그룹을 사용한다.

Connect는 팀이 합의한 공용 DB 계정 `omni`를 사용한다. 8083 Worker의 `FileConfigProvider`가 접근 권한을 제한한 `/opt/kafka/config/omni-cdc-shared-db.properties`에서 MariaDB와 MongoDB의 접속값을 읽는다. Connect 설정에는 접속값 대신 파일 참조를 등록한다.

## 저장 경로와 자동 시작

| 서비스 | 설정 파일 | 저장 경로 |
| --- | --- | --- |
| `zookeeper.service` | `/etc/zookeeper/config/zookeeper.properties` | `dataDir=/var/lib/zookeeper` |
| `kafka.service` | `/etc/kafka/config/server.properties` | `log.dirs=/var/lib/kafka/data` |

- 저장 경로를 `/tmp` 아래에 두지 않는다. Kafka-01은 부팅할 때 `/tmp`를 비운다. 2026-12-30 재부팅 때 기본 경로(`/tmp/kafka-logs`, `/tmp/zookeeper`)에 있던 토픽, 커넥터 설정, 오프셋이 모두 사라져 위 경로로 옮겼다.
- 두 경로는 함께 관리한다. ZooKeeper 데이터만 사라지면 cluster ID가 달라져 Kafka가 시작되지 않을 수 있다.
- Kafka-01에는 ZooKeeper, Kafka, kafbat UI(8080)가 있다. Kafka Connect는 Connector-01에서 실행한다.

## 커넥터를 모두 잃었을 때

커넥터 설정과 Source 오프셋은 Kafka 토픽에 저장되므로 Kafka 데이터를 잃으면 함께 사라진다. Connector-01의 `/var/backups/omni-cdc/`에 변경 직전 설정을 root 전용으로 보관한다. 복구 시 공용 DB 계정의 접속값을 자격 증명 파일에 준비하고, Connector 설정은 파일을 참조하도록 등록한다. 백업에는 이전 접속 정보가 들어 있을 수 있으므로 저장소나 로그로 옮기지 않는다.

1. CDC 토픽을 파티션 3개, `shop-signal`을 파티션 1개로 먼저 만든다. 소비자가 켜져 있으면 토픽이 파티션 1개로 자동 생성될 수 있으므로 `--describe`로 확인한다.
2. MongoDB Sink 4개를 등록하고 `RUNNING`인지 확인한다.
3. Source에 `snapshot.include.collection.list`로 적재할 테이블을 지정해 등록한다. 재고처럼 큰 테이블은 제외하고, 저장할 소비자를 띄운 뒤 증분 스냅샷으로 따로 적재한다. 저장된 오프셋이 없으면 초기 스냅샷이 자동으로 시작되며, 시작할 때 MariaDB에 전역 읽기 잠금이 걸린다(2026-12-30 약 4.5초).
4. 로그의 `Snapshot ended with SnapshotResult [status=COMPLETED`와 모든 Sink의 지연 0을 확인한 뒤 원본과 MongoDB를 행 단위로 대조한다. 스냅샷에는 삭제가 없으므로 원본에 없는 문서도 찾는다.
5. Source 설정에서 `snapshot.include.collection.list`를 빼고, 로그에서 저장된 오프셋부터 binlog에 다시 연결됐는지 확인한다.
6. `cdc_shop_product.detail_image_urls`를 다시 채운다. 이 필드는 MariaDB에 없어 재적재로 복구되지 않고 4번의 대조에서도 드러나지 않는다. 상품 서버의 `/home/test/omni_product/current`에서 `./venv/bin/python -m scripts.backfill_cdc_detail_image_urls`로 대상 건수를 확인하고 `--apply`를 붙여 실행한다. 자세한 내용은 [백엔드 README](../../backend/README.md#상세-문서-적재와-검증)를 참고한다.

2026-12-30에는 이 순서로 상품 11,320건, 리뷰 255,563건, Q&A 396,228건, 고시 11,320건을 약 10분 동안 적재했고 네 테이블 모두 원본과 일치했다. 다만 6번을 빠뜨려 상품 상세 이미지가 보이지 않았고, 같은 날 스크립트를 실행해 복구했다.

## 전환 검증 기록

8084 Source 정지 요청 후 상품 Sink 세 파티션의 지연 0을 확인하고 기존 Worker를 정지했다. 기존 8083 Source의 binlog 위치에서 재개했고, 상품 Sink 이름과 소비자 그룹을 유지했다. 상품 1번의 판매가 변경과 복원을 MongoDB의 동일한 `_id.product_id` 문서에서 확인했다. 8083 서비스 재시작 후에도 상품 Source와 Sink의 Task 0가 복구됐다. 상품 삭제는 이 검증 범위에 포함되지 않았다.

전환 전 서비스 파일과 설정은 Kafka-01에 보존했다. 복구할 때는 먼저 활성 Source를 확인한다. 같은 MariaDB 복제 서버 ID를 사용하는 두 Source가 동시에 실행되면 안 된다.

관리자 LOT 재고의 MongoDB 및 MinIO 연동은 [LOT CDC 운영 구성](admin_lot_cdc/README.md)을 참고합니다.

출고 작업 이벤트와 상태의 연결은 [출고 작업 Kafka 구성](shipment/README.md)을 참고합니다. 주문 접수 이벤트는 [주문 이벤트 Kafka 구성](shop_order/README.md)을 참고합니다.
