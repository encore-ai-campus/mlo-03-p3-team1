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

## 쇼핑 기능 변경

- 기존 DB에는 backend/sql/modules/member_preferences.sql을 1회 적용합니다. 공유 umni는 이미 반영했습니다.
- 회원 API의 profile은 나이·성별·기본 매장, password는 비밀번호 변경과 전체 로그아웃, direct-checkout은 단일 상품 주문을 처리합니다.
- 주문일과 주문번호는 UTC 주문 시각을 한국 시간으로 변환해 표시합니다. 주문 기본키는 유지합니다.
- 관심 매장은 관리자 ST 코드를 사용합니다. IP 근사 위치는 사용자 동의 시 ipapi.co를 통해 조회합니다.
- 개발 API 포트는 frontend/.env.development.local의 OMNI_DEV_API_PORT로 변경할 수 있습니다. 기본값은 8000입니다.
