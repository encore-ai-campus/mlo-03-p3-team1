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

## 장기 재고·유통기한 배치 (시나리오 6)

`spark/lot_aging_batch.py`는 같은 LOT Bronze를 읽어 하루 마감 기준의 장기 재고, 기한 임박, 미판매 상품을 계산한다. CDC 해석은 위 통합 배치의 함수를 함께 쓰고 출력 경로는 따로 둔다. 환경 설정 파일은 통합 배치와 같다.

```bash
bash spark/run_lot_aging_batch.sh --check            # Bronze와 MariaDB의 세 LOT 테이블을 행·값 단위로 대조, 저장하지 않음
bash spark/run_lot_aging_batch.sh                    # 검증 시각까지 마감된 마지막 날짜를 계산
bash spark/run_lot_aging_batch.sh --date 2027-01-01  # 날짜 지정, 다시 실행하면 해당 날짜를 덮어씀
```

각 경로는 `omni-lake` 아래의 `date=YYYY-MM-DD/` Parquet이다. Silver 칼럼은 `umni_컬럼다운로드_20261231111726.xlsx`의 후보컬럼명을 쓰고, 엑셀에 없는 `quality_issue`만 영문으로 둔다.

| 경로 | 데이터 |
| --- | --- |
| `silver/logistics/lot_stock_daily` | 마감 시점의 거점·상품·LOT별 잔량과 LOT 기본정보 |
| `silver/logistics/lot_movement` | 그날의 LOT별 증감량과 거점·사유·주문 번호 |
| `silver/logistics/product_sales` | 마감까지의 주문 상품과 판매 시각. 회원 정보는 넣지 않는다 |
| `gold/logistics/lot_inventory_daily` | LOT별 입고 후 일수, 남은 기한, 매입 원가 |
| `gold/logistics/inventory_aging_summary` | 30일 미만·30~59일·60~89일·90일 이상 수량과 원가 |
| `gold/logistics/expiry_risk_current` | 기한이 0~30일 남은 LOT |
| `gold/logistics/unsold_products_daily` | 재고가 있는 상품의 마지막 판매일과 30·60·90일 미판매 여부 |

- 첫 실행만 Bronze 전체를 읽는다. 이후에는 직전 날짜의 LOT 상태에 새 Parquet만 반영하고, MariaDB 재고도 직전 마감 이후 바뀐 행만 대조한다. 움직이지 않은 LOT도 보관 일수가 바뀌므로 Gold는 전체 LOT로 계산한다. 상태는 `silver/logistics/_lot_aging_state/date=YYYY-MM-DD/`에 날짜별로 저장하며 자동으로 지우지 않는다. 같은 날짜를 다시 실행하면 그 전날 상태에서 다시 계산해 늦게 들어온 파일을 반영한다. `--check`는 항상 전체를 읽는다.
- Bronze 파일이 많아 MinIO 읽기가 대부분의 시간을 차지한다. 기본으로 코어 9개와 executor당 메모리 2GB를 쓰며, 환경 파일의 `LOT_AGING_SPARK_CORES`와 `LOT_AGING_EXECUTOR_MEMORY`로 바꿀 수 있다.
- 실행 전에 Spark 워커의 디스크 여유를 확인한다. 약 612MB인 AWS SDK 파일이 executor마다 워커에 복사되고 종료 후에도 공간이 돌아오지 않아, 2026-12-31 실행에서 워커 한 대가 `No space left on device`로 빠졌다. 워커를 정리하고 재발 방지 설정을 적용하기 전에는 매일 자동 실행을 등록하지 않는다. MinIO 업로드는 워커의 임시 폴더 대신 메모리를 쓴다.
- `GENERATED` 날짜는 시나리오용 가상 값이다. 보관 기간과 남은 기한을 계산하되 `date_status`를 결과에 남겨 실제 확인된 `VERIFIED`와 구분한다. `UNKNOWN`은 `unverified`, 날짜가 모순된 LOT는 `invalid`, 기한이 지난 LOT는 `expired`로 따로 집계한다.
- 입고 단가가 없는 LOT의 원가는 추정하지 않고 null로 둔다. `uncosted_quantity`는 원가 합계에서 빠진 수량이다.
- 판매는 `orders`·`order_items` 기준이다. `stock_movements`는 2026-12-22부터만 있어 미판매 기간을 판단할 수 없다. 완료된 취소는 판매에서 빼고, 반품된 주문은 판매일을 유지한다.
- Kafka 오프셋 누락, CDC 오류, 마감 이후 바뀌지 않은 재고 행의 MariaDB 불일치가 있으면 저장 전에 실패한다. 저장 후 Silver·Gold 수량 합계가 같아야 `gold/logistics/_lot_aging_batches/<날짜>.complete`를 만든다.
- 월별 회전율, 폐기·공급업체 반품 분석, MongoDB·화면 제공은 포함하지 않는다.

