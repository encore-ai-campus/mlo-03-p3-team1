# Kafka Connect 8083 통합 운영

Kafka-01의 `omni_kafka_connect.service`가 `/opt/kafka/config/connect-distributed.properties`로 단일 Worker를 실행한다. REST 주소는 `http://192.168.0.131:8083`, Worker 그룹은 `cdc-connect-cluster`다. 설정·Source 오프셋·상태는 각각 `connect-configs`, `connect-offsets`, `connect-status`에 저장한다.

| MariaDB Source | Kafka 토픽 | 같은 Worker에서 실행되는 Sink | MongoDB |
| --- | --- | --- | --- |
| `product-connector` · `umni.products` | `cdc_shop_product` (target) | `product_cdc_mongodb_sink` | `umni.product_cdc` |
| `product-connector` · `umni.reviews` | `cdc_shop_review` (target) | `reviews_cdc_mongodb_sink` | `umni.reviews_cdc` |

리뷰는 [리뷰 CDC](review_cdc/README.md), 상품정보제공고시는 [고시 CDC](disclosure_cdc/README.md)를 참고한다. 고시 CDC도 같은 Source와 전용 Sink로 운영 중이다. 이 저장소와 검색 consumer는 `cdc_shop_product`·`cdc_shop_review`를 목표 이름으로 사용한다. 운영 Source·Sink 전환은 현재 별도 rollout 단계이며, 새 토픽으로 전환하기 전까지 운영 발행은 기존 `product_cdc`·`reviews_cdc`로 계속된다. MongoDB 컬렉션 `product_cdc`·`reviews_cdc`, Sink 이름과 기존 consumer group은 바꾸지 않는다.

