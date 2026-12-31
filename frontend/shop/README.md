# 엄니도영 고객 쇼핑몰

Vue 3 독립 애플리케이션입니다. 설치·실행·테스트·빌드는 이 디렉터리에서 수행합니다.

## 실행

Node.js 24를 사용합니다.

```sh
cd frontend/shop
npm ci
npm run dev
```

개발 주소는 `http://localhost:5173/`입니다. `/api/v1/` 요청은 로컬 FastAPI 8000 포트로 전달됩니다. `.env.development.local`의 `OMNI_DEV_API_PORT`로 대상 포트를 지정할 수 있습니다. 브라우저에 노출할 인증정보를 환경변수에 넣지 않습니다.

```sh
npm test
npm run build
npm run preview
```

빌드 산출물은 `dist/`입니다. 다른 앱의 소스·node_modules·빌드 결과를 요구하지 않습니다. `package-lock.json`을 함께 커밋하고 재현 가능한 설치에는 `npm ci`를 사용합니다.

## 배포

`main`에 머지할 때 운영에 배포하려면 PR에 `🖥️ Frontend`, `🛍️ Shop`과 색상 라벨(`🔵 Blue`, `🟢 Green`)을 함께 붙입니다. 색상 라벨이 없으면 Jenkins가 쇼핑몰 배포를 건너뜁니다. 자세한 조건은 [Jenkins 배포 문서](../../infra/jenkins/frontend/README.md)를 참고합니다.

