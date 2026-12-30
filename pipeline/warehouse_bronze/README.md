# 재고 CDC Bronze 운영 절차

MariaDB 재고 테이블 두 개를 기존 `product-connector`로 수집하고 MinIO의 비공개 `inventory-bronze` 버킷에 보관합니다. 관리자의 입출고 내역은 기존 MariaDB 조회 API를 사용합니다.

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
3. 승인된 MinIO 인스턴스에 `inventory-bronze`를 생성합니다. 기존 이미지 버킷과 별개이며, 전용 서비스 계정에 버킷 확인 및 `raw_events/*` 객체 쓰기 권한을 부여합니다. 소비자를 설치한 뒤 시작합니다.
4. Kafka Connect의 기존 Source 설정을 접근 제한된 파일에 백업합니다. 두 테이블과 SMT만 추가한 전체 설정을 Connector 검증 API로 확인한 뒤 PUT합니다. 기존 상품·리뷰·문의 라우트, Source 오프셋, Schema History 및 Converter는 유지합니다. 상세 운영 기준은 [기존 Connect 문서](../../infra/kafka_connect/README.md)를 따릅니다.
5. Source와 각 작업이 RUNNING인지 확인한 뒤 기존 카프카 시그널 채널로 재고 테이블의 증분 스냅샷을 요청합니다. 신규 테이블의 기존 데이터는 `r`로, 이후 변경은 일반 CDC 이벤트로 보관합니다. Connect 로그에서 스냅샷 완료를 확인합니다.
6. 두 토픽의 메시지와 MinIO 객체를 대조한 뒤 백엔드와 관리자를 배포합니다. 전용 테스트 상품·거점에서 1건 이동한 후 이력의 양쪽에 같은 `transfer_id`가 기록되는지 확인합니다.

```bash
for topic in cdc_logistics_warehouse_stock cdc_logistics_stock_movement; do
  kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --create --if-not-exists \
    --topic "$topic" --partitions 3 --replication-factor 1
  kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --describe --topic "$topic"
done

mc mb --ignore-existing "$MINIO_ALIAS/inventory-bronze"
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

### 소비자 설치 및 검증

`archive.py`, `requirements.txt`를 `/opt/omni-warehouse-bronze`에 설치하고 해당 위치의 격리된 Python 가상환경에 패키지를 설치합니다. 예제 systemd 유닛의 `omni-bronze` 전용 실행 계정을 준비하고 환경 파일에 `KAFKA_BOOTSTRAP_SERVERS`, `MINIO_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, 필요 시 `AWS_DEFAULT_REGION`을 주입합니다. 기본 버킷은 `inventory-bronze`이며 기본 Kafka 그룹은 `warehouse_bronze_archive`입니다.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now omni_warehouse_bronze
sudo journalctl -u omni_warehouse_bronze -n 50
kafka-consumer-groups.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --describe --group warehouse_bronze_archive
mc ls --recursive "$MINIO_ALIAS/inventory-bronze/raw_events/"
```

- 객체 경로는 `raw_events/topic=<토픽>/partition=<파티션>/offset=<20자리 오프셋>.json`입니다. 메시지 키, 값, 헤더는 원본 바이트를 Base64로 담습니다. 삭제 후 tombstone 값은 JSON null로 보관합니다.
- MinIO 쓰기 성공 후에만 해당 오프셋을 커밋합니다. 재수신은 같은 객체 키에 같은 내용을 씁니다. 초기 범위에서는 메시지당 객체 하나로 보관합니다. 적재량이 많아지면 객체 수와 처리 지연을 측정해 배치 적재를 검토합니다.
- 장애 시 소비자를 중지하고 오류 원인을 수정한 뒤 동일 그룹으로 재시작합니다. Connector 롤백이 필요하면 기존 백업 설정을 다시 PUT합니다. DB 컬럼과 이미 수집한 객체는 유지합니다. Kafka 토픽을 삭제·재생성할 경우에는 새로운 보관 경로 또는 버킷과 소비자 그룹으로 전환해 오프셋 충돌을 방지합니다.
