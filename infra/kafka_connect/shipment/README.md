# 출고 작업 Kafka 구성

출고 작업(`shipments`)의 이벤트와 현재 상태를 Kafka로 보내 MongoDB와 MinIO Bronze에 저장한다. 이 폴더의 JSON은 예시이며, 운영 Kafka에는 승인을 받은 뒤 등록한다. 2026-12-30에 실제용과 시뮬레이션용을 모두 운영에 등록했다. 전용 Source의 `database.server.id`는 `184055`다.

```text
logistics_outbox → event_logistics_shipment_source ─→ event_logistics_shipment ─┬→ MongoDB Sink (이벤트)
shipments ───────→ product-connector (공용 Source) ─→ cdc_logistics_shipment ───┼→ MongoDB Sink (상태)
                                                                               └→ S3 Sink → MinIO Bronze
시뮬레이터 ───────→ 두 토픽의 _sim ─→ 시뮬레이션용 Sink 3개
```

| 파일 | 등록할 Worker | 하는 일 |
| --- | --- | --- |
| [source_delta](source_delta.example.json) | 8083 | 공용 Source에 합칠 `shipments` 설정 |
| [event_logistics_shipment_source](event_logistics_shipment_source.example.json) | 8083 | Outbox 전용 Source |
| [event_logistics_shipment_mongodb_sink](event_logistics_shipment_mongodb_sink.example.json) | 8083 | `event_id`를 문서 키로 저장 |
| [cdc_logistics_shipment_mongodb_sink](cdc_logistics_shipment_mongodb_sink.example.json) | 8083 | 출고 작업의 현재 상태를 복제 |
| [shipment_bronze_s3_sink](shipment_bronze_s3_sink.example.json) | 8084 (MinIO용) | `bronze/logistics/shipment/`에 원본 저장 |
| `_sim` 파일 3개 | 위와 같음 | 토픽·컬렉션·경로만 다르다 |

- **Outbox를 별도 Source로 둔 이유:** 공용 Source는 메시지를 스키마와 함께 JSON으로 감싼다. 이벤트는 팀 규칙대로 저장된 본문과 문자열 키를 그대로 보내야 해서 변환기가 다르고, 한 커넥터에는 변환기를 하나만 지정할 수 있다.
- **담당 관리자:** `claimed_by`, `claimed_until`은 Kafka로 보내지 않는다. 두 테이블에는 이름·주소·연락처가 없다.

## 등록 순서

출고 작업 스위치를 켜기 전에 연결하면 두 테이블이 비어 있어 기존 행을 옮길 필요가 없다. REST 접속 방법은 [운영 문서](../README.md)를 따른다.

1. 공용 Source의 전체 설정과 모든 커넥터의 상태를 백업한다. 접속 정보가 들어 있으므로 저장소나 로그에 남기지 않는다.
2. 토픽 4개를 파티션 3개, 복제 1개, 보관 7일로 만들고 `--describe`로 확인한다. 자동 생성이 꺼진 브로커에서는 내부 토픽 `__debezium-heartbeat.shipment_event`도 파티션 1개로 만든다.
3. Worker가 쓰는 공용 DB 계정이 출고 컬렉션 4개(실제 2개, `_sim` 2개)에 쓸 수 있는지 설정 검사로 확인한다. 권한이 없으면 등록이 400으로 거부된다.
   8084 Worker의 MinIO 접속 키에는 `omni-lake`의 `bronze/logistics/shipment_sim/*`, `bronze/logistics/shipment/*`에 대한 `s3:PutObject`, `s3:AbortMultipartUpload` 권한이 필요하다(2026-12-30 추가). 이 키는 허용한 경로에만 쓸 수 있고, 설정 검사로는 권한 부족이 드러나지 않는다. 권한은 키 하나에 묶여 있어 바꿀 때 전체가 교체되므로, LOT·고객 행동 경로를 반드시 함께 유지한다.