화면·API 기준 명세는 [루트 README](../../README.md#2-6-화면-명세)에서 관리합니다. 호출 계약을 바꾸면 같은 PR에서 함께 수정합니다.

SPA 경로는 Nginx에서 `try_files $uri $uri/ /index.html`로 처리하고 `/api/`는 기존 API 라우팅을 사용합니다. 브라우저에 포함되는 상대 API 경로와 세션 계약은 바꾸지 않습니다.

## 구조와 경로

| 경로 | 내용 |
| --- | --- |
| `src/main.js`, `src/App.vue` | 고객 앱 진입점 |
| `src/router/index.js` | 고객 라우터, `/` 및 쿼리 기반 화면 |
| `src/views/` | 상품·회원·마이페이지·주문 화면 |
| `src/components/` | 상품·주소·카테고리·리뷰 UI |
| `src/services/` | 상품·회원·검색·매장 API 및 상태 |
| `src/styles/`, `src/assets/` | 고객 스타일·글꼴·파비콘 |
| `public/shop/`, `public/images/` | URL을 유지하는 정적 이미지 |
| `tests/` | 고객 기능·홈 렌더링·빌드 응답 검증 |

상품 상세 `/?page=상품 상세&id=...`, 마이페이지 `/?page=마이페이지`, 리뷰 `/?page=리뷰` 등 기존 URL을 유지합니다. 관리자 라우터·지도·Three.js를 포함하지 않습니다. 탭 제목은 엄니도영을 유지합니다.

## 상품·매장 데이터

고객용 매장 기준 자료는 기존 ST 코드와 좌표를 유지한 스냅샷입니다. 관리자 그래프 파일을 런타임 import하지 않습니다. 실제 매장 재고 조회는 기존 DB API를 사용하며, 관심 매장 기준 자료와 재고 API는 구분합니다. 기준 자료를 갱신할 때 기존 회원의 매장 ID가 바뀌지 않도록 검증합니다.

- GET /api/v1/user/products에서 products, product_categories, product_category_links를 읽습니다. 실패하면 재시도 화면을 표시합니다.
- 상품 기본키로 장바구니, 좋아요, 주문을 연결합니다. 판매 페이지의 메인 검색은 `GET /api/v1/user/search/storefront/products`로 조회합니다. 매장 재고 찾기와 상품 Q&A의 상품 검색은 `GET /api/v1/user/search/products`를 사용합니다.
- 메인 검색창에 두 글자 이상 입력하면 같은 판매 검색 API를 250ms 지연 호출해 상품명을 최대 5개 제안합니다. 제안 선택 시 상품명으로 검색하며, 제안 조회 실패 시에도 직접 검색할 수 있습니다.
- 매장 재고 찾기는 MariaDB `warehouse`의 오프라인 매장 ID·이름·주소·좌표와 `warehouse_stock`의 상품별 수량을 사용합니다. 조회가 성공한 경우에만 재고 행이 없거나 수량이 0인 조합을 품절로 표시합니다.
- 매장 재고 찾기에서 서울·인천·경기·강원·충청·전라·경상·제주 중 하나를 선택하면 해당 지역의 매장만 표시합니다. 경기는 시를 선택해 더 좁힐 수 있고, 매장 이름과 ST 코드는 선택한 범위에서 검색합니다.
- 상품별 재고는 선택한 매장의 상품 목록과 수량을 표시합니다. 매장별 재고에서는 선택한 상품의 매장별 수량을 보고, 매장 코드순 또는 재고 많은 순으로 정렬할 수 있습니다.
- 매장 지도는 관리자 매장 주소와 좌표를 OpenStreetMap 타일의 단일 지도에 표시합니다. 사용자가 현재 위치를 허용하면 `내 위치` 라벨 핀과 매장 핀을 같이 표시합니다. 위치 재확인 후 내 위치 핀으로 이동하며, 지도 안에서 휠로 확대·축소할 수 있습니다. 핀을 누르면 이름·주소 팝업을 엽니다. 상단 매장 메뉴의 위치 찾기는 지도까지 스크롤합니다. 가까운 매장 최대 세 곳을 직선거리순으로 보여주며 각 매장에서 지도 위치 확인 또는 관심 매장 등록을 할 수 있습니다. 현재 GPS 좌표는 BigDataCloud 역지오코딩에만 전달되며, 위치 버튼을 누른 경우에만 사용합니다.
- 주소 검색은 카카오, 지도 타일은 OpenStreetMap, 상품 이미지는 DB `products.image_url`을 사용합니다. 쇼핑몰 서버의 `https://www.omni.o-r.kr/product-images/`와 원본 자료의 이미지 서버 주소만 표시하고, 다른 주소는 빈 이미지로 둡니다. 상품 상세 이미지는 `GET /api/v1/user/products/{pid}/stats`가 반환하는 `detail_image_urls`를 표시합니다.
- 비회원 장바구니와 좋아요는 로그인 시 합칩니다. 로그인 후 회원 데이터는 [회원 API](../../backend/signup.md)로 관리합니다.
- 주문 단계 조회, 취소·반품·교환 신청, 모의 결제 기록을 지원합니다. 실제 PG와 배송사 연동은 하지 않습니다. 관리자 답변은 문의 화면에서 확인합니다.
- 회원탈퇴 시 주문 포함 회원 데이터가 삭제됩니다. 운영 전 보존 정책 검토가 필요합니다.

## 회원·주문 기능

- 기존 DB에는 backend/sql/modules/member_preferences.sql을 1회 적용합니다. 공유 umni는 이미 반영했습니다.
- 회원 API의 profile은 나이·성별·기본 매장, password는 비밀번호 변경과 전체 로그아웃, direct-checkout은 단일 상품 주문을 처리합니다.
- 주문일과 주문번호는 UTC 주문 시각을 한국 시간으로 변환해 표시합니다. 주문 기본키는 유지합니다.
- 관심 매장은 관리자 ST 코드를 사용합니다. IP 근사 위치는 사용자 동의 시 ipapi.co를 통해 조회합니다.
- 개발 API 포트는 frontend/shop/.env.development.local의 OMNI_DEV_API_PORT로 변경할 수 있습니다. 기본값은 8000입니다.

## 리뷰·메뉴

상품 상세는 리뷰 API를 10건씩 호출합니다. 리뷰 영역의 총건수와 평균 별점은 열람 가능한 리뷰 기준이고, 상품 상단에는 수집처 누적 건수가 표시될 수 있습니다. 더 보기를 누르면 다음 페이지를 리뷰 번호 기준으로 중복 없이 이어 붙이며, 마지막 페이지에서는 버튼이 사라집니다. 다음 offset은 서버에서 받은 행 수만큼 증가합니다. 조회 도중 추가·삭제된 리뷰 때문에 페이지 경계가 이동할 수 있으며, 목록을 새로 열면 최신순 첫 페이지부터 조회합니다.

본인 리뷰는 별점과 본문을 수정할 수 있으며 실패 시 작성 내용을 유지합니다. 재입고 알림 UI와 미완성 랭킹·신상품·세일·뷰티 추천 메뉴는 숨겨져 있습니다. 기존 알림 데이터는 삭제하지 않습니다.

### 배포 서버 구분 (`server_number.txt`)

Jenkins 프론트엔드 배포(`infra/jenkins/frontend/Jenkinsfile`)가 서버마다 `/var/www/html/server_number.txt`를 `서버번호 IP뒷자리` 형식으로 만듭니다. 탭 제목은 `엄니도영`으로 표시하고, 응답 서버 번호는 `/server`에서 확인합니다.

| 서버 | IP | `server_number.txt` | `/server` 표시 |
| --- | --- | --- | --- |
| Nginx-01 (Blue) | 192.168.0.125 | `1 125` | `1` |
| Nginx-02 (Green) | 192.168.0.126 | `2 126` | `2` |

- `src/views/home/ServerNumber.vue`: 2초마다 읽어 첫 번째 값(서버 번호)만 표시합니다.

모든 서버에 같은 `index.html`이 배포되므로 번호는 HTML이 아니라 이 파일에서 읽습니다. 배포할 때마다 Jenkins가 다시 만들므로 서버에서 직접 고치지 않고, `frontend/shop/public/`에도 추가하지 않습니다.

배포 후에는 각 서버에 직접 요청해 번호 파일과 배포된 빌드를 확인합니다.

```sh
curl http://192.168.0.125/server_number.txt   # 1 125
curl http://192.168.0.126/server_number.txt   # 2 126
curl -s http://192.168.0.125/ | grep -o '<!-- omni [^ ]* -->'   # 배포된 커밋-빌드 번호
```

