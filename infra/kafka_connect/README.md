# Kafka Connect 8083 통합 운영

Kafka-01의 `omni_kafka_connect.service`가 `/opt/kafka/config/connect-distributed.properties`로 단일 Worker를 실행한다. REST 주소는 `http://192.168.0.131:8083`, Worker 그룹은 `cdc-connect-cluster`다. 설정·Source 오프셋·상태는 각각 `connect-configs`, `connect-offsets`, `connect-status`에 저장한다.

| MariaDB Source | Kafka 토픽 | 같은 Worker에서 실행되는 Sink | MongoDB |
| --- | --- | --- | --- |
| `product-connector` · `umni.products` | `product_cdc` | `product_cdc_mongodb_sink` | `umni.product_cdc` |

리뷰는 [리뷰 CDC](review_cdc/README.md), 상품정보제공고시는 [고시 CDC](disclosure_cdc/README.md)를 참고한다. 고시 CDC도 같은 Source와 전용 Sink로 운영 중이다. 토픽 이름은 [Kafka 토픽 규칙](../../docs/kafka_topic_convention.md#5-기존-cdc-토픽-이름-전환)에 따라 바꿀 예정이다.

상품 상세 API는 `MONGO_DETAIL_COLLECTION`이 비어 있을 때 `product_cdc`를 읽는다. 자세한 내용은 [백엔드 README](../../backend/README.md#쇼핑몰-상품-상세-조회)를 참고한다.

상품 Source와 Sink의 키·값 변환기는 Connector별로 `JsonConverter`, `schemas.enable=true`를 지정한다. Worker 공통값은 그대로 둔다. 상품 Sink의 소비자 그룹은 `connect-product_cdc_mongodb_sink`다. 이 그룹의 파티션별 커밋 위치는 Source의 MariaDB binlog 위치와 별도로 관리한다.

## 읽기 전용 점검

```bash
curl -fsS 'http://192.168.0.131:8083/connectors?expand=status'
systemctl is-active omni_kafka_connect.service
systemctl is-enabled omni_mongodb_sink_connect.service
/etc/kafka/bin/kafka-consumer-groups.sh --bootstrap-server 192.168.0.131:9092 --describe --group connect-product_cdc_mongodb_sink
```

각 Connector와 Task 0의 상태는 `RUNNING`, Worker ID는 `192.168.0.131:8083`이다. 이전 8084 서비스는 `disabled`다. PR #175의 독립 Worker 설치 스크립트는 이전 구성 복원 참고용이다. 운영 점검 시 실행하면 별도 Worker를 만들 수 있다.

## 전환 검증 기록

8084 Source 정지 요청 후 상품 Sink 세 파티션의 지연 0을 확인하고 기존 Worker를 정지했다. 기존 8083 Source의 binlog 위치에서 재개했고, 상품 Sink 이름과 소비자 그룹을 유지했다. 상품 1번의 판매가 변경과 복원을 MongoDB의 동일한 `_id.product_id` 문서에서 확인했다. 8083 서비스 재시작 후에도 상품 Source와 Sink의 Task 0가 복구됐다. 상품 삭제는 이 검증 범위에 포함되지 않았다.

전환 전 서비스 파일과 설정은 Kafka-01에 보존했다. 복구할 때는 먼저 활성 Source를 확인한다. 같은 MariaDB 복제 서버 ID를 사용하는 두 Source가 동시에 실행되면 안 된다.