4. 시뮬레이션용 Sink 3개를 등록하고 [시뮬레이터](../../../pipeline/README.md#출고-작업-시뮬레이터)로 정답과 비교한다. 여기까지는 공용 Source를 건드리지 않는다.
5. 실제 토픽의 Sink 3개를 등록하고 `RUNNING`인지 확인한다.
6. `event_logistics_shipment_source`를 등록한다. `<unique_server_id>`에는 MariaDB와 다른 Source가 쓰지 않는 번호를 넣는다.
7. 공용 Source의 **기존 목록 끝에** `table.include.list`는 `umni.shipments`, `transforms`는 `routeShipment`를 추가하고 `source_delta`를 합친다. `column.exclude.list`가 이미 있으면 기존 값에 이어 붙인다. `PUT .../config`는 전체를 교체하므로 나머지 항목을 모두 유지한다. 반영할 때 기존 CDC가 잠시 재시작된다.
8. 기존 커넥터까지 모두 `RUNNING`이고 상품·리뷰 변경이 계속 반영되는지 확인한다.

등록 전에 각 설정을 `PUT /connector-plugins/<클래스>/config/validate`로 검사한다. 접속 정보는 값 대신 [운영 문서](../README.md#ssh-점검과-자격-증명)의 자격 증명 파일 참조로 넣고, S3 접속값은 8084 Worker의 참조를 쓴다.

스위치를 켠 뒤에 연결했다면 이벤트는 전용 Source가 처음 시작할 때 쌓인 행을 모두 보낸다. 상태는 이후 변경만 오므로 기존 행을 증분 스냅샷으로 채운다. 신호를 받기까지 1분쯤 걸릴 수 있다.

```sh
echo 'shop|{"type":"execute-snapshot","data":{"data-collections":["umni.shipments"],"type":"INCREMENTAL"}}' |
  kafka-console-producer.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" --topic shop-signal \
    --property parse.key=true --property key.separator='|'
```

## 문제가 생겼을 때

| 상황 | 동작과 조치 |
| --- | --- |
| 같은 이벤트가 다시 옴 | MongoDB에는 한 건만 남는다. Bronze에는 모두 남으므로 배치가 `event_id`로 중복을 없앤다 |
| 형식이 잘못된 이벤트 | MongoDB Sink는 건너뛰고 계속한다. 원본은 Bronze에 남는다. 건너뛴 메시지의 본문이 Connect 로그에 남을 수 있다 |
| 객체지만 항목이 빠지거나 틀린 이벤트 | 그대로 저장된다. `event_id`가 없으면 `_id`가 빈 문서 하나에 덮어쓴다. 조회와 배치에서 걸러 낸다 |
| MongoDB가 멈춤 | Sink 작업이 `FAILED`가 되고 저절로 복구되지 않는다. MongoDB를 복구한 뒤 `POST /connectors/<이름>/restart?includeTasks=true&onlyFailed=true`로 재시작하면 멈춘 곳부터 이어진다 |
| MinIO가 저장을 거부함 | S3 Sink는 `RUNNING`으로 보이지만 저장하지 못하고 처음부터 다시 읽기를 반복한다. 상태만 보지 말고 소비자 그룹의 저장된 위치와 지연을 확인한다. 로그에 `Offset commit failed`와 `AccessDenied`가 남는다 |
| MongoDB가 문서를 거부함 | 이벤트 Sink는 로그만 남기고 건너뛴다. 컬렉션에 검증 규칙이나 추가 고유 인덱스를 만들지 않는다 |
| Outbox의 오래된 행을 지움 | 이벤트가 만들어지지 않는다 |

되돌릴 때는 공용 Source를 백업한 설정으로 되돌리고 이 폴더의 커넥터만 삭제한다. 출고 작업은 MariaDB에서 처리하므로 연결을 끊어도 주문과 출고는 계속된다. 커넥터를 삭제한 뒤 같은 이름으로 다시 등록하면 저장된 위치부터 이어진다.

## 로컬 시험 결과 (2026-12-30)

운영 서버와 분리된 PC에서 MariaDB 10.11, Kafka 3.9.1, Debezium 3.7.1, MongoDB Kafka Connector 1.15.0과 3.1.3(운영 버전), Aiven S3 Sink 2.15.0으로 이 폴더의 설정을 그대로 실행했다. MinIO 대신 S3 호환 시험 서버를 썼다.

| 확인 | 결과 |
| --- | --- |
| 출고 작업 코드가 만든 이벤트 | Kafka·MongoDB 본문이 Outbox와 일치, 한 작업의 순서 유지, 연결 전에 쌓인 이벤트도 전송 |
| 시뮬레이션 주문 3,000건씩 3회 (중복·잘못된 형식 포함) | MongoDB의 이벤트와 상태가 매번 정답과 일치 |
| 전송 중 Connect 강제 종료 | 재시작 후 MongoDB는 정답과 일치, Bronze 69,131건 누락·중복 없음 |
| 전송 중 MongoDB 8초 중단 | Sink가 `FAILED`가 됐고, 재시작 후 정답과 일치 |
| 공용 Source에 `shipments` 추가 | 기존 상품 CDC 정상 |

## 운영 시뮬레이션 결과 (2026-12-30)

운영 Kafka에 시뮬레이션 주문 3,000건(메시지 34,986건)을 초당 500건으로 보냈다. 실행 ID는 `stage3-20261230`이다.

| 확인 | 결과 |
| --- | --- |
| MongoDB | 이벤트 17,146건, 출고 작업 3,000건이 정답과 일치 |
| MinIO Bronze | 이전 시험 메시지를 포함한 61,434건이 Kafka 원본과 키·값까지 일치, 중복 없음 |
| 다른 커넥터 11개 | 모두 `RUNNING` |

같은 날 실제 토픽을 연결했다. 커넥터 18개가 모두 `RUNNING`이고, 전용 Source와 공용 Source가 MariaDB binlog에 연결됐으며, 메시지가 있는 기존 Sink의 지연은 0이었다. 두 테이블이 비어 있어 옮길 행은 없었다.

실제 출고 작업이 Kafka를 거쳐 저장되는지는 출고 작업 스위치를 켠 뒤 확인한다. 이보다 큰 부하는 확인하지 않았다.
