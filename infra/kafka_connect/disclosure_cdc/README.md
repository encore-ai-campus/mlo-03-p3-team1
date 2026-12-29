# 상품정보제공고시 CDC 등록 및 검증

**아직 운영에 등록하지 않았다.** 등록 전에는 상품 상세 API가 고시를 MariaDB에서 읽으므로 화면에 영향이 없다. 등록한 뒤에도 `origin`과 `updated_at`이 원본과 같은 문서만 쓴다. 구성과 절차는 운영 중인 [리뷰 CDC](../review_cdc/README.md)를 따른다.

| MariaDB 테이블 | 8083의 공유 Source | Kafka 토픽 | 고시 전용 Sink | MongoDB 컬렉션 |
| --- | --- | --- | --- | --- |
| `umni.product_disclosures` | `product-connector` | `product_disclosure_cdc` | `product_disclosure_cdc_mongodb_sink` | `umni.product_disclosure_cdc` |

상품당 문서 하나를 유지하고, 기본키 `product_id`가 `_id: {product_id}`가 된다. API는 이 `_id`로 조회하므로 추가 인덱스가 필요 없다.

## 설정 파일

- [Source 변경분](source_delta.example.json)은 기존 `product-connector` 설정에 병합할 속성이다. `PUT /connectors/product-connector/config`는 전체 설정을 교체하므로, 먼저 현재 설정을 조회·백업하고 고시 항목만 추가한 전체 설정을 보낸다. 상품·리뷰 라우팅, JSON 변환기, 스키마 이력 설정을 보존한다.
- [Sink 등록 예시](mongodb_disclosure_sink.example.json)는 리뷰와 같은 `RdbmsHandler`를 쓴다. Debezium MongoDB Sink 3.7.1.Final은 리뷰 시험에서 삭제가 반영되지 않아 쓰지 않는다. 접속값은 등록할 때만 넣고 저장소에 올리지 않는다.

## 등록 순서

승인을 받고 진행한다. Source 설정을 바꾸면 Source가 다시 시작되므로 **상품·리뷰 CDC도 잠시 멈춘다.**

1. 변경 전 상태를 기록한다.
   - Source 전체 설정과 처리 위치: `GET /connectors/product-connector/config`, `GET /connectors/product-connector/offsets`
   - 상품·리뷰 Sink의 상태와 파티션별 `CURRENT-OFFSET`, `LOG-END-OFFSET`, `LAG`. 모두 `RUNNING`이고 `LAG` 합계가 0일 때만 진행한다.
   - MariaDB와 MongoDB의 상품·리뷰 건수
