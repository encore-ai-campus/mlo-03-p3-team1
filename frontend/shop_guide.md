# 엄니도영 고객 사이트

고객 앱은 frontend/src/stores에 있습니다. npm run dev는 /api/v1/user 요청을 로컬 FastAPI 8000번 포트로 보냅니다.
배포에는 infra/jenkins/frontend/Jenkinsfile과 npm run build:user를 사용합니다. API를 먼저 배포하고 HTTPS 동일 출처에서 확인합니다.

- GET /api/v1/user/products에서 products, product_categories, product_category_links를 읽습니다. 실패하면 재시도 화면을 표시합니다.
- 상품 기본키로 장바구니, 좋아요, 주문을 연결합니다. 검색은 내려받은 상품의 이름·브랜드·분류로 필터링합니다.
- 관리자 network.json에서 ST 코드와 좌표를 가져옵니다. 매장 재고는 상품·매장별로 계산한 0~30개 모의 수량입니다. 입고 감지와 외부 알림 전송은 연결 전입니다.
- 주소 검색은 카카오, 지도는 Google, 상품 이미지는 DB에 등록된 올리브영 이미지 주소를 사용합니다.
- 비회원 장바구니와 좋아요는 로그인 시 합칩니다. 로그인 후 회원 데이터는 [회원 API](../backend/signup.md)로 관리합니다.
- 주문은 접수까지만 처리합니다. PG, 배송사, 고객센터 답변 입력, 공식 증빙 발급 연동은 별도입니다. 거래명세서는 주문 내역으로 인쇄합니다.
- 회원탈퇴 시 주문 포함 회원 데이터가 삭제됩니다. 운영 전 보존 정책 검토가 필요합니다.
