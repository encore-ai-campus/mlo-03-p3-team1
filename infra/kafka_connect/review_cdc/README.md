# 리뷰 CDC 운영 및 검증

## 리뷰 변경이 전달되는 경로

| MariaDB 테이블 | 8083의 공유 Source | Kafka 토픽 | 리뷰 전용 Sink | MongoDB 컬렉션 |
| --- | --- | --- | --- | --- |
| `umni.reviews` | `product-connector` | `cdc_shop_review` (target) | `reviews_cdc_mongodb_sink` | `umni.reviews_cdc` |

[8083으로 통합한 Worker](../README.md)에서 상품과 리뷰가 같은 Source를 사용한다. Source의 `routeReview` 변환은 `shop.umni.reviews`를 `cdc_shop_review`로 보낸다. 리뷰 Sink는 이 토픽을 구독해 기존 MongoDB 컬렉션 `umni.reviews_cdc`에 리뷰당 문서 하나를 유지한다. 운영 전환이 끝날 때까지 Source와 Sink는 현재 토픽 `reviews_cdc`를 사용한다. Sink 이름·consumer group·MongoDB 컬렉션은 변경하지 않는다.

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

운영 컬렉션을 읽기 전용으로 조회한 표본 한 건에서 `_id`는 BSON 문서였고, 내부 필드는 순서대로 `user_id`, `order_id`, `product_id`였다. 이 표본에서 세 ID와 `review_id`·`stars`는 BSON int, `body`·`created_at`은 문자열이었다. 인덱스 목록에서 `review_id_1`의 `unique: true`와 위 정렬 인덱스의 필드 순서·방향을 확인했다.

## 초기 적재

### 당시 수행한 작업과 확인한 범위

리뷰 CDC가 실행 중인 상태에서 MariaDB 세션을 UTC로 설정하고 기존 리뷰를 SELECT했다. 같은 복합키의 문서를 500건씩 묶어 `updateOne({_id: doc._id}, {$setOnInsert: doc}, {upsert: true})`로 적재했다. 이 연산은 이미 있는 문서의 값을 덮어쓰지 않는다.

적재 후 MariaDB를 다시 조회해 MongoDB와 전수 대조했다. **당시 대조 시점**에 양쪽 모두 11,256건이었고, 리뷰 번호별 복합키·본문·별점·작성 시각의 불일치와 한쪽에만 있는 리뷰는 0건이었다.

초기 SELECT와 Debezium의 특정 binlog 위치를 연결한 검증 기록은 없다. 적재 중 리뷰 쓰기가 중단됐는지, 동시에 발생한 등록·수정·삭제가 모두 반영됐는지는 이 대조만으로 확인할 수 없다. 예를 들어 SELECT 이후 삭제 이벤트가 먼저 처리되면 초기 적재가 이전 행을 다시 삽입할 수 있다.

### 재현 시 조건

리뷰 쓰기를 잠시 중단하고 중단 전 변경분이 Source를 거쳐 리뷰 토픽에 발행되고 Sink까지 반영됐는지 확인한다. Sink 지연 0은 이미 발행된 레코드에 대한 지표다. 쓰기를 재개하기 전에 적재와 전수 대조를 끝낸다. 전체 건수뿐 아니라 한쪽에만 있는 리뷰 번호와 각 필드의 차이도 확인한다.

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