2. 고시 토픽을 리뷰와 같이 파티션 3개, 복제 계수 1로 만들고 Sink를 등록한다. Connector와 Task 0가 `RUNNING`인지 확인한다.
3. 고시 쓰기(상품 등록 포함)를 중단하고 Source에 변경분을 적용한다. 아래 [복구 완료 조건](#복구-완료-조건)을 모두 만족하는지 확인한다.
4. 기존 고시는 자동으로 들어오지 않는다. MariaDB에서 읽어 `_id: {product_id}` 문서로 만들고, 이미 있는 문서를 덮어쓰지 않도록 `$setOnInsert`와 `upsert`로 적재한다.
5. 쓰기를 재개하기 전에 상품 번호, 13개 고시 항목, `origin`, `updated_at`을 전수 대조한다. `updated_at`은 `2026-12-28T07:48:55Z` 같은 UTC 문자열로 넣는다. 형식이 다르면 API가 그 문서를 쓰지 않는다.
6. 시험용 상품의 고시를 등록·수정·삭제해 문서가 1건으로 유지되고 삭제 후 0건이 되는지 확인한다. 상품 가격과 리뷰의 변경도 계속 반영되는지 확인한다.
7. 5~6번을 모두 통과한 뒤에 고시 쓰기를 재개한다.

```bash
curl -fsS 'http://192.168.0.131:8083/connectors?expand=status'
for sink in product_cdc reviews_cdc product_disclosure_cdc; do
  /etc/kafka/bin/kafka-consumer-groups.sh --bootstrap-server 192.168.0.131:9092 --describe --group "connect-${sink}_mongodb_sink"
done
```

## 복구 완료 조건

Source를 바꾸거나 되돌린 뒤 세 가지를 모두 확인해야 끝난 것으로 본다.

1. 상품·리뷰·고시의 Connector와 Task 0가 모두 `RUNNING`이고 Source의 처리 위치가 변경 전보다 뒤로 가지 않았다.
2. 각 Sink의 `LAG`가 줄어 0이 된다. Sink의 `LAG`는 토픽에 들어온 메시지만 세므로, Source가 멈춰 있어도 0일 수 있다. 그래서 3번을 함께 확인한다.
3. 상품과 리뷰를 하나씩 바꿨다가 되돌려 MongoDB에 반영되는지 확인하고, 멈춘 동안 바뀐 행을 포함해 건수와 값을 원본과 대조한다.

다음 중 하나라도 해당하면 [되돌리기](#되돌리기)를 한다.

- 상품이나 리뷰 Connector·Task가 `FAILED`이고 재시작해도 돌아오지 않는다.
- 상품이나 리뷰의 `LAG`가 5분 동안 줄지 않거나, 시험 변경이 5분 안에 반영되지 않는다.
- 상품이나 리뷰에 원본과 다른 값이나 누락이 있다.

고시만 다르면 Source는 두고 [고시만 다시 적재](#고시만-다시-적재)한다.

## 고시만 다시 적재

상품·리뷰 CDC는 정상이고 고시만 원본과 다를 때 승인을 받고 진행한다. 컬렉션이 비어 있는 동안 API는 MariaDB의 고시를 사용한다.

1. **고시 쓰기를 중단한다.** 상품 등록과 고시 적재 스크립트를 포함한다. MariaDB `product_disclosures`의 건수와 마지막 `updated_at`이 더 바뀌지 않는지 확인한다.
2. 고시 Sink를 `PUT /connectors/product_disclosure_cdc_mongodb_sink/pause`로 멈추고 `PAUSED`인지 확인한다. 그다음 `product_disclosure_cdc`를 비운다.
3. [등록 순서](#등록-순서) 4번과 같이 적재하고 5번의 전수 대조를 한다.
4. **Sink를 `PUT /connectors/product_disclosure_cdc_mongodb_sink/resume`으로 재개한다.** Connector와 Task 0가 `RUNNING`이고 `LAG`가 모두 0인지 확인한다.
5. 멈춘 동안 밀린 메시지가 반영됐으므로 원본과 **다시 전수 대조**한다.
6. 일반 쓰기는 계속 막은 채로 시험용 상품의 고시만 등록·수정·삭제해 MongoDB에 반영되는지 확인한다.
7. 4~6번을 모두 통과한 뒤에 고시 쓰기를 재개한다. 하나라도 실패하면 재개하지 않고 원인을 찾는다. 쓰기를 오래 막을 수 없으면 Sink를 멈추고 컬렉션을 비운 뒤 재개한다. 이때 API는 MariaDB의 고시를 사용한다.

## 알려진 한계

상품을 삭제하면 고시도 외래 키(`ON DELETE CASCADE`)로 함께 삭제된다. 이런 삭제는 MariaDB binlog에 남지 않아 MongoDB에 고시 문서가 남는다. API는 상품이 있는지를 MariaDB로 확인하므로 화면에는 나오지 않는다.

상품을 삭제한 작업 뒤에는 MongoDB 문서의 `_id.product_id` 중 MariaDB `product_disclosures`에 없는 번호를 찾아 목록과 건수를 확인하고, 승인을 받아 그 문서만 삭제한다. 등록 직후의 고시를 잘못 지우지 않도록 `LAG`가 0일 때 MongoDB를 먼저 읽고 MariaDB를 나중에 읽는다.

## 되돌리기

Source 설정을 1번에서 기록한 값으로 되돌리고 상품·리뷰가 [복구 완료 조건](#복구-완료-조건)을 만족하는지 확인한다. 그다음 고시 Sink를 삭제하고 `product_disclosure_cdc` 컬렉션을 비운다. Source의 처리 위치는 직접 바꾸지 않는다. 컬렉션이 비면 API는 MariaDB의 고시를 사용한다.