상품 상세 API는 Kafka 토픽이 아니라 MongoDB의 기존 `product_cdc` 컬렉션을 읽는다. 자세한 내용은 [백엔드 README](../../backend/README.md#쇼핑몰-상품-상세-조회)를 참고한다.

상품 Source와 Sink의 키·값 변환기는 Connector별로 `JsonConverter`, `schemas.enable=true`를 지정한다. Worker 공통값은 그대로 둔다. 상품 Sink의 소비자 그룹은 `connect-product_cdc_mongodb_sink`다. 이 그룹의 파티션별 커밋 위치는 Source의 MariaDB binlog 위치와 별도로 관리한다.

## 읽기 전용 점검

```bash
curl -fsS 'http://192.168.0.131:8083/connectors?expand=status'
systemctl is-active omni_kafka_connect.service
systemctl is-enabled omni_mongodb_sink_connect.service
/etc/kafka/bin/kafka-consumer-groups.sh --bootstrap-server 192.168.0.131:9092 --describe --group connect-product_cdc_mongodb_sink
```

각 Connector와 Task 0의 상태는 `RUNNING`, Worker ID는 `192.168.0.131:8083`이다. 이전 8084 서비스는 `disabled`다. PR #175의 독립 Worker 설치 스크립트는 이전 구성 복원 참고용이다. 운영 점검 시 실행하면 별도 Worker를 만들 수 있다.

## 저장 경로와 자동 시작

| 서비스 | 설정 파일 | 저장 경로 |
| --- | --- | --- |
| `zookeeper.service` | `/etc/zookeeper/config/zookeeper.properties` | `dataDir=/var/lib/zookeeper` |
| `kafka.service` | `/etc/kafka/config/server.properties` | `log.dirs=/var/lib/kafka/data` |

- 저장 경로를 `/tmp` 아래에 두지 않는다. Kafka-01은 부팅할 때 `/tmp`를 비운다. 2026-12-30 재부팅 때 기본 경로(`/tmp/kafka-logs`, `/tmp/zookeeper`)에 있던 토픽, 커넥터 설정, 오프셋이 모두 사라져 위 경로로 옮겼다.
- 두 경로는 함께 관리한다. ZooKeeper 데이터만 사라지면 cluster ID가 달라져 Kafka가 시작되지 않을 수 있다.
- ZooKeeper, Kafka, Kafka Connect, kafbat UI(8080)는 부팅할 때 자동으로 시작된다. Kafka는 ZooKeeper 다음에, Connect와 kafbat UI는 Kafka 다음에 시작한다.

## 커넥터를 모두 잃었을 때

커넥터 설정과 Source 오프셋은 Kafka 토픽에 저장되므로 Kafka 데이터를 잃으면 함께 사라진다. 전체 설정은 Kafka-01의 `/var/backups/omni-cdc/`에 root만 읽을 수 있게 보관한다. 접속 정보가 들어 있으므로 저장소나 로그에 남기지 않는다. 커넥터 설정을 바꾸면 이 백업도 갱신한다.

1. CDC 토픽을 파티션 3개, `shop-signal`을 파티션 1개로 먼저 만든다. 소비자가 켜져 있으면 토픽이 파티션 1개로 자동 생성될 수 있으므로 `--describe`로 확인한다.
2. MongoDB Sink 4개를 등록하고 `RUNNING`인지 확인한다.
3. Source에 `snapshot.include.collection.list`로 적재할 테이블을 지정해 등록한다. 재고처럼 큰 테이블은 제외하고, 저장할 소비자를 띄운 뒤 증분 스냅샷으로 따로 적재한다. 저장된 오프셋이 없으면 초기 스냅샷이 자동으로 시작되며, 시작할 때 MariaDB에 전역 읽기 잠금이 걸린다(2026-12-30 약 4.5초).
4. 로그의 `Snapshot ended with SnapshotResult [status=COMPLETED`와 모든 Sink의 지연 0을 확인한 뒤 원본과 MongoDB를 행 단위로 대조한다. 스냅샷에는 삭제가 없으므로 원본에 없는 문서도 찾는다.
5. Source 설정에서 `snapshot.include.collection.list`를 빼고, 로그에서 저장된 오프셋부터 binlog에 다시 연결됐는지 확인한다.
6. `product_cdc.detail_image_urls`를 다시 채운다. 이 필드는 MariaDB에 없어 재적재로 복구되지 않고 4번의 대조에서도 드러나지 않는다. 상품 서버의 `/home/test/omni_product/current`에서 `./venv/bin/python -m scripts.backfill_cdc_detail_image_urls`로 대상 건수를 확인하고 `--apply`를 붙여 실행한다. 자세한 내용은 [백엔드 README](../../backend/README.md#상세-문서-적재와-검증)를 참고한다.

2026-12-30에는 이 순서로 상품 11,320건, 리뷰 255,563건, Q&A 396,228건, 고시 11,320건을 약 10분 동안 적재했고 네 테이블 모두 원본과 일치했다. 다만 6번을 빠뜨려 상품 상세 이미지가 보이지 않았고, 같은 날 스크립트를 실행해 복구했다.

## 전환 검증 기록

8084 Source 정지 요청 후 상품 Sink 세 파티션의 지연 0을 확인하고 기존 Worker를 정지했다. 기존 8083 Source의 binlog 위치에서 재개했고, 상품 Sink 이름과 소비자 그룹을 유지했다. 상품 1번의 판매가 변경과 복원을 MongoDB의 동일한 `_id.product_id` 문서에서 확인했다. 8083 서비스 재시작 후에도 상품 Source와 Sink의 Task 0가 복구됐다. 상품 삭제는 이 검증 범위에 포함되지 않았다.

전환 전 서비스 파일과 설정은 Kafka-01에 보존했다. 복구할 때는 먼저 활성 Source를 확인한다. 같은 MariaDB 복제 서버 ID를 사용하는 두 Source가 동시에 실행되면 안 된다.

관리자 LOT 재고의 MongoDB 및 MinIO 연동은 [LOT CDC 운영 구성](admin_lot_cdc/README.md)을 참고합니다.
