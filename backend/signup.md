# 고객 회원가입

POST /api/v1/user/auth/signup 은 인증 없이 이메일(email)과 비밀번호(password, 15~128자)를 JSON으로 받습니다.
이메일은 소문자로 정규화하고 비밀번호는 Argon2id 해시로 저장합니다.
성공 시 201, 길이 오류 400, 중복 409, 형식 오류 422를 반환합니다. 이메일 소유 확인은 별도입니다.

DB 담당자 검토 후 신규 테이블이 필요할 때만 sql/modules/users.sql을 적용합니다.
기존 회원 테이블이나 별도 설계가 있으면 먼저 매핑을 조정합니다. 자동 실행하지 않습니다.
검증은 SHOW CREATE TABLE users 및 SHOW INDEX FROM users 로 이메일 고유 제약을 확인합니다.
문제 발생 시 이전 애플리케이션으로 복귀하고 계정 데이터는 보존합니다.
운영 전 HTTPS, 가입 요청 빈도 제한, 개인정보 처리 안내 및 이메일 인증 정책을 확인합니다.
로컬 검증은 python -m pytest services/user/tests/test_auth.py 로 인메모리 DB에서 실행합니다.

## 회원 API

로그인과 세션은 /api/v1/user/auth 하위 경로를 사용합니다. login은 signup과 같은 JSON을 받습니다.
GET session은 로그인 정보와 회원 데이터를 반환합니다. 비회원이면 data가 null입니다.
signup 이외의 POST에는 X-Omni-Request 헤더에 1을 넣습니다. 쿠키는 HTTPS 전용이고 8시간 유효합니다.
logout은 현재 세션을 끝냅니다. withdraw는 현재 비밀번호를 확인하고 계정과 연결된 내역을 모두 삭제합니다.
결제 연동 전 주문 접수용입니다. 실거래 도입 전에 거래 기록 보존과 회원탈퇴 정책을 별도 검토합니다.

preferences, checkout, inquiry, claim, review는 세션 회원만 처리합니다. user_id와 revision은
다중 탭 충돌 검사용입니다. 충돌 시 session에서 다시 조회합니다. 주문 단계 0~3은 접수, 준비, 배송, 완료입니다.
배송 시스템 연동 전까지는 아래 주문 단계 진행 규칙을 사용합니다. 신규 DB에는 products 생성 후 sql/modules/users.sql을 한 번만 적용합니다.

## 개발 환경에서 공유 DB 연결

backend/.env에 DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD를 설정하고 FastAPI를 다시 시작합니다.
공유 DB 이름은 umni입니다. 연결 설정은 Git에 포함하지 않습니다. 공유 DB에 이미 적용된 users.sql은 다시 실행하지 않습니다.
backend에서 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000을 실행한 뒤 frontend에서 npm run dev를 실행합니다.
Chrome에서 localhost로 접속해 같은 출처의 /api/v1/user 요청을 사용합니다. 로그인 쿠키는 Secure 속성을 사용합니다.
상품 조회와 주문에 같은 SQLAlchemy 엔진을 사용합니다. 개발 화면에서 가입하거나 주문해도 공유 DB에 기록됩니다.

## 주문 단계 진행

자동 진행: 회원 요청과 관리자 주문 조회 때 접수 시각부터 ORDER_STAGE_INTERVAL_SECONDS(기본 1800초, 30분)마다 한 단계씩 반영합니다.
단계는 앞으로만 진행하며 취소·반품·교환 신청 주문은 멈춥니다. 0으로 설정하면 자동 진행을 끕니다. DB 구조 변경은 없습니다.
출고 작업(`shipments`)이 있는 주문은 시간이 지나도 진행하지 않고 피킹·출고·배송 완료 작업으로만 단계가 바뀝니다.
자동 진행은 접수 시각 기준이므로 관리자가 앞당긴 주문도 같은 시각 기준으로 다음 단계에 도달합니다.

수동 진행: GET /api/v1/admin/orders?stage=&limit=&offset= 로 주문을 조회하고,
POST /api/v1/admin/orders/{order_id}/stage 에 {"expected_stage": 현재 단계}를 보내 한 단계 올립니다.
현재 단계가 다르거나 클레임·완료 주문, 출고 작업이 있는 주문이면 409, 없는 주문은 404입니다. 관리자 화면 /admin/orders에서도 처리합니다.
관리자 로그인이 필요합니다. 화면을 로그인 방식으로 바꿀 때까지는 X-Admin-Token 헤더(ADMIN_API_TOKEN 값)도 허용합니다. 없거나 다르면 401입니다.
운영 서버의 관리자 사이트 Nginx는 /api/ 요청을 막고 있어, 배포 환경에서 화면을 쓰려면 프록시 설정 검토가 필요합니다.

