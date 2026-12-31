# LOT 재고 Spark 통합 배치

Debezium과 Kafka Connect가 MinIO Bronze에 적재한 LOT CDC를 Spark로 읽어 최신 거점·상품 재고와 한국시간 일 마감 재고를 계산한다. Spark Gateway에서 셸을 실행하면 Python 배치 파일 하나를 Spark에 제출한다.

## Bronze 검증

운영 Aiven S3 Sink는 `omni-lake/bronze/logistics/lot_inventory_connector01/topic=…/partition=…/`에 아래 세 토픽을 보관한다. 2026-12-31 15:47:42 KST에 Debezium의 초기 스냅샷이 완료됐고, 15:55:28 KST에 Sink가 다시 시작할 때 9개 파티션에서 커밋된 오프셋을 이어받았다. 15:57 KST에 고정한 Kafka 끝 오프셋까지 Parquet 오프셋 열을 읽어 전체 범위를 대조했다.

| 토픽 | Kafka 레코드 | 파티션별 끝 오프셋 (미포함) | Parquet 파일 |
| --- | ---: | --- | ---: |
| `cdc_logistics_inventory_lot` | 84,125 | 27,986 / 28,157 / 27,982 | 25 |
| `cdc_logistics_warehouse_lot_stock` | 3,592,027 | 1,198,529 / 1,195,711 / 1,197,787 | 3,229 |
| `cdc_logistics_stock_lot_movement` | 20 | 5 / 6 / 9 | 11 |

누락·중복 오프셋은 각각 0건이었다. Blue·Green MinIO에서 파일 이름·크기·ETag가 모두 일치했다. 첫 운영 배치의 Bronze 기준 시각에는 스냅샷 종료 시각인 `2026-12-31T15:47:42.487+09:00`을 사용한다. 이 시각 이후로 기준을 갱신할 때는 Debezium 원천 로그 위치, Kafka 오프셋, Bronze 적재 범위를 다시 대조한다. [Kafka Connect 운영 절차](../infra/kafka_connect/admin_lot_cdc/README.md)

## 배치 처리와 출력

- **Silver**는 새 Parquet을 증분 처리하고 원천 binlog 파일 번호·위치·행 순서로 최신 상태를 고른다. 삭제는 최신 재고에서 제외한다. 거점·상품·LOT 참조가 없거나 CDC 값이 잘못된 행은 오류 사유와 함께 `silver/inventory/generation=…/quarantine`에 보관한다.
- Silver 업무 칼럼은 `umni_컬럼다운로드_20261231112404.xlsx`의 후보컬럼명을 쓴다. 예를 들어 거점 ID는 `LGST_CNTR_NO`, 상품 ID는 `GDS_NO`, LOT ID는 `INVT_BNDL_NO`, 원장 수량은 `INVT_CNT`다.
- 재고는 검증된 LOT 잔량을 합산한다. 판매 허용 상태와 유통기한이 유효한 LOT에서 CDC의 활성 예약 수량을 차감한다. CDC에 `reserved_quantity`가 없으면 0을 적용하므로 별도 예약 원장을 사용하는 환경에서는 CDC 입력 정의를 확인한다. 안전재고는 `inventory_safety_stock`의 거점·상품별 적용일을 따르고, 해당 설정이 없으면 10개를 적용한다.
- **Gold**는 날짜·상품·거점·이동 유형 차원과 날짜×상품×거점 마감 재고, 이동 이력 팩트를 저장한다. 이동 LOT 증감량은 MariaDB의 `stock_movements`와 대조하고, `transfer_id`를 기준으로 이동 중 수량을 집계한다. 늦게 도착한 변경이 이전 마감에 영향을 주면 해당 날짜 이후의 발행분을 다시 계산한다.
- 처리한 파일과 출력 경로는 `silver/inventory/_state/manifest.json`에 기록한다. 참조 또는 CDC 오류가 난 경우 원천이나 입력을 확인하고 같은 검증 시각으로 재실행한다.

## 실행

1. [환경 설정 예시](../pipeline/lot_inventory/spark.env.example)를 Gateway의 `~/.config/omni/lot_inventory_batch.env`로 복사하고 접속 정보를 입력한다. 설정 위치는 `XDG_CONFIG_HOME` 또는 `LOT_ENV_FILE`로 바꿀 수 있다. MinIO에는 Bronze 읽기와 Silver·Gold 쓰기 권한이 필요하다. JDBC 연결은 상품·거점·안전재고와 `stock_movements.transfer_id`를 읽는다.
2. `LOT_BASELINE_DATE`에 일 마감 상태를 재구성할 수 있는 첫 한국 날짜를, `LOT_BRONZE_VERIFIED_THROUGH`에 Bronze 적재를 확인한 시각을 UTC 오프셋과 함께 설정한다. 배치는 기준 시각까지 검증된 재고를 집계하고 한국시간 자정이 지난 검증 날짜의 Gold 결과를 생성한다.
3. 저장소 루트에서 인자 없이 실행한다. crontab이나 Airflow에서도 Bronze 검증 시각을 갱신한 뒤 같은 명령을 사용한다.

   ```bash
   bash spark/run_lot_inventory_batch.sh
   ```

4. MongoDB에 조회용 결과를 게시하려면 Spark Driver에 PyMongo를 설치하고 `LOT_MONGO_URI`와 `LOT_MONGO_DB`를 모두 지정한다. 최신 상품별·거점별 결과는 `inventory_silver_products`와 `inventory_silver_locations`에, 일별 상품 결과는 `inventory_gold_daily_products`에 게시한다. 읽을 세대와 반영 시각은 `inventory_silver_publications`에서 확인한다.

로컬 검증은 Java 17, PySpark 4.1.4, pytest, PyArrow 환경에서 `python -m pytest pipeline/lot_inventory/tests`로 실행한다.
