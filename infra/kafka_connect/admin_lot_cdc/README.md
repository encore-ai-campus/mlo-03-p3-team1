# 관리자 LOT 재고 변경의 Kafka·MongoDB·MinIO 운영 구성

관리자 재고 화면은 MariaDB에서 재고를 조회합니다. `POST /api/v1/admin/inventory/lot-operations`가 상품 총재고, 거점 재고, 거점·LOT 잔량, 일반·LOT 이력 및 요청 처리 결과를 한 트랜잭션에서 커밋합니다. 이미 완료된 요청 ID에는 이전 결과를 반환합니다. 같은 ID에 다른 내용을 보내면 409입니다.

- 이동은 재고를 보관하는 서로 다른 거점 사이에서 처리하며 출발 거점의 낮은 lot_id부터 배정합니다. 도착 거점에 같은 LOT를 더합니다.
- 입고와 출고는 중앙 물류센터에서 처리합니다. 입고는 신규 LOT를 만들고 실제 제조일·사용기한 정보가 들어오기 전까지 날짜 상태를 UNKNOWN으로 기록합니다.
- 주문 백엔드의 `ORDER_LOT_TRACKING_ENABLED=true`는 기존 주문 트랜잭션에서 낮은 LOT ID부터 차감하고, 주문 취소·반품 시 기존 LOT 이력을 따라 복구합니다. LOT 도입 전 주문의 복구분은 출처·사용기한이 없는 별도 LOT에 기록합니다. 주문 Kafka 메시지가 이미 반영한 주문을 다시 차감하도록 별도 소비자를 두지 않습니다.
- 사용자 주문에 LOT 추적을 활성화하기 전에 LOT와 일반 재고를 대조하고, 기존 재고만 변경하는 쓰기 경로를 확인합니다. 두 원장이 어긋난 상품의 작업은 409로 실패합니다. 기능을 켠 뒤 LOT 복구가 남아 있는 주문을 처리하는 서비스에서 옵션을 꺼버리면 복구 이력이 어긋날 수 있습니다. 주문 전용 서비스와 통합 앱의 설정을 함께 맞춥니다.

```text
관리자 → FastAPI → MariaDB → Debezium → 기존 Kafka LOT 토픽
                                             ├─ MongoDB Sink → 조회용 컬렉션
                                             └─ Aiven S3 Sink → MinIO Bronze Parquet
```

| 기존 Kafka 토픽 | 원본 및 키 | MongoDB 컬렉션 |
|---|---|---|
| `cdc_logistics_warehouse_lot_stock` | `warehouse_lot_stock` · `warehouse_id, product_id, lot_id` | `umni.cdc_logistics_warehouse_lot_stock` |
| `cdc_logistics_stock_lot_movement` | `stock_lot_movements` · `movement_id, lot_id` | `umni.cdc_logistics_stock_lot_movement` |

두 테이블의 본문은 거점·상품·LOT·이력 ID, 수량 및 재고 갱신 시각으로 구성됩니다. MongoDB는 비동기 CDC 복제본입니다. 관리자 성공 응답은 MariaDB 커밋 완료를 나타냅니다. Sink 진행 상태는 각각의 Kafka 오프셋으로 확인합니다.

## 배포 전 적용

1. 백엔드를 배포하기 전에 DB 승인 후 기존 LOT 모듈과 [관리자 재고 모듈](../../../backend/sql/modules/inventory_admin_operations.sql)을 순서대로 적용합니다. `stock_movements.transfer_id`, 출고 사유 CHECK, `inventory_admin_operations`가 준비됐는지 확인합니다. [LOT 정합성 검증 SQL](../../../backend/sql/modules/inventory_lots_verify.sql)과 운영 점검을 수행합니다.
2. Kafka에 이미 생성된 두 토픽과 기존 `product-connector`의 해당 라우트를 확인합니다. 기존 구성이 있다면 유지합니다. 라우트를 추가해야 할 경우 Source 전체를 백업하고 [source_routes.json](source_routes.json) 설정, SMT 이름 `routeWarehouseLotStock,routeStockLotMovement`, 테이블 `umni.warehouse_lot_stock,umni.stock_lot_movements`를 **기존 목록에 추가**한 뒤 검증하고 PUT합니다. 기존 Source 토픽·오프셋을 유지합니다.
3. 기존 MongoDB Connect Worker에 두 [LOT 스톡 Sink](cdc_logistics_warehouse_lot_stock_mongodb_sink.example.json), [LOT 이력 Sink](cdc_logistics_stock_lot_movement_mongodb_sink.example.json)를 등록합니다. 기존 팀 방식의 MongoDB CDC 핸들러를 사용합니다. 커넥터별 워커 권한과 연결 비밀을 확인하고, 배포 시 URI는 비밀 저장소에서 주입합니다.
4. Aiven S3 Sink 3.4.6이 설치된 별도 Connect Worker에서 [Parquet 설정](lot_bronze_s3_sink.example.json)을 등록합니다. 운영 Connect에 이 플러그인이 없는 경우 기존 Debezium Worker를 재시작하는 대신 전용 Worker를 사용합니다. Worker에 `EnvVarConfigProvider`를 `env`로 설정하고 `BRONZE_S3_ACCESS_KEY`, `BRONZE_S3_SECRET_KEY`, `BRONZE_S3_ENDPOINT`를 주입합니다. 기존 비공개 `omni-lake` 버킷의 `bronze/logistics/lot_inventory/` 경로에 적재합니다. Debezium 키·값은 바이너리로 보존하고 Parquet 호환을 위해 헤더 값은 문자열로 읽습니다.
5. Sink별 기존 오프셋과 Kafka 보존 범위를 확인합니다. 처음부터 거점별 LOT 전체가 MongoDB에 필요하면 기존 값만 기다리지 말고 운영 승인 후 `warehouse_lot_stock`과 필요 시 `stock_lot_movements` 증분 스냅샷을 실행합니다. 초기 적재와 운영 변경분을 구분하고, Parquet과 MongoDB의 레코드를 토픽·키·오프셋으로 대조합니다.

배포 승인 후 전용 검증 상품으로 관리자 화면에서 이동 1회, 입고 1회, 출고 1회를 실행합니다. MariaDB LOT 합계와 일반 재고, LOT 이력 합계와 일반 이력을 비교하고 MongoDB 복제 행과 MinIO Parquet의 키·값을 확인합니다. 처리 지연이나 Sink 오류가 있으면 재시도를 먼저 검토합니다.

복구 시 새 관리자 쓰기와 Sink 실행을 중지하고, 운영 승인 후 이전 앱 버전으로 전환합니다. 변경된 재고와 이력은 보존하며, 업무상 복구가 필요한 경우 별도 반대 작업으로 기록합니다. Sink 설정 변경 전에는 오프셋과 설정을 백업합니다.
