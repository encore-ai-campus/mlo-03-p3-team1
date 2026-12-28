# MariaDB 상품 CDC → MongoDB

`192.168.0.131`의 Kafka Connect worker `127.0.0.1:8084`(`omni_mongodb_sink_connect` 서비스)가 MariaDB Source와 MongoDB Sink를 함께 실행합니다(2026-12-28 확인). 서버 안에서만 접속할 수 있고, 이 서비스를 재시작하면 Source와 Sink가 함께 멈춥니다. 처음에 Source를 실행하던 `:8083`은 더 이상 사용하지 않습니다.

이 디렉터리의 설치 스크립트는 MongoDB 플러그인 3.7.1.Final과 worker를 처음 설치할 때 사용했습니다.

## 운영 대상

| 항목 | 값 |
| --- | --- |
| Source | `product-connector`, MariaDB `umni.products` |
| Kafka 토픽 | `product_cdc` |
| Sink 이름 | `product_cdc_mongodb_sink` |
| MongoDB | `192.168.0.132:27017`, DB `umni`, 컬렉션 `product_cdc` |
| 기존 상품 이벤트 | `add_product` → 기존 Python 컨슈머 → `umni.umni` |

상품 상세 API는 `MONGO_DETAIL_COLLECTION`이 있으면 `umni.umni`의 상세 스냅샷을, 비어 있으면 `product_cdc`를 읽습니다. 자세한 내용은 [백엔드 README](../../backend/README.md#쇼핑몰-상품-상세-조회)를 참고합니다. 두 적재 경로는 서로 다른 컬렉션을 사용합니다.

## 설치와 등록

1. Kafka-01의 여유 디스크를 확인하고 `setup_mongodb_sink_worker.sh`를 root로 실행합니다. 스크립트는 Maven Central의 플러그인 압축 파일을 SHA-1 체크섬과 비교하고, 독립적인 Connect 내부 토픽과 systemd 서비스를 만듭니다.
2. `curl -s http://127.0.0.1:8084/connector-plugins`에서 3.7.1.Final의 실제 클래스 `io.debezium.connector.mongodb.MongoDbSinkConnector`가 표시되는지 확인합니다.
3. `mongodb_sink_connector.example.json`을 기준으로 연결 URI의 계정과 비밀번호를 **실행 시에만** 넣고 `PUT /connector-plugins/io.debezium.connector.mongodb.MongoDbSinkConnector/config/validate`로 검사합니다. 비밀값이 들어간 JSON 파일을 저장소에 추가하지 않습니다.
4. `POST http://127.0.0.1:8084/connectors`로 등록합니다. `GET /connectors/product_cdc_mongodb_sink/status`에서 커넥터와 태스크가 `RUNNING`인지 확인합니다.
5. MongoDB의 `umni.product_cdc`에 상품 ID별 문서가 적재되는지 확인합니다. 기존 `umni.umni`로 지정하지 않습니다. 3.7.1.Final은 CDC 메시지의 `product_id` 키를 MongoDB `_id.product_id`로 매핑하고 같은 ID를 갱신합니다. 이 버전은 `primary.key.mode` 설정을 사용하지 않으므로 예시에 넣지 않았습니다.

`product_cdc`는 Debezium의 schemaful JSON 메시지이므로 worker는 기존 Source와 동일한 `JsonConverter` 및 `schemas.enable=true`를 사용합니다. 이 설정은 `add_product` 토픽을 읽지 않습니다.

3.7.1.Final의 설정 검사 API에는 `delete.enabled`가 표시되지 않습니다. 예시 설정에는 이 값을 명시했지만 운영 상품 삭제 이벤트로 동작을 검증하지 않았으므로, 삭제 반영은 별도로 확인해야 합니다.

설치된 3.7.1.Final의 소스에서는 삭제 이벤트를 받으면 같은 `_id`의 문서를 지웁니다. 운영에서도 시험용 상품으로 확인합니다.

## 상품정보제공고시 추가

**아직 운영에 등록하지 않았습니다.** 등록 전에도 상품 상세 API는 고시를 MariaDB에서 읽습니다. 기존 `product-connector`를 바꾸지 않도록 Source와 Sink를 하나씩 더 등록합니다.

| 항목 | 값 |
| --- | --- |
| Source | `product_disclosure_source`, MariaDB `umni.product_disclosures` |
| Kafka 토픽 | `omni_disclosure.umni.product_disclosures` |
| Sink | `product_disclosure_mongodb_sink` |
| MongoDB | DB `umni`, 컬렉션 `product_disclosure_cdc` |

1. `curl -s http://127.0.0.1:8084/connector-plugins`에 `io.debezium.connector.mariadb.MariaDbConnector`가 있는지 확인합니다. 없으면 `product-connector`가 쓰는 클래스로 바꿉니다.
2. `disclosure_source_connector.example.json`의 계정과 `database.server.id`를 채웁니다. 번호는 MariaDB(`1`)와 `product-connector`가 쓰는 값과 달라야 합니다. 비밀값이 들어간 파일은 저장소에 추가하지 않습니다.
3. `POST http://127.0.0.1:8084/connectors`로 Source를 등록합니다. 처음에 기존 고시를 모두 읽어 토픽으로 보냅니다. **시작할 때 MariaDB 전체에 읽기 잠금을 잠깐 걸어 주문 같은 쓰기가 대기할 수 있으므로** 이용이 적은 시간에 승인을 받고 진행합니다.
4. Source가 `RUNNING`이고 토픽이 만들어지면 `disclosure_mongodb_sink_connector.example.json`으로 Sink를 등록합니다.
5. `product_disclosure_cdc`의 문서 수가 MariaDB `product_disclosures`의 행 수와 같은지, 고시 한 건을 바꿨을 때 반영되는지 확인합니다.

상품을 삭제하면 고시는 외래 키로 함께 지워지는데, 이 삭제는 MariaDB 변경 기록에 남지 않아 MongoDB에 문서가 남습니다. API는 MariaDB에 상품이 있을 때만 응답하므로 화면에는 나오지 않습니다.

문제가 있으면 `DELETE /connectors/product_disclosure_mongodb_sink`와 `DELETE /connectors/product_disclosure_source`로 두 커넥터를 제거합니다. API는 MariaDB의 고시를 사용합니다. 적재된 문서가 오래된 채로 남지 않도록 `product_disclosure_cdc` 컬렉션도 승인을 받아 비웁니다.

## 확인과 복구

```bash
curl -s "http://127.0.0.1:8084/connectors?expand=status"
systemctl status omni_mongodb_sink_connect.service
```

문제가 있으면 `PUT /connectors/product_cdc_mongodb_sink/pause`로 소비를 멈추고 원인을 확인합니다. 기존 `omni_mongo_consumer`는 별도 프로세스입니다.
