# 재고 CDC Bronze 운영 절차

MariaDB 재고 테이블 두 개를 기존 `product-connector`로 수집하고 MinIO의 공용 비공개 `omni-lake` 버킷에 Spark Structured Streaming으로 묶어 저장합니다. 관리자의 입출고 내역은 기존 MariaDB 조회 API를 사용합니다.

## Kafka 토픽 등록

[Kafka 토픽 규칙](../../docs/kafka_topic_convention.md#4-토픽-목록)의 물류 영역 CDC 규칙을 적용합니다.

| 토픽 | 원본 테이블 및 메시지 키 | 파티션 / 복제 | 상태 |
|---|---|---|---|
| `cdc_logistics_warehouse_stock` | `umni.warehouse_stock` · 거점 ID와 상품 ID | 3 / 1 | 예정 |
| `cdc_logistics_stock_movement` | `umni.stock_movements` · 이력 ID | 3 / 1 | 예정 |

두 원본 테이블의 스키마를 검토했습니다. 메시지에는 거점·상품·이력 식별자, 수량, 처리 사유와 처리 시각이 포함됩니다. 이력에는 이름·주소·연락처 없이 내부 주문 식별자만 포함됩니다. Bronze 소비자는 메시지 본문을 로그에 출력하지 않습니다.

## 적용 순서

1. PR 리뷰 및 운영 반영 승인을 확인합니다. 기존 DB의 `warehouse_stock`과 `stock_movements`는 재사용합니다. [마이그레이션](../../backend/sql/migrations/add_stock_movement_transfer_id.sql)을 먼저 적용하고 `SHOW COLUMNS FROM stock_movements LIKE 'transfer_id'`로 확인합니다. 이전 백엔드 버전도 계속 쓸 수 있는 NULL 허용 컬럼입니다. 이후 관리자 API는 이 컬럼이 존재해야 배포할 수 있습니다.
2. Kafka 서버에서 두 토픽을 직접 만들고 `--describe`로 확인합니다. 보관 등 추가 설정은 브로커 기본값을 사용합니다.
3. 공용 MinIO에 `omni-lake`가 없다면 생성합니다. 전용 Spark 계정에 버킷 목록 조회와 아래 Bronze 및 체크포인트 경로의 읽기·쓰기·작업 파일 정리 권한을 부여합니다. 공용 버킷의 다른 데이터 경로는 기존 정책을 유지합니다.
4. Kafka Connect의 기존 Source 설정을 접근 제한된 파일에 백업합니다. 두 테이블과 SMT만 추가한 전체 설정을 Connector 검증 API로 확인한 뒤 PUT합니다. 기존 상품·리뷰·문의 라우트, Source 오프셋, Schema History 및 Converter는 유지합니다. 상세 운영 기준은 [기존 Connect 문서](../../infra/kafka_connect/README.md)를 따릅니다.
5. Source와 각 작업이 RUNNING인지 확인한 뒤 기존 카프카 시그널 채널로 재고 테이블의 증분 스냅샷을 요청합니다. 신규 테이블의 기존 데이터는 `r`로, 이후 변경은 일반 CDC 이벤트로 보관합니다. Connect 로그에서 스냅샷 완료를 확인합니다.
6. 두 토픽의 메시지와 MinIO 객체를 대조한 뒤 백엔드와 관리자를 배포합니다. 전용 테스트 상품·거점에서 1건 이동한 후 이력의 양쪽에 같은 `transfer_id`가 기록되는지 확인합니다.

```bash
for topic in cdc_logistics_warehouse_stock cdc_logistics_stock_movement; do
  kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --create --if-not-exists \
    --topic "$topic" --partitions 3 --replication-factor 1
  kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --describe --topic "$topic"
done

mc mb --ignore-existing "$MINIO_ALIAS/omni-lake"
```

### 기존 Source 설정에 병합

아래 명령은 SSH로 접근하는 운영자 환경에서 실행합니다. 백업 파일에는 접속 정보가 포함될 수 있으므로 작업 디렉터리에는 접근 제한을 적용하고 Git에 올리지 않습니다. `validate` 응답에는 설정값이 포함될 수 있어 오류 수만 출력합니다.

```bash
umask 077
curl -fsS "$CONNECT_URL/connectors/product-connector/config" > product-connector.before.json
python infra/kafka_connect/warehouse_cdc/merge_source_config.py \
  < product-connector.before.json > product-connector.warehouse.json

curl -fsS -X PUT -H 'Content-Type: application/json' \
  --data-binary @product-connector.warehouse.json \
  "$CONNECT_URL/connector-plugins/io.debezium.connector.mariadb.MariaDbConnector/config/validate" \
  | jq -e '.error_count == 0'

# 검증이 true일 때 적용
curl -fsS -X PUT -H 'Content-Type: application/json' \
  --data-binary @product-connector.warehouse.json \
  "$CONNECT_URL/connectors/product-connector/config" | jq '{name}'

printf '%s\n' 'shop:{"type":"execute-snapshot","data":{"data-collections":["umni.warehouse_stock","umni.stock_movements"],"type":"INCREMENTAL"}}' |
  kafka-console-producer.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" \
    --topic shop-signal --property parse.key=true --property key.separator=:
```

### Spark 적재 및 검증

- 출력은 `s3a://omni-lake/bronze/logistics/warehouse_cdc/topic=<토픽>/kafka_date=<UTC 날짜>/part-*.snappy.parquet`에 저장합니다.
- Kafka의 key, value, headers는 바이너리로 보관합니다. Kafka 시각·시각 유형·토픽·파티션·오프셋을 함께 저장하며 tombstone의 value는 NULL입니다.
- 기본 설정은 60초 마이크로배치, 배치당 최대 25만 Kafka 오프셋, 파일당 최대 10만 행입니다. `--available-now`를 주면 시작 시점까지의 백로그를 처리한 뒤 종료합니다.
- 체크포인트는 `s3a://omni-lake/checkpoints/spark_logistics_bronze`입니다. Spark가 Kafka의 시작·종료 위치와 배치 완료를 관리합니다. Kafka 그룹의 커밋 위치로 진행률을 판단하지 않습니다. Spark UI의 입력 행 및 소스 오프셋과 출력 `_spark_metadata`를 확인합니다.
- 하나의 체크포인트 및 출력 경로를 동시에 두 작업에서 쓰지 않습니다. 재시작할 때는 같은 경로를 사용합니다. 데이터 읽기는 토픽 하위 폴더보다 Spark 파일 싱크 메타데이터가 있는 출력 루트를 기준으로 합니다. 오프셋이 보존 기간을 벗어나면 작업이 실패하며, 누락 범위를 판단한 뒤 증분 스냅샷을 재요청합니다.

Spark 배포판의 Spark·Scala 버전에 맞는 Kafka 커넥터와 `spark-hadoop-cloud`를 설치합니다. Hadoop 3.3.1 이상에서 배포판과 일치하는 S3A 라이브러리가 필요합니다. 부팅 시 드라이버와 실행자에 승인된 S3A 자격 증명(환경변수 또는 자격증명 공급자)을 주입합니다. `MINIO_ENDPOINT_URL`과 `KAFKA_BOOTSTRAP_SERVERS` 환경변수를 드라이버에 설정합니다. 패키지 예시는 Spark 3.5.8 / Scala 2.12 기준입니다.

```bash
export SPARK_BRONZE_PACKAGES=org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.8,org.apache.spark:spark-hadoop-cloud_2.12:3.5.8
spark-submit --master "$SPARK_MASTER_URL" --deploy-mode client \
  --packages "$SPARK_BRONZE_PACKAGES" pipeline/warehouse_bronze/archive.py --available-now

mc ls --recursive "$MINIO_ALIAS/omni-lake/bronze/logistics/warehouse_cdc/"
```

### 첫 적재 대조

첫 스냅샷 완료 후 작업을 시작하기 전에 두 토픽의 파티션별 earliest/end 오프셋을 기록합니다. 신규 체크포인트는 `earliest`(그 시점에 남아 있는 최초 오프셋)부터 읽습니다. 시작 오프셋이 최초 스냅샷 범위 이후라면 이미 삭제된 데이터를 읽을 수 없으므로, 증분 스냅샷을 다시 요청하고 그 범위를 기록합니다. 기존 체크포인트가 있으면 설정한 `earliest`보다 체크포인트의 위치가 우선합니다.

```bash
spark-submit --master "$SPARK_MASTER_URL" --deploy-mode client \
  --packages "$SPARK_BRONZE_PACKAGES" pipeline/warehouse_bronze/archive.py --audit
```

`--audit`는 토픽별 전체 행, 고유 Kafka 위치, 스냅샷 행, 스냅샷 고유 키와 파티션별 첫·마지막 위치를 출력합니다. 두 재고 토픽 중 하나가 없거나 동일한 Kafka 위치가 저장소에 중복되면 실패합니다. 출력 범위는 적재 전후 기록한 Kafka 위치와 대조합니다. MariaDB에서 두 테이블의 `COUNT(*)`를 기록하고 스냅샷 고유 키와 비교합니다. 스냅샷 수집 중 발생한 추가·삭제나 재스냅샷은 건수 차이를 만들 수 있으므로, 차이가 있으면 CDC 변경분과 수집 구간을 확인합니다. 체크포인트를 유지한 채 재실행해서 이미 저장한 Kafka 위치가 중복되지 않는지도 확인합니다. 운영 서비스는 예제 systemd 유닛에서 해당 서버의 Spark 설치 경로, 전용 계정 및 환경 파일을 적용해 시작합니다.

복구가 필요하면 Spark 작업을 중지하고 기존 체크포인트와 Parquet를 보존합니다. Source 변경을 되돌려야 하면 백업한 Connect 설정으로 복원합니다. Kafka 토픽을 재생성할 때는 새 출력·체크포인트 경로를 지정해 이전 오프셋과 구분합니다.

참고: [Spark Kafka 연동](https://spark.apache.org/docs/3.5.8/structured-streaming-kafka-integration.html), [Spark 오브젝트 스토리지 연동](https://spark.apache.org/docs/3.5.8/cloud-integration.html#spark-streaming-and-object-storage).