## 재고 차감과 모의 결제

checkout과 direct-checkout은 주문 상품의 온라인 재고(product_stock.quantity)를 상품 ID 순서로 잠그고 확인합니다.
하나라도 모자라면 409와 함께 상품명·남은 수량을 알려 주고 아무것도 바꾸지 않습니다. 충분하면 주문 수량만큼 차감합니다.
재고 행이 없는 상품은 품절로 봅니다. 매장·거점 재고(warehouse_stock)는 모의 배분이라 주문에 따라 바꾸지 않습니다.

결제대행 연동 전까지 모의 결제를 씁니다. checkout 본문의 method(카드·계좌이체·간편결제, 생략 시 카드)를 받아
항상 승인하고 order_payments에 결제수단, 무작위 승인번호 12자리, 금액을 남깁니다. 카드번호 등은 받지도 저장하지도 않습니다.
출고 작업이 있는 주문은 피킹을 시작하기 전까지만 직접 취소할 수 있고, 이후에는 409(SHIPMENT_STARTED)와 1:1 문의 안내를 돌려줍니다. 출고 작업이 없는 주문은 상품 준비 단계까지 취소할 수 있습니다.
주문 취소(claim의 "주문 취소")는 주문 수량만큼 재고를 되돌리고 refunded_at에 환불 시각을 기록합니다.
반품·교환은 신청만으로는 재고와 결제를 바꾸지 않고, 아래 관리자 처리에서 반품 완료 시 반영합니다.
상품 목록·검색·상품 상세 집계(/products/{id}/stats)는 stock(온라인 재고)을 함께 보내고, 화면은 품절 상품의 구매를 막습니다.
GET /api/v1/user/products/stock?ids=1,2,3 은 상품 ID(최대 100개)별 최신 온라인 재고를 돌려줍니다.
화면은 장바구니·주문서에 들어갈 때마다(서로 오갈 때·주문 대상 상품이 바뀔 때 포함), 주문 직후(성공·실패 모두), 주문 취소 직후 해당 상품의 재고를 다시 받아 첫 화면 목록 값보다 우선해 표시합니다.
100개가 넘으면 100개씩 나눠 최대 3개 요청만 동시에 보내고, 실패한 묶음의 상품은 기존 표시를 유지합니다.
상세 조회와 일괄 조회는 상품별 요청 순번을 함께 써서, 늦게 도착한 이전 응답이 최신 재고를 덮어쓰지 않습니다.

적용 순서: 이 기능을 배포하기 전에 승인을 받아 공유 DB에 sql/modules/order_payments.sql을 한 번 적용합니다.
세션 조회도 order_payments를 읽으므로, 테이블 없이 배포하면 로그인 후 회원 API가 실패합니다.
검증은 SHOW CREATE TABLE order_payments 로 확인합니다. 되돌릴 때는 이전 애플리케이션으로 복귀하며, 테이블은 남겨도 됩니다.

## 취소·반품·교환 처리

order_claims.status는 신청·완료·거절이고 processed_at은 처리 시각입니다. 주문 취소는 신청 즉시 완료이며 재고 복원과 환불이 함께 일어납니다.
반품·교환은 신청 상태로 남고, 관리자가 POST /api/v1/admin/orders/{order_id}/claim 에 {"decision": "완료" 또는 "거절"}을 보내 처리합니다.
반품 완료는 회수 확인으로 보고 재고를 되돌리고 모의 결제를 환불합니다. 교환 완료는 회수한 상품을 다시 넣고 같은 상품을 보내므로 재고가 그대로입니다.
거절은 재고와 결제를 바꾸지 않습니다. 이미 처리된 신청은 409(CLAIM_ALREADY_RESOLVED), 취소 건은 409(CLAIM_NOT_RESOLVABLE), 신청이 없으면 404입니다.
GET /api/v1/admin/orders 는 claim_status(신청·완료·거절)로 거를 수 있고, 관리자 화면 /admin/orders에서도 처리합니다.
회원 화면은 "반품 신청·반품 완료·반품 거절"처럼 처리 상태를 표시하고, 주문 검색 status에도 같은 값을 씁니다.

적용 순서: 이 기능을 배포하기 전에 승인을 받아 공유 DB에 sql/modules/order_claim_status.sql을 한 번 적용합니다.
칼럼 추가와 함께 기존 취소 건을 완료로 바꿉니다. 회원 주문 조회가 status를 읽으므로 칼럼 없이 배포하면 로그인 후 회원 API가 실패합니다.
이전 애플리케이션은 새 칼럼을 쓰지 않으므로 칼럼을 먼저 추가해도 영향이 없습니다. 검증은 SHOW COLUMNS FROM order_claims 로 확인합니다.

