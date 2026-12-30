# 상품 Q&A CDC

MariaDB `umni.product_questions` → Debezium `product-connector` → Kafka `cdc_shop_product_question` → MongoDB Kafka Sink의 Debezium `RdbmsHandler` → MongoDB `umni.cdc_shop_product_question`

- 상품 상세의 공개 Q&A API는 MongoDB 설정이 있는 환경에서 이 컬렉션의 공개 문의와 상품별 예시를 조회한다. 회원 문의를 먼저 보여 주고 작성자는 마스킹하며, 예시에는 음수 ID를 부여한다.
- 신규 공개 상품 문의와 답변 변경은 MariaDB 트리거가 같은 트랜잭션에서 복제용 테이블에 반영한다. 공개 해제와 삭제는 복제 행을 지운다. 복제본에는 회원 ID나 이메일을 저장하지 않는다. 이관 이전 공개 문의는 이 컬렉션에 적재된 경우에 조회할 수 있다.

## 적용 순서

1. 적용 대상에서 `SELECT COUNT(*) FROM umni.products`가 11,332인지 확인하고 예시를 생성할 상품 ID 목록을 보관한다. 변경 중 상품 목록과 문의 쓰기를 고정한다. 행 기반 binlog와 Debezium 계정의 테이블 접근 권한을 확인한다.
2. `inquiry_public.sql`, `inquiry_answered_at.sql`, `member_preferences.sql`의 대상 열이 있는지 확인하고 [테이블과 트리거](../../../backend/sql/modules/product_questions.sql)를 적용한다. 신규 애플리케이션은 이 단계 이후 배포한다.
3. 기존 토픽이 없으면 Kafka에서 아래 명령으로 생성한다. 복제 계수 등 나머지 설정은 브로커 기본값을 사용한다. 기존 토픽은 파티션 수를 먼저 확인한다.

   ```bash
   kafka-topics.sh --bootstrap-server "$KAFKA_BOOTSTRAP_SERVERS" \
     --create --topic cdc_shop_product_question --partitions 3
   ```

4. `product-connector` 전체 설정을 안전한 위치에 백업한다. [Source 변경분](source_delta.example.json)의 테이블과 변환기를 기존 목록에 추가하고 나머지 기존 설정을 유지한다. 예시는 토픽 접두사 `shop` 기준이다. 스키마 이력이 초기 캡처 테이블로 한정된 환경에서는 사용 중인 Debezium 버전의 스키마 이력 절차를 적용한 뒤 변경한다.
5. [Sink 설정](mongodb_sink.example.json)에 실행 환경의 MongoDB URI를 주입해 등록한다. Source와 Sink의 커넥터와 태스크 상태가 모두 `RUNNING`인지 확인한다. 예시의 `keyFlagToBoolean` 변환은 빼지 않는다. 이유는 [키 타입](#키-타입)을 참고한다.
6. [예시 데이터 SQL](../../../backend/sql/modules/seed_product_questions.sql)을 한 번 실행해 상품별 첫 예시를 삽입한다. 저장소 루트에서 `python backend/scripts/expand_product_questions.py --apply`를 실행하면 첫 예시가 있는 동일 상품 11,332개에 상품별 총 30~40건을 채운다. 상품 ID로 목표 수량을 정하며, 같은 상품 목록에서 재시도하면 기본키로 중복을 방지한다. 이후 상품 등록 시 예시는 자동 생성되지 않는다.

## 키 타입

MongoDB 문서의 `_id.is_example`은 불리언이고 상품 상세 API도 `[false, true]`로만 조회한다. 반면 스냅샷은 `tinyint(1)` 칼럼을 숫자(`int8`)로 보낸다. MongoDB는 `1`과 `true`를 다른 키로 보므로, 변환 없이 적재하면 같은 Q&A가 숫자 키로 한 번 더 저장되고 API에는 나오지 않는다. 그래서 Sink에서 `Cast$Key`로 키를 불리언으로 바꾼다.

실행 중이던 Sink에 이 변환을 추가할 때는 일시 중지했다가 재개하지 말고, 토픽에 새 메시지가 들어오기 전에 설정을 적용한다. 2026-12-30에 중지한 Sink의 설정을 바꾸고 재개했을 때 첫 500건이 변환 없이 저장됐다. 적용 후 아래 결과가 0인지 확인한다.

```javascript
db.getSiblingDB("umni").cdc_shop_product_question.countDocuments({"_id.is_example": {$type: "int"}})
```

## 검증과 복구

- MariaDB에서 예시 상품 수가 11,332개이고 상품별 건수가 30~40건인지 확인한다. MongoDB에서 `db.getSiblingDB("umni").cdc_shop_product_question.countDocuments({"_id.is_example": true})`를 확인하고 상품별 건수와 상품 ID 목록을 대조한다.
- 공개 상품 문의 등록과 답변 변경이 동일 MongoDB 키 `{is_example, question_id}`에 반영되는지 확인한다. 비공개 문의와 1:1 문의는 이벤트가 없어야 한다. 공개 해제 및 삭제 후에는 복제 문서가 사라져야 한다. 상품 상세에서 최초 페이지와 더 보기, 예시 표시를 확인한 후 쓰기를 재개한다.
- 예시만 되돌릴 경우 CDC를 유지한 채 `DELETE FROM umni.product_questions WHERE is_example=1`을 실행하고 MongoDB에서 예시가 제거됐는지 확인한다. 전체 변경을 되돌리려면 애플리케이션을 먼저 복원하고, 문의 쓰기를 중단한 상태에서 Sink 중지 및 Source 설정 복원 후 이 모듈의 트리거와 테이블을 제거한다.
