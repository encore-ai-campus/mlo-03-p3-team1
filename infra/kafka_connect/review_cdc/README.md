# 리뷰 CDC 운영 및 검증

## 리뷰 변경이 전달되는 경로

| MariaDB 테이블 | 8083의 공유 Source | Kafka 토픽 | 리뷰 전용 Sink | MongoDB 컬렉션 |
| --- | --- | --- | --- | --- |
| `umni.reviews` | `product-connector` | `reviews_cdc` | `reviews_cdc_mongodb_sink` | `umni.reviews_cdc` |

[8083으로 통합한 Worker](../README.md)에서 상품과 리뷰가 같은 Source를 사용한다. Source의 `routeReview` 변환은 `shop.umni.reviews`를 `reviews_cdc`로 보낸다. 리뷰 Sink는 이 토픽을 구독해 MongoDB에 리뷰당 문서 하나를 유지한다.

## 설정 파일 사용

- [Source 변경분](source_delta.example.json)은 기존 Source 설정에 병합할 속성이다. Connect의 `PUT /connectors/product-connector/config`는 전체 설정을 교체한다. 적용할 때는 기존 설정을 먼저 조회·백업하고 전체 설정에 변경분을 병합한다. 기존 테이블이나 변환기가 예시보다 많으면 각 목록에 리뷰 항목만 추가한다. 상품 라우팅, JSON 변환기, 스키마 이력 설정을 보존한다.
- 리뷰 토픽의 운영 설정은 파티션 3개, 복제 계수 1이다. 토픽이 이미 있으면 구성을 조회한다.
- [Sink 등록 예시](mongodb_review_sink.example.json)는 신규 환경에서 사용하는 POST 본문이다. MongoDB 접속값은 적용 시 주입한다. 기존 환경에서는 등록된 설정을 조회해 비교한다. MongoDB Kafka Connector의 관계형 Debezium 처리기 `RdbmsHandler`로 등록·수정·삭제를 처리한다. 같은 서버의 Debezium MongoDB Sink 3.7.1.Final로 시험했을 때는 삭제된 리뷰가 남아 이 처리기를 선택했다.

## MariaDB 행과 MongoDB 문서 대응

| MariaDB | MongoDB | 의미 |
| --- | --- | --- |
| 복합 기본키 `(user_id, order_id, product_id)` | `_id: {user_id, order_id, product_id}` | 어느 회원이 어느 주문으로 구매한 어느 상품의 리뷰인지 식별한다. |
| 고유키 `review_id` | `review_id` 고유 인덱스 | 리뷰 한 건을 찾고 원본과 대조한다. |
| `stars`, `body`, `created_at` | 같은 이름의 필드 | 별점, 본문, 작성 시각을 보존한다. 작성 시각은 UTC 문자열로 대조한다. |

상품별 최신순 조회 인덱스는 `{"_id.product_id": 1, "created_at": -1, "review_id": -1}`이다. 작성 시각이 같으면 리뷰 번호 내림차순으로 순서를 정한다.

## 초기 적재

기존 Source의 캡처 목록에 테이블을 추가해도 이전 리뷰 전체가 자동 발행된다고 가정할 수 없다. 최초 구축 때는 아래 방식으로 기존 11,256건을 채우고 전수 대조했다.

1. Source와 리뷰 Sink의 Task가 모두 RUNNING인지 확인한다. 초기 적재를 재현할 때에는 리뷰 쓰기가 없는 시간대를 확보하고 실시간 Sink가 토픽 끝까지 처리했는지 먼저 확인한다. 적재 중 삭제된 행을 오래된 스냅샷이 되살릴 수 있기 때문이다.
2. MariaDB 세션을 UTC로 설정하고 `reviews`를 일관된 스냅샷으로 읽는다. 행마다 위 표의 필드로 문서를 만든다. `_id` 내부 필드는 실시간 Sink와 동일한 순서와 숫자 형식으로 구성한다. 시각 예시는 `2026-12-28T18:42:06Z`다.
3. 문서를 500건씩 묶어 같은 `_id`에 대해 `updateOne({_id: doc._id}, {$setOnInsert: doc}, {upsert: true})`를 적용한다. 이미 있는 문서의 최신 값을 보존하며 누락분만 삽입한다.
4. 건수와 함께 `review_id`별 복합키·본문·별점·작성 시각을 전수 비교한다. 양쪽에만 존재하는 ID와 필드 불일치를 각각 집계한다. 차이가 있으면 원본과 Sink 지연을 확인한 뒤 해당 리뷰를 다시 대조한다. 기존 문서를 일괄 삭제하거나 오프셋을 초기화하지 않는다.

## 등록·수정·삭제 검증

1. 테스트 주문 상세에서 리뷰가 없는 `(user_id, order_id, product_id)` 한 조합을 선택한다. 테스트 전 같은 키의 MongoDB 문서도 0건인지 확인한다.
2. 그 키와 고유한 테스트 본문 표식으로 MariaDB 리뷰 1건을 INSERT하고 커밋한다. 생성된 `review_id`를 기록한다. 아래 조회로 MongoDB에 동일 키·번호·별점·본문이 나타날 때까지 확인한다.
3. 기록한 리뷰 번호와 본문 표식으로 행을 제한해 별점을 두 차례 UPDATE한다. 매번 커밋 후 새 별점이 보이는지, 같은 복합키의 문서가 1건인지 확인한다.
4. 같은 번호와 표식으로 테스트 행만 DELETE하고 커밋한다. 해당 키의 문서가 0건이 되고 다른 리뷰 건수는 테스트 전과 같은지 확인한다. 응답이 늦으면 아래 상태와 소비 지연을 확인한다.

```javascript
// mongosh에서 userId, orderId, productId를 테스트 주문 상세의 숫자 값으로 지정
const reviews = db.getSiblingDB("umni").reviews_cdc
const key = {"_id.user_id": userId, "_id.order_id": orderId, "_id.product_id": productId}
reviews.findOne(key)
reviews.countDocuments(key)
```

```bash
curl -fsS 'http://192.168.0.131:8083/connectors?expand=status'
/etc/kafka/bin/kafka-consumer-groups.sh --bootstrap-server 192.168.0.131:9092 --describe --group connect-reviews_cdc_mongodb_sink
```

이전 운영 검증에서는 별점이 4 → 5 → 3으로 바뀌는 동안 문서 1건을 유지했고 삭제 후 0건을 확인했다. 상품 CDC도 상품 1번의 판매가를 26,400원 → 26,401원 → 26,400원으로 변경·복원해 동일 상품 문서의 갱신을 확인했다.
