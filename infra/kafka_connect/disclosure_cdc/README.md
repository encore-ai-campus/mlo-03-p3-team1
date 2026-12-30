# 상품정보제공고시 CDC

| MariaDB | 공유 Source (8083) | Kafka 토픽 | 전용 Sink (8083) | MongoDB |
|---|---|---|---|---|
| `umni.product_disclosures` | `product-connector` | `cdc_shop_product_disclosure` | `cdc_shop_product_disclosure_mongodb_sink` | `umni.cdc_shop_product_disclosure` |

상품번호를 `_id: {product_id}`로 사용한다. 상품 상세 API는 상품과 이미지 정보를 `cdc_shop_product`에서, 등록된 고시는 `cdc_shop_product_disclosure`에서 같은 상품번호로 조회한다. 고시가 없으면 `disclosure: null`을 반환한다. MongoDB를 설정하지 않은 환경은 MariaDB의 고시를 조회한다.

기존 상품 Sink의 `collection.name.format`은 `cdc_shop_product`로 고정되어 있다. 상품과 고시 이벤트는 같은 상품번호를 공유하므로 한 컬렉션으로 보내면 문서가 충돌할 수 있다. 고시에는 리뷰와 같은 MongoDB Kafka Sink의 Debezium `RdbmsHandler`를 사용한다. 별도 Worker나 포트는 필요 없다.

## 등록 순서

1. Source 설정과 오프셋, 상품·리뷰·Q&A Sink 상태 및 지연을 확인한다. 운영 설정에 접속 정보가 들어 있으므로 저장소에 올리거나 로그에 남기지 않는다.
2. `cdc_shop_product_disclosure` 토픽을 파티션 3개, `shop-signal` 토픽을 파티션 1개로 만들고 기존 클러스터의 복제 계수를 적용한다. [고시 Sink 예시](mongodb_disclosure_sink.example.json)를 8083 Worker에 등록한다.
3. Source의 기존 `table.include.list`에 `umni.product_disclosures`를, `transforms`에 `routeDisclosure`를 추가하고 [Source 변경분](source_delta.example.json)을 병합한다. Kafka Connect의 `PUT .../config`는 전체 설정을 교체하므로 기존 라우팅, 접속 설정, 오프셋, 스키마 이력 토픽을 보존한다. MariaDB의 GTID와 ROW binlog를 먼저 확인한다. Source 설정 교체 시 기존 CDC 스트리밍은 잠시 재시작된다.
4. 모든 Connector와 Task가 `RUNNING`이면 아래 신호를 한 번 보낸다. Debezium이 기존 고시를 묶음으로 읽어 같은 고시 토픽에 READ 이벤트를 발행한다. 설치 전에 생성한 고시까지 모두 적재하며, MongoDB에 별도로 직접 쓰지 않는다.

```sh
python infra/kafka_connect/disclosure_cdc/request_snapshot.py \
  --bootstrap-servers 192.168.0.131:9092
```

5. 고시 Sink의 지연이 0일 때 상품번호, 고시 13개 필드, `origin`, `updated_at`을 MariaDB와 MongoDB에서 대조한다. 상품·리뷰·Q&A Sink도 계속 정상인지 함께 확인한다. API 배포 후 실제 쇼핑몰에서 새로 적재한 상품의 상세 고시를 확인한다.

## 운영 및 복구

- 기존 상품·리뷰·Q&A Connector 상태를 유지하면서 증분 스냅샷을 실행한다. 소비자 지연 0만으로는 스냅샷 완료를 확인할 수 없으므로 전체 고시 행도 대조한다.
- 기존 상품·리뷰 스트리밍이 실패하면 적용 전 Source 설정을 복구한다. Source 오프셋과 이력 토픽, 기존 Sink를 초기화하지 않는다.
- 제품고시만 누락된 경우 활성화된 Source와 Sink 상태를 확인하고 증분 스냅샷을 다시 요청할 수 있다. 상품번호가 문서 키이므로 같은 상품이 중복 생성되지 않는다.
- 상품 삭제 시 외래 키에 의한 고시 연쇄 삭제는 MariaDB binlog에 별도 고시 삭제 이벤트로 남지 않을 수 있다. 상세 API는 먼저 `cdc_shop_product`의 상품 존재를 확인한다. 잔여 고시 문서는 Sink가 따라잡은 뒤 원본과 대조해 해당 번호만 정리한다.

증분 스냅샷과 Kafka 신호 형식은 [Debezium MariaDB 커넥터](https://debezium.io/documentation/reference/3.7/connectors/mariadb.html)와 [Debezium 신호 문서](https://debezium.io/documentation/reference/3.7/configuration/signalling.html)를 참고한다.
