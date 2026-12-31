# 관리자 LOT 재고 변경의 Kafka·MongoDB·MinIO 운영 구성

관리자 재고 화면의 상품별 조회는 [MongoDB 상품 조회 모델](../../../docs/inventory_mongo_read_model.md)을 사용할 수 있습니다. `POST /api/v1/admin/inventory/lot-operations`가 MariaDB에서 상품 총재고, 거점 재고, 거점·LOT 잔량, 일반·LOT 이력 및 요청 처리 결과를 한 트랜잭션에서 커밋합니다. 이미 완료된 요청 ID에는 이전 결과를 반환합니다. 같은 ID에 다른 내용을 보내면 409입니다.

- 이동은 재고를 보관하는 서로 다른 거점 사이에서 처리하며 출발 거점의 낮은 lot_id부터 배정합니다. 도착 거점에 같은 LOT를 더합니다.
- 입고와 출고는 중앙 물류센터에서 처리합니다. 입고는 신규 LOT를 만들고 실제 제조일·사용기한 정보가 들어오기 전까지 날짜 상태를 UNKNOWN으로 기록합니다.
- LOT 테이블이 준비되면 기존 관리자 입고·조정·이동과 상품 등록 입고도 원장과 LOT 잔량을 함께 기록합니다. 대조와 증분 스냅샷은 [LOT 재고 점검 도구](../../../pipeline/lot_inventory/README.md), 일별 집계는 [통합 재고 배치](../../../docs/inventory_medallion.md)를 참고합니다.
- 주문 백엔드의 `ORDER_LOT_TRACKING_ENABLED=true`는 기존 주문 트랜잭션에서 판매 가능한 LOT를 만료일이 빠른 순서로 차감하고, 주문 취소·반품 시 기존 LOT 이력을 따라 복구합니다. LOT 도입 전 주문의 복구분은 출처·사용기한이 없는 별도 LOT에 기록합니다. 주문 Kafka 메시지가 이미 반영한 주문을 다시 차감하도록 별도 소비자를 두지 않습니다.
- 사용자 주문에 LOT 추적을 활성화하기 전에 LOT와 일반 재고를 대조하고, 기존 재고만 변경하는 쓰기 경로를 확인합니다. 두 원장이 어긋난 상품의 작업은 409로 실패합니다. 기능을 켠 뒤 LOT 복구가 남아 있는 주문을 처리하는 서비스에서 옵션을 꺼버리면 복구 이력이 어긋날 수 있습니다. 주문 전용 서비스와 통합 앱의 설정을 함께 맞춥니다.

```text
관리자 → FastAPI → MariaDB → Debezium → 기존 Kafka LOT 토픽
                                             ├─ MongoDB Kafka Sink → MongoDB CDC 복제본
                                             └─ Aiven S3 Sink → MinIO Bronze Parquet
```

| 기존 Kafka 토픽 | 원본 및 키 | MongoDB 컬렉션 | Sink 설정 |
|---|---|---|---|
| `cdc_logistics_inventory_lot` | `inventory_lots` · `lot_id` | `umni.cdc_logistics_inventory_lot` | [LOT 기본정보](cdc_logistics_inventory_lot_mongodb_sink.example.json) |
| `cdc_logistics_warehouse_lot_stock` | `warehouse_lot_stock` · `warehouse_id, product_id, lot_id` | `umni.cdc_logistics_warehouse_lot_stock` | [거점별 LOT 수량](cdc_logistics_warehouse_lot_stock_mongodb_sink.example.json) |
| `cdc_logistics_stock_lot_movement` | `stock_lot_movements` · `movement_id, lot_id` | `umni.cdc_logistics_stock_lot_movement` | [LOT 이동 이력](cdc_logistics_stock_lot_movement_mongodb_sink.example.json) |

공식 MongoDB Kafka Sink의 Debezium `RdbmsHandler`가 각 토픽의 키를 사용해 등록·수정·삭제 및 스냅샷 이벤트를 반영합니다. 별도 재고 조회 모델 Worker는 거점별 LOT 수량 이벤트를 구독해, 이동 출발·도착이 함께 커밋된 MariaDB의 잔량을 상품별 문서로 저장합니다. 행 복제 Sink 진행 상태는 각각의 Kafka 오프셋으로 확인합니다.