## 재고 변화 Bronze 스트리밍

`spark/lot_bronze_stream.py`는 `cdc_logistics_warehouse_lot_stock`과 `cdc_logistics_stock_lot_movement`를 Kafka에서 계속 읽어 원본 그대로 MinIO에 저장한다. 출고가 완료되면 LOT 재고 변경과 이동 이력이 다음 순서로 들어온다.

`출고 완료(SHIPPED) → MariaDB LOT 차감·이력 기록 → Debezium → Kafka → Spark Structured Streaming → MinIO Bronze`

| 항목 | 값 |
| --- | --- |
| 저장 위치 | `omni-lake/bronze/logistics/lot_inventory_stream/topic=…/partition=…/*.parquet` |
| 체크포인트 | `omni-lake/checkpoints/spark_lot_inventory_bronze` |
| 칼럼 | Kafka의 `key`, `value`, `offset`, `timestamp`, `headers`를 바꾸지 않고 저장. 삭제 표시 메시지는 `value`가 NULL |
| 자원 | executor 1개, 코어 2개, 메모리 2GB |

기존 S3 Sink의 `lot_inventory_connector01`과 경로를 나눈다. 두 경로에는 같은 메시지가 들어가므로 합쳐서 읽지 않는다. 위의 일별 배치는 계속 기존 경로를 읽는다.

실행 위치와 방식은 배치와 같다. Gateway에서 셸을 실행하면 `spark-submit`이 client 모드로 Master에 제출한다. 환경 파일도 같은 것을 쓰며 `LOT_KAFKA_BOOTSTRAP_SERVERS`만 추가한다. MinIO 계정에는 위 저장 위치와 체크포인트의 읽기·쓰기·삭제 권한이 필요하다.

```bash
bash spark/run_lot_bronze_stream.sh --available-now   # 지금까지 쌓인 메시지를 저장하고 종료
bash spark/run_lot_bronze_stream.sh                    # 30초마다 새 메시지를 저장하며 계속 실행
bash spark/run_lot_bronze_stream.sh --check            # 오프셋 누락·중복 검사와 최근 변경 출력, 저장하지 않음
```

- 첫 실행은 Kafka에 남아 있는 가장 오래된 메시지부터 읽는다. 이후에는 체크포인트의 위치부터 이어 읽으므로 다시 시작해도 이미 저장한 메시지를 건너뛴다.
- 같은 체크포인트에 두 작업이 동시에 쓰지 않도록 Gateway에서 잠금 파일을 쓴다. 이미 실행 중이면 종료 코드 75로 끝난다.
- Kafka 보관 기간(7일)보다 오래 멈춰 읽지 못한 메시지가 지워졌다면 누락을 숨기지 않고 실패한다. 이때는 증분 스냅샷을 검토한다.
- 데이터는 `lot_inventory_stream` 루트를 Spark로 읽는다. 저장 도중 실패한 묶음의 파일이 남아도 `_spark_metadata`를 기준으로 제외된다.
- `LOT_BRONZE_STREAM_TRIGGER`, `LOT_BRONZE_STREAM_MAX_OFFSETS`, `LOT_BRONZE_STREAM_CORES`, `LOT_BRONZE_STREAM_EXECUTOR_MEMORY`로 주기와 자원을 바꿀 수 있다. 계속 실행하는 동안 해당 자원을 점유하므로 코어 9개를 쓰는 장기 재고 배치는 executor를 덜 받을 수 있다.

서버를 재시작해도 계속 실행하려면 [서비스 파일](../spark/omni_lot_bronze_stream.service)을 등록한다. `User`는 환경 파일을 가진 Gateway 계정으로 맞춘다.

```bash
sudo install -d /opt/omni/lot_bronze_stream
sudo install -m 644 spark/lot_bronze_stream.py spark/inventory_medallion.py spark/run_lot_bronze_stream.sh /opt/omni/lot_bronze_stream/
sudo install -m 644 spark/omni_lot_bronze_stream.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now omni_lot_bronze_stream
journalctl -u omni_lot_bronze_stream -f
```