## 문의 답변

회원의 1:1 문의와 상품 Q&A(inquiries)에 관리자가 답변합니다. 답변은 기존 answer 칼럼에 저장하며 DB 구조 변경은 없습니다.
GET /api/v1/admin/inquiries?answered=&limit=&before_id= 로 최신 문의부터 조회합니다. answered=false는 답변 대기, true는 답변 완료입니다.
다음 페이지는 마지막으로 받은 문의번호를 before_id로 보냅니다. 앞쪽 문의에 답변해 대기 목록에서 빠져도 다음 페이지가 누락되지 않습니다. offset도 계속 받습니다.
GET /api/v1/admin/inquiries/{inquiry_id} 는 문의 한 건의 최신 답변을 돌려줍니다. 저장 충돌 후 화면이 최신 답변을 다시 읽을 때 씁니다.
POST /api/v1/admin/inquiries/{inquiry_id}/answer 에 {"answer": 답변(1~2000자), "expected_answer": 화면에서 본 기존 답변(첫 답변이면 null)}을 보냅니다.
기존 답변은 대소문자·끝 공백까지 바이트 단위로 비교하며, 다르면 409(ANSWER_CHANGED), 없는 문의는 404입니다.
관리자 화면은 저장하지 않은 초안을 목록을 다시 받아도 유지하고, 충돌하면 최신 답변을 보여 준 뒤 다시 저장하게 합니다. 주문 관리와 같은 X-Admin-Token으로 보호하고 관리자 화면 /admin/inquiries에서도 처리합니다.
저장한 답변은 회원 마이페이지 1:1 문의내역·상품 Q&A 내역에 바로 표시됩니다.
등록·수정할 때마다 answered_at에 마지막 답변 시각을 기록하고 관리자 목록과 회원 화면에 표시합니다.
적용 순서: 배포 전에 승인을 받아 공유 DB에 sql/modules/inquiry_answered_at.sql을 한 번 적용합니다.
회원 정보 조회와 관리자 문의 조회가 answered_at을 읽으므로 칼럼 없이 배포하면 두 API가 실패합니다. 이전 애플리케이션은 이 칼럼을 쓰지 않습니다.

## 상품 상세 보강
상품 목록·검색·상세의 상품 정보에 rating(만족도 %, 정수)을 함께 보냅니다. 화면은 5점 만점 별점(만족도 ÷ 20)으로 표시하고 값이 없으면 숨깁니다.
혜택 배지는 flags 중 쿠폰·증정만 표시합니다. 세일은 할인율로 이미 보이고, 오늘드림은 이 쇼핑몰에 없는 배송 서비스라 표시하지 않습니다.
GET /api/v1/user/products/{id}/reviews?limit=&offset= 은 회원 리뷰를 최신순으로 돌려줍니다(total, average, items). 각 리뷰의 id는 공개용 리뷰 번호(reviews.review_id)라 회원 ID·주문번호를 드러내지 않습니다.
작성자는 이메일 아이디를 최대 두 글자까지 보여 줍니다. 1자 이하는 회원***, 2~3자는 첫 한 글자(a***), 4자 이상은 첫 두 글자(ab***)입니다.
상품의 리뷰 수에는 수집된 누적 리뷰 수가 포함되어 있어, 실제 작성된 회원 리뷰 수와 다를 수 있습니다. 화면은 그 차이를 안내합니다.
GET /api/v1/user/products/{id}/questions?limit=&offset= 은 작성자가 공개를 선택한 상품 Q&A만 돌려줍니다. 작성자는 같은 방식으로 가립니다.
상품 Q&A 작성 시 public(기본 false)으로 공개 여부를 고릅니다. 1:1 문의(상품 없음)는 항상 비공개로 저장하고, 화면은 등록에 성공하면 선택을 비공개로 되돌립니다.
관리자 문의 조회는 is_public을 함께 보내고, 관리자 화면은 공개 문의에 "답변이 상품 상세에 공개됩니다. 개인정보를 입력하지 마세요."를 표시합니다.
적용 순서: 배포 전에 승인을 받아 공유 DB에 sql/modules/inquiry_public.sql과 sql/modules/review_id.sql을 한 번씩 적용합니다. 기존 문의는 모두 비공개(0)가 되고, 기존 리뷰에는 번호가 자동으로 붙습니다.
회원 정보 조회·상품 Q&A·관리자 문의 조회는 is_public을, 상품 리뷰 조회는 review_id를 읽으므로 칼럼 없이 배포하면 해당 API가 실패합니다. 이전 애플리케이션은 두 칼럼을 쓰지 않습니다.
