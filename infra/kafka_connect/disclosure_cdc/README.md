# 상품정보제공고시 CDC 등록 및 검증

**아직 운영에 등록하지 않았다.** 등록 전에는 상품 상세 API가 고시를 MariaDB에서 읽으므로 화면에 영향이 없다. 구성과 절차는 운영 중인 [리뷰 CDC](../review_cdc/README.md)를 따른다.

| MariaDB 테이블 | 8083의 공유 Source | Kafka 토픽 | 고시 전용 Sink | MongoDB 컬렉션 |
| --- | --- | --- | --- | --- |
| `umni.product_disclosures` | `product-connector` | `product_disclosure_cdc` | `product_disclosure_cdc_mongodb_sink` | `umni.product_disclosure_cdc` |

상품당 문서 하나를 유지하고, 기본키 `product_id`가 `_id: {product_id}`가 된다. API는 이 `_id`로 조회하므로 추가 인덱스가 필요 없다.

## 설정 파일

- [Source 변경분](source_delta.example.json)은 기존 `product-connector` 설정에 병합할 속성이다. `PUT /connectors/product-connector/config`는 전체 설정을 교체하므로, 먼저 현재 설정을 조회·백업하고 고시 항목만 추가한 전체 설정을 보낸다. 상품·리뷰 라우팅, JSON 변환기, 스키마 이력 설정을 보존한다.
- [Sink 등록 예시](mongodb_disclosure_sink.example.json)는 리뷰와 같은 `RdbmsHandler`를 쓴다. Debezium MongoDB Sink 3.7.1.Final은 리뷰 시험에서 삭제가 반영되지 않아 쓰지 않는다. 접속값은 등록할 때만 넣고 저장소에 올리지 않는다.

## 등록 순서

승인을 받고 진행한다. Source 설정을 바꾸면 Source가 다시 시작되므로 **상품·리뷰 CDC도 잠시 멈춘다.**

1. 고시 토픽을 리뷰와 같이 파티션 3개, 복제 계수 1로 만든다.
2. Sink를 등록하고 Connector와 Task 0가 `RUNNING`인지 확인한다.
3. 고시 쓰기(상품 등록 포함)를 중단하고 Source에 변경분을 적용한다. 상품·리뷰 Connector도 모두 `RUNNING`인지 확인한다.
4. 기존 고시는 자동으로 들어오지 않는다. MariaDB에서 읽어 `_id: {product_id}` 문서로 만들고, 이미 있는 문서를 덮어쓰지 않도록 `$setOnInsert`와 `upsert`로 적재한다.
5. 쓰기를 재개하기 전에 상품 번호, 13개 고시 항목, `origin`을 전수 대조한다.
6. 시험용 상품의 고시를 등록·수정·삭제해 문서가 1건으로 유지되고 삭제 후 0건이 되는지 확인한다. 상품 가격과 리뷰의 변경도 계속 반영되는지 확인한다.

```bash
curl -fsS 'http://192.168.0.131:8083/connectors?expand=status'
/etc/kafka/bin/kafka-consumer-groups.sh --bootstrap-server 192.168.0.131:9092 --describe --group connect-product_disclosure_cdc_mongodb_sink
```

## 알려진 한계

상품을 삭제하면 고시도 외래 키(`ON DELETE CASCADE`)로 함께 삭제된다. 이런 삭제는 MariaDB binlog에 남지 않아 MongoDB에 고시 문서가 남는다. API는 상품이 있는지를 MariaDB로 확인하므로 화면에는 나오지 않는다.

## 되돌리기

고시 Sink를 삭제하고 Source 설정을 백업한 값으로 되돌린 뒤, 오래된 값이 조회되지 않도록 `product_disclosure_cdc` 컬렉션을 비운다. 컬렉션이 비면 API는 MariaDB의 고시를 사용한다.
