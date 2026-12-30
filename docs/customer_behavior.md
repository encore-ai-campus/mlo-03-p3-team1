# Shop 고객 행동 수집

관련 이슈: [#223](https://github.com/encore-ai-campus/mlo-03-p3-team1/issues/223)

## 수집 위치와 이번 범위

기존 사용자 FastAPI(8002)의 `POST /api/v1/user/auth/behavior`로 모은다. 검색(8001)·상품(8003)·주문(8004)·재고(8005)의 업무 처리는 유지한다. 비회원 장바구니는 브라우저 저장이므로 각 API 호출만 감시해서는 전체 행동을 알 수 없다. 화면이 성공을 확인한 뒤 공통 수집 API로 보내는 방식을 사용한다. 새 FastAPI 앱·MariaDB 테이블·컬럼은 만들지 않는다. 통합 앱(8000)도 같은 user 라우터를 포함한다.

서버는 검증한 JSON을 `customer_behavior` 표식과 함께 stdout에 쓰고 기존 systemd journal이 받는다. 응답은 `202`, `stage: application_log`, `kafka_published: false`다. **Kafka broker ack·consumer 수신·MinIO/MongoDB 적재 완료를 뜻하지 않는다.** 로그는 임시 검증 수단이며 내구성 있는 분석 저장소나 정확히 한 번 처리 보장이 아니다.

## 실제 행동과 배너

| event_type | 발생 기준 | 행동별 필드 |
|---|---|---|
| `BANNER_CLICKED` | 홈 기획전의 '지금 보러가기' 클릭 | `banner_id`, `banner_name` |
| `CATEGORY_VIEWED` | 유효한 카테고리 목록 표시 | `category_id`, `result_count` |
| `SEARCH_PERFORMED` | 유효한 검색 응답을 현재 화면에 적용 | `search_request_id`, `query_length`, `result_count`, `page`, `search_action`, 선택적 `category_id` |
| `PRODUCT_VIEWED` | 현재 상품의 상세 응답을 받은 뒤 화면 표시, 숨겨진 탭 제외 | `product_id` |
| `CART_ITEM_ADDED` | 회원은 preferences 저장 성공, 비회원은 localStorage 쓰기 성공 | `product_id`, 추가 `quantity`, `cart_scope` |
| `ORDER_COMPLETED` | 주문 성공 응답의 새 주문 1건과 상품·수량이 일치 | `order_id`, `items` |

공통 필드는 `schema_version`, `event_id`, `event_time`(UTC), `anonymous_id`, `session_id`, `entry_source`, `data_source`다. 배너 유입에는 `banner_id`, `banner_name`을 추가한다. 자유 입력 검색어 대신 길이·결과 수·분류만 받는다. 이메일·이름·주소·연락처·회원 ID·쿠키·원문 URL·임의 LOT 필드는 받지 않는다. 익명 ID는 localStorage, 세션 ID는 sessionStorage의 임의 UUID이며 실명 식별자가 아니다.

이벤트는 클라이언트가 보고한 행동이다. 공개 API의 주문 번호·수량은 구매·매출·출고의 신뢰 원본이 아니며 실제 orders/order_items/재고 이력으로 대조한다. 창 종료·네트워크 오류·브라우저 저장 차단 등으로 누락될 수 있다.

`entry_source`는 `banner/search/category/home/product_detail/cart/direct`를 구분한다. 수분·립 등 기존 배너와 추가 기획전 모두 같은 필드를 사용한다. **테마 탐색 진입점은 홈 기획전 배너로 한정한다. 별도 테마 메뉴나 버튼은 만들지 않는다.**

배너 목록은 `frontend/shop/src/services/banner_catalog.js`에 있고 서버의 ID/이름 검증 목록과 일치해야 한다. 상품명·카테고리의 주제별 규칙으로 기존 실제 상품을 고르고 재고 0 상품을 제외한다. 폭염 배너는 선케어·쿨링/수딩·데오드란트/피지 관리 상품을 섞는다. 목록 진입 후 최신 온라인 재고도 갱신한다. 'SNS 뷰티'는 편집 주제이며 실제 바이럴 순위라고 주장하지 않는다. 상품 등록·가격·재고·LOT·주문 로직은 바꾸지 않는다.

배너 유입 문맥은 탭 안에서 최대 30분 유지해 이후 상품·장바구니·주문에 붙인다. 새 배너는 이전 배너를 대체하고 일반 검색·카테고리·홈·브랜드 탐색은 배너 문맥을 해제한다. URL 배너 ID는 등록된 값만 허용한다. 실제 배너 이름은 `banner_name` 필드의 값이며 별도 DB 컬럼명이 아니다.

## 명절·폭염·바이럴 시나리오와 LOT

지역은 `region_id`(기존 물류 권역 1~6), `region_source`, `region_is_generated`로 출처를 함께 기록한다. 확인 전 기본 지역·첫 매장·IP 추천은 지역 미확인(`region_id=null`, `region_source=unknown`)이다. 직접 확인한 매장은 `confirmed_store`, 주문에 사용한 배송지 우편번호의 권역은 `delivery_address`다. 관심 매장 권역을 현재 위치로 취급하지 않는다. 임의 생성 지역은 `region_source=generated`와 `region_is_generated=true`가 필수이며 simulation 데이터에서만 허용한다.

메인 `StorePrompt`는 관심 매장을 직접 선택·확인하도록 한다. 회원은 기존 profile API로 저장하며 비회원은 브라우저에 저장한다. 회원정보의 IP 자동 추천은 실제 위치 확정이 아님을 표시한다. 매장 찾기의 현재 위치 버튼은 브라우저 Geolocation이며 권한 거부·기기 위치 미수신·시간 초과를 나눠 안내한다. 좌표는 이벤트에 보내지 않는다.

주문서는 `GET /api/v1/user/auth/delivery-addresses`로 본인 주문 20건에서 고유 배송지 최대 3개를 읽는다. 최근 주소와 저장된 주소를 '사용하기'로 선택하며 '다음에도 사용하기'와 '배송지에 추가'는 기존 preferences API를 사용한다. 배송지 추가에 실패하면 체크한 저장을 완료하기 전 주문하지 않고, 중복 결제 제출도 막는다. 주소·수령인·우편번호 원문은 행동 이벤트에 넣지 않는다. 실제 주문은 입력한 배송지 우편번호로 출고 권역을 정한다.

배너 이름은 실제 배너를 식별하며 폭염이라는 사건 자체를 증명하지 않는다. 분석할 때 별도로 확정한 사건의 시작·종료 시각(필요하면 권역)과 `event_time`을 연결한다. 배너를 거치지 않은 검색·카테고리 페르소나도 같은 기간 분석에 포함한다. 이벤트에 고정 `scenario_id` 컬럼이나 실제 날씨 자동 판정을 추가하지 않는다. 사건 기간·지역 확정과 분석은 후속 작업이다.

상품 행동은 `product_id` 기준이다. 구매가 발생하면 `order_id`·상품으로 기존 `stock_movements`를 찾고 `movement_id` → `stock_lot_movements` → `inventory_lots`로 실제 출고 LOT을 연결한다. LOT 생성·초기 배분과 업무 코드의 실시간 동기화 완료는 별개다. 이력이 없으면 LOT 연결 대기이며 임의 배정·과거 출고 소급 추정은 하지 않는다. `date_status=GENERATED`는 실제 증빙 유통기한이 아니다. 물류 이동은 완규님의 `transfer_id` 작업과 실제 이력으로 후속 연결한다.

## 전송·검증·배포

브라우저는 최대 100건 메모리 큐를 사용하고 한 번에 20건까지 보낸다. 서버 오류·응답 유실은 같은 event_id로 최대 2회 재시도하며 검증 오류는 반복하지 않는다. 서버는 같은 요청 안의 중복 ID를 1건으로 기록하지만 여러 요청·서버 간 중복 제거는 하지 않는다. 후속 consumer는 event_id 기준으로 처리한다. 전송 실패는 기존 쇼핑 기능의 성공 결과를 실패로 바꾸지 않는다.

`data_source=simulation`인 시험 이벤트는 `simulation_run_id`가 필수다. 실제 shop과 집계 시 분리한다. 로그 확인 예:

```sh
journalctl -u omni_user --since '10 minutes ago' -o cat | grep '"kind":"customer_behavior"'
```

배포 PR에는 Frontend·Shop·User·Backend·Blue·Green 라벨을 지정한다. user 두 서버가 동일 버전이며 OpenAPI에 collector가 있을 때만 HAProxy에 정확한 `/api/v1/user/auth/behavior` 경로를 추가한다. 기존 전환 락·설정 백업·문법 검사·reload 실패 복구 절차를 사용한다. 기존 회원·상품·검색·주문·재고 경로는 유지한다.

다음 작업은 팀과 고객 행동 토픽명·key·그룹·보관 규칙을 확정한 뒤 Kafka producer와 확인용 consumer를 연결하는 것이다. 이 문서만으로 운영 토픽을 생성하지 않는다.
