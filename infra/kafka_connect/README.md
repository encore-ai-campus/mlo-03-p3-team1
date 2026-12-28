# MariaDB 상품 CDC → MongoDB

`192.168.0.131`의 기존 Kafka Connect `:8083`은 MariaDB Source를 실행합니다. 이 디렉터리의 설치 스크립트는 같은 서버에 MongoDB 플러그인 3.7.1.Final과 별도 Sink worker `127.0.0.1:8084`를 설치합니다. Source 프로세스를 재시작하지 않습니다.

## 운영 대상

| 항목 | 값 |
| --- | --- |
| Source | `product-connector`, MariaDB `umni.products` |
| Kafka 토픽 | `product_cdc` |
| Sink 이름 | `product_cdc_mongodb_sink` |
| MongoDB | `192.168.0.132:27017`, DB `umni`, 컬렉션 `product_cdc` |
| 기존 상품 이벤트 | `add_product` → 기존 Python 컨슈머 → `umni.umni` |

기존 상품 API는 `umni.umni`의 `add_product` 이벤트와 상세 스냅샷을 읽습니다. CDC Sink의 문서 구조가 다르므로 이 설정만으로 API 조회 대상이 전환되지 않습니다. 두 적재 경로는 서로 다른 컬렉션을 사용합니다.

## 설치와 등록

1. Kafka-01의 여유 디스크를 확인하고 `setup_mongodb_sink_worker.sh`를 root로 실행합니다. 스크립트는 Maven Central의 플러그인 압축 파일을 SHA-1 체크섬과 비교하고, 독립적인 Connect 내부 토픽과 systemd 서비스를 만듭니다.
2. `curl -s http://127.0.0.1:8084/connector-plugins`에서 3.7.1.Final의 실제 클래스 `io.debezium.connector.mongodb.MongoDbSinkConnector`가 표시되는지 확인합니다.
3. `mongodb_sink_connector.example.json`을 기준으로 연결 URI의 계정과 비밀번호를 **실행 시에만** 넣고 `PUT /connector-plugins/io.debezium.connector.mongodb.MongoDbSinkConnector/config/validate`로 검사합니다. 비밀값이 들어간 JSON 파일을 저장소에 추가하지 않습니다.
4. `POST http://127.0.0.1:8084/connectors`로 등록합니다. `GET /connectors/product_cdc_mongodb_sink/status`에서 커넥터와 태스크가 `RUNNING`인지 확인합니다.
5. MongoDB의 `umni.product_cdc`에 상품 ID별 문서가 적재되는지 확인합니다. 기존 `umni.umni`로 지정하지 않습니다. 3.7.1.Final은 CDC 메시지의 `product_id` 키를 MongoDB `_id.product_id`로 매핑하고 같은 ID를 갱신합니다. 이 버전은 `primary.key.mode` 설정을 사용하지 않으므로 예시에 넣지 않았습니다.

`product_cdc`는 Debezium의 schemaful JSON 메시지이므로 worker는 기존 Source와 동일한 `JsonConverter` 및 `schemas.enable=true`를 사용합니다. 이 설정은 `add_product` 토픽을 읽지 않습니다.

3.7.1.Final의 설정 검사 API에는 `delete.enabled`가 표시되지 않습니다. 예시 설정에는 이 값을 명시했지만 운영 상품 삭제 이벤트로 동작을 검증하지 않았으므로, 삭제 반영은 별도로 확인해야 합니다.

## 확인과 복구

```bash
curl -s http://127.0.0.1:8084/connectors/product_cdc_mongodb_sink/status
systemctl status omni_mongodb_sink_connect.service
```

문제가 있으면 `POST /connectors/product_cdc_mongodb_sink/pause`로 소비를 멈추고 원인을 확인합니다. Source worker `:8083`과 기존 `omni_mongo_consumer`는 별도 프로세스입니다.