## 실행 위치

Kafka Connect 워커 `192.168.0.138`의 로컬 `127.0.0.1:8083`에서는 Debezium과 두 LOT MongoDB Sink를 운영합니다. MongoDB-01(`192.168.0.132:27017`)은 복제 대상입니다. 로컬 `127.0.0.1:8084`의 `lot_bronze_s3_sink_connector01`은 세 LOT 토픽을 구독하며, Blue·Green 양쪽 MinIO의 `omni-lake/bronze/logistics/lot_inventory_connector01/`에 Parquet가 저장됩니다. LOT 기본정보 MongoDB Sink는 별도 적용 대상입니다.

## 배포 전 적용

1. 백엔드를 배포하기 전에 DB 승인 후 기존 LOT 모듈과 [관리자 재고 모듈](../../../backend/sql/modules/inventory_admin_operations.sql)을 순서대로 적용합니다. `stock_movements.transfer_id`, 출고 사유 CHECK, `inventory_admin_operations`가 준비됐는지 확인합니다. [LOT 정합성 검증 SQL](../../../backend/sql/modules/inventory_lots_verify.sql)과 운영 점검을 수행합니다.
2. Kafka의 세 LOT 토픽과 `product-connector`의 기존 라우트를 확인합니다. 신규 환경에서는 [source_routes.json](source_routes.json)의 세 라우트와 위 MariaDB 테이블을 기존 Source 설정에 추가합니다. 기존 Source 토픽과 오프셋은 유지합니다.
3. 운영 중인 두 Sink는 기존 이름과 오프셋을 유지합니다. LOT 기본정보 Sink JSON에서 `connection.uri`에 비밀 저장소의 MongoDB URI를 주입한 뒤, 승인된 Worker의 `POST /connectors`에 등록합니다. `GET /connectors/cdc_logistics_inventory_lot_mongodb_sink/status`에서 커넥터와 태스크가 모두 `RUNNING`인지 확인합니다.
4. 신규 환경에서는 Aiven S3 Sink 3.4.6이 설치된 Connect Worker에 [Parquet 설정](lot_bronze_s3_sink.example.json)을 등록합니다. Worker에 `EnvVarConfigProvider`를 `env`로 설정하고 `BRONZE_S3_ACCESS_KEY`, `BRONZE_S3_SECRET_KEY`, `BRONZE_S3_ENDPOINT`를 주입합니다. 운영에서는 기존 `lot_bronze_s3_sink_connector01`의 파일 경로와 소비 오프셋을 유지합니다. Debezium 키·값은 바이너리로 보존하고 Parquet 호환을 위해 헤더 값은 문자열로 읽습니다.
5. Sink별 소비 오프셋과 Kafka 보존 범위를 확인합니다. LOT 기본정보의 과거 행이 Kafka 보존 범위를 벗어났으면 승인 후 `inventory_lots` 증분 스냅샷을 실행합니다. 다른 두 테이블은 대조 결과 누락이 확인된 경우 함께 요청합니다. MongoDB는 MariaDB와 행 키 및 최신 값으로 대조하고, Bronze는 Kafka와 토픽·파티션·오프셋으로 대조합니다.

배포 승인 후 전용 검증 상품으로 관리자 화면에서 이동 1회, 입고 1회, 출고 1회를 실행합니다. MariaDB LOT 합계와 일반 재고, LOT 이력 합계와 일반 이력을 비교하고 MongoDB 복제 행과 MinIO Parquet의 키·값을 확인합니다. 처리 지연이나 Sink 오류가 있으면 재시도를 먼저 검토합니다.

복구 시 새 관리자 쓰기와 Sink 실행을 중지하고, 운영 승인 후 이전 앱 버전으로 전환합니다. 변경된 재고와 이력은 보존하며, 업무상 복구가 필요한 경우 별도 반대 작업으로 기록합니다. Sink 설정 변경 전에는 오프셋과 설정을 백업합니다.
