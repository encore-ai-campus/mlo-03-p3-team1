# LOT 재고 Spark 배치

Kafka Connect가 적재한 MinIO Bronze Parquet을 읽어 한국시간 기준 일별 Silver·Gold 데이터를 생성합니다. Spark-gw(`192.168.0.133`)에서 배치 Driver를 제출하고 Spark Worker에서 집계합니다. Kafka Connect 배포 및 Debezium 스냅샷은 [운영 문서](../infra/kafka_connect/admin_lot_cdc/README.md)를 참고합니다.

## 입력과 기준

- Bronze는 `topic=<LOT 토픽>/partition=<Kafka 파티션>/<시작 offset>.parquet` 형태입니다. `key`, `value`는 Debezium JSON 바이트이고 `offset`은 정수입니다. LOT 기본정보, 거점별 LOT 수량, LOT 이동 이력 토픽을 사용합니다.
- 운영 LOT Bronze Sink `lot_bronze_s3_sink_connector01`의 경로는 `s3a://omni-lake/bronze/logistics/lot_inventory_connector01`입니다. 다른 Sink의 `lot_inventory` 경로와 섞지 않습니다.
- 재고 스냅샷은 지정일 다음 날 00:00 KST 직전 기준입니다. Debezium 원천 시각으로 마감 범위를 정하고 동일 키의 최신 Kafka 오프셋을 적용합니다. 초기 적재 이벤트의 기준은 Debezium이 행을 읽은 시각입니다. Bronze에 스냅샷과 변경분이 도착한 이후에 실행해야 하며 최초 스냅샷 이전 날짜의 재고는 복원할 수 없습니다.
- 이동 이력은 지정일의 MariaDB `stock_movements.created_at` 기준입니다. DB에서 거점·사유·이동 ID를 읽고 Bronze LOT 증감량을 원장과 대조합니다. 수량이 누락되거나 불일치하면 결과를 쓰기 전에 실패합니다. 거점 이동의 출발·도착은 같은 `transfer_id`와 음수·양수로 확인합니다.

## 출력

각 경로 아래에 `date=YYYY-MM-DD/` Parquet 파티션을 씁니다.

| 경로 | 데이터 |
|---|---|
| `silver/logistics/warehouse_lot_stock` | 마감 시점 거점·상품·LOT별 잔량과 LOT 기본정보 |
| `silver/logistics/stock_lot_movements` | LOT별 증감량, 이동 ID, 거점, 사유, 원장 처리 시각 |
| `gold/logistics/inventory_snapshot_daily` | 거점·상품별 마감 잔량과 재고 상태 |
| `gold/logistics/stock_status_by_location` | 품절과 부족 상품 목록. 기본 임계값은 10개 |
| `gold/logistics/inventory_movement_daily` | 거점·상품·사유별 증감량과 이동 건수 |
| `gold/logistics/lot_inventory_daily` | 거점·LOT별 마감 잔량, 확인된 입고 후 일수·남은 기한, 입고 원가 |
| `gold/logistics/inventory_aging_summary` | 거점·상품별 30일 미만·30~59일·60~89일·90일 이상 잔량과 원가 |
| `gold/logistics/expiry_risk_current` | 기준일에 기한이 0~30일 남은 확인된 LOT의 잔량과 원가 |

장기 재고와 기한 임박 집계는 `date_status=VERIFIED`인 LOT의 입고일과 기한만 확정값으로 사용합니다. `UNKNOWN`·`GENERATED`의 잔량은 보관 기간 집계의 `unverified` 항목에, 기한이 지난 잔량은 `expired` 항목에 별도 표시합니다. 두 항목은 30·60·90일 보관 기간 합계에 넣지 않습니다. `receipt_unit_cost`가 없는 LOT의 원가는 null입니다. `lot_inventory_daily`의 `quantity`는 원천 잔량이며, 기한 이외의 판매 가능 조건은 원천에 없어 추정하지 않습니다. 제조일이 기한보다 늦거나 확인된 LOT의 입고일·기한이 없으면 결과를 쓰기 전에 실패합니다.

## 실행

1. 기존 Spark 4.1.4 환경의 Gateway에서 [.env.example](.env.example)을 바탕으로 비공개 환경 파일을 준비합니다. MinIO 권한은 Bronze 읽기와 Silver·Gold 쓰기, MariaDB 권한은 `stock_movements` 및 `stock_lot_movements` 읽기가 필요합니다. JDBC URL 형식은 `jdbc:mariadb://<host>:3306/<database>`입니다.
2. S3 Sink가 대상 일자의 Kafka 레코드를 MinIO에 모두 적재했는지 확인합니다. 첫 실행은 세 LOT 테이블의 Baseline 적재와 MariaDB 대조가 완료된 이후 날짜를 지정합니다. 최초 스냅샷 이전 날짜의 잔량은 복원할 수 없습니다.
3. `LOT_ENV_FILE=/path/to/lot_batch.env bash spark/run_lot_inventory_batch.sh --date 2026-12-29`로 실행합니다. 날짜 생략 시 한국시간 전일이며 `--threshold`로 부족 임계값을 바꿀 수 있습니다.
4. 여덟 출력을 모두 쓴 뒤 생성되는 `gold/logistics/_lot_inventory_batches/<날짜>.complete`와 재고·이동 표본을 확인합니다. 지연 적재나 쓰기 실패 후 같은 날짜를 실행하면 해당 날짜 파티션을 다시 씁니다. 재작성 중에는 완료 파일이 없으며 Gateway는 배치의 동시 실행을 막습니다.

배치는 보관된 Bronze 파일을 읽어 날짜별 결과를 계산합니다. 로컬 검증은 Linux 또는 Hadoop 네이티브 라이브러리가 설치된 Windows에서 Java 17, PySpark 4.1.4, pytest, PyArrow로 `python -m pytest spark/tests`를 실행합니다.
